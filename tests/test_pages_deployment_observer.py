import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "observe-pages-deployment.yml"


def workflow_shell(source, step_name):
    """Execute the actual embedded Bash, not a Python reimplementation."""
    step = source.split(f"      - name: {step_name}\n", 1)[1]
    step = step.split("\n      - name:", 1)[0]
    return textwrap.dedent(step.split("        run: |\n", 1)[1])


class PagesDeploymentObserverWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = WORKFLOW.read_text(encoding="utf-8")

    def test_observer_has_permission_to_recover_deferred_publication(self):
        self.assertIn("actions: write", self.source)

    def test_observer_distinguishes_workflow_success_from_real_deployment(self):
        self.assertIn("workflowName,jobs", self.source)
        self.assertIn('select(.name == "deploy")', self.source)
        self.assertIn('deployment_status="deferred"', self.source)
        self.assertIn("deploymentStatus", self.source)
        self.assertIn("deployConclusion", self.source)

    def test_observer_recovers_stale_tracking_snapshot(self):
        self.assertIn("tracking configuration is newer than the article snapshot", self.source)
        self.assertIn('deferred_reason="tracking_snapshot_refresh"', self.source)
        self.assertIn("gh workflow run scheduled-sync.yml", self.source)
        self.assertIn("--ref main", self.source)

    def test_independent_reconciliation_cannot_loop_on_diagnostic_writes(self):
        self.assertIn('cron: "17,47 * * * *"', self.source)
        trigger = self.source.split("\npermissions:", 1)[0]
        self.assertIn('".github/workflows/observe-pages-deployment.yml"', trigger)
        self.assertNotIn("diagnostics/", trigger)
        job = self.source.split("jobs:", 1)[1]
        self.assertIn("github.event_name == 'schedule'", job)
        self.assertIn("github.event_name == 'push'", job)
        self.assertEqual(self.source.count("if: steps.observe.outputs.recorded == 'true'"), 3)
        self.assertIn("group: vciq-pages-observer", self.source)
        self.assertIn("cancel-in-progress: false", self.source)

    def test_diagnostic_writer_shares_the_repository_writer_lock(self):
        record_job = self.source.split("  record:\n", 1)[1]
        self.assertIn(
            "group: vciq-repository-writer-${{ github.ref }}",
            record_job,
        )
        self.assertIn("queue: max", record_job)

    def test_observation_only_callback_does_not_replace_manual_recovery(self):
        trigger = self.source.split("\npermissions:", 1)[0]
        self.assertIn("observation_only:", trigger)
        self.assertIn("type: boolean", trigger)
        self.assertIn("default: false", trigger)
        self.assertIn("pages_run_id:", trigger)
        recovery = workflow_shell(self.source, "Recover a deferred stale-tracking publication")
        self.assertLess(recovery.index("OBSERVATION_ONLY"),
                        recovery.index('if [ "$EVENT_NAME" != "workflow_dispatch" ]'))


class PagesObserverShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # jq/bash are already required by the production observer. Missing
        # dependencies fail the tests rather than reporting a skipped success.
        for executable in ("bash", "jq", "python3", "git", "timeout"):
            if not shutil.which(executable):
                raise RuntimeError(f"Observer shell tests require {executable}")
        cls.source = WORKFLOW.read_text(encoding="utf-8")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "diagnostics").mkdir()
        (self.root / "bin").mkdir()
        self.status_path = self.root / "diagnostics/pages-latest-status.json"
        self.failure_path = self.root / "diagnostics/pages-latest-failure.txt"
        self.output = self.root / "output"
        self.output.write_text("")
        self.calls = self.root / "calls.jsonl"
        self.fixture = self.root / "run.json"
        self.request_fixture = self.root / "requested-run.json"
        self.env = {
            "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.root),
            "GITHUB_OUTPUT": str(self.output),
            "GITHUB_REPOSITORY": "VCIQ/VCIQ.github.io",
            "RUNNER_TEMP": str(self.root),
            "EVENT_NAME": "schedule",
            "EVENT_RUN_ID": "",
            "OBSERVATION_ONLY": "false",
            "REQUESTED_RUN_ID": "",
            "FAKE_LATEST_ID": "3141",
            "FAKE_FIXTURE": str(self.fixture),
            "FAKE_CALLS": str(self.calls),
            "FAKE_REQUEST_FIXTURE": str(self.request_fixture),
            "FAKE_REQUEST_COUNT": str(self.root / "request-count"),
        }
        fake = self.root / "bin/gh"
        fake.write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import json, os, sys, time
            from pathlib import Path
            args = sys.argv[1:]
            with open(os.environ["FAKE_CALLS"], "a") as stream:
                stream.write(json.dumps(args) + "\\n")
            if os.environ.get("FAKE_ERROR"):
                sys.exit(1)
            if args[:1] == ["api"]:
                count_path = Path(os.environ["FAKE_REQUEST_COUNT"])
                count = int(count_path.read_text()) if count_path.exists() else 0
                count_path.write_text(str(count + 1))
                if os.environ.get("FAKE_API_DELAY"):
                    time.sleep(float(os.environ["FAKE_API_DELAY"]))
                with open(os.environ["FAKE_REQUEST_FIXTURE"]) as stream:
                    payload = json.load(stream)
                states = json.loads(os.environ.get("FAKE_REQUEST_STATES", '["completed"]'))
                payload["status"] = states[min(count, len(states) - 1)]
                print(json.dumps(payload))
            elif args[:2] == ["run", "list"]:
                if "databaseId,status,headSha,createdAt" in args:
                    if os.environ.get("FAKE_ACTIVE_LIST_ERROR"):
                        sys.exit(1)
                    print(os.environ.get("FAKE_ACTIVE_PAGES", "[]"))
                else:
                    print(os.environ["FAKE_LATEST_ID"])
            elif args[:2] == ["run", "view"] and "--json" in args:
                with open(os.environ["FAKE_FIXTURE"]) as stream:
                    print(stream.read())
            elif args[:2] == ["run", "view"] and "--log" in args:
                print(os.environ.get("FAKE_BUILD_LOG", ""))
            elif args[:2] == ["run", "view"] and "--log-failed" in args:
                print("test failure log")
            elif args[:2] == ["workflow", "run"]:
                pass
            else:
                sys.exit(92)
            '''))
        fake.chmod(0o755)
        validator = self.root / "bin/node"
        validator.write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import os, sys
            print(os.environ.get("FAKE_TRACKING_OUTPUT", ""))
            sys.exit(int(os.environ.get("FAKE_TRACKING_EXIT", "1")))
            '''))
        validator.chmod(0o755)
        sleeper = self.root / "bin/sleep"
        sleeper.write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import json, os, sys
            with open(os.environ["FAKE_CALLS"], "a") as stream:
                print(json.dumps(["sleep", *sys.argv[1:]]), file=stream)
            '''))
        sleeper.chmod(0o755)
        self.set_fixture()
        self.set_requested()

    def set_requested(self, **overrides):
        payload = {
            "id": 3141, "path": ".github/workflows/pages.yml", "head_branch": "main",
            "created_at": "2026-09-10T05:15:04Z", "updated_at": "2026-09-10T05:21:17Z",
        }
        payload.update(overrides)
        self.request_fixture.write_text(json.dumps(payload))

    def set_fixture(self, **overrides):
        payload = {
            "databaseId": 3141, "status": "completed", "conclusion": "success",
            "createdAt": "2026-09-10T05:15:04Z", "updatedAt": "2026-09-10T05:21:17Z",
            "headSha": "a" * 40, "url": "https://github.com/VCIQ/VCIQ.github.io/actions/runs/3141",
            "event": "workflow_dispatch", "workflowName": "Build and deploy GitHub Pages",
            "jobs": [
                {"name": "build", "databaseId": 1, "conclusion": "success"},
                {"name": "deploy", "databaseId": 2, "conclusion": "success"},
            ],
        }
        payload.update(overrides)
        self.fixture.write_text(json.dumps(payload))
        return payload

    def run_step(self, name="Record latest Pages run and real deployment outcome", check=True):
        result = subprocess.run(
            ["bash", "-c", workflow_shell(self.source, name)], cwd=self.root,
            env=self.env, capture_output=True, text=True, timeout=15,
        )
        if check:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def recorded(self):
        values = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        return values.get("recorded") == "true"

    def gh_calls(self):
        return [json.loads(line) for line in self.calls.read_text().splitlines()]

    def test_delayed_old_event_reconciles_latest_completed_run(self):
        self.env["EVENT_RUN_ID"] = "3139"
        self.env["EVENT_NAME"] = "workflow_run"
        self.run_step()
        snapshot = json.loads(self.status_path.read_text())
        self.assertEqual(snapshot["databaseId"], 3141)
        self.assertEqual(snapshot["deploymentStatus"], "deployed")
        self.assertNotIn("jobs", snapshot)
        self.assertTrue(self.recorded())
        args = self.gh_calls()[0]
        self.assertEqual(args[args.index("--status") + 1], "completed")
        self.assertEqual(args[args.index("--branch") + 1], "main")
        self.assertEqual(args[args.index("--workflow") + 1], "pages.yml")

    def test_callback_waits_for_its_pages_run_before_selecting_latest_completed(self):
        self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID="3141",
                        FAKE_REQUEST_STATES='["in_progress", "completed"]')
        self.run_step()
        calls = self.gh_calls()
        api_indices = [i for i, call in enumerate(calls) if call[0] == "api"]
        list_index = next(i for i, call in enumerate(calls) if call[:2] == ["run", "list"])
        self.assertEqual(len(api_indices), 2)
        self.assertGreater(list_index, api_indices[-1])
        self.assertEqual([call for call in calls if call[0] == "sleep"], [["sleep", "5"]])
        self.assertEqual(calls[api_indices[0]], [
            "api", "repos/VCIQ/VCIQ.github.io/actions/runs/3141"])
        self.assertTrue(self.recorded())
        self.assertEqual(json.loads(self.status_path.read_text())["databaseId"], 3141)

    def test_callback_timeout_preserves_existing_evidence_without_reading_an_older_run(self):
        self.status_path.write_text('{"sentinel": true}')
        self.failure_path.write_text("previous failure")
        self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID="3141",
                        FAKE_REQUEST_STATES='["in_progress"]')
        self.run_step()
        calls = self.gh_calls()
        self.assertEqual(sum(call[0] == "api" for call in calls), 6)
        self.assertEqual(sum(call[0] == "sleep" for call in calls), 5)
        self.assertFalse(any(call[:2] == ["run", "list"] for call in calls))
        self.assertFalse(self.recorded())
        self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')
        self.assertEqual(self.failure_path.read_text(), "previous failure")

    def test_callback_rejects_invalid_ids_before_api_access(self):
        self.status_path.write_text('{"sentinel": true}')
        for run_id in ("", "0", "3141; touch injected", "$(touch injected)", "1" * 21):
            with self.subTest(run_id=run_id):
                self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID=run_id)
                self.assertNotEqual(self.run_step(check=False).returncode, 0)
                self.assertFalse(self.calls.exists())
                self.assertFalse(self.recorded())
                self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')
        self.assertFalse((self.root / "injected").exists())

    def test_callback_requires_the_exact_main_branch_pages_run(self):
        self.status_path.write_text('{"sentinel": true}')
        self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID="3141")
        for override in (
            {"id": 3139}, {"path": ".github/workflows/research-agent-v1.yml"},
            {"head_branch": "feature"}, {"created_at": None}, {"updated_at": None},
        ):
            with self.subTest(override=override):
                self.calls.unlink(missing_ok=True)
                self.set_requested(**override)
                self.assertNotEqual(self.run_step(check=False).returncode, 0)
                self.assertEqual(len(self.gh_calls()), 1)
                self.assertFalse(self.recorded())
                self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')

    def test_callback_api_failure_preserves_existing_evidence(self):
        self.status_path.write_text('{"sentinel": true}')
        self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID="3141", FAKE_ERROR="1")
        self.assertNotEqual(self.run_step(check=False).returncode, 0)
        self.assertEqual(self.gh_calls(), [["api", "repos/VCIQ/VCIQ.github.io/actions/runs/3141"]])
        self.assertFalse(self.recorded())
        self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')

    def test_callback_api_request_has_its_own_timeout(self):
        self.status_path.write_text('{"sentinel": true}')
        self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID="3141", FAKE_API_DELAY="6")
        self.assertEqual(self.run_step(check=False).returncode, 124)
        self.assertEqual(len(self.gh_calls()), 1)
        self.assertFalse(self.recorded())
        self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')

    def test_callback_does_not_observe_a_stale_latest_completed_response(self):
        self.status_path.write_text('{"sentinel": true}')
        self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID="3141", FAKE_LATEST_ID="3140")
        self.set_fixture(databaseId=3140, createdAt="2026-09-10T05:07:20Z")
        result = self.run_step()
        self.assertIn("predates the callback", result.stdout)
        self.assertFalse(self.recorded())
        self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')

    def test_callback_does_not_hide_a_newer_completed_failure(self):
        self.env.update(OBSERVATION_ONLY="true", REQUESTED_RUN_ID="3140")
        self.set_requested(id=3140, created_at="2026-09-10T05:07:20Z")
        self.set_fixture(conclusion="failure", jobs=[
            {"name": "build", "databaseId": 1, "conclusion": "failure"},
            {"name": "deploy", "databaseId": 2, "conclusion": "skipped"},
        ])
        self.run_step()
        snapshot = json.loads(self.status_path.read_text())
        self.assertEqual((snapshot["databaseId"], snapshot["deploymentStatus"]), (3141, "failed"))
        self.assertTrue(self.recorded())

    def test_newer_failure_is_not_hidden_by_an_older_success(self):
        previous = self.set_fixture(databaseId=3140, createdAt="2026-09-10T05:07:20Z")
        self.status_path.write_text(json.dumps(previous))
        self.set_fixture(conclusion="failure", jobs=[
            {"name": "build", "databaseId": 1, "conclusion": "failure"},
            {"name": "deploy", "databaseId": 2, "conclusion": "skipped"},
        ])
        self.run_step()
        self.assertEqual(json.loads(self.status_path.read_text())["deploymentStatus"], "failed")
        self.assertIn("test failure log", self.failure_path.read_text())

    def test_workflow_success_without_successful_deploy_is_never_deployed(self):
        for outcome, expected in (("skipped", "deferred"), ("cancelled", "incomplete"), (None, "incomplete")):
            with self.subTest(outcome=outcome):
                self.set_fixture(jobs=[{"name": "deploy", "conclusion": outcome}])
                self.run_step()
                self.assertEqual(json.loads(self.status_path.read_text())["deploymentStatus"], expected)

    def test_absent_run_preserves_snapshot_without_recovery(self):
        self.status_path.write_text('{"sentinel": true}')
        self.env["FAKE_LATEST_ID"] = ""
        self.run_step()
        self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')
        self.assertFalse(self.recorded())

    def test_api_failure_is_not_written_as_a_success(self):
        self.status_path.write_text('{"sentinel": true}')
        self.env["FAKE_ERROR"] = "1"
        self.assertNotEqual(self.run_step(check=False).returncode, 0)
        self.assertEqual(self.status_path.read_text(), '{"sentinel": true}')
        self.assertFalse(self.recorded())

    def test_mismatched_or_nonterminal_api_result_fails_closed(self):
        for override in ({"databaseId": 3139}, {"status": "in_progress"}, {"jobs": None}):
            with self.subTest(override=override):
                self.set_fixture(**override)
                self.assertNotEqual(self.run_step(check=False).returncode, 0)
                self.assertFalse(self.status_path.exists())
                self.assertFalse(self.recorded())

    def test_old_response_cannot_overwrite_newer_diagnostic(self):
        newer = self.set_fixture(databaseId=3142, createdAt="2026-09-10T06:00:00Z")
        original = json.dumps(newer)
        self.status_path.write_text(original)
        self.set_fixture(updatedAt="2026-09-11T00:00:00Z")
        self.run_step()
        self.assertEqual(self.status_path.read_text(), original)
        self.assertFalse(self.recorded())

    def test_older_observation_of_same_run_cannot_regress_diagnostic(self):
        newer = self.set_fixture(updatedAt="2026-09-11T00:00:00Z")
        original = json.dumps(newer)
        self.status_path.write_text(original)
        self.set_fixture()
        self.run_step()
        self.assertEqual(self.status_path.read_text(), original)
        self.assertFalse(self.recorded())

    def test_scheduled_bootstrap_and_delayed_events_cannot_start_full_refresh(self):
        self.status_path.write_text(json.dumps({
            "databaseId": 3141, "deploymentStatus": "deferred",
            "deferredReason": "tracking_snapshot_refresh",
        }))
        for event, event_id in (("schedule", ""), ("push", ""), ("workflow_run", "3139")):
            with self.subTest(event=event):
                self.env.update(EVENT_NAME=event, EVENT_RUN_ID=event_id)
                self.run_step("Recover a deferred stale-tracking publication")
                self.assertFalse(self.calls.exists())

    def test_current_event_and_manual_recovery_remain_available(self):
        self.status_path.write_text(json.dumps({
            "databaseId": 3141, "deploymentStatus": "deferred",
            "deferredReason": "tracking_snapshot_refresh",
        }))
        for event, event_id in (("workflow_dispatch", ""), ("workflow_run", "3141")):
            with self.subTest(event=event):
                self.env.update(EVENT_NAME=event, EVENT_RUN_ID=event_id)
                self.run_step("Recover a deferred stale-tracking publication")
                self.assertEqual(self.gh_calls()[-1][:3], ["workflow", "run", "scheduled-sync.yml"])

    def prepare_current_recovery(self):
        self.status_path.write_text(json.dumps({
            "databaseId": 3141, "createdAt": "2026-09-10T05:15:04Z",
            "deploymentStatus": "deferred", "deferredReason": "tracking_snapshot_refresh",
        }))
        for args in (["init", "-q"], ["config", "user.name", "Test"],
                     ["config", "user.email", "test@example.invalid"],
                     ["add", "diagnostics"], ["commit", "-qm", "baseline"]):
            subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True,
                           capture_output=True, timeout=15)
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root,
                                      env=self.env, text=True).strip()
        self.env.update(EVENT_NAME="workflow_run", EVENT_RUN_ID="3141",
                        FAKE_TRACKING_EXIT="0", FAKE_TRACKING_OUTPUT="Tracking snapshot valid: 30 tracks")
        return {"databaseId": 3142, "headSha": sha, "status": "in_progress",
                "createdAt": "2026-09-10T05:20:00Z"}

    def test_current_tracking_and_newer_exact_active_pages_suppress_full_refresh(self):
        active = self.prepare_current_recovery()
        for status in ("queued", "in_progress", "pending", "requested", "waiting"):
            with self.subTest(status=status):
                self.calls.unlink(missing_ok=True)
                self.env["FAKE_ACTIVE_PAGES"] = json.dumps([{**active, "status": status}])
                result = self.run_step("Recover a deferred stale-tracking publication")
                self.assertIn("no duplicate full refresh", result.stdout)
                self.assertEqual(len(self.gh_calls()), 1)
                self.assertEqual(self.gh_calls()[0][:2], ["run", "list"])

    def test_current_tracking_without_matching_newer_active_pages_keeps_fallback(self):
        active = self.prepare_current_recovery()
        for rows in ([], [{**active, "status": "completed"}],
                     [{**active, "headSha": "b" * 40}],
                     [{**active, "databaseId": 3140, "createdAt": "2026-09-10T05:00:00Z"}],
                     [{"unexpected": True}]):
            with self.subTest(rows=rows):
                self.calls.unlink(missing_ok=True)
                self.env["FAKE_ACTIVE_PAGES"] = json.dumps(rows)
                self.run_step("Recover a deferred stale-tracking publication")
                self.assertEqual(self.gh_calls()[-1][:3], ["workflow", "run", "scheduled-sync.yml"])

    def test_manual_rolling_stale_and_unverified_active_list_keep_existing_fallback(self):
        active = self.prepare_current_recovery()
        baseline = dict(self.env, FAKE_ACTIVE_PAGES=json.dumps([active]))
        for overrides in ({"EVENT_NAME": "workflow_dispatch"},
                          {"VCIQ_ROLLING_RETENTION_ENABLED": "true"},
                          {"FAKE_TRACKING_EXIT": "1"},
                          {"FAKE_TRACKING_OUTPUT": "unrecognized success"},
                          {"FAKE_ACTIVE_LIST_ERROR": "1"},
                          {"FAKE_ACTIVE_PAGES": "not json"}):
            with self.subTest(overrides=overrides):
                self.calls.unlink(missing_ok=True)
                self.env = {**baseline, **overrides}
                self.run_step("Recover a deferred stale-tracking publication")
                self.assertEqual(self.gh_calls()[-1][:3], ["workflow", "run", "scheduled-sync.yml"])

    def test_observation_only_callback_can_never_dispatch_deferred_recovery(self):
        self.status_path.write_text(json.dumps({
            "databaseId": 3141, "deploymentStatus": "deferred",
            "deferredReason": "tracking_snapshot_refresh",
        }))
        self.env.update(EVENT_NAME="workflow_dispatch", OBSERVATION_ONLY="true",
                        REQUESTED_RUN_ID="3141")
        self.run_step("Recover a deferred stale-tracking publication")
        self.assertFalse(self.calls.exists())

    def test_same_receipt_is_idempotent_and_clears_stale_failure_text(self):
        self.failure_path.write_text("old failure")
        self.run_step()
        first = self.status_path.read_bytes()
        self.run_step()
        self.assertEqual(first, self.status_path.read_bytes())
        self.assertEqual(self.failure_path.read_text(), "")

    def test_deferred_tracking_reason_is_derived_from_the_build_log(self):
        self.set_fixture(jobs=[
            {"name": "build", "databaseId": 1, "conclusion": "success"},
            {"name": "deploy", "databaseId": 2, "conclusion": "skipped"},
        ])
        self.env["FAKE_BUILD_LOG"] = "tracking configuration is newer than the article snapshot"
        self.run_step()
        self.assertEqual(json.loads(self.status_path.read_text())["deferredReason"], "tracking_snapshot_refresh")

    def test_unchanged_diagnostic_does_not_commit_or_push(self):
        self.run_step()
        for args in (["init", "-q"], ["config", "user.name", "Test"],
                     ["config", "user.email", "test@example.invalid"],
                     ["add", "diagnostics"], ["commit", "-qm", "baseline"]):
            subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True,
                           capture_output=True, timeout=15)
        before = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root, env=self.env)
        result = self.run_step("Publish diagnostic snapshot")
        after = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root, env=self.env)
        self.assertEqual(before, after)
        self.assertIn("already current", result.stdout)


if __name__ == "__main__":
    unittest.main()
