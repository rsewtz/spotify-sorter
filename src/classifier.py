"""
Song classifier backed by the decision contract and a local artist genre cache.

Genre tags are read from data/artist_genre_cache.json (keyed by artist ID, with a
name-based fallback index). Genre data never needs to be passed in per-song.

v6 confidence penalty: when data_source is model_inferred, 20 points are deducted
from the model's raw confidence before checking the 70-point auto-file threshold.
The penalty is applied host-side; the model always returns its raw score.
"""
import json
from pathlib import Path
from dotenv import load_dotenv
import anthropic

_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / "config" / ".env")

_contract_path = _project_root / "docs" / "decision_contract.md"
_cache_path = _project_root / "data" / "artist_genre_cache.json"

# Lazily populated at first call.
_genre_cache: dict = {}      # artist_id  → cache entry
_name_index: dict = {}       # lower(artist_name) → artist_id / synthetic key
_cache_loaded = False
_contract_text: str | None = None

_CLASSIFY_TOOL = {
    "name": "classify_song",
    "description": "Output the classification result for a song according to the decision contract.",
    "input_schema": {
        "type": "object",
        "properties": {
            "bucket": {
                "type": "string",
                "enum": ["EDM/Party", "Country", "Indie/Dream Pop", "Exclude"],
                "description": "The classification bucket.",
            },
            "confidence": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100,
                "description": (
                    "Raw confidence score 0–100 before any data-source penalty. "
                    "Do not apply the model_inferred penalty yourself — the host applies it."
                ),
            },
            "reasoning": {
                "type": "string",
                "description": "One-line plain language explanation of the classification.",
            },
            "route": {
                "type": "string",
                "enum": ["auto-file", "review-queue"],
                "description": (
                    "Filing route based on raw confidence and contract rules "
                    "(ambiguous-crossover, missing-data, tie-break). "
                    "Do not apply the model_inferred penalty here — the host may override."
                ),
            },
            "review_reason": {
                "type": "string",
                "enum": ["low-confidence", "ambiguous-crossover", "missing-data", "null"],
                "description": "Reason for review-queue routing, or 'null' when auto-filing.",
            },
        },
        "required": ["bucket", "confidence", "reasoning", "route", "review_reason"],
    },
}

_MODEL_INFERRED_PENALTY = 20


def _load_cache() -> None:
    global _genre_cache, _name_index, _cache_loaded
    if _cache_loaded:
        return
    if _cache_path.exists():
        raw: dict = json.loads(_cache_path.read_text())
        _genre_cache.update(raw)
        for aid, entry in raw.items():
            _name_index[entry["artist_name"].lower()] = aid
    _cache_loaded = True


def inject_verified(artist_name: str, genre_tags: list[str]) -> None:
    """Inject a verified genre entry by artist name into the in-memory cache.

    Used by run_calibration.py so the calibration harness doesn't need to write
    to the cache file. Verified entries are never penalised.
    """
    _load_cache()
    key = f"__verified__{artist_name.lower()}"
    _genre_cache[key] = {
        "artist_name": artist_name,
        "genre_tags": genre_tags,
        "data_source": "verified",
    }
    _name_index[artist_name.lower()] = key


def _lookup_genres(artist_id: str | None, artist_name: str) -> tuple[list[str], str]:
    """Return (genre_tags, data_source) from cache.

    Lookup order: artist_id → artist_name (case-insensitive) → model_inferred fallback.
    """
    _load_cache()
    if artist_id and artist_id in _genre_cache:
        entry = _genre_cache[artist_id]
        return entry["genre_tags"], entry["data_source"]
    name_key = artist_name.lower()
    if name_key in _name_index:
        entry = _genre_cache[_name_index[name_key]]
        return entry["genre_tags"], entry["data_source"]
    return [], "model_inferred"


def classify_song(
    title: str,
    artist_name: str,
    album: str | None,
    artist_id: str | None = None,
) -> dict:
    """Classify a song against the decision contract using Claude.

    Genre tags are resolved from the artist genre cache (by artist_id, then by
    artist_name). The v6 confidence penalty is applied host-side when the source
    is model_inferred.

    Returns a dict with keys:
      bucket, confidence (effective, post-penalty), raw_confidence,
      reasoning, route, review_reason, data_source.
    """
    global _contract_text
    if _contract_text is None:
        _contract_text = _contract_path.read_text()

    genre_tags, data_source = _lookup_genres(artist_id, artist_name)

    genre_str = ", ".join(genre_tags) if genre_tags else "none available"
    album_str = album or "unknown"

    user_content = (
        f"Classify this song according to the decision contract.\n\n"
        f"Track title: {title}\n"
        f"Artist: {artist_name}\n"
        f"Album: {album_str}\n"
        f"Artist genre tags: {genre_str}\n"
        f"Genre data source: {data_source}"
    )

    client = anthropic.Anthropic()

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=(
            "You are a music classifier. Apply the decision contract below exactly as written. "
            "Do not invent genre signals not present in the metadata. "
            "Return your raw confidence score before any data-source penalty — the host applies "
            "the model_inferred penalty separately. "
            "Call the classify_song tool with your result.\n\n"
            f"---\n\n{_contract_text}"
        ),
        messages=[{"role": "user", "content": user_content}],
        tools=[_CLASSIFY_TOOL],
        tool_choice={"type": "tool", "name": "classify_song"},
    )

    tool_use = next(b for b in response.content if b.type == "tool_use")
    result = dict(tool_use.input)

    # v6: apply confidence penalty for model_inferred sources, host-side.
    raw_confidence: int = result["confidence"]
    if data_source == "model_inferred":
        effective_confidence = max(0, raw_confidence - _MODEL_INFERRED_PENALTY)
        # Override route if the penalty pushes an auto-file below the threshold.
        if result["route"] == "auto-file" and effective_confidence < 70:
            result["route"] = "review-queue"
            result["review_reason"] = "low-confidence"
    else:
        effective_confidence = raw_confidence

    result["raw_confidence"] = raw_confidence
    result["confidence"] = effective_confidence
    result["data_source"] = data_source

    return result
