from __future__ import annotations

import unittest
from unittest.mock import patch
from datetime import UTC, datetime, timedelta

from tools.source_health_summary import main as reconcile_summary_cli
from tools.source_health_summary import rebuild_source_health_summary
from tools.update_source_health import DEFAULT_POLICY, update_health


def payload(status: dict, articles: list[dict] | None = None) -> dict:
    return {"sourceStatus": [status], "articles": articles or []}


def graded_article(source_id: str, grade: str) -> dict:
    return {
        "sourceId": source_id,
        "source": {"evidenceGrade": grade},
    }


class SourceHealthTest(unittest.TestCase):
    def test_post_rebase_projection_recounts_without_advancing_health(self) -> None:
        old = {"sources": {
            "a": {"publishedCount": 8, "retainedCount": 8, "consecutiveFailures": 2,
                  "performance": {"samples": [{"published": 8}]}},
            "b": {"publishedCount": 0, "retainedCount": 0, "collectionState": "quarantined"},
        }, "generatedAt": "2026-12-02T03:31:36+00:00"}
        articles = {"generatedAt": "2026-12-02T03:33:22+00:00",
                    "articles": [graded_article("b", "C")]}
        result = rebuild_source_health_summary(old, article_payload=articles)
        self.assertEqual(result["sources"]["a"]["retainedCount"], 0)
        self.assertEqual(result["sources"]["b"]["retainedCount"], 1)
        for key, row in old["sources"].items():
            self.assertEqual({k: v for k, v in result["sources"][key].items()
                              if k != "retainedCount"},
                             {k: v for k, v in row.items() if k != "retainedCount"})
        self.assertEqual(result["generatedAt"], old["generatedAt"])
        self.assertEqual(old["sources"]["a"]["retainedCount"], 8)
        self.assertEqual(rebuild_source_health_summary(result, article_payload=articles), result)

    def test_summary_cli_checks_requested_snapshot_without_writing(self) -> None:
        old = {"sources": {"a": {"retainedCount": 3}}}
        articles = {"articles": []}
        args = ["--state", "health.json", "--articles", "articles.json", "--check"]
        fixed = rebuild_source_health_summary(old, article_payload=articles)
        with patch("tools.source_health_summary._read", side_effect=[old, articles]), \
             patch("tools.source_health_summary.Path.write_text") as write:
            with self.assertRaises(SystemExit):
                reconcile_summary_cli(args)
            write.assert_not_called()
        with patch("tools.source_health_summary._read", side_effect=[fixed, articles]), \
             patch("tools.source_health_summary.Path.write_text") as write:
            self.assertEqual(reconcile_summary_cli(args), 0)
            write.assert_not_called()

    def test_retained_count_is_separate_from_stage_publication(self) -> None:
        state, _ = update_health(
            {},
            {
                "generatedAt": "2026-12-02T03:33:22+00:00",
                "sourceStatus": [
                    {"id": "search", "status": "ok", "accepted": 8,
                     "candidateCount": 8, "publishedCount": 8},
                    {"id": "official", "status": "empty", "accepted": 0,
                     "publishedCount": 0},
                ],
                "articles": [graded_article("official", "A"), graded_article("official", "A")],
            },
            DEFAULT_POLICY,
            now=datetime(2026, 12, 2, tzinfo=UTC),
        )
        search = state["sources"]["search"]
        self.assertEqual(search["publishedCount"], 8)
        self.assertEqual(search["retainedCount"], 0)
        self.assertEqual(search["lastStatus"], "ok")
        self.assertEqual(search["consecutiveFailures"], 0)
        self.assertEqual(state["sources"]["official"]["publishedCount"], 0)
        self.assertEqual(state["sources"]["official"]["retainedCount"], 2)
        self.assertEqual(state["retainedSnapshotGeneratedAt"], "2026-12-02T03:33:22+00:00")

    def test_missing_source_count_is_recomputed_without_advancing_health(self) -> None:
        old = {"sources": {"search": {"id": "search", "retainedCount": 8,
                                       "consecutiveFailures": 2, "publishedCount": 8}}}
        state, _ = update_health(
            old, {"sourceStatus": [], "articles": []}, DEFAULT_POLICY,
            now=datetime(2026, 12, 2, tzinfo=UTC),
        )
        entry = state["sources"]["search"]
        self.assertTrue(entry["missingFromCurrentRun"])
        self.assertEqual(entry["retainedCount"], 0)
        self.assertEqual(entry["consecutiveFailures"], 2)
        self.assertEqual(entry["publishedCount"], 8)
        self.assertEqual(old["sources"]["search"]["retainedCount"], 8)

    def test_missing_article_array_is_unknown_not_zero(self) -> None:
        old = {"sources": {"search": {"id": "search", "retainedCount": 8}}}
        state, _ = update_health(
            old, {"sourceStatus": []}, DEFAULT_POLICY,
            now=datetime(2026, 12, 2, tzinfo=UTC),
        )
        self.assertIsNone(state["sources"]["search"]["retainedCount"])
        self.assertIsNone(state["retainedSnapshotGeneratedAt"])
        self.assertIsNone(state["retainedSnapshotSourceFingerprint"])

    def test_retained_source_fingerprint_tracks_counts_not_row_order(self) -> None:
        now = datetime(2026, 12, 2, tzinfo=UTC)
        rows = [graded_article("a", "A"), graded_article("b", "C")]
        def fingerprint(items: list[dict]) -> str:
            state, _ = update_health({}, {"sourceStatus": [], "articles": items},
                                     DEFAULT_POLICY, now=now)
            return state["retainedSnapshotSourceFingerprint"]
        self.assertEqual(fingerprint(rows), fingerprint(list(reversed(rows))))
        self.assertNotEqual(fingerprint(rows), fingerprint(rows[:1]))
        self.assertNotEqual(fingerprint(rows), fingerprint([graded_article("a", "A")] * 2))

    def test_three_explicit_errors_trigger_and_success_recovers(self) -> None:
        state: dict = {}
        base = datetime(2026, 7, 29, tzinfo=UTC)
        status = {
            "id": "source-a",
            "name": "Source A",
            "platform": "网站",
            "status": "error",
            "accepted": 0,
            "error": "HTTP 503",
        }
        for offset in range(3):
            state, summary = update_health(
                state,
                payload(status, [graded_article("source-a", "C")]),
                DEFAULT_POLICY,
                now=base + timedelta(hours=offset),
            )
        self.assertEqual(summary["newAlerts"], ["source-a"])
        self.assertEqual(state["activeAlerts"], ["source-a"])
        self.assertEqual(state["sources"]["source-a"]["consecutiveFailures"], 3)

        recovered = dict(status, status="ok", accepted=2, error="")
        state, summary = update_health(
            state,
            payload(recovered, [graded_article("source-a", "C")]),
            DEFAULT_POLICY,
            now=base + timedelta(hours=4),
        )
        self.assertEqual(summary["recoveries"], ["source-a"])
        self.assertEqual(state["activeAlerts"], [])
        self.assertEqual(state["sources"]["source-a"]["consecutiveFailures"], 0)

    def test_critical_wechat_empty_counts_as_failure(self) -> None:
        state, _ = update_health(
            {},
            payload(
                {
                    "id": "wechat-a",
                    "name": "微信源",
                    "platform": "微信",
                    "status": "empty",
                    "accepted": 0,
                }
            ),
            DEFAULT_POLICY,
            now=datetime(2026, 7, 29, tzinfo=UTC),
        )
        self.assertEqual(state["sources"]["wechat-a"]["consecutiveFailures"], 1)

    def test_noncritical_empty_does_not_trigger_failure(self) -> None:
        state, _ = update_health(
            {},
            payload(
                {
                    "id": "optional-feed",
                    "name": "可选 RSS",
                    "platform": "RSS",
                    "status": "empty",
                    "accepted": 0,
                }
            ),
            DEFAULT_POLICY,
            now=datetime(2026, 7, 29, tzinfo=UTC),
        )
        self.assertEqual(state["sources"]["optional-feed"]["consecutiveFailures"], 0)

    def test_grade_c_source_is_quarantined_after_seven_failures(self) -> None:
        state: dict = {}
        base = datetime(2026, 7, 1, tzinfo=UTC)
        status = {
            "id": "media-c",
            "name": "Media C",
            "platform": "专业媒体",
            "status": "error",
            "accepted": 0,
            "error": "HTTP 503",
        }
        for offset in range(7):
            state, summary = update_health(
                state,
                payload(status, [graded_article("media-c", "C")]),
                DEFAULT_POLICY,
                now=base + timedelta(days=offset),
            )
        entry = state["sources"]["media-c"]
        self.assertEqual(entry["collectionState"], "quarantined")
        self.assertFalse(entry["publicationEligible"])
        self.assertEqual(summary["quarantinedNow"], ["media-c"])

    def test_grade_a_source_alerts_but_is_never_auto_quarantined(self) -> None:
        state: dict = {}
        base = datetime(2026, 7, 1, tzinfo=UTC)
        status = {
            "id": "sec",
            "name": "SEC",
            "platform": "SEC",
            "status": "error",
            "accepted": 0,
            "error": "HTTP 503",
        }
        for offset in range(9):
            state, _ = update_health(
                state,
                payload(status, [graded_article("sec", "A")]),
                DEFAULT_POLICY,
                now=base + timedelta(days=offset),
            )
        entry = state["sources"]["sec"]
        self.assertEqual(entry["collectionState"], "active")
        self.assertTrue(entry["alertActive"])

    def test_three_productive_probes_restore_quarantined_source(self) -> None:
        previous = {
            "sources": {
                "media-c": {
                    "id": "media-c",
                    "name": "Media C",
                    "platform": "专业媒体",
                    "evidenceGrade": "C",
                    "collectionState": "quarantined",
                    "publicationEligible": False,
                    "consecutiveFailures": 7,
                    "recoverySuccesses": 0,
                    "alertActive": True,
                    "firstObservedAt": "2026-07-01T00:00:00+00:00",
                    "lastProductiveAt": "2026-06-30T00:00:00+00:00",
                }
            }
        }
        status = {
            "id": "media-c",
            "name": "Media C",
            "platform": "专业媒体",
            "status": "ok",
            "accepted": 2,
        }
        base = datetime(2026, 8, 1, tzinfo=UTC)
        state = previous
        for offset in range(2):
            state, _ = update_health(
                state,
                payload(status, [graded_article("media-c", "C")]),
                DEFAULT_POLICY,
                now=base + timedelta(days=offset),
            )
            self.assertEqual(state["sources"]["media-c"]["collectionState"], "probation")
        state, summary = update_health(
            state,
            payload(status, [graded_article("media-c", "C")]),
            DEFAULT_POLICY,
            now=base + timedelta(days=2),
        )
        self.assertEqual(state["sources"]["media-c"]["collectionState"], "active")
        self.assertTrue(state["sources"]["media-c"]["publicationEligible"])
        self.assertEqual(summary["resumedNow"], ["media-c"])

    def test_thirty_days_without_productive_output_lowers_priority(self) -> None:
        previous = {
            "sources": {
                "optional-feed": {
                    "id": "optional-feed",
                    "name": "Optional",
                    "platform": "RSS",
                    "evidenceGrade": "C",
                    "collectionState": "active",
                    "alertActive": False,
                    "consecutiveFailures": 0,
                    "firstObservedAt": "2026-06-01T00:00:00+00:00",
                    "lastProductiveAt": "2026-06-01T00:00:00+00:00",
                }
            }
        }
        state, _ = update_health(
            previous,
            payload(
                {
                    "id": "optional-feed",
                    "name": "Optional",
                    "platform": "RSS",
                    "status": "empty",
                    "accepted": 0,
                },
                [graded_article("optional-feed", "C")],
            ),
            DEFAULT_POLICY,
            now=datetime(2026, 7, 5, tzinfo=UTC),
        )
        entry = state["sources"]["optional-feed"]
        self.assertEqual(entry["priority"], "low")
        self.assertGreaterEqual(entry["inactiveDays"], 30)

    def test_missing_status_preserves_previous_cross_run_state(self) -> None:
        previous = {
            "sources": {
                "missing-source": {
                    "id": "missing-source",
                    "collectionState": "quarantined",
                    "alertActive": True,
                    "evidenceGrade": "D",
                }
            }
        }
        state, _ = update_health(
            previous,
            {"sourceStatus": [], "articles": []},
            DEFAULT_POLICY,
            now=datetime(2026, 7, 5, tzinfo=UTC),
        )
        self.assertEqual(
            state["sources"]["missing-source"]["collectionState"],
            "quarantined",
        )
        self.assertTrue(state["sources"]["missing-source"]["missingFromCurrentRun"])


    def test_removed_auto_runtime_source_is_not_preserved(self) -> None:
        previous = {
            "sources": {
                "user-source-source-auto-media-retired": {
                    "id": "user-source-source-auto-media-retired",
                    "collectionState": "quarantined",
                    "alertActive": True,
                },
                "owner-source": {
                    "id": "owner-source",
                    "collectionState": "quarantined",
                    "alertActive": True,
                },
            }
        }
        article_payload = {
            "sourceStatus": [
                {
                    "id": "user-source-source-auto-media-retired",
                    "status": "error",
                    "error": "HTTP 403",
                }
            ],
            "articles": [],
        }
        state, _ = update_health(
            previous,
            article_payload,
            DEFAULT_POLICY,
            now=datetime(2026, 8, 4, tzinfo=UTC),
            configured_source_ids=set(),
        )
        self.assertNotIn(
            "user-source-source-auto-media-retired",
            state["sources"],
        )
        self.assertIn("owner-source", state["sources"])
        self.assertTrue(state["sources"]["owner-source"]["missingFromCurrentRun"])

if __name__ == "__main__":
    unittest.main()
