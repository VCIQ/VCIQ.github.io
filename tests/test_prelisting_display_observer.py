from __future__ import annotations

import contextlib
import copy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from tests.test_pages_deployment_observer import WORKFLOW, workflow_shell
from tests.test_prelisting_collection_report import fixtures
from tests import test_prelisting_display_verification as display_tests
from tools import prelisting_collection_report as reporting
from tools.verify_prelisting_company_display import verify_company_display


def display_fixture(*, missing_page=False):
    config, registry, data, fetch, _ = display_tests.CompanyDisplayVerificationTest().setup_fetch(missing_page=missing_page)
    receipt = verify_company_display(config, registry, "a" * 40, data, fetch=fetch)
    receipt.update(configSha256=reporting.digest(json.dumps(config).encode()),
                   registrySha256=reporting.digest(json.dumps(registry).encode()),
                   observedAt="2026-12-05T06:20:00Z")
    for row in receipt["perCompany"]:
        row["fetchedAt"] = "2026-12-05T06:15:00Z"
    existing = reporting.public_summary(reporting.build_report(config, registry, data, ledger=fixtures()[-1]))
    return config, registry, data, receipt, existing


def display_report(config, registry, data, receipt):
    return reporting.build_report(config, registry, data, display_receipt=receipt,
        config_sha256=reporting.digest(json.dumps(config).encode()),
        registry_sha256=reporting.digest(json.dumps(registry).encode()))


class DisplaySummaryMergeTests(unittest.TestCase):
    def merge(self, fixture):
        config, registry, data, receipt, existing = fixture
        return reporting.merge_display_summary(existing, display_report(config, registry, data, receipt),
                                               receipt, expected_commit="a" * 40)

    def test_same_snapshot_keeps_every_collection_field_and_only_adds_display_evidence(self):
        fixture = display_fixture()
        original = copy.deepcopy(fixture[-1])
        updated, changed = self.merge(fixture)
        self.assertTrue(changed)
        self.assertEqual(fixture[-1], original)
        self.assertEqual(updated["companies"][0]["displayedCount"], 1)
        self.assertEqual(updated["summary"]["companyPagesVerified"], 42)
        self.assertTrue(updated["summary"]["displayCoverageComplete"])
        # Remove exactly the permitted display changes; the rest must be identical.
        updated["displayObservedAt"] = original["displayObservedAt"]
        for key in ("companiesWithVerifiedDisplayedArticles", "companyPagesVerified", "displayCoverageComplete"):
            updated["summary"][key] = original["summary"][key]
        for row, old in zip(updated["companies"], original["companies"]):
            row["displayedCount"] = old["displayedCount"]
            row["verification"]["companyPageObserved"] = old["verification"]["companyPageObserved"]
        self.assertEqual(updated, original)

    def test_new_observation_clock_and_deployment_id_alone_are_a_noop(self):
        config, registry, data, receipt, existing = display_fixture()
        first, _ = self.merge((config, registry, data, receipt, existing))
        receipt["observedAt"] = "2026-12-05T07:20:00Z"
        receipt["deploymentRunId"] = "gha:124:1:pages-deploy"
        for key in ("deploymentBefore", "deploymentAfter"):
            receipt[key].update(runId=receipt["deploymentRunId"], sha256="b" * 64)
        second, changed = self.merge((config, registry, data, receipt, first))
        self.assertFalse(changed)
        self.assertIs(second, first)
        self.assertEqual(second["displayObservedAt"], "2026-12-05T06:20:00Z")

    def test_partial_page_failure_preserves_pending_or_previous_complete_evidence(self):
        complete, _ = self.merge(display_fixture())
        config, registry, data, receipt, pending = display_fixture(missing_page=True)
        receipt["observedAt"] = "2026-12-05T07:20:00Z"
        private = display_report(config, registry, data, receipt)
        self.assertIsNone(private["companies"][0]["displayedCount"])
        self.assertEqual(private["summary"]["companyPagesVerified"], 41)
        for existing in (pending, complete):
            before = copy.deepcopy(existing)
            with self.assertRaisesRegex(ValueError, "page-coverage-incomplete"):
                self.merge((config, registry, data, receipt, existing))
            self.assertEqual(existing, before)
        # A forged aggregate flag cannot override the actual row coverage.
        receipt.update(passed=True, companyPagesObserved=42)
        with self.assertRaisesRegex(ValueError, "page-coverage-incomplete"):
            self.merge((config, registry, data, receipt, complete))

    def test_changed_article_summary_or_company_scope_cannot_inherit_current_run(self):
        for mutate in (
            lambda summary: summary.update(snapshotArticlesSha256="f" * 64),
            lambda summary: summary["companies"][0].update(snapshotRetainedCount=9),
            lambda summary: summary["companies"][0].update(trackSlug="different"),
        ):
            with self.subTest(mutate=mutate):
                fixture = display_fixture()
                mutate(fixture[-1])
                with self.assertRaisesRegex(ValueError, "summary-is-not-current"):
                    self.merge(fixture)

    def test_tampered_receipt_bindings_and_provenance_cannot_update_display(self):
        for mutate in (
            lambda receipt: receipt.update(expectedSourceSha="f" * 40),
            lambda receipt: receipt.update(expectedArticlesSha256="f" * 64),
            lambda receipt: receipt.update(deployedArticlesSha256="f" * 64),
            lambda receipt: receipt.update(configSha256="f" * 64),
            lambda receipt: receipt.update(registrySha256="f" * 64),
            lambda receipt: receipt.update(stableDeploymentVerified=False),
            lambda receipt: receipt["deploymentAfter"].update(sha256="f" * 64),
            lambda receipt: receipt.update(observedAt="2026-12-05T05:00:00Z"),
            lambda receipt: receipt.update(observedAt="2099-12-05T06:20:00Z"),
        ):
            with self.subTest(mutate=mutate):
                fixture = display_fixture()
                mutate(fixture[-2])
                with self.assertRaisesRegex(ValueError, "receipt-not-bound"):
                    self.merge(fixture)

    def test_tampered_company_route_scope_or_future_fetch_is_rejected(self):
        for change in ({"company": "wrong"}, {"trackSlug": "wrong"},
                       {"pageUrl": "https://evil.example/companies/deepseek/"},
                       {"linkEvidenceScope": "script-json"}, {"fetchedAt": "2026-12-06T00:00:00Z"}):
            with self.subTest(change=change):
                fixture = display_fixture()
                fixture[-2]["perCompany"][0].update(change)
                with self.assertRaisesRegex(ValueError, "company-scope-mismatch"):
                    self.merge(fixture)

    def test_older_receipt_cannot_change_counts_and_unknown_current_run_stays_unknown(self):
        config, registry, data, receipt, existing = display_fixture()
        existing = reporting.public_summary(reporting.build_report(config, registry, data))
        updated, _ = self.merge((config, registry, data, receipt, existing))
        self.assertIsNone(updated["companies"][0]["currentRun"])
        receipt["observedAt"] = "2026-12-05T06:19:00Z"
        receipt["perCompany"][0]["observedArticleUrls"] = []
        with self.assertRaisesRegex(ValueError, "observation-is-not-newer"):
            self.merge((config, registry, data, receipt, updated))

    def test_cli_unchanged_display_leaves_file_bytes_clock_and_current_run_untouched(self):
        config, registry, data, receipt, existing = display_fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "checkout"
            (root / "config").mkdir(parents=True)
            (root / "public/data").mkdir(parents=True)
            (root / "config/user_tracking.json").write_text(json.dumps(config))
            (root / "config/company_registry.json").write_text(json.dumps(registry))
            (root / "public/data/articles.json").write_bytes(data)
            output = root / "public/data/prelisting_collection_summary.json"
            output.write_text(json.dumps(existing))
            private = Path(directory) / "display.json"
            private.write_text(json.dumps(receipt))
            args = ["--display-receipt", str(private), "--expected-commit", "a" * 40,
                    "--update-display-only", "--public-output", str(output)]
            with patch.object(reporting, "ROOT", root), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(reporting.main(args), 0)
                first, first_clock = output.read_bytes(), output.stat().st_mtime_ns
                receipt["observedAt"] = "2026-12-05T07:20:00Z"
                private.write_text(json.dumps(receipt))
                self.assertEqual(reporting.main(args), 0)
            self.assertEqual(output.read_bytes(), first)
            self.assertEqual(output.stat().st_mtime_ns, first_clock)
            self.assertEqual(json.loads(first)["companies"][0]["currentRun"], existing["companies"][0]["currentRun"])


class DisplayObserverPublicationTests(unittest.TestCase):
    """Run the real workflow Bash with local git remotes and a recording gh."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.root = self.directory / "checkout"
        self.root.mkdir()
        self.remote = self.directory / "remote.git"
        self.bin = self.directory / "bin"
        self.bin.mkdir()
        self.calls = self.directory / "gh.jsonl"
        self.env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}",
            GITHUB_REPOSITORY="VCIQ/VCIQ.github.io", GH_TOKEN="fixture",
            DISPLAY_CHANGED="true", FAKE_CALLS=str(self.calls))
        self.real_git = shutil.which("git")
        self.source = WORKFLOW.read_text()
        (self.bin / "gh").write_text(textwrap.dedent('''\
            #!/usr/bin/env python3
            import json, os, sys
            with open(os.environ["FAKE_CALLS"], "a") as stream:
                stream.write(json.dumps(sys.argv[1:]) + "\\n")
            '''))
        (self.bin / "gh").chmod(0o755)
        for path in ("diagnostics", "public/data", "config"):
            (self.root / path).mkdir(parents=True)
        (self.root / "config/user_tracking.json").write_text('{"tracks": []}')
        (self.root / "config/company_registry.json").write_text('{"companies": []}')
        (self.root / "diagnostics/pages-latest-status.json").write_text('{"databaseId": 123}')
        (self.root / "diagnostics/pages-latest-failure.txt").write_text("")
        articles = b'{"articleCount": 0, "articles": []}'
        self.article_path = self.root / "public/data/articles.json"
        self.article_path.write_bytes(articles)
        self.summary_path = self.root / "public/data/prelisting_collection_summary.json"
        self.summary_path.write_text(json.dumps({"snapshotArticlesSha256": reporting.digest(articles),
                                               "displayObservedAt": None}))
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.git("branch", "-M", "main")
        subprocess.run([self.real_git, "init", "--bare", "-q", str(self.remote)], check=True)
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-qu", "origin", "main")
        self.base = self.git("rev-parse", "HEAD")
        self.env.update(DISPLAY_BASE_SHA=self.base, DISPLAY_ARTICLES_SHA=reporting.digest(articles))
        updated = json.loads(self.summary_path.read_text())
        updated["displayObservedAt"] = "2026-12-05T06:20:00Z"
        updated["summary"] = {"companyPagesVerified": 42}
        self.summary_path.write_text(json.dumps(updated))

    def git(self, *args, cwd=None):
        return subprocess.check_output([self.real_git, *args], cwd=cwd or self.root,
            env=self.env, stderr=subprocess.STDOUT, text=True, timeout=15).strip()

    def run_publisher(self):
        result = subprocess.run(["bash", "-c", workflow_shell(self.source, "Publish diagnostic snapshot")],
            cwd=self.root, env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def gh_calls(self):
        return [json.loads(line) for line in self.calls.read_text().splitlines()] if self.calls.exists() else []

    def create_competing_commit(self):
        rival = self.directory / "rival"
        self.git("clone", "-q", "--branch", "main", str(self.remote), str(rival))
        self.git("config", "user.name", "Other writer", cwd=rival)
        self.git("config", "user.email", "other@example.invalid", cwd=rival)
        (rival / "new-main.txt").write_text("a newer main input")
        self.git("add", ".", cwd=rival)
        self.git("commit", "-qm", "newer main", cwd=rival)
        return rival

    def test_one_semantic_display_write_dispatches_once_and_next_diagnostic_does_not(self):
        self.run_publisher()
        self.assertNotEqual(self.git("rev-parse", "origin/main"), self.base)
        self.assertEqual(self.gh_calls(), [["workflow", "run", "pages.yml", "--ref", "main",
                                           "--repo", "VCIQ/VCIQ.github.io"]])
        # The completed Pages run updates diagnostics, while equal display
        # counts make the earlier observation step report changed=false.
        self.env["DISPLAY_CHANGED"] = "false"
        (self.root / "diagnostics/pages-latest-status.json").write_text('{"databaseId": 124}')
        self.run_publisher()
        self.assertEqual(len(self.gh_calls()), 1)

    def test_diagnostic_only_write_never_dispatches_pages(self):
        self.git("restore", "public/data/prelisting_collection_summary.json")
        self.env["DISPLAY_CHANGED"] = "false"
        (self.root / "diagnostics/pages-latest-status.json").write_text('{"databaseId": 124}')
        self.run_publisher()
        self.assertEqual(self.gh_calls(), [])

    def test_main_advance_during_capture_skips_summary_without_rebase_or_dispatch(self):
        rival = self.create_competing_commit()
        self.git("push", "-q", "origin", "main", cwd=rival)
        newer = self.git("rev-parse", "HEAD", cwd=rival)
        result = self.run_publisher()
        self.assertIn("skipping this write", result.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("rev-parse", "origin/main"), newer)
        self.assertEqual(self.gh_calls(), [])

    def test_article_or_summary_hash_change_cannot_be_pushed_or_dispatched(self):
        for changed_path in (self.article_path, self.summary_path):
            with self.subTest(changed_path=changed_path):
                before = changed_path.read_bytes()
                payload = json.loads(before)
                payload["snapshotArticlesSha256"] = "f" * 64
                changed_path.write_text(json.dumps(payload))
                self.run_publisher()
                self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
                self.assertEqual(self.gh_calls(), [])
                changed_path.write_bytes(before)

    def test_push_race_cannot_rebase_the_summary_over_newer_main(self):
        rival = self.create_competing_commit()
        wrapper = self.bin / "git"
        wrapper.write_text(textwrap.dedent(f'''\
            #!{shutil.which("python3")}
            import os, subprocess, sys
            args = sys.argv[1:]
            if args[:2] == ["push", "origin"]:
                subprocess.run([{self.real_git!r}, "push", "-q", "origin", "main"], cwd={str(rival)!r}, check=True)
            os.execv({self.real_git!r}, [{self.real_git!r}, *args])
            '''))
        wrapper.chmod(0o755)
        result = self.run_publisher()
        self.assertIn("without rebasing stale evidence", result.stdout)
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").split()[0], self.git("rev-parse", "HEAD", cwd=rival))
        self.assertEqual(self.gh_calls(), [])

    def test_main_advance_after_push_does_not_dispatch_another_snapshot(self):
        wrapper = self.bin / "git"
        marker = self.directory / "fetch-count"
        # On the second fetch, the competing writer starts from our successful
        # push and advances main before the observer can dispatch Pages.
        wrapper.write_text(textwrap.dedent(f'''\
            #!{shutil.which("python3")}
            import os, pathlib, subprocess, sys
            args = sys.argv[1:]
            marker = pathlib.Path({str(marker)!r})
            if args[:2] == ["fetch", "origin"]:
                count = int(marker.read_text()) + 1 if marker.exists() else 1
                marker.write_text(str(count))
                if count == 2:
                    rival = pathlib.Path({str(self.directory / "post-push-rival")!r})
                    def git(*arguments):
                        subprocess.run([{self.real_git!r}, *arguments], cwd=rival, check=True, capture_output=True)
                    subprocess.run([{self.real_git!r}, "clone", "-q", "--branch", "main", {str(self.remote)!r}, str(rival)], check=True)
                    git("config", "user.name", "Other writer")
                    git("config", "user.email", "other@example.invalid")
                    (rival / "public/data/articles.json").write_text('{{"articleCount":1}}')
                    git("add", ".")
                    git("commit", "-qm", "new snapshot")
                    git("push", "-q", "origin", "main")
            os.execv({self.real_git!r}, [{self.real_git!r}, *args])
            '''))
        wrapper.chmod(0o755)
        result = self.run_publisher()
        self.assertIn("Main advanced after the display write", result.stdout)
        self.assertNotEqual(self.git("rev-parse", "origin/main"), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.gh_calls(), [])

    def run_capture(self, *, verification_exit=0, expected_commit=None):
        expected_commit = expected_commit or self.base
        (self.root / "diagnostics/pages-latest-status.json").write_text(json.dumps({
            "deploymentStatus": "deployed", "deployConclusion": "success", "headSha": expected_commit}))
        output, calls = self.directory / "outputs", self.directory / "python-calls.jsonl"
        output.write_text("")
        calls.unlink(missing_ok=True)
        self.env.update(GITHUB_OUTPUT=str(output), RUNNER_TEMP=str(self.directory), PYTHON_CALLS=str(calls),
                        FAKE_VERIFICATION_EXIT=str(verification_exit))
        fake = self.bin / "python3"
        fake.write_text(textwrap.dedent(f'''\
            #!{shutil.which("python3")}
            import json, os, pathlib, sys
            args = sys.argv[1:]
            with open(os.environ["PYTHON_CALLS"], "a") as stream:
                stream.write(json.dumps(args) + "\\n")
            if args[:2] == ["-m", "tools.verify_prelisting_company_display"]:
                pathlib.Path(args[args.index("--output") + 1]).write_text('{{"fixture": true}}')
                sys.exit(int(os.environ["FAKE_VERIFICATION_EXIT"]))
            elif args[:2] == ["-m", "tools.prelisting_collection_report"]:
                # A valid receipt with unchanged counts causes no file write.
                assert "--update-display-only" in args
            else:
                sys.exit(91)
            '''))
        fake.chmod(0o755)
        result = subprocess.run(["bash", "-c", workflow_shell(self.source, "Observe the deployed 42-company display")],
            cwd=self.root, env=self.env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        invocations = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
        values = dict(line.split("=", 1) for line in output.read_text().splitlines())
        return result, invocations, values

    def test_capture_uses_pages_head_sha_and_keeps_identical_counts_a_noop(self):
        self.git("restore", "public/data/prelisting_collection_summary.json")
        deployed_commit = self.base
        (self.root / "unrelated.txt").write_text("diagnostic-only change")
        self.git("add", "unrelated.txt")
        self.git("commit", "-qm", "unrelated change after deploy")
        current = self.git("rev-parse", "HEAD")
        _, invocations, values = self.run_capture(expected_commit=deployed_commit)
        self.assertEqual(len(invocations), 2)
        for args in invocations:
            self.assertEqual(args[args.index("--expected-commit") + 1], deployed_commit)
        self.assertEqual(values["base_sha"], current)
        self.assertEqual(values["changed"], "false")
        self.assertEqual(values["articles_sha"], self.env["DISPLAY_ARTICLES_SHA"])
        self.assertEqual(list(self.directory.glob("prelisting-display.*.json")), [])

    def test_changed_deployed_inputs_defer_before_network_capture(self):
        for path in ("public/data/articles.json", "config/user_tracking.json",
                     "config/company_registry.json"):
            with self.subTest(path=path):
                self.git("reset", "--hard", self.base)
                (self.root / path).write_text('{"changed": true}')
                self.git("add", path)
                self.git("commit", "-qm", "changed deployed input")
                before = self.summary_path.read_bytes()
                result, invocations, values = self.run_capture(expected_commit=self.base)
                self.assertIn("inputs differ from current checkout", result.stdout)
                self.assertEqual(invocations, [])
                self.assertEqual(values["changed"], "false")
                self.assertEqual(self.summary_path.read_bytes(), before)
                self.assertEqual(self.gh_calls(), [])

    def test_unknown_deployed_commit_defers_before_network_capture(self):
        result, invocations, values = self.run_capture(expected_commit="f" * 40)
        self.assertIn("not a known main ancestor", result.stdout)
        self.assertEqual(invocations, [])
        self.assertEqual(values["changed"], "false")

    def test_uncommitted_scope_change_cannot_supply_display_receipt(self):
        (self.root / "config/user_tracking.json").write_text('{"changed": true}')
        result, invocations, values = self.run_capture()
        self.assertIn("inputs differ from current checkout", result.stdout)
        self.assertEqual(invocations, [])
        self.assertEqual(values["changed"], "false")

    def test_partial_or_transient_capture_preserves_old_display_and_does_not_dispatch(self):
        self.git("add", "public/data/prelisting_collection_summary.json")
        self.git("commit", "-qm", "previous complete display evidence")
        self.git("push", "-q", "origin", "main")
        self.base = self.git("rev-parse", "HEAD")
        before, clock = self.summary_path.read_bytes(), self.summary_path.stat().st_mtime_ns
        result, invocations, values = self.run_capture(verification_exit=1)
        self.assertIn("Display capture is incomplete", result.stdout)
        self.assertEqual(len(invocations), 1)  # No public merge after incomplete capture.
        self.assertEqual(values["changed"], "false")
        self.assertEqual(self.summary_path.read_bytes(), before)
        self.assertEqual(self.summary_path.stat().st_mtime_ns, clock)
        self.env["DISPLAY_CHANGED"] = values["changed"]
        self.run_publisher()
        self.assertEqual(self.gh_calls(), [])
        self.assertEqual(self.summary_path.read_bytes(), before)
        self.assertEqual(list(self.directory.glob("prelisting-display.*.json")), [])


if __name__ == "__main__":
    unittest.main()
