"""Bounded entry point against real journals/SQLite and injected collectors."""
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from tests.social_orchestration_fixtures import NOW, result_for, tracking
from tests.test_social_contracts import fixture
from tools.social.bounded_acceptance import run_once, summarize
from tools.social.contracts import ContractError
from tools.social.guard import GuardError
from tools.social.policy import load_policy
from tools.social.query_registry import build_query_registry
from tools.social.scheduler_state import SchedulerStore, read_state
from tools.social.shadow_run import ROOT
from tools.social.shadow_state import load, request_stop, run_lock, save, stopped, stopped_run_lock


class BoundedAcceptanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "private"; self.root.mkdir(mode=0o700)
        self.roots = (ROOT,)
        self.now, self.calls = NOW, []
        self.runtime = fixture("runtime_config")
        self.runtime.update(enabled=False, stateDir=str(self.root), profileRoot=str(self.root / "profiles"),
            mediacrawlerDir=None, interactiveAuthAllowed=False)
        for row in self.runtime["platforms"].values(): row["enabled"] = False
        self.runtime_file = self.root / "runtime.json"
        self.runtime_file.write_text(json.dumps(self.runtime)); self.runtime_file.chmod(0o600)
        self.tracking_file = self.root / "tracking.json"
        self.tracking_file.write_text(json.dumps(tracking(("机器人", "机器人产品")))); self.tracking_file.chmod(0o600)
        request_stop(self.root, self.roots)
        self.enterContext(patch("tools.social.worker.preflight", return_value=None))
        self.enterContext(patch("tools.social.shadow_run.dispatch", side_effect=self.execute))
        self.enterContext(patch("tools.social.bounded_acceptance.registry_input", return_value=[]))
        for target in ("socket.create_connection", "socket.socket.connect", "urllib.request.urlopen", "subprocess.Popen"):
            self.enterContext(patch(target, side_effect=AssertionError("no external I/O")))

    def execute(self, job, context, **kwargs):
        self.assertFalse(stopped(self.root, self.roots))
        with self.assertRaisesRegex(ContractError, "run_busy"):
            with run_lock(self.root, self.roots): pass
        self.calls.append(job)
        return result_for(job, now=self.now)

    def run_it(self, **overrides):
        options = dict(state_dir=self.root, runtime_file=self.runtime_file, platform="xhs", keyword="机器人",
            campaign="test-observation", tracking_file=self.tracking_file, clock=lambda: self.now)
        options.update(overrides)
        return run_once(**options)

    def summary(self, **overrides):
        options = dict(state_dir=self.root, campaign="test-observation", now=self.now)
        options.update(overrides)
        return summarize(**options)

    def test_preview_never_writes_or_claims(self):
        before = {str(path): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        result = self.run_it()
        self.assertEqual(result["plannedJobs"], 1); self.assertFalse(result["liveExecuted"])
        self.assertEqual(before, {str(path): path.read_bytes() for path in self.root.rglob("*") if path.is_file()})
        self.assertEqual(self.calls, [])

    def test_one_job_one_page_one_record_and_restore_controls(self):
        original = self.runtime_file.read_bytes()
        result = self.run_it(live=True)
        self.assertTrue(result["ok"], result); self.assertTrue(result["stopRequested"])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0]["limits"], {"maxSearchPages": 1, "maxRecords": 1, "maxWallSeconds": 120})
        self.assertEqual(original, self.runtime_file.read_bytes())
        self.assertEqual((self.root / "shadow.stop").read_bytes(), b'{"stop":true}\n')
        temporary = self.root / result["receiptPath"].replace("receipt.json", "runtime.json")
        disabled = json.loads(temporary.read_text())
        self.assertFalse(disabled["enabled"]); self.assertFalse(any(row["enabled"] for row in disabled["platforms"].values()))
        summary = self.summary()["platforms"]["xhs"]
        self.assertEqual(summary["successfulStoredRuns"], 1); self.assertEqual(summary["runsWithContent"], 1)
        self.assertFalse(summary["dailyWindowComplete"])

    def test_same_keyword_cannot_bypass_cadence(self):
        first = self.run_it(live=True); second = self.run_it(live=True)
        self.assertTrue(first["ok"]); self.assertEqual(second["status"], "idle")
        self.assertFalse(second["liveExecuted"]); self.assertEqual(len(self.calls), 1)
        summary = self.summary()["platforms"]["xhs"]
        self.assertEqual(summary["idleRuns"], 1); self.assertEqual(summary["successfulStoredRuns"], 1)

    def test_repeat_after_due_creates_new_evidence_without_old_overwrite(self):
        first = self.run_it(live=True); original = (self.root / first["receiptPath"]).read_bytes()
        self.now += timedelta(hours=1)
        second = self.run_it(live=True)
        self.assertTrue(second["ok"], second)
        self.assertNotEqual(first["invocationId"], second["invocationId"])
        self.assertEqual(original, (self.root / first["receiptPath"]).read_bytes())
        report = self.summary(); summary = report["platforms"]["xhs"]
        self.assertEqual(summary["successfulStoredRuns"], 2); self.assertEqual(summary["observedSpanHours"], 1)
        self.assertEqual(len(summary["successfulUtcDates"]), 1)
        self.assertFalse(summary["dailyWindowComplete"]); self.assertFalse(report["scheduledSamplesAttested"])

    def test_existing_longer_next_due_is_not_reset(self):
        self.run_it(live=True, cadence_hours=24); self.now += timedelta(hours=1)
        report = self.run_it(live=True, cadence_hours=1)
        self.assertEqual(report["status"], "idle"); self.assertEqual(len(self.calls), 1)

    def test_one_keyword_does_not_deactivate_other_registered_queries(self):
        registry = build_query_registry(tracking(("机器人产品",)), load_policy(), platforms=("xhs",))
        with SchedulerStore(self.root, repo_roots=self.roots) as store: store.sync(registry)
        other = registry.entries[0]["queryId"]
        self.run_it(live=True)
        self.assertTrue(read_state(self.root, repo_roots=self.roots)["queries"][other]["active"])

    def test_auth_pause_is_retained_and_not_retried(self):
        def auth(job, context, **kw): return result_for(job, now=self.now, status="auth_required", positive=False)
        with patch("tools.social.shadow_run.dispatch", side_effect=auth):
            first = self.run_it(live=True)
        self.assertFalse(first["ok"]); self.now += timedelta(days=2)
        second = self.run_it(live=True)
        self.assertEqual(second["status"], "idle"); self.assertEqual(second["pauseReason"], "auth")
        self.assertTrue(stopped(self.root, self.roots))
        self.assertEqual(self.summary()["platforms"]["xhs"]["failedRuns"], 1)

    def test_preflight_failure_is_retained_without_clearing_stop(self):
        with patch("tools.social.worker.preflight", side_effect=ContractError("synthetic_preflight")):
            result = self.run_it(live=True)
        self.assertFalse(result["ok"]); self.assertEqual(result["error"], "synthetic_preflight")
        self.assertTrue(stopped(self.root, self.roots)); self.assertEqual(self.calls, [])
        self.assertEqual(self.summary()["platforms"]["xhs"]["failedRuns"], 1)

    def test_storage_failure_after_collection_does_not_claim_zero_traffic(self):
        def fail_late(root, relative, value, roots, **kwargs):
            if relative.endswith("/journal.json") and "checkpointed" in value.get("attempts", {}).values():
                raise ContractError("synthetic_journal_failure")
            return save(root, relative, value, roots, **kwargs)
        with patch("tools.social.shadow_run.save", side_effect=fail_late):
            result = self.run_it(live=True)
        self.assertFalse(result["ok"]); self.assertTrue(result["liveExecuted"])
        self.assertTrue(result["stopRequested"]); self.assertEqual(len(self.calls), 1)

    def test_interrupted_invocation_remains_visible(self):
        with patch("tools.social.shadow_run.dispatch", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt): self.run_it(live=True)
        self.assertTrue(stopped(self.root, self.roots))
        summary = self.summary()["platforms"]["xhs"]
        self.assertEqual(summary["interruptedRuns"], 1); self.assertEqual(summary["successfulStoredRuns"], 0)

    def test_runtime_must_begin_disabled(self):
        self.runtime["enabled"] = True; self.runtime_file.write_text(json.dumps(self.runtime))
        with self.assertRaisesRegex(ContractError, "disabled_baseline"):
            self.run_it(live=True)
        self.assertEqual(self.calls, [])

    def test_absent_or_noncanonical_stop_never_resumes(self):
        (self.root / "shadow.stop").write_bytes(b'{"stop":false}\n')
        with self.assertRaisesRegex(ContractError, "stop_marker_required"):
            self.run_it(live=True)
        (self.root / "shadow.stop").unlink()
        with self.assertRaises((ContractError, GuardError, OSError)):
            self.run_it(live=True)
        self.assertEqual(self.calls, [])

    def test_busy_lock_never_clears_stop(self):
        with run_lock(self.root, self.roots):
            result = self.run_it(live=True)
        self.assertEqual(result["error"], "shadow_run_busy")
        self.assertTrue(stopped(self.root, self.roots)); self.assertEqual(self.calls, [])

    def test_different_process_owner_rejected_before_state_changes(self):
        before = {str(path): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        with patch("tools.social.shadow_state.os.geteuid", return_value=self.root.stat().st_uid + 1):
            with self.assertRaisesRegex(GuardError, "state_owner_required"):
                self.run_it(live=True)
            with self.assertRaisesRegex(GuardError, "state_owner_required"):
                with stopped_run_lock(self.root, self.roots): pass
        self.assertEqual(before, {str(path): path.read_bytes() for path in self.root.rglob("*") if path.is_file()})
        self.assertTrue(stopped(self.root, self.roots)); self.assertEqual(self.calls, [])

    def test_stop_restored_on_base_exception(self):
        with self.assertRaises(KeyboardInterrupt):
            with stopped_run_lock(self.root, self.roots):
                self.assertFalse(stopped(self.root, self.roots)); raise KeyboardInterrupt()
        self.assertTrue(stopped(self.root, self.roots))

    def test_corrupt_evidence_cannot_be_counted(self):
        result = self.run_it(live=True)
        path = self.root / result["receiptPath"]
        payload = json.loads(path.read_text()); payload["payload"]["result"]["ok"] = False
        path.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ContractError, "checksum"): self.summary()

    def test_future_samples_rejected(self):
        self.run_it(live=True)
        with self.assertRaisesRegex(ContractError, "future_sample"):
            self.summary(now=self.now - timedelta(seconds=1))

    def test_seven_daily_samples_do_not_claim_seven_elapsed_days(self):
        for index in range(7):
            self.now = NOW + timedelta(days=index)
            self.assertTrue(self.run_it(live=True)["ok"])
        self.assertFalse(self.summary()["platforms"]["xhs"]["dailyWindowComplete"])
        self.now = NOW + timedelta(days=7)
        summary = self.summary()["platforms"]["xhs"]
        self.assertTrue(summary["dailyWindowComplete"]); self.assertEqual(summary["coveredDailySlots"], list(range(7)))

    def test_missing_day_never_disappears_from_summary(self):
        for index in (0, 1, 2, 4, 5, 6):
            self.now = NOW + timedelta(days=index); self.run_it(live=True)
        self.now = NOW + timedelta(days=7)
        summary = self.summary()["platforms"]["xhs"]
        self.assertFalse(summary["dailyWindowComplete"]); self.assertNotIn(3, summary["coveredDailySlots"])


if __name__ == "__main__": unittest.main()
