"""Tests that fallback coverage is additive and never alters source-health streaks."""
import unittest
from datetime import datetime, timezone
from tools.source_health_summary import rebuild_source_health_summary

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)

class SourceFallbackProjectionTests(unittest.TestCase):
    def test_default_snapshot_unchanged(self):
        original = {"sources": {"battery-china": {
            "status": "error", "consecutiveFailures": 6,
            "lastSuccessfulAt": "2026-11-01T00:00:00Z"
        }}}
        without = rebuild_source_health_summary(original)
        self.assertNotIn("fallbackCoverage", without)
        with_fallback = rebuild_source_health_summary(
            original, fallback_now=NOW,
            fallback_observations=[{
                "target_source_id": "battery-china",
                "alternate_source_id": "bjx",
                "robots_allowed": True, "usage_allowed": True,
                "source_identity_verified": True, "body_accessible": True,
                "published_at": "2026-12-07T00:00:00Z",
                "date_evidence": "publisher_html",
            }],
        )
        self.assertEqual(with_fallback["sources"], without["sources"])
        self.assertEqual(with_fallback["fallbackCoverage"]["shadowEligible"], 1)
        self.assertFalse(with_fallback["fallbackCoverage"]["publicationEnabled"])
        self.assertFalse(with_fallback["fallbackCoverage"]["originalSourceRecoveryUpdated"])
        self.assertEqual(original["sources"]["battery-china"]["consecutiveFailures"], 6)

    def test_empty_fallback_projection_is_distinct_from_absent(self):
        summary = rebuild_source_health_summary(
            {"sources": {"battery-china": {}}},
            fallback_observations=[], fallback_now=NOW)
        self.assertEqual(summary["fallbackCoverage"]["observed"], 0)
        self.assertEqual(summary["fallbackCoverage"]["targets"], [])

    def test_reproducible_timestamp_required(self):
        with self.assertRaises(ValueError):
            rebuild_source_health_summary(
                {"sources": {"battery-china": {}}}, fallback_observations=[])

if __name__ == "__main__":
    unittest.main()
