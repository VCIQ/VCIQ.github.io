from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock

check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/public_refresh_backstop.py"))["check"]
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
