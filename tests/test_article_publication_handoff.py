"""Exercise publication handoffs without GitHub, database or website access."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = {
    "pages": ROOT / ".github/workflows/pages.yml",
    "discovery": ROOT / ".github/workflows/company-candidate-discovery.yml",
    "onboarding": ROOT / ".github/workflows/company-candidate-onboarding.yml",
}
DIGEST = "a" * 64
COMMIT = "c" * 40
VALIDATE = "Validate candidate ledger publication handoff"
DISCOVER = "Continue private review, refresh or publication after reconciliation"
ONBOARD = "Commit published profiles and continue the requested handoff"
FALLBACK = "Publish the unchanged fixed-point snapshot after isolated onboarding failure"
RECOVER = "Recover deferred publication inputs"
VERIFY = "Verify the terminal published article snapshot"
ARCHIVE = "Bind and verify the terminal private candidate ledger"


def step_script(workflow, name):
    lines = WORKFLOWS[workflow].read_text().splitlines()
    start = lines.index("      - name: " + name)
    run = next(i for i in range(start + 1, len(lines)) if lines[i] == "        run: |")
    end = run + 1
    while end < len(lines) and (not lines[end] or lines[end].startswith("          ")):
        end += 1
    return textwrap.dedent("\n".join(lines[run + 1:end])) + "\n"


STAND_IN = r'''
import json
import os
import sys
from pathlib import Path

program = Path(sys.argv[0]).name
args = sys.argv[1:]
if program == "python" and args[0] in {"-", "-c"}:
    os.execv(sys.executable, [sys.executable, *args])
with Path(os.environ["TEST_TRACE"]).open("a") as handle:
    handle.write(json.dumps({"program": program, "args": args}) + "\n")
state_path = Path(os.environ["TEST_STATE"])
state = json.loads(state_path.read_text()) if state_path.exists() else {}
if program == "git":
    if args[0] == "rev-parse":
        print("c" * 40)
    elif args[0] == "merge-base" and os.environ.get("TEST_REMOTE_ADVANCED") == "1":
        sys.exit(1)
    elif args[0] == "diff" and "--cached" in args:
        sys.exit(int(os.environ.get("TEST_CHANGES") == "1" and not state.get("committed")))
    elif args[0] == "commit":
        state["committed"] = True
        state_path.write_text(json.dumps(state))
elif program == "python" and args[:2] == ["-m", "tools.finalize_terminal_candidate_ledger"]:
    if os.environ.get("TEST_ARCHIVE_FAILURE") == "1":
        sys.exit(1)
    assert args[args.index("--source-ledger-sha256") + 1] == "a" * 64
    assert args[args.index("--commit") + 1] == "c" * 40
    root = Path(args[args.index("--private-dir") + 1])
    assert root.stat().st_mode & 0o777 == 0o700
    assert not root.is_relative_to(Path(os.environ["GITHUB_WORKSPACE"]))
    assert Path(os.environ["VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT"]).stat().st_mode & 0o777 == 0o600
    receipt = {"commitSha": "c" * 40, "snapshotBytesSha256": "d" * 64,
               "articleCount": 2, "archiveVerified": True, "publicationVerified": False}
    if os.environ.get("TEST_RECEIPT_MISMATCH") == "1":
        receipt["commitSha"] = "e" * 40
    Path(args[args.index("--receipt") + 1]).write_text(json.dumps(receipt))
    print(json.dumps({"state": "prepared"}))
elif program == "python" and args[:2] == ["-m", "tools.verify_article_publication"]:
    state["verifications"] = state.get("verifications", 0) + 1
    state_path.write_text(json.dumps(state))
    assert args[args.index("--expected-commit") + 1] == "c" * 40
    assert args[args.index("--expected-snapshot-sha256") + 1] == "d" * 64
    assert args[args.index("--expected-article-count") + 1] == "2"
    passed = state["verifications"] > int(os.environ.get("TEST_VERIFY_FAILURES", "0"))
    Path(args[args.index("--report") + 1]).write_text(json.dumps({"passed": passed}))
    print(json.dumps({"passed": passed}))
    sys.exit(0 if passed else 1)
'''


class ArticlePublicationHandoffTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name in ("gh", "git", "python", "npx", "sleep"):
            executable = self.bin / name
            executable.write_text("#!" + sys.executable + "\n" + STAND_IN)
            executable.chmod(0o700)
        self.workspace = self.root / "checkout"
        self.workspace.mkdir()
        self.runner_temp = self.root / "runner-temp"
        self.runner_temp.mkdir(mode=0o700)
        self.trace_path = self.root / "trace.jsonl"
        self.env = {
            **os.environ,
            "PATH": str(self.bin) + os.pathsep + os.environ.get("PATH", ""),
            "TEST_TRACE": str(self.trace_path), "TEST_STATE": str(self.root / "state.json"),
            "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": COMMIT,
            "GITHUB_OUTPUT": str(self.root / "output"),
            "GITHUB_WORKSPACE": str(self.workspace), "RUNNER_TEMP": str(self.runner_temp),
            "GITHUB_REPOSITORY": "fixture/site", "CANDIDATE_LEDGER_SHA256": DIGEST,
            "VCIQ_ROLLING_RETENTION_ENABLED": "true", "POST_ONBOARDING_HANDOFF": "none",
            "ONBOARDING_BASE_SHA": COMMIT, "CANDIDATE_QUEUE": "queue.json",
            "ONBOARDING_STATE": "onboarding.json", "PUBLISHED_COUNT": "0",
            "MERGED_COUNT": "0", "UNATTEMPTED_REMAINING": "0",
            "EXPECTED_COMMIT": COMMIT, "EXPECTED_SNAPSHOT_SHA256": "d" * 64,
            "EXPECTED_ARTICLE_COUNT": "2",
        }

    def run_step(self, workflow, name, **environment):
        self.trace_path.unlink(missing_ok=True)
        Path(self.env["TEST_STATE"]).unlink(missing_ok=True)
        Path(self.env["GITHUB_OUTPUT"]).unlink(missing_ok=True)
        return subprocess.run(
            ["bash", "-c", step_script(workflow, name)], cwd=self.workspace,
            env={**self.env, **environment}, capture_output=True, text=True, timeout=20,
        )

    def trace(self, program="gh"):
        if not self.trace_path.exists():
            return []
        return [row["args"] for line in self.trace_path.read_text().splitlines()
                if (row := json.loads(line))["program"] == program]

    def assert_digest(self, arguments, *, present=True):
        self.assertEqual("candidate_ledger_sha256=" + DIGEST in arguments, present)

    def test_all_entry_points_reject_malformed_or_nonmain_audited_requests(self):
        for workflow in WORKFLOWS:
            for digest in ("A" * 64, "a" * 63, DIGEST + "\n", "bad; echo unsafe"):
                with self.subTest(workflow=workflow, digest=repr(digest)):
                    result = self.run_step(workflow, VALIDATE, CANDIDATE_LEDGER_SHA256=digest)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.trace(), [])
            result = self.run_step(workflow, VALIDATE, GITHUB_REF="refs/heads/feature")
            self.assertNotEqual(result.returncode, 0)
            for digest in (DIGEST, ""):
                result = self.run_step(workflow, VALIDATE, CANDIDATE_LEDGER_SHA256=digest)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_discovery_preserves_digest_for_metadata_handoffs(self):
        for candidate, tracking, publish, target, handoff in [
            ("true", "false", "true", "company-candidate-onboarding.yml", "publish-with-research"),
            ("true", "true", "true", "company-candidate-onboarding.yml", "refresh"),
            ("true", "false", "false", "company-candidate-onboarding.yml", None),
            ("false", "false", "true", "pages.yml", None),
        ]:
            with self.subTest(target=target, handoff=handoff):
                result = self.run_step("discovery", DISCOVER, CANDIDATE_CHANGED=candidate,
                                       TRACKING_CHANGED=tracking, PUBLISH_AFTER_RECONCILIATION=publish)
                self.assertEqual(result.returncode, 0, result.stderr)
                calls = self.trace()
                self.assertEqual(len(calls), 1)
                self.assertIn(target, calls[0])
                self.assert_digest(calls[0])
                if handoff:
                    self.assertIn("post_onboarding_handoff=" + handoff, calls[0])

    def test_required_recrawls_require_rolling_and_do_not_reuse_old_digest(self):
        cases = [
            ("discovery", DISCOVER, {"TRACKING_CHANGED": "true"}),
            ("pages", RECOVER, {"NEEDS_TRACKING_REFRESH": "true"}),
            ("onboarding", ONBOARD, {"POST_ONBOARDING_HANDOFF": "refresh"}),
        ]
        for workflow, step, fields in cases:
            with self.subTest(workflow=workflow):
                result = self.run_step(workflow, step, **fields)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(len(self.trace()), 1)
                self.assertIn("frequent-intelligence-refresh.yml", self.trace()[0])
                self.assertIn("force_crawl=true", self.trace()[0])
                self.assertIn("require_candidate_ledger=true", self.trace()[0])
                self.assert_digest(self.trace()[0], present=False)
                result = self.run_step(workflow, step, VCIQ_ROLLING_RETENTION_ENABLED="false", **fields)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.trace(), [])
                result = self.run_step(workflow, step, CANDIDATE_LEDGER_SHA256="",
                                       VCIQ_ROLLING_RETENTION_ENABLED="false", **fields)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assert_digest(self.trace()[0], present=False)
                self.assertNotIn("require_candidate_ledger=true", self.trace()[0])

    def test_legacy_metadata_handoffs_do_not_add_a_digest(self):
        cases = [
            ("discovery", DISCOVER, {"PUBLISH_AFTER_RECONCILIATION": "true"}),
            ("pages", RECOVER, {"NEEDS_ENTITY_RECONCILIATION": "true"}),
            ("onboarding", ONBOARD, {"POST_ONBOARDING_HANDOFF": "publish-with-research"}),
            ("onboarding", FALLBACK, {}),
        ]
        for workflow, step, fields in cases:
            with self.subTest(workflow=workflow, step=step):
                result = self.run_step(workflow, step, CANDIDATE_LEDGER_SHA256="", **fields)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(len(self.trace()), 1)
                self.assertFalse(any(arg.startswith("candidate_ledger_sha256=")
                                     for arg in self.trace()[0]))

    def test_pages_entity_recovery_preserves_digest(self):
        result = self.run_step("pages", RECOVER, NEEDS_ENTITY_RECONCILIATION="true")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("company-candidate-discovery.yml", self.trace()[0])
        self.assertIn("publish_after_reconciliation=true", self.trace()[0])
        self.assert_digest(self.trace()[0])

    def test_onboarding_publish_continuation_and_retry_preserve_digest(self):
        result = self.run_step("onboarding", ONBOARD,
                               POST_ONBOARDING_HANDOFF="publish-with-research",
                               UNATTEMPTED_REMAINING="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.trace()), 2)
        self.assertIn("pages.yml", self.trace()[0])
        self.assertIn("company-candidate-onboarding.yml", self.trace()[1])
        for arguments in self.trace():
            self.assert_digest(arguments)
        result = self.run_step("onboarding", ONBOARD, TEST_REMOTE_ADVANCED="1",
                               POST_ONBOARDING_HANDOFF="publish-with-research")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.trace()), 1)
        self.assertIn("company-candidate-onboarding.yml", self.trace()[0])
        self.assert_digest(self.trace()[0])

    def test_default_onboarding_public_change_keeps_audited_handoff(self):
        result = self.run_step("onboarding", ONBOARD, TEST_CHANGES="1", PUBLISHED_COUNT="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.trace()), 1)
        self.assertIn("pages.yml", self.trace()[0])
        self.assert_digest(self.trace()[0])

    def test_onboarding_fallback_cannot_bypass_digest_or_ref_validation(self):
        result = self.run_step("onboarding", FALLBACK)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_digest(self.trace()[0])
        for fields in ({"CANDIDATE_LEDGER_SHA256": "invalid"},
                       {"GITHUB_REF": "refs/heads/feature"}):
            result = self.run_step("onboarding", FALLBACK, **fields)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.trace(), [])

    def test_deployment_gate_requires_archive_success_only_for_audited_chain(self):
        text = WORKFLOWS["pages"].read_text()
        deploy = text.split("\n  deploy:\n", 1)[1]
        expression = re.search(r"if: >-\n(.*?)\n    environment:", deploy, re.S).group(1).strip()
        expression = expression.removeprefix("${{").removesuffix("}}").strip()
        for audited in (False, True):
            for build in ("success", "failure"):
                for ready in ("true", "false"):
                    for archive in ("success", "failure", "skipped"):
                        for ref in ("refs/heads/main", "refs/heads/feature"):
                            values = {
                                "needs.build.result": build, "needs.build.outputs.ready": ready,
                                "needs.build.outputs.candidate_ledger_sha256": DIGEST if audited else "",
                                "needs.archive-candidate-ledger.result": archive, "github.ref": ref,
                            }
                            code = expression
                            for key in sorted(values, key=len, reverse=True):
                                code = code.replace(key, repr(values[key]))
                            code = code.replace("&&", " and ").replace("||", " or ")
                            code = re.sub(r"!(?!=)", "not ", code)
                            for cancelled in (False, True):
                                actual = eval(code, {"__builtins__": {}},
                                              {"always": lambda: True, "cancelled": lambda: cancelled})
                                expected = (not cancelled and build == "success" and ready == "true"
                                            and (not audited or (archive == "success" and ref == "refs/heads/main")))
                                self.assertEqual(actual, expected, values)

    def test_pages_archive_is_isolated_and_build_article_bytes_are_checked(self):
        text = WORKFLOWS["pages"].read_text()
        build, following = text.split("\n  archive-candidate-ledger:\n", 1)
        archive, deploy = following.split("\n  deploy:\n", 1)
        self.assertLess(build.index("cmp public/data/articles.json out/data/articles.json"),
                        build.index("actions/upload-pages-artifact@v3"))
        self.assertIn("name: candidate-ledger-production", archive)
        self.assertIn("deployment: false", archive)
        self.assertIn("needs: build", archive)
        self.assertIn("ref: ${{ github.sha }}", archive)
        self.assertIn("fetch-depth: 0", archive)
        self.assertIn("needs: [build, archive-candidate-ledger]", deploy)
        self.assertNotIn("VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL", build)
        self.assertNotIn("VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL", deploy)
        self.assertIn("steps.publication_acceptance.outputs.verified == 'true'", deploy)
        self.assertLess(deploy.index(VERIFY), deploy.index("Continue to Research Agent"))

    def test_terminal_archive_emits_only_verified_commit_metadata(self):
        result = self.run_step("pages", ARCHIVE,
                               VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL="PRIVATE-DSN-MARKER",
                               VCIQ_CANDIDATE_ARCHIVE_CA_PEM="PRIVATE-CA-MARKER")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = Path(self.env["GITHUB_OUTPUT"]).read_text()
        self.assertEqual(output, "source_sha=" + COMMIT + "\nsnapshot_sha256="
                         + "d" * 64 + "\narticle_count=2\n")
        for secret in ("PRIVATE-DSN-MARKER", "PRIVATE-CA-MARKER"):
            self.assertNotIn(secret, result.stdout + result.stderr + self.trace_path.read_text())
        self.assertEqual(self.trace(), [])

    def test_terminal_archive_failure_or_wrong_receipt_produces_no_outputs(self):
        for fields in ({"TEST_ARCHIVE_FAILURE": "1"}, {"TEST_RECEIPT_MISMATCH": "1"},
                       {"VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL": ""}):
            with self.subTest(fields=fields):
                values = {"VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL": "PRIVATE-DSN-MARKER",
                          "VCIQ_CANDIDATE_ARCHIVE_CA_PEM": "PRIVATE-CA-MARKER", **fields}
                result = self.run_step("pages", ARCHIVE, **values)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(Path(self.env["GITHUB_OUTPUT"]).exists())
                self.assertEqual(self.trace(), [])

    def test_public_verification_retries_then_succeeds_with_fixed_expectations(self):
        result = self.run_step("pages", VERIFY, TEST_VERIFY_FAILURES="2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.trace("python")), 3)
        self.assertEqual(len(self.trace("sleep")), 2)
        self.assertIn("verified=true", Path(self.env["GITHUB_OUTPUT"]).read_text())
        reports = list(self.runner_temp.rglob("publication-*.json"))
        self.assertEqual(len(reports), 3)
        self.assertTrue(all(path.stat().st_mode & 0o777 == 0o600 for path in reports))

    def test_public_verification_exhaustion_does_not_mark_success(self):
        result = self.run_step("pages", VERIFY, TEST_VERIFY_FAILURES="99")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.trace("python")), 6)
        self.assertEqual(len(self.trace("sleep")), 5)
        self.assertFalse(Path(self.env["GITHUB_OUTPUT"]).exists())


if __name__ == "__main__":
    unittest.main()
