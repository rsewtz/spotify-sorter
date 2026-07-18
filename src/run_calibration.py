"""
Run the classifier against the calibration set and report pass/fail for every entry.

Calibration entries carry embedded, manually-verified genre tags. These are injected
into the classifier's in-memory cache before any classification runs, so the cache file
(data/artist_genre_cache.json) does not need to exist for calibration to work.

For entries without genre_tags, the classifier falls back to its normal cache lookup
(live → model_inferred) just as it would for a full library run.
"""
import json
import sys
from pathlib import Path

_project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_project_root / "src"))

from classifier import classify_song, inject_verified


def main():
    calibration_path = _project_root / "data" / "calibration_set.json"
    entries = json.loads(calibration_path.read_text())

    # Inject verified genres into the in-memory cache before any classify calls.
    for entry in entries:
        if "genre_tags" in entry:
            inject_verified(entry["artist"], entry["genre_tags"])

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

        result = classify_song(title, artist_name=artist, album=None)

        actual_bucket = result["bucket"]
        actual_route = result["route"]
        actual_confidence = result["confidence"]
        actual_raw = result["raw_confidence"]
        actual_review_reason = result["review_reason"]
        actual_reasoning = result["reasoning"]
        data_source = result["data_source"]

        # For ambiguous entries the bucket is genuinely contested — only route is checked.
        if expected_bucket == "ambiguous":
            passed = actual_route == expected_route
        else:
            passed = actual_bucket == expected_bucket and actual_route == expected_route

        if not passed:
            mismatches += 1

        status = "PASS" if passed else "FAIL"
        conf_str = (
            f"confidence: {actual_confidence} (raw {actual_raw} − 20 penalty)"
            if data_source == "model_inferred"
            else f"confidence: {actual_confidence}"
        )

        print(f"[{status}] {title} — {artist}  ({test_type})")
        print(f"  Source     : {data_source}")

        if passed:
            print(f"  Bucket     : {actual_bucket}  ({conf_str})")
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
            print(f"  {conf_str}")
            print(f"  Reasoning  : {actual_reasoning}")

        print()

    print("=" * 72)
    print(f"Results: {total - mismatches}/{total} passed,  {mismatches} mismatch(es)")


if __name__ == "__main__":
    main()
