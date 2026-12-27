from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/public_refresh_backstop.py"))
check = module["check"]
check_tick = module["check_tick"]
daily_skip = module["daily_skip"]
TICK = datetime(2026, 12, 16, 12, 35, tzinfo=timezone.utc)
OLD = {"lastNewsCrawlAt": "2026-12-16T10:19:06Z", "generatedAt": "2026-12-16T12:34:00Z"}
IDLE = {"workflow_runs": [{"status": "completed"}]}


class PublicRefreshBackstopTests(unittest.TestCase):
    def test_missed_refresh_dispatches_once_without_force(self):
        api = Mock(side_effect=[OLD, IDLE, IDLE, None])
        self.assertEqual(check(TICK, api)["status"], "dispatched")
        self.assertEqual(api.call_count, 4)
        self.assertIn("pipeline_health.json?ref=main", api.call_args_list[0].args[0])
        self.assertIn("frequent-intelligence-refresh.yml/runs?branch=main", api.call_args_list[1].args[0])
        self.assertIn("scheduled-sync.yml/runs?branch=main", api.call_args_list[2].args[0])
        api.assert_called_with("actions/workflows/frequent-intelligence-refresh.yml/dispatches",
                               payload={"ref": "main", "inputs": {"force_crawl": "false"}})

    def test_exact_age(self):
        for seconds, status in (("01", "fresh"), ("00", "dispatched")):
            api = Mock(side_effect=[{"lastNewsCrawlAt": f"2026-12-16T11:00:{seconds}Z"}, IDLE, IDLE, None])
            self.assertEqual(check(TICK, api)["status"], status)
            self.assertEqual(api.call_count, 1 if status == "fresh" else 4)

    def test_real_duration_fits_every_offset_of_an_on_time_ten_minute_tick(self):
        # 49801653985 dispatched at 12:55:50, lastNewsCrawlAt 13:07:14 UTC.
        runtime = timedelta(minutes=11, seconds=24)
        for seconds in range(600):
            last = TICK - timedelta(minutes=95) + timedelta(seconds=seconds)
            stamp = last.strftime("%Y-%m-%dT%H:%M:%SZ")
            for tick in (TICK, TICK + timedelta(minutes=10)):
                api = Mock(side_effect=[{"lastNewsCrawlAt": stamp}, IDLE, IDLE, None])
                if check(tick, api)["status"] == "dispatched":
                    self.assertGreaterEqual(tick - last, timedelta(minutes=95))
                    self.assertLessEqual(tick + runtime - last, timedelta(hours=2))
                    break
            else:
                self.fail(f"no recovery for offset {seconds}")

    def test_reservation_precedes_io(self):
        api = Mock()
        for hour in (22, 23, 0):
            self.assertEqual(check(TICK.replace(hour=hour), api)["status"], "reserved")
        api.assert_not_called()

    def test_non_terminal_runs_block_both_paths(self):
        for status in ("waiting", "in_progress", "queued", "requested", "pending", "unknown"):
            for prior in ([], [IDLE]):
                api = Mock(side_effect=[OLD, *prior, {"workflow_runs": [{"id": 13, "status": status}]}])
                receipt = check(TICK, api)
                self.assertEqual(receipt["status"], "in-flight")
                self.assertEqual(receipt["runId"], 13)

    def test_bad_clock_or_actions_response_cannot_dispatch(self):
        for responses in ([{}], [{"lastNewsCrawlAt": "2026-12-16T13:00:00Z"}],
                          [{"lastNewsCrawlAt": "bad"}], [OLD, {}], [OLD, IDLE, {"workflow_runs": None}]):
            api = Mock(side_effect=responses)
            with self.assertRaises((KeyError, ValueError)):
                check(TICK, api)
            self.assertEqual(api.call_count, len(responses))

    def test_no_retry_on_uncertain_post(self):
        api = Mock(side_effect=[OLD, IDLE, IDLE, TimeoutError()])
        with self.assertRaises(TimeoutError):
            check(TICK, api)
        self.assertEqual(api.call_count, 4)


# Actual local 06:35 tick and previous audit from 2026-12-27.
DAWN = datetime(2026, 12, 26, 22, 35, 45, tzinfo=timezone.utc)
YESTERDAY = {"workflow_runs": [{"status": "completed", "created_at": "2026-12-26T02:31:00Z"}]}
PRIOR = {"refreshAudit": {"lastFullRefreshAt": "2026-12-26T02:57:15+00:00",
                          "lastNewsCrawlAt": "2026-12-26T21:13:16+00:00", "pipelineCompleted": True}}
FRESH = {"refreshAudit": {"lastFullRefreshAt": "2026-12-26T22:58:10+00:00",
                          "lastNewsCrawlAt": "2026-12-27T00:40:16+00:00", "pipelineCompleted": True}}


class DailyRecoveryTests(unittest.TestCase):
    def test_missing_native_full_recovers_only_the_daily_slot(self):
        api = Mock(side_effect=[YESTERDAY, IDLE, PRIOR, None])
        self.assertEqual(check_tick(DAWN, api)["status"], "daily-recovery-requested")
        self.assertEqual(api.call_count, 4)
        api.assert_called_with("actions/workflows/scheduled-sync.yml/dispatches",
                               payload={"ref": "main", "inputs": {"daily_recovery_date": "2026-12-27"}})

    def test_no_duplicate_for_busy_unknown_cancelled_or_failed_runs(self):
        for state in ("in_progress", "queued", "waiting", "requested", "unknown"):
            for previous in ([], [YESTERDAY]):
                api = Mock(side_effect=[*previous, {"workflow_runs": [{"status": state}]}])
                self.assertEqual(check_tick(DAWN, api)["status"], "in-flight")
        for outcome in ("failure", "success", "cancelled", "skipped"):
            run = {"status": "completed", "created_at": "2026-12-26T22:30:00Z", "conclusion": outcome}
            api = Mock(side_effect=[{"workflow_runs": [run]}])
            self.assertEqual(check_tick(DAWN, api)["status"], "daily-attempt-seen")

    def test_no_recovery_with_missing_invalid_or_future_evidence(self):
        for history in ({}, {"workflow_runs": []}, IDLE):
            with self.assertRaises((KeyError, ValueError)):
                check_tick(DAWN, Mock(side_effect=[history]))
        for snapshot in ({}, FRESH, {"refreshAudit": dict(PRIOR["refreshAudit"], pipelineCompleted=False)},
                         {"refreshAudit": dict(PRIOR["refreshAudit"], lastFullRefreshAt="2026-12-26T23:14:00Z")}):
            with self.assertRaises((KeyError, ValueError)):
                check_tick(DAWN, Mock(side_effect=[YESTERDAY, IDLE, snapshot]))
            self.assertTrue(daily_skip(snapshot, DAWN, "2026-12-27"))
            self.assertFalse(daily_skip(snapshot, DAWN, ""))

    def test_protect_initial_slot_and_expire_queued_recovery(self):
        api = Mock()
        self.assertEqual(check_tick(DAWN.replace(minute=34), api)["status"], "reserved")
        api.assert_not_called()
        self.assertFalse(daily_skip(PRIOR, DAWN, "2026-12-27"))
        self.assertTrue(daily_skip(PRIOR, DAWN, "2026-12-26"))
        close = datetime(2026, 12, 27, 1, 0, tzinfo=timezone.utc)
        self.assertTrue(daily_skip(PRIOR, close, "2026-12-27"))
        self.assertFalse(daily_skip(PRIOR, close, ""))
        api = Mock(side_effect=[{"lastNewsCrawlAt": "2026-12-27T00:45:00Z"}])
        self.assertEqual(check_tick(close, api)["status"], "fresh")

    def test_late_native_and_recovery_both_recheck_locked_audit(self):
        now = DAWN + timedelta(hours=2, minutes=15)
        self.assertTrue(daily_skip(FRESH, now, "2026-12-27"))
        self.assertTrue(daily_skip(FRESH, now + timedelta(hours=1), ""))
        self.assertFalse(daily_skip(PRIOR, now + timedelta(hours=1), ""))
        api = Mock(side_effect=[YESTERDAY, IDLE, FRESH])
        self.assertEqual(check_tick(now, api)["status"], "daily-complete")

    def test_one_post_only_on_timeout(self):
        api = Mock(side_effect=[YESTERDAY, IDLE, PRIOR, TimeoutError()])
        with self.assertRaises(TimeoutError):
            check_tick(DAWN, api)
        self.assertEqual(api.call_count, 4)
