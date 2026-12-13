from __future__ import annotations

import unittest
from datetime import UTC, datetime
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

from tools.frequent_refresh_due import evaluate_due, evaluate_dispatch_due, tracking_recovery_state


def payload(*, last_news: str, last_full: str = "", mode: str = "frequent") -> dict:
    audit = {
        "mode": mode,
        "pipelineCompleted": True,
        "completedAt": last_news,
        "lastNewsCrawlAt": last_news,
    }
    if last_full:
        audit["lastFullRefreshAt"] = last_full
    return {"refreshAudit": audit}


class FrequentRefreshDueTests(unittest.TestCase):
    def test_delayed_scheduled_run_is_blocked_in_full_refresh_window(self) -> None:
        result = evaluate_due(
            payload(last_news="2026-08-13T20:07:35+00:00"),
            event_name="schedule",
            now=datetime(2026, 8, 13, 22, 25, tzinfo=UTC),
        )
        self.assertFalse(result["due"])
        self.assertEqual(result["reason"], "awaiting-daily-full-refresh")

    def test_current_day_full_refresh_releases_scheduled_refreshes(self) -> None:
        result = evaluate_due(
            payload(
                last_news="2026-08-13T23:30:00+00:00",
                last_full="2026-08-13T23:30:00+00:00",
            ),
            event_name="schedule",
            now=datetime(2026, 8, 14, 0, 30, tzinfo=UTC),
            min_age_minutes=30,
        )
        self.assertTrue(result["due"])
        self.assertEqual(result["reason"], "age-threshold")

    def test_previous_day_full_refresh_blocks_during_reservation(self) -> None:
        result = evaluate_due(
            payload(
                last_news="2026-08-13T22:00:00+00:00",
                last_full="2026-08-13T15:30:00+00:00",
            ),
            event_name="schedule",
            now=datetime(2026, 8, 14, 0, 17, tzinfo=UTC),
        )
        self.assertFalse(result["due"])
        self.assertEqual(result["reason"], "awaiting-daily-full-refresh")

    def test_previous_day_full_refresh_fails_open_after_reservation(self) -> None:
        result = evaluate_due(
            payload(
                last_news="2026-08-14T00:00:00+00:00",
                last_full="2026-08-13T15:30:00+00:00",
            ),
            event_name="schedule",
            now=datetime(2026, 8, 14, 2, 17, tzinfo=UTC),
        )
        self.assertTrue(result["due"])
        self.assertEqual(result["reason"], "age-threshold")

    def test_unforced_dispatch_respects_full_refresh_reservation(self) -> None:
        result = evaluate_due(
            payload(last_news="2026-08-13T20:07:35+00:00"),
            event_name="workflow_dispatch",
            now=datetime(2026, 8, 13, 22, 25, tzinfo=UTC),
        )
        self.assertFalse(result["due"])
        self.assertEqual(result["reason"], "awaiting-daily-full-refresh")

    def test_unforced_dispatch_respects_recent_crawl_freshness(self) -> None:
        result = evaluate_due(
            payload(
                last_news="2026-09-02T09:32:00+00:00",
                last_full="2026-09-02T09:32:00+00:00",
            ),
            event_name="workflow_dispatch",
            now=datetime(2026, 9, 2, 9, 45, tzinfo=UTC),
        )
        self.assertFalse(result["due"])
        self.assertEqual(result["reason"], "age-threshold")
        self.assertEqual(result["ageMinutes"], 13)

    def test_forced_dispatch_bypasses_reservation_and_freshness(self) -> None:
        result = evaluate_due(
            payload(last_news="2026-08-13T20:07:35+00:00"),
            event_name="workflow_dispatch",
            force=True,
            now=datetime(2026, 8, 13, 22, 25, tzinfo=UTC),
        )
        self.assertTrue(result["due"])
        self.assertEqual(result["reason"], "forced-dispatch")

    def test_scheduled_refresh_before_reservation_uses_age_threshold(self) -> None:
        result = evaluate_due(
            payload(last_news="2026-08-13T18:00:00+00:00"),
            event_name="schedule",
            now=datetime(2026, 8, 13, 20, 17, tzinfo=UTC),
        )
        self.assertTrue(result["due"])
        self.assertEqual(result["reason"], "age-threshold")

    def test_rollout_without_full_marker_fails_open_after_reservation(self) -> None:
        result = evaluate_due(
            payload(last_news="2026-08-13T23:00:00+00:00"),
            event_name="schedule",
            now=datetime(2026, 8, 14, 2, 17, tzinfo=UTC),
        )
        self.assertTrue(result["due"])
        self.assertEqual(result["reason"], "age-threshold")

    def test_legacy_full_audit_counts_as_full_refresh_marker(self) -> None:
        legacy = payload(last_news="2026-08-13T23:20:00+00:00", mode="full")
        result = evaluate_due(
            legacy,
            event_name="schedule",
            now=datetime(2026, 8, 14, 0, 50, tzinfo=UTC),
        )
        self.assertTrue(result["due"])
        self.assertEqual(result["reason"], "age-threshold")


class TrackingRecoveryDueTests(unittest.TestCase):
    def setUp(self):
        self.params = dict(event_name="workflow_dispatch", force=True, recovery=True,
                           rolling=False, require_ledger=False, ref="refs/heads/main",
                           now=datetime(2026, 12, 13, 9, 3, tzinfo=UTC))
        self.snapshot = payload(last_news="2026-12-13T09:02:31Z")

    def test_already_current_recovery_does_not_crawl_or_change_real_clock(self):
        with patch("tools.frequent_refresh_due.tracking_recovery_state", return_value="current"):
            result = evaluate_dispatch_due(self.snapshot, **self.params)
        self.assertFalse(result["due"])
        self.assertEqual(result["reason"], "tracking-snapshot-already-current")
        self.assertEqual(result["lastNewsCrawlAt"], "2026-12-13T09:02:31Z")

    def test_stale_tracking_still_forces_real_crawl_despite_fresh_clock(self):
        with patch("tools.frequent_refresh_due.tracking_recovery_state", return_value="stale"):
            result = evaluate_dispatch_due(self.snapshot, **self.params)
        self.assertTrue(result["due"])
        self.assertEqual(result["reason"], "forced-dispatch")

    def test_manual_force_and_rolling_or_audited_recovery_do_not_skip(self):
        for overrides in ({"recovery": False}, {"rolling": True}, {"require_ledger": True}):
            with self.subTest(overrides=overrides):
                with patch("tools.frequent_refresh_due.tracking_recovery_state") as validator:
                    result = evaluate_dispatch_due(self.snapshot, **(self.params | overrides))
                self.assertTrue(result["due"])
                validator.assert_not_called()

    def test_invalid_recovery_flags_fail_closed(self):
        for overrides in ({"event_name": "schedule"}, {"force": False}, {"ref": "refs/heads/other"}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                evaluate_dispatch_due(self.snapshot, **(self.params | overrides))

    def test_validator_accepts_only_current_or_recognized_stale(self):
        stale = "TRACKING_SNAPSHOT_ERROR: tracking configuration is newer than the article snapshot"
        missing = "TRACKING_SNAPSHOT_ERROR: missing crawler coverage record"
        for status, stdout, stderr, expected in (
            (0, "Tracking snapshot valid: 42 tracks", "", "current"),
            (1, "", stale, "stale"),
            (1, "", stale + "\n" + missing, "stale"),
            (1, "", missing, None),
            (1, "", stale + "\nTRACKING_SNAPSHOT_ERROR: incomplete discovery routes", None),
            (1, "", stale + "\nunexpected traceback", None),
            (127, "", "", None),
            (0, "", "", None),
        ):
            with self.subTest(status=status, stderr=stderr):
                with patch("tools.frequent_refresh_due.subprocess.run",
                           return_value=CompletedProcess([], status, stdout, stderr)):
                    if expected is None:
                        with self.assertRaises(RuntimeError):
                            tracking_recovery_state()
                    else:
                        self.assertEqual(tracking_recovery_state(), expected)

    def test_validator_timeout_does_not_skip_or_crawl(self):
        with patch("tools.frequent_refresh_due.subprocess.run",
                   side_effect=TimeoutExpired("node", 60)):
            with self.assertRaises(TimeoutExpired):
                evaluate_dispatch_due(self.snapshot, **self.params)


if __name__ == "__main__":
    unittest.main()
