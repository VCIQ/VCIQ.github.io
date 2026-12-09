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

    def test_stale_fallback_snapshot_is_not_carried_without_current_observations(self):
        previous = {"sources": {"original": {"consecutiveFailures": 5}},
                    "fallbackCoverage": {"schemaVersion": 1, "observed": 100}}
        result = rebuild_source_health_summary(previous)
        self.assertNotIn("fallbackCoverage", result)
        self.assertEqual(result["sources"]["original"]["consecutiveFailures"], 5)

    def test_projection_has_explicit_observation_time(self):
        result = rebuild_source_health_summary(
            {"sources": {"original": {}}},
            fallback_observations=[], fallback_now=NOW)
        self.assertEqual(
            result["fallbackCoverage"]["observedAt"],
            "2026-12-08T15:00:00+00:00")

    def test_empty_fallback_projection_is_distinct_from_absent(self):
        summary = rebuild_source_health_summary(
            {"sources": {"battery-china": {}}},
            fallback_observations=[], fallback_now=NOW)
        self.assertEqual(summary["fallbackCoverage"]["observed"], 0)
        self.assertEqual(summary["fallbackCoverage"]["targets"], [])

    def test_reviewed_ledger_routes_project_without_promoting_source(self):
        source = {"sources": {"original": {
            "consecutiveFailures": 4, "lastSuccessAt": "2026-11-01T00:00:00Z",
            "collectionState": "quarantined",
        }}}
        article = {"refreshAudit": {"completedAt": "2026-12-08T14:45:00Z",
                                    "crawlBatchId": "audit-batch-1"}, "sourceStatus": [
            {"id": "backup-1", "status": "ok", "accepted": 5,
             "crawlBatchId": "audit-batch-1",
             "bodyVerified": True, "publishedAtVerified": True,
             "publishedAt": "2026-12-07T09:00:00Z",
             "dateEvidence": "publisher_html"},
        ]}
        routes = {"backup-1": {"approved": True,
            "target_source_id": "original", "alternate_source_id": "separate-media",
            "robots_allowed": True, "usage_allowed": True, "identity_verified": True}}
        normal = rebuild_source_health_summary(source)
        alternate = rebuild_source_health_summary(
            source, article_payload=article, reviewed_fallback_routes=routes,
            fallback_now=NOW)
        self.assertEqual(alternate["sources"]["original"]["consecutiveFailures"], 4)
        self.assertEqual(alternate["sources"]["original"]["collectionState"], "quarantined")
        self.assertEqual(alternate["sources"]["original"]["lastSuccessAt"], normal["sources"]["original"]["lastSuccessAt"])
        self.assertEqual(alternate["fallbackCoverage"]["shadowEligible"], 1)
        self.assertFalse(alternate["fallbackCoverage"]["publicationEnabled"])

    def test_empty_approval_does_not_fabricate_coverage(self):
        source = {"sources": {"original": {"collectionState": "quarantined"}}}
        article = {"refreshAudit": {"completedAt": "2026-12-08T14:45:00Z"}, "sourceStatus": [{"id":"backup-1","status":"ok","accepted": 9}]}
        value = rebuild_source_health_summary(
            source, article_payload=article, reviewed_fallback_routes={},
            fallback_now=NOW)
        self.assertEqual(value["fallbackCoverage"]["observed"], 0)
        self.assertEqual(value["fallbackCoverage"]["targets"], [])

    def test_old_ledger_cannot_claim_fresh_shadow_coverage(self):
        previous = {"sources": {"original": {"consecutiveFailures": 7}}}
        article = {"refreshAudit": {"completedAt": "2026-12-01T15:00:00Z"},
                   "sourceStatus": [{"id": "backup-1", "status": "ok"}]}
        with self.assertRaisesRegex(ValueError, "stale"):
            rebuild_source_health_summary(previous, article_payload=article,
                reviewed_fallback_routes={}, fallback_now=NOW)
        self.assertEqual(previous["sources"]["original"]["consecutiveFailures"], 7)

    def test_missing_or_future_crawl_completion_rejected(self):
        for timestamp in (None, "2026-12-09T15:00:00Z", "invalid", "2026-12-08"):
            payload = {"refreshAudit": {"completedAt": timestamp}, "sourceStatus": []}
            with self.assertRaises(ValueError):
                rebuild_source_health_summary(
                    {"sources": {"original": {}}}, article_payload=payload,
                    reviewed_fallback_routes={}, fallback_now=NOW)

    def test_routes_cannot_be_mixed_with_preprocessed_observations(self):
        with self.assertRaises(ValueError):
            rebuild_source_health_summary(
                {"sources": {"original": {}}}, article_payload={"sourceStatus":[]},
                reviewed_fallback_routes={}, fallback_observations=[], fallback_now=NOW)

    def test_ledger_route_requires_explicit_source_status_list(self):
        with self.assertRaises(ValueError):
            rebuild_source_health_summary(
                {"sources": {"original": {}}}, article_payload={"articles":[]},
                reviewed_fallback_routes={}, fallback_now=NOW)

    def test_reproducible_timestamp_required(self):
        with self.assertRaises(ValueError):
            rebuild_source_health_summary(
                {"sources": {"battery-china": {}}}, fallback_observations=[])

if __name__ == "__main__":
    unittest.main()
