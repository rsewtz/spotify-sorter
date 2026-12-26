"""Offline tests for genre lookup and routing. The Claude API is mocked."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import classifier


def fake_client(confidence, route="auto-file"):
    """Stand in for anthropic.Anthropic() and return one fixed answer."""
    answer = {
        "bucket": "Country",
        "confidence": confidence,
        "reasoning": "test",
        "route": route,
        "review_reason": "null" if route == "auto-file" else "ambiguous-crossover",
    }
    response = SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=answer)])
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **_: response))


class ClassifierTests(unittest.TestCase):
    def setUp(self):
        # Replace the module's cache so tests never read the real library.
        cache = {
            "id-1": {"artist_name": "Inferred Artist", "genre_tags": ["country"], "data_source": "model_inferred"},
            "id-2": {"artist_name": "Live Artist", "genre_tags": ["house"], "data_source": "live"},
        }
        names = {"inferred artist": "id-1", "live artist": "id-2"}
        for target, value in (("_genre_cache", cache), ("_name_index", names), ("_cache_loaded", True)):
            patcher = patch.object(classifier, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def classify(self, artist, confidence, route="auto-file"):
        with patch.object(classifier.anthropic, "Anthropic", lambda: fake_client(confidence, route)):
            return classifier.classify_song("Song", artist_name=artist, album=None)

    def test_lookup_by_id_then_by_name_ignoring_case(self):
        self.assertEqual(classifier._lookup_genres("id-2", "Inferred Artist"), (["house"], "live"))
        self.assertEqual(classifier._lookup_genres(None, "LIVE ARTIST"), (["house"], "live"))

    def test_unknown_artist_is_treated_as_inferred(self):
        self.assertEqual(classifier._lookup_genres(None, "Nobody"), ([], "model_inferred"))

    def test_penalty_sends_inferred_song_to_review(self):
        result = self.classify("Inferred Artist", 85)
        self.assertEqual((result["raw_confidence"], result["confidence"]), (85, 65))
        self.assertEqual((result["route"], result["review_reason"]), ("review-queue", "low-confidence"))

    def test_inferred_song_is_filed_at_exactly_the_threshold(self):
        result = self.classify("Inferred Artist", 90)
        self.assertEqual((result["confidence"], result["route"]), (70, "auto-file"))

    def test_live_and_verified_sources_are_not_penalized(self):
        classifier.inject_verified("Verified Artist", ["country"])
        for artist in ("Live Artist", "Verified Artist"):
            with self.subTest(artist=artist):
                result = self.classify(artist, 85)
                self.assertEqual((result["confidence"], result["route"]), (85, "auto-file"))

    def test_ambiguous_song_keeps_its_review_reason(self):
        result = self.classify("Inferred Artist", 95, route="review-queue")
        self.assertEqual(result["review_reason"], "ambiguous-crossover")

    def test_confidence_never_goes_below_zero(self):
        self.assertEqual(self.classify("Inferred Artist", 5)["confidence"], 0)


class CalibrationSetTests(unittest.TestCase):
    def test_labels_use_known_values(self):
        entries = json.loads((ROOT / "data" / "calibration_set.json").read_text())
        buckets = {"EDM/Party", "Country", "Indie/Dream Pop", "Exclude", "ambiguous"}
        self.assertEqual(len(entries), 12)
        for entry in entries:
            with self.subTest(title=entry["title"]):
                self.assertIn(entry["expected_bucket"], buckets)
                self.assertIn(entry["expected_route"], {"auto-file", "review-queue"})
                self.assertTrue(entry["genre_tags"])


if __name__ == "__main__":
    unittest.main()
