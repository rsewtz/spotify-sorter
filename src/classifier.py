import os
from pathlib import Path
from dotenv import load_dotenv
import anthropic

_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / "config" / ".env")

_contract_path = _project_root / "docs" / "decision_contract.md"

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
                "description": "Confidence score 0–100.",
            },
            "reasoning": {
                "type": "string",
                "description": "One-line plain language explanation of the classification.",
            },
            "route": {
                "type": "string",
                "enum": ["auto-file", "review-queue"],
                "description": "Filing route: auto-file if confidence >= 70 and no tie-break applies, otherwise review-queue.",
            },
            "review_reason": {
                "type": "string",
                "enum": ["low-confidence", "ambiguous-crossover", "missing-data", "null"],
                "description": "Reason for routing to review queue, or 'null' when route is auto-file.",
            },
        },
        "required": ["bucket", "confidence", "reasoning", "route", "review_reason"],
    },
}


def classify_song(
    title: str,
    artist: str,
    album: str | None,
    genre_tags: list[str] | None,
) -> dict:
    """Classify a song against the decision contract using Claude.

    Returns a dict with keys: bucket, confidence, reasoning, route, review_reason.
    """
    contract = _contract_path.read_text()

    genre_str = ", ".join(genre_tags) if genre_tags else "none available"
    album_str = album or "unknown"

    user_content = (
        f"Classify this song according to the decision contract.\n\n"
        f"Track title: {title}\n"
        f"Artist: {artist}\n"
        f"Album: {album_str}\n"
        f"Artist genre tags: {genre_str}"
    )

    client = anthropic.Anthropic()

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=(
            "You are a music classifier. Apply the decision contract below exactly as written. "
            "Do not invent genre signals not present in the metadata. "
            "Call the classify_song tool with your result.\n\n"
            f"---\n\n{contract}"
        ),
        messages=[{"role": "user", "content": user_content}],
        tools=[_CLASSIFY_TOOL],
        tool_choice={"type": "tool", "name": "classify_song"},
    )

    tool_use = next(b for b in response.content if b.type == "tool_use")
    return tool_use.input
