import json
import sys
from pathlib import Path

_project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_project_root / "src"))

from auth import get_spotify_client
from classifier import classify_song


def fetch_spotify_metadata(sp, title: str, artist: str) -> dict:
    """Live Spotify fallback — only called when genre_tags is absent from the entry."""
    results = sp.search(q=f"track:{title} artist:{artist}", type="track", limit=1)
    tracks = results["tracks"]["items"]
    if not tracks:
        return {"album": None, "genre_tags": []}

    track = tracks[0]
    album = track["album"]["name"]
    artist_id = track["artists"][0]["id"]
    artist_info = sp.artist(artist_id)
    genre_tags = artist_info.get("genres", [])

    return {"album": album, "genre_tags": genre_tags}


def main():
    calibration_path = _project_root / "data" / "calibration_set.json"
    entries = json.loads(calibration_path.read_text())

    # Only init Spotify client if at least one entry is missing genre_tags.
    needs_spotify = any("genre_tags" not in e for e in entries)
    sp = get_spotify_client() if needs_spotify else None

    total = len(entries)
    mismatches = 0

    print(f"Running calibration on {total} songs...\n")
    print("=" * 72)

    for entry in entries:
        title = entry["title"]
        artist = entry["artist"]
        expected_bucket = entry["expected_bucket"]
        expected_route = entry["expected_route"]
        test_type = entry["test_type"]

        if "genre_tags" in entry:
            meta = {"album": entry.get("album"), "genre_tags": entry["genre_tags"]}
            genre_source = "json"
        else:
            meta = fetch_spotify_metadata(sp, title, artist)
            genre_source = "spotify"
        result = classify_song(title, artist, meta["album"], meta["genre_tags"])

        actual_bucket = result["bucket"]
        actual_route = result["route"]
        actual_confidence = result["confidence"]
        actual_review_reason = result["review_reason"]
        actual_reasoning = result["reasoning"]

        # For ambiguous entries the bucket is genuinely contested — only the route is checked.
        if expected_bucket == "ambiguous":
            passed = actual_route == expected_route
        else:
            passed = actual_bucket == expected_bucket and actual_route == expected_route

        if not passed:
            mismatches += 1

        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {title} — {artist}  ({test_type})")
        print(f"  Genre tags : {', '.join(meta['genre_tags']) or 'none'}  [{genre_source}]")

        if passed:
            print(f"  Bucket     : {actual_bucket}  (confidence: {actual_confidence})")
            print(f"  Route      : {actual_route}  (review_reason: {actual_review_reason})")
            print(f"  Reasoning  : {actual_reasoning}")
        else:
            if expected_bucket != "ambiguous":
                bucket_match = actual_bucket == expected_bucket
                print(
                    f"  Bucket     : expected={expected_bucket!r}  actual={actual_bucket!r}"
                    f"  {'ok' if bucket_match else '!! MISMATCH'}"
                )
            route_match = actual_route == expected_route
            print(
                f"  Route      : expected={expected_route!r}  actual={actual_route!r}"
                f"  {'ok' if route_match else '!! MISMATCH'}"
            )
            print(f"  Confidence : {actual_confidence}")
            print(f"  Reasoning  : {actual_reasoning}")

        print()

    print("=" * 72)
    print(f"Results: {total - mismatches}/{total} passed,  {mismatches} mismatch(es)")


if __name__ == "__main__":
    main()
