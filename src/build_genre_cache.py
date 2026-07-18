"""
Build data/artist_genre_cache.json from the liked-songs library.

For each unique artist:
  1. Try a live Spotify artist lookup — if genres come back, data_source=live.
  2. If Spotify returns empty genres, ask Claude to infer them — data_source=model_inferred.

The cache is keyed by Spotify artist ID and written incrementally after every entry,
so an interrupted run can be resumed safely (already-cached artists are skipped).
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_project_root / "src"))

from dotenv import load_dotenv
load_dotenv(_project_root / "config" / ".env")

import anthropic
import spotipy
from auth import get_spotify_client

_cache_path = _project_root / "data" / "artist_genre_cache.json"

_INFER_TOOL = {
    "name": "infer_artist_genres",
    "description": "Return Spotify-style genre tags for an artist based on general music knowledge.",
    "input_schema": {
        "type": "object",
        "properties": {
            "genre_tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "2–5 Spotify-style lowercase genre tags (e.g. 'indie pop', 'house', "
                    "'country', 'hip hop'). Return fewer tags if genuinely uncertain — "
                    "do not guess."
                ),
            }
        },
        "required": ["genre_tags"],
    },
}


def _spotify_artist_with_retry(sp: spotipy.Spotify, artist_id: str, max_retries: int = 4) -> dict:
    for attempt in range(max_retries):
        try:
            return sp.artist(artist_id)
        except spotipy.SpotifyException as exc:
            if exc.http_status == 429:
                retry_after = 5
                if exc.headers:
                    retry_after = int(exc.headers.get("Retry-After", 5))
                wait = retry_after + 1
                print(f"  [Spotify 429] sleeping {wait}s …")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"Spotify lookup failed after {max_retries} retries for {artist_id}")


def _infer_genres_llm(
    client: anthropic.Anthropic,
    artist_name: str,
    sample_tracks: list[str],
    max_retries: int = 3,
) -> list[str]:
    tracks_str = ", ".join(sample_tracks[:6]) if sample_tracks else "unknown"
    for attempt in range(max_retries):
        try:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=256,
                system=(
                    "You are a music metadata assistant. Return Spotify-style genre tags for artists. "
                    "Use lowercase, real Spotify genre labels (e.g. 'indie pop', 'edm', 'country', "
                    "'hip hop'). Return 2–5 tags that best describe the artist's primary genre(s). "
                    "Return fewer tags rather than guessing."
                ),
                messages=[{
                    "role": "user",
                    "content": (
                        f"What Spotify-style genre tags best describe the artist '{artist_name}'?\n"
                        f"Sample tracks/albums from this artist in the library: {tracks_str}"
                    ),
                }],
                tools=[_INFER_TOOL],
                tool_choice={"type": "tool", "name": "infer_artist_genres"},
            )
            tool_use = next(b for b in response.content if b.type == "tool_use")
            return tool_use.input["genre_tags"]
        except anthropic.RateLimitError:
            wait = 5 * (2 ** attempt)  # 5, 10, 20 s
            print(f"  [Anthropic 429] sleeping {wait}s …")
            time.sleep(wait)
    raise RuntimeError(f"LLM inference failed after {max_retries} retries for '{artist_name}'")


def _fetch_all_liked_tracks(sp: spotipy.Spotify) -> list[dict]:
    """Page through current_user_saved_tracks and return all items."""
    first = sp.current_user_saved_tracks(limit=1)
    total = first["total"]
    print(f"Fetching {total} liked songs …")

    items = []
    limit = 50
    offset = 0
    while offset < total:
        batch = sp.current_user_saved_tracks(limit=limit, offset=offset)
        items.extend(batch["items"])
        offset += limit
        print(f"  {min(offset, total)}/{total}", end="\r")
    print()
    return items


def main():
    sp = get_spotify_client()
    llm = anthropic.Anthropic()

    # Load existing cache so interrupted runs can resume.
    if _cache_path.exists():
        cache: dict = json.loads(_cache_path.read_text())
        print(f"Loaded existing cache — {len(cache)} entries already resolved.\n")
    else:
        cache = {}

    # Build artist_id → {name, sample_tracks} from liked songs.
    liked = _fetch_all_liked_tracks(sp)
    artists: dict[str, dict] = {}
    for item in liked:
        track = item["track"]
        for a in track["artists"]:
            aid = a["id"]
            if aid not in artists:
                artists[aid] = {"name": a["name"], "tracks": []}
            artists[aid]["tracks"].append(f"{track['name']} ({track['album']['name']})")

    total = len(artists)
    new_live = new_inferred = skipped = 0
    print(f"Found {total} unique artists. Building genre cache …\n")

    for i, (artist_id, info) in enumerate(artists.items(), 1):
        name = info["name"]

        if artist_id in cache:
            skipped += 1
            print(f"[{i:3}/{total}] {name} — already cached ({cache[artist_id]['data_source']})")
            continue

        print(f"[{i:3}/{total}] {name}", end=" — ")

        # 1. Try live Spotify lookup.
        artist_info = _spotify_artist_with_retry(sp, artist_id)
        genre_tags: list[str] = artist_info.get("genres", [])

        if genre_tags:
            data_source = "live"
            print(f"live  {genre_tags}")
            new_live += 1
        else:
            # 2. Fall back to LLM inference.
            print("no Spotify genres → inferring … ", end="", flush=True)
            genre_tags = _infer_genres_llm(llm, name, info["tracks"])
            data_source = "model_inferred"
            print(f"{genre_tags}")
            new_inferred += 1

        cache[artist_id] = {
            "artist_name": name,
            "genre_tags": genre_tags,
            "data_source": data_source,
            "resolved_at": datetime.now(timezone.utc).isoformat(),
        }

        # Write after every entry — a crash loses at most one lookup.
        _cache_path.write_text(json.dumps(cache, indent=2))

        # Small courtesy delay between Spotify requests.
        time.sleep(0.15)

    print(f"\nDone.")
    print(f"  {new_live} live, {new_inferred} model_inferred, {skipped} already cached.")
    print(f"  Cache: {_cache_path}")


if __name__ == "__main__":
    main()
