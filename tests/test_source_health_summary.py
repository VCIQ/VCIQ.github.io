from __future__ import annotations

import copy
import unittest
from datetime import datetime, timezone

from tools.source_health_summary import rebuild_source_health_summary
from tools.tracking_source_governance import normalize_tracking_sources


class SourceHealthSummaryTests(unittest.TestCase):
    def stale_payload(self) -> dict:
        return {
            "schemaVersion": 3,
            "generatedAt": "2026-08-07T06:00:00+00:00",
            "activeAlertCount": 3,
            "activeAlerts": ["a", "b", "ghost"],
            "quarantinedSourceCount": 2,
            "quarantinedSources": ["a", "b"],
            "probationSourceCount": 0,
            "probationSources": [],
            "sources": {
                "a": {
                    "id": "a",
                    "alertActive": True,
                    "collectionState": "quarantined",
                    "priority": "normal",
                },
                "b": {
                    "id": "b",
                    "alertActive": True,
                    "collectionState": "probation",
                    "priority": "low",
                    "performance": {"reviewRequired": True, "reviewState": "monitor"},
                },
            },
        }

    def test_rebuild_changes_only_aggregate_fields(self) -> None:
        payload = self.stale_payload()
        before_sources = copy.deepcopy(payload["sources"])
        normalized = rebuild_source_health_summary(payload)
        self.assertEqual(normalized["sources"], before_sources)
        self.assertEqual(normalized["activeAlertCount"], 2)
        self.assertEqual(normalized["activeAlerts"], ["a", "b"])
        self.assertEqual(normalized["quarantinedSources"], ["a"])
        self.assertEqual(normalized["probationSources"], ["b"])
        self.assertEqual(normalized["lowPrioritySources"], ["b"])
        self.assertEqual(normalized["performanceReviewSources"], ["b"])
        self.assertEqual(normalized["monitorSources"], ["b"])
        self.assertEqual(normalized["generatedAt"], payload["generatedAt"])

    def test_reviewed_fallback_requires_matching_audited_crawl_batch(self) -> None:
        now = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
        route = {
            "feed-1": {
                "approved": True, "target_source_id": "a",
                "alternate_source_id": "independent-media",
                "robots_allowed": True, "usage_allowed": True,
                "identity_verified": True,
            }
        }
        article = {
            "refreshAudit": {
                "completedAt": "2026-12-08T14:59:00Z",
                "crawlBatchId": "current-run",
            },
            "sourceStatus": [{
                "id": "feed-1", "status": "ok",
                "bodyVerified": True, "publishedAtVerified": True,
                "publishedAt": "2026-12-07T09:00:00Z",
                "dateEvidence": "publisher_feed",
                "crawlBatchId": "previous-run",
            }],
        }
        old = rebuild_source_health_summary(
            self.stale_payload(), article_payload=article,
            reviewed_fallback_routes=route, fallback_now=now,
        )
        self.assertEqual(old["fallbackCoverage"]["shadowEligible"], 0)
        self.assertEqual(old["fallbackCoverage"]["states"]["listing_only"], 1)
        article["sourceStatus"][0]["crawlBatchId"] = "current-run"
        fresh = rebuild_source_health_summary(
            self.stale_payload(), article_payload=article,
            reviewed_fallback_routes=route, fallback_now=now,
        )
        self.assertEqual(fresh["fallbackCoverage"]["shadowEligible"], 1)
        article["refreshAudit"].pop("crawlBatchId")
        missing = rebuild_source_health_summary(
            self.stale_payload(), article_payload=article,
            reviewed_fallback_routes=route, fallback_now=now,
        )
        self.assertEqual(missing["fallbackCoverage"]["shadowEligible"], 0)
        self.assertFalse(missing["fallbackCoverage"]["publicationEnabled"])

    def test_rebuild_is_idempotent(self) -> None:
        first = rebuild_source_health_summary(self.stale_payload())
        second = rebuild_source_health_summary(first)
        self.assertEqual(first, second)

    def test_governance_reports_summary_only_fixed_point_drift(self) -> None:
        config = {"tracks": [], "sources": []}
        ledger = {"added": [], "removed": []}
        payload = self.stale_payload()
        # Use non-auto health rows so governance has no row deletion reason.
        _, _, normalized, stats = normalize_tracking_sources(config, ledger, payload)
        self.assertEqual(normalized["sources"], payload["sources"])
        self.assertTrue(stats["healthSummaryChanged"])
        self.assertEqual(stats["healthRowsRemoved"], 0)


if __name__ == "__main__":
    unittest.main()
