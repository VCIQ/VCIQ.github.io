"""Offline safeguards for optional SourceStatus -> fallback observation mapping."""
import unittest
from datetime import datetime, timezone

from tools.source_fallback_ledger_adapter import map_fallback_statuses
from tools.source_fallback_status import project_fallback_coverage

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
ROUTE = {
    "feed-1": {
        "approved": True, "target_source_id": "original-media",
        "alternate_source_id": "independent-media",
        "robots_allowed": True, "usage_allowed": True,
        "identity_verified": True,
    }
}

class LedgerAdapterTests(unittest.TestCase):
    def test_health_ok_is_not_body_or_date_evidence(self):
        mapped = map_fallback_statuses([{
            "id": "feed-1", "status": "ok", "accepted": 10,
            "publishedAt": "2026-12-07T09:00:00Z",
        }], ROUTE)
        self.assertEqual(len(mapped), 1)
        self.assertFalse(mapped[0]["body_accessible"])
        self.assertIsNone(mapped[0]["published_at"])
        projected = project_fallback_coverage(mapped, now=NOW, known_source_ids={"original-media"})
        self.assertEqual(projected["states"]["listing_only"], 1)
        self.assertEqual(projected["shadowEligible"], 0)

    def test_explicit_verified_evidence_only_shadow_eligible(self):
        rows = map_fallback_statuses([{
            "id": "feed-1", "status": "ok", "bodyVerified": True,
            "publishedAtVerified": True, "dateEvidence": "publisher_html",
            "publishedAt": "2026-12-07T09:00:00Z",
            "crawlBatchId": "refresh-20261208",
        }], ROUTE, expected_batch_id="refresh-20261208")
        projected = project_fallback_coverage(rows, now=NOW, known_source_ids={"original-media"})
        self.assertEqual(projected["shadowEligible"], 1)
        self.assertFalse(projected["publicationEnabled"])
        self.assertFalse(projected["originalSourceRecoveryUpdated"])

    def test_retained_previous_batch_cannot_reuse_positive_evidence(self):
        raw = {
            "id": "feed-1", "status": "ok", "bodyVerified": True,
            "publishedAtVerified": True, "dateEvidence": "publisher_feed",
            "publishedAt": "2026-12-07T09:00:00Z",
            "crawlBatchId": "older-run",
        }
        for expected in (None, "", "current-run"):
            with self.subTest(expected=expected):
                rows = map_fallback_statuses(
                    [raw], ROUTE, expected_batch_id=expected
                )
                self.assertFalse(rows[0]["body_accessible"])
                result = project_fallback_coverage(
                    rows, now=NOW, known_source_ids={"original-media"}
                )
                self.assertEqual(result["shadowEligible"], 0)

    def test_batch_id_missing_in_row_or_audit_fails_closed(self):
        raw = {
            "id": "feed-1", "status": "ok", "bodyVerified": True,
            "publishedAtVerified": True, "dateEvidence": "publisher_html",
            "publishedAt": "2026-12-07T09:00:00Z",
        }
        for expected in (None, "current-run"):
            rows = map_fallback_statuses(
                [raw], ROUTE, expected_batch_id=expected
            )
            self.assertFalse(rows[0]["body_accessible"])

    def test_unapproved_or_unknown_routes_are_ignored(self):
        routes = dict(ROUTE, **{"feed-2": {**ROUTE["feed-1"], "approved": False}})
        rows = map_fallback_statuses([
            {"id": "feed-2", "status": "ok"},
            {"id": "unknown", "status": "ok"},
            {"id": "feed-1", "status": "error"}
        ], routes)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["alternate_source_id"], "independent-media")

    def test_retained_snapshot_not_new_evidence(self):
        rows = map_fallback_statuses([{
            "id": "feed-1", "status": "ok", "retainedPrevious": True,
            "bodyVerified": True, "publishedAtVerified": True,
            "dateEvidence": "publisher_html", "publishedAt": "2026-12-07T09:00:00Z",
        }], ROUTE)
        self.assertFalse(rows[0]["body_accessible"])
        self.assertIsNone(rows[0]["published_at"])

    def test_waf_wins_over_article_evidence(self):
        rows = map_fallback_statuses([{
            "id": "feed-1", "status": "ok", "wafChallenge": True,
            "bodyVerified": True, "publishedAtVerified": True,
            "dateEvidence": "publisher_html", "publishedAt": "2026-12-07T09:00:00Z",
        }], ROUTE)
        projected = project_fallback_coverage(rows, now=NOW, known_source_ids={"original-media"})
        self.assertEqual(projected["states"]["waf_challenge"], 1)

    def test_terms_not_confirmed_block(self):
        route = {**ROUTE["feed-1"], "usage_allowed": None}
        rows = map_fallback_statuses([{"id": "feed-1", "status": "ok"}], {"feed-1": route})
        projected = project_fallback_coverage(rows, now=NOW, known_source_ids={"original-media"})
        self.assertEqual(projected["states"]["blocked"], 1)

    def test_missing_source_identity_stays_pending(self):
        route = {**ROUTE["feed-1"], "identity_verified": None}
        rows = map_fallback_statuses([{"id": "feed-1", "status": "ok"}], {"feed-1": route})
        projected = project_fallback_coverage(rows, now=NOW, known_source_ids={"original-media"})
        self.assertEqual(projected["states"]["identity_pending"], 1)

if __name__ == "__main__":
    unittest.main()
