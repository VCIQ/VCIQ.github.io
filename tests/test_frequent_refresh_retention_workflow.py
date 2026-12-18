"""Execute workflow shell boundaries with isolated git/storage stand-ins."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/frequent-intelligence-refresh.yml"
SETUP = "Prepare the private rolling-retention archive"
PASSIVE_SETUP = "Prepare the temporary frequent candidate audit"
REQUIRE = "Validate required candidate ledger mode"
COMMIT = "Commit the checked intelligence snapshot"
HANDOFF = "Reconcile derived entity state before publication"
CRAWL = "Crawl news, tracking, innovation listing watchlist, STAR VC watchlist, professional media, X and WeChat sources"
BASELINE_BLOB = "f" * 40


def step_script(name: str) -> str:
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = lines.index("      - name: " + name)
    run = next(i for i in range(start + 1, len(lines)) if lines[i] == "        run: |")
    end = run + 1
    while end < len(lines) and (not lines[end] or lines[end].startswith("          ")):
        end += 1
    return textwrap.dedent("\n".join(lines[run + 1:end])) + "\n"


STAND_IN = r'''
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

program = Path(sys.argv[0]).name
args = sys.argv[1:]
state_path = Path(os.environ["TEST_STATE"])
state = json.loads(state_path.read_text()) if state_path.exists() else {"sha": "0" * 40, "fetches": 0, "pushes": 0}
with Path(os.environ["TEST_TRACE"]).open("a") as trace:
    trace.write(json.dumps({"program": program, "args": args, "sha": state["sha"], "fetches": state["fetches"]}) + "\n")

def save():
    state_path.write_text(json.dumps(state))

def value(flag):
    return args[args.index(flag) + 1]

if program == "git":
    command = args[0]
    if command in {"fetch", "pull"}:
        state["fetches"] += 1
        save()
    elif command == "rev-parse":
        if args[1] == "HEAD":
            print(state["sha"])
        elif args[1].startswith("origin/main:"):
            drift = int(os.environ.get("TEST_REMOTE_DRIFT_AT", "999"))
            print("e" * 40 if state["fetches"] >= drift else "f" * 40)
        else:
            print("f" * 40)
    elif command == "diff":
        if args[1] == "--quiet" and "--" in args:
            assert args[-2:] == ["public/data/articles.json", "public/data/prelisting_independent_index.json"]
            drift = int(os.environ.get("TEST_INDEX_DRIFT_AT", "999"))
            sys.exit(1 if state["fetches"] >= drift else 0)
        sys.exit(0 if os.environ.get("TEST_NO_CHANGES") == "1" else 1)
    elif command == "commit":
        state["sha"] = ("abcdef"[state["fetches"] - 1] if "--amend" in args else "1") * 40
        save()
    elif command == "show":
        print("{}")
    elif command == "push":
        state["pushes"] += 1
        save()
        sys.exit(1 if state["pushes"] <= int(os.environ.get("TEST_PUSH_FAILURES", "0")) else 0)
    sys.exit(0)

if args[0] in {"-", "-c"}:
    os.execv(sys.executable, [sys.executable, *args])
if args[0] == "tools/semantic_data_diff.py":
    print(json.dumps({"changed": True}))
elif args[:2] == ["-m", "tools.full_refresh_candidate_audit"]:
    assert os.environ.get("VCIQ_PASSIVE_AUDIT_SCOPE") == "frequent-news"
    if args[2] == "summary":
        Path("public/data/prelisting_collection_summary.json").write_text(json.dumps({"snapshot": state["sha"], "passive": True}) + "\n")
    else:
        assert args[2] == "init"
elif args[:2] == ["-m", "tools.prelisting_collection_report"]:
    if os.environ.get("TEST_FAILURE") == "summary":
        sys.exit(1)
    Path(value("--public-output")).write_text(json.dumps({"snapshot": state["sha"]}) + "\n")
elif args[:2] == ["-m", "tools.finalize_candidate_ledger"]:
    if os.environ.get("TEST_FAILURE") == "finalize":
        sys.exit(1)
    assert value("--commit") == state["sha"], "Binding must follow the last amend"
    ledger = Path(value("--output"))
    data = json.dumps({"publicationBinding": {"state": "prepared", "commitSha": state["sha"]}}).encode()
    if ledger.exists():
        assert ledger.read_bytes() == data, "Commit-keyed output must be immutable"
    else:
        ledger.write_bytes(data)
        ledger.chmod(0o600)
    print(json.dumps({"state": "prepared", "commitSha": state["sha"], "snapshotBytesSha256": "c" * 64, "ledgerBytesSha256": hashlib.sha256(data).hexdigest()}))
elif args[:2] == ["-m", "tools.audit_private_archive_coverage"]:
    assert "--require-complete" in args, "Publication must require exact parser coverage"
    data = json.loads(Path(value("--ledger")).read_bytes())
    assert data["publicationBinding"]["commitSha"] == state["sha"]
    complete = (os.environ.get("TEST_FAILURE") != "coverage"
                and state["fetches"] < int(os.environ.get("TEST_COVERAGE_FAIL_AT", "999")))
    print(json.dumps({"kind": "private-archive-parser-coverage-audit",
                      "exactParserCoverageComplete": complete,
                      "archiveModified": False, "publicationVerified": False}))
    sys.exit(0 if complete else 1)
elif args[:2] == ["-m", "tools.upload_private_candidate_ledger"]:
    assert os.environ.get("VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL"), "Missing archive credentials"
    ca = Path(os.environ["VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT"])
    assert stat.S_IMODE(ca.stat().st_mode) == 0o600, "CA must be private"
    phase = "preflight" if "--check-connection" in args else "upload"
    if os.environ.get("TEST_FAILURE") == phase:
        sys.exit(1)
    receipt = {"verified": True}
    if phase == "upload":
        ledger = Path(value("--ledger"))
        data = ledger.read_bytes()
        assert json.loads(data)["publicationBinding"]["commitSha"] == state["sha"]
        receipt.update({"rawSha256": hashlib.sha256(data).hexdigest(), "publicationBinding": {"commitSha": state["sha"]}, "remoteReadbackVerified": True, "exactBytesVerified": True})
        restore_dir = Path(value("--restore-dir"))
        assert stat.S_IMODE(restore_dir.stat().st_mode) == 0o700
        restored = restore_dir / "restored.json"
        restored.write_bytes(data)
        restored.chmod(0o600)
        output = Path(value("--receipt"))
        output.write_text(json.dumps(receipt))
        output.chmod(0o600)
    print(json.dumps(receipt))
'''


class FrequentRefreshRetentionWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository = self.root / "checkout"
        (self.repository / "public/data").mkdir(parents=True)
        self.runner_temp = self.root / "runner-temp"
        self.runner_temp.mkdir(mode=0o700)
        self.private = self.runner_temp / "private"
        self.private.mkdir(mode=0o700)
        for name in ("archive", "commits"):
            (self.private / name).mkdir(mode=0o700)
        self.raw = self.private / "raw-crawler-ledger.json"
        self.raw.write_text('{"privateCandidate": "never-log-candidate"}\n')
        self.raw.chmod(0o600)
        self.ca = self.private / "archive-ca.pem"
        self.ca.write_text("SYNTHETIC-CA-CONTENT")
        self.ca.chmod(0o600)
        self.binary = self.root / "bin"
        self.binary.mkdir()
        for name in ("git", "python", "gh"):
            executable = self.binary / name
            executable.write_text("#!" + sys.executable + "\n" + textwrap.dedent(STAND_IN))
            executable.chmod(0o700)
        self.trace_path = self.root / "trace.jsonl"
        self.github_env = self.root / "github-env"
        self.github_env.touch()
        self.github_output = self.root / "github-output"
        self.github_output.touch()
        self.environment = {key: value for key, value in os.environ.items() if not key.startswith("VCIQ_")}
        self.environment.update({
            "PATH": str(self.binary) + os.pathsep + os.environ.get("PATH", ""),
            "TEST_TRACE": str(self.trace_path),
            "TEST_STATE": str(self.root / "git-state.json"),
            "RUNNER_TEMP": str(self.runner_temp),
            "GITHUB_WORKSPACE": str(self.repository),
            "GITHUB_ENV": str(self.github_env),
            "GITHUB_OUTPUT": str(self.github_output),
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_RUN_ID": "100",
            "GITHUB_RUN_ATTEMPT": "1",
            "VCIQ_ROLLING_RETENTION_ENABLED": "true",
            "VCIQ_CANDIDATE_PRIVATE_ROOT": str(self.private),
            "VCIQ_CANDIDATE_LEDGER": str(self.raw),
            "VCIQ_CANDIDATE_BASELINE_BLOB": BASELINE_BLOB,
            "VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL": "synthetic-database-secret",
            "VCIQ_CANDIDATE_ARCHIVE_CA_PEM": "SYNTHETIC-CA-CONTENT",
            "VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT": str(self.ca),
            "CANDIDATE_LEDGER_SHA256": "",
            "REQUIRE_CANDIDATE_LEDGER": "false",
        })

    def run_step(self, name: str, **overrides: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", "-c", step_script(name)], cwd=self.repository,
            env={**self.environment, **overrides}, text=True, capture_output=True, timeout=20,
        )

    def trace(self) -> list[dict]:
        return [json.loads(line) for line in self.trace_path.read_text().splitlines()] if self.trace_path.exists() else []

    def calls(self, program: str, prefix: list[str]) -> list[dict]:
        return [item for item in self.trace() if item["program"] == program and item["args"][:len(prefix)] == prefix]

    def test_changed_step_scripts_have_valid_bash_syntax(self) -> None:
        for name in (REQUIRE, SETUP, PASSIVE_SETUP, CRAWL, COMMIT, HANDOFF):
            with self.subTest(step=name):
                result = subprocess.run(["bash", "-n"], input=step_script(name), text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_required_recrawl_cannot_downgrade_or_run_off_main(self) -> None:
        text = WORKFLOW.read_text()
        self.assertIn("require_candidate_ledger:", text)
        self.assertLess(text.index("name: " + REQUIRE), text.index("uses: actions/checkout@v4"))
        for enabled in ("false", "true"):
            for ref in ("refs/heads/main", "refs/heads/feature"):
                with self.subTest(enabled=enabled, ref=ref):
                    result = self.run_step(REQUIRE, REQUIRE_CANDIDATE_LEDGER="true",
                                           VCIQ_ROLLING_RETENTION_ENABLED=enabled, GITHUB_REF=ref)
                    self.assertEqual(result.returncode == 0, enabled == "true" and ref == "refs/heads/main")
                    self.assertEqual(self.trace(), [])
        result = self.run_step(REQUIRE, REQUIRE_CANDIDATE_LEDGER="false",
                               VCIQ_ROLLING_RETENTION_ENABLED="false")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_required_requests_always_reach_a_job_instead_of_silent_skip(self) -> None:
        text = WORKFLOW.read_text()
        for enabled in ("", "false", "true"):
            for ref in ("refs/heads/main", "refs/heads/feature"):
                values = {"vars.VCIQ_ROLLING_RETENTION_ENABLED": enabled,
                          "inputs.require_candidate_ledger": True, "github.ref": ref}
                selected = []
                for job in ("crawl", "crawl-with-retention"):
                    job_text = text.split("  " + job + ":\n", 1)[1]
                    expression = re.search(r"^    if: (.+)$", job_text, re.M).group(1)
                    for key, value in values.items():
                        expression = expression.replace(key, repr(value))
                    expression = re.sub(r"\btrue\b(?=\s*&&|\s*\))", "True", expression)
                    expression = expression.replace("&&", " and ").replace("||", " or ")
                    if eval(expression, {"__builtins__": {}}, {}):
                        selected.append(job)
                with self.subTest(enabled=enabled, ref=ref):
                    self.assertEqual(selected, ["crawl-with-retention"] if enabled == "true" and ref == "refs/heads/main" else ["crawl"])

    def test_crawler_flag_is_exclusive_to_the_enabled_path(self) -> None:
        for enabled in ("false", "true"):
            with self.subTest(enabled=enabled):
                result = self.run_step(CRAWL, VCIQ_ROLLING_RETENTION_ENABLED=enabled)
                self.assertEqual(result.returncode, 0, result.stderr)
                args = self.trace()[-1]["args"]
                self.assertEqual("--rolling-retention" in args, enabled == "true")
                self.assertEqual("--preserve-source-history" in args, enabled == "false")

    def test_setup_requires_both_secrets_and_main_before_using_storage(self) -> None:
        for overrides in (
            {"VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL": ""},
            {"VCIQ_CANDIDATE_ARCHIVE_CA_PEM": ""},
            {"GITHUB_REF": "refs/heads/untrusted"},
        ):
            with self.subTest(overrides=overrides):
                result = self.run_step(SETUP, **overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.trace(), [])
                self.assertEqual(self.github_env.read_text(), "")

    def test_setup_uses_private_files_and_exports_no_secret_values(self) -> None:
        result = self.run_step(SETUP)
        self.assertEqual(result.returncode, 0, result.stderr)
        exported = dict(line.split("=", 1) for line in self.github_env.read_text().splitlines())
        private = Path(exported["VCIQ_CANDIDATE_PRIVATE_ROOT"])
        self.assertFalse(private.is_relative_to(self.repository))
        self.assertEqual(stat.S_IMODE(private.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(Path(exported["VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT"]).stat().st_mode), 0o600)
        self.assertEqual(exported["VCIQ_CANDIDATE_BASELINE_BLOB"], BASELINE_BLOB)
        self.assertEqual(len(self.calls("python", ["-m", "tools.upload_private_candidate_ledger", "--check-connection"])), 1)
        for secret in ("synthetic-database-secret", "SYNTHETIC-CA-CONTENT"):
            self.assertNotIn(secret, self.github_env.read_text() + result.stdout + result.stderr)

    def test_preflight_failure_does_not_export_an_enabled_ledger(self) -> None:
        result = self.run_step(SETUP, TEST_FAILURE="preflight")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.github_env.read_text(), "")

    def test_legacy_commit_never_calls_ledger_or_storage_tools(self) -> None:
        result = self.run_step(COMMIT, VCIQ_ROLLING_RETENTION_ENABLED="false", VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL="")
        self.assertEqual(result.returncode, 0, result.stderr)
        module_calls = self.calls("python", ["-m"])
        self.assertEqual(len(module_calls), 2)
        for call in module_calls:
            self.assertEqual(call["args"][1], "tools.prelisting_collection_report")
            self.assertNotIn("--raw-ledger", call["args"])
        self.assertEqual(len(self.calls("git", ["pull", "--rebase"])), 1)
        self.assertEqual(list((self.private / "commits").iterdir()), [])
        self.assertIn("changed=true", self.github_output.read_text())

    def test_frequent_passive_setup_exports_only_temporary_scope(self) -> None:
        result = self.run_step(PASSIVE_SETUP, VCIQ_ROLLING_RETENTION_ENABLED="false",
                               VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL="")
        self.assertEqual(result.returncode, 0, result.stderr)
        exported = dict(line.split("=", 1) for line in self.github_env.read_text().splitlines())
        self.assertEqual(exported["VCIQ_PASSIVE_AUDIT_SCOPE"], "frequent-news")
        self.assertEqual(exported["VCIQ_FREQUENT_AUDIT_BASELINE_BLOB"], BASELINE_BLOB)
        self.assertTrue(Path(exported["VCIQ_FULL_AUDIT_DIR"]).is_relative_to(self.runner_temp))
        self.assertEqual(set(exported), {"VCIQ_PASSIVE_AUDIT_SCOPE", "VCIQ_FREQUENT_AUDIT_BASELINE_BLOB",
                                         "VCIQ_FULL_AUDIT_DIR"})
        self.assertEqual(len(self.calls("python", ["-m", "tools.full_refresh_candidate_audit", "init"])), 1)
        self.assertFalse(self.calls("python", ["-m", "tools.upload_private_candidate_ledger"]))

    def test_frequent_passive_summary_does_not_grant_storage(self) -> None:
        result = self.run_step(COMMIT, VCIQ_ROLLING_RETENTION_ENABLED="false",
            VCIQ_PASSIVE_AUDIT_SCOPE="frequent-news", VCIQ_FULL_AUDIT_DIR=str(self.private),
            VCIQ_FREQUENT_AUDIT_BASELINE_BLOB=BASELINE_BLOB, VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.calls("python", ["-m", "tools.full_refresh_candidate_audit", "summary"])), 2)
        self.assertFalse(self.calls("python", ["-m", "tools.finalize_candidate_ledger"]))
        self.assertFalse(self.calls("python", ["-m", "tools.upload_private_candidate_ledger"]))

    def test_frequent_passive_drift_omits_old_evidence_but_preserves_legacy_push(self) -> None:
        result = self.run_step(COMMIT, VCIQ_ROLLING_RETENTION_ENABLED="false",
            VCIQ_PASSIVE_AUDIT_SCOPE="frequent-news", VCIQ_FULL_AUDIT_DIR=str(self.private),
            VCIQ_FREQUENT_AUDIT_BASELINE_BLOB=BASELINE_BLOB, TEST_REMOTE_DRIFT_AT="1",
            VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.calls("python", ["-m", "tools.full_refresh_candidate_audit", "summary"])), 1)
        reports = self.calls("python", ["-m", "tools.prelisting_collection_report"])
        self.assertEqual(len(reports), 1)
        self.assertNotIn("--raw-ledger", reports[0]["args"])
        self.assertEqual(len(self.calls("git", ["push"])), 1)
        self.assertIn("omit current-run frequent audit", result.stdout)
        self.assertFalse(self.calls("python", ["-m", "tools.upload_private_candidate_ledger"]))

    def test_every_retry_binds_the_last_amend_and_restores_before_push(self) -> None:
        raw_before = self.raw.read_bytes()
        result = self.run_step(COMMIT, TEST_PUSH_FAILURES="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        trace = self.trace()
        finalizations = self.calls("python", ["-m", "tools.finalize_candidate_ledger"])
        coverage = self.calls("python", ["-m", "tools.audit_private_archive_coverage"])
        uploads = self.calls("python", ["-m", "tools.upload_private_candidate_ledger"])
        pushes = self.calls("git", ["push"])
        summaries = self.calls("python", ["-m", "tools.prelisting_collection_report"])
        self.assertEqual(len(summaries), 3)
        for call in summaries:
            self.assertIn("--raw-ledger", call["args"])
            self.assertIn(str(self.raw), call["args"])
        for index, finalized in enumerate(finalizations):
            self.assertLess(trace.index(summaries[index + 1]), trace.index(finalized))
        self.assertEqual(len(finalizations), 2)
        self.assertEqual(len(coverage), 2)
        self.assertEqual(len(uploads), 2)
        self.assertEqual(len(pushes), 2)
        for index, sha in enumerate(("a" * 40, "b" * 40)):
            with self.subTest(commit=sha):
                finalized = finalizations[index]
                self.assertEqual(finalized["sha"], sha)
                self.assertIn(str(self.private / "commits" / sha / "final-bound-ledger.json"), finalized["args"])
                self.assertEqual(coverage[index]["sha"], sha)
                self.assertIn("--require-complete", coverage[index]["args"])
                self.assertIn(str(self.private / "commits" / sha / "final-bound-ledger.json"), coverage[index]["args"])
                self.assertLess(trace.index(finalized), trace.index(coverage[index]))
                self.assertLess(trace.index(coverage[index]), trace.index(uploads[index]))
                self.assertLess(trace.index(uploads[index]), trace.index(pushes[index]))
                bound = json.loads((self.private / "commits" / sha / "final-bound-ledger.json").read_text())
                self.assertEqual(bound["publicationBinding"]["state"], "prepared")
                report_path = self.private / "commits" / sha / f"attempt-{index + 1}" / "parser-coverage.json"
                self.assertTrue(json.loads(report_path.read_text())["exactParserCoverageComplete"])
                self.assertEqual(stat.S_IMODE(report_path.stat().st_mode), 0o600)
        receipts = list((self.private / "commits").glob("*/attempt-*/push-receipt.json"))
        self.assertEqual(len(receipts), 1)
        receipt = json.loads(receipts[0].read_text())
        self.assertEqual(receipt["commitSha"], "b" * 40)
        self.assertTrue(receipt["repositoryPushVerified"])
        self.assertFalse(receipt["deploymentVerified"])
        outputs = dict(line.split("=", 1) for line in self.github_output.read_text().splitlines())
        self.assertEqual(outputs["candidate_ledger_sha256"], receipt["ledgerBytesSha256"])
        self.assertEqual(stat.S_IMODE(receipts[0].stat().st_mode), 0o600)
        self.assertEqual(self.raw.read_bytes(), raw_before)
        self.assertNotIn("never-log-candidate", result.stdout + result.stderr)
        self.assertEqual(self.calls("git", ["pull"]), [])
        self.assertIn("changed=true", self.github_output.read_text())

    def test_index_only_drift_blocks_opted_in_legacy_before_rebase_or_push(self) -> None:
        result = self.run_step(COMMIT, VCIQ_ROLLING_RETENTION_ENABLED="false",
                               VCIQ_PRELISTING_INDEX_PUBLISH="true", TEST_INDEX_DRIFT_AT="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("independent index baseline changed", result.stdout)
        self.assertEqual(self.calls("git", ["rebase"]), [])
        self.assertEqual(self.calls("git", ["push"]), [])
        self.assertEqual(self.calls("gh", ["workflow"]), [])
        guard = self.calls("git", ["diff", "--quiet"])
        self.assertEqual(len(guard), 1)
        self.assertEqual(guard[0]["args"][2:4], ["0" * 40, "f" * 40])

    def test_index_only_drift_after_rejected_push_stops_rolling_retry(self) -> None:
        result = self.run_step(COMMIT, VCIQ_PRELISTING_INDEX_PUBLISH="true",
                               TEST_PUSH_FAILURES="1", TEST_INDEX_DRIFT_AT="2")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("independent index baseline changed", result.stdout)
        self.assertEqual(len(self.calls("git", ["push"])), 1)
        self.assertEqual(len(self.calls("git", ["rebase"])), 1)
        self.assertEqual(len(self.calls("git", ["fetch"])), 2)
        self.assertEqual(self.calls("git", ["pull"]), [])
        self.assertEqual(len(self.calls("python", ["-m", "tools.finalize_candidate_ledger"])), 1)
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])
        self.assertNotIn("changed=true", self.github_output.read_text())

    def test_index_enabled_unchanged_baselines_rebase_checked_ref(self) -> None:
        result = self.run_step(COMMIT, VCIQ_ROLLING_RETENTION_ENABLED="false",
                               VCIQ_PRELISTING_INDEX_PUBLISH="true")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.calls("git", ["push"])), 1)
        self.assertEqual(self.calls("git", ["pull"]), [])
        self.assertEqual(self.calls("git", ["rebase"])[0]["args"], ["rebase", "-X", "theirs", "f" * 40])
        self.assertIn("changed=true", self.github_output.read_text())

    def test_summary_failure_prevents_commit_binding_and_push(self) -> None:
        result = self.run_step(COMMIT, TEST_FAILURE="summary")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls("git", ["commit"]), [])
        self.assertEqual(self.calls("python", ["-m", "tools.finalize_candidate_ledger"]), [])
        self.assertEqual(self.calls("git", ["push"]), [])

    def test_binding_or_upload_failure_prevents_push(self) -> None:
        for failure in ("finalize", "upload"):
            with self.subTest(failure=failure):
                # Each subtest gets its own immutable commit receipt directory.
                private = self.private / failure
                private.mkdir(mode=0o700)
                (private / "archive").mkdir(mode=0o700)
                (private / "commits").mkdir(mode=0o700)
                result = self.run_step(COMMIT, TEST_FAILURE=failure, VCIQ_CANDIDATE_PRIVATE_ROOT=str(private))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.calls("git", ["push"]), [])
                self.assertEqual(list(private.glob("commits/*/attempt-*/push-receipt.json")), [])
                self.assertNotIn("changed=true", self.github_output.read_text())

    def test_incomplete_coverage_prevents_upload_and_push(self) -> None:
        result = self.run_step(COMMIT, TEST_FAILURE="coverage")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.calls("python", ["-m", "tools.finalize_candidate_ledger"])), 1)
        self.assertEqual(len(self.calls("python", ["-m", "tools.audit_private_archive_coverage"])), 1)
        self.assertEqual(self.calls("python", ["-m", "tools.upload_private_candidate_ledger"]), [])
        self.assertEqual(self.calls("git", ["push"]), [])
        reports = list(self.private.glob("commits/*/attempt-*/parser-coverage.json"))
        self.assertEqual(len(reports), 1)
        self.assertFalse(json.loads(reports[0].read_text())["exactParserCoverageComplete"])
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])
        self.assertNotIn("changed=true", self.github_output.read_text())

    def test_incomplete_retry_coverage_stops_before_the_second_upload_or_push(self) -> None:
        result = self.run_step(COMMIT, TEST_PUSH_FAILURES="1", TEST_COVERAGE_FAIL_AT="2")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.calls("python", ["-m", "tools.finalize_candidate_ledger"])), 2)
        self.assertEqual(len(self.calls("python", ["-m", "tools.audit_private_archive_coverage"])), 2)
        self.assertEqual(len(self.calls("python", ["-m", "tools.upload_private_candidate_ledger"])), 1)
        self.assertEqual(len(self.calls("git", ["push"])), 1)
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])
        self.assertNotIn("changed=true", self.github_output.read_text())

    def test_missing_credentials_prevent_push_even_if_setup_is_bypassed(self) -> None:
        result = self.run_step(COMMIT, VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls("git", ["push"]), [])

    def test_remote_article_drift_aborts_before_rebase_or_binding(self) -> None:
        result = self.run_step(COMMIT, TEST_REMOTE_DRIFT_AT="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls("git", ["rebase"]), [])
        self.assertEqual(self.calls("python", ["-m", "tools.finalize_candidate_ledger"]), [])
        self.assertEqual(self.calls("git", ["push"]), [])

    def test_article_drift_after_a_rejected_push_stops_the_next_attempt(self) -> None:
        result = self.run_step(COMMIT, TEST_PUSH_FAILURES="1", TEST_REMOTE_DRIFT_AT="2")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.calls("git", ["fetch"])), 2)
        self.assertEqual(len(self.calls("git", ["rebase"])), 1)
        self.assertEqual(len(self.calls("git", ["push"])), 1)
        self.assertEqual(len(self.calls("python", ["-m", "tools.finalize_candidate_ledger"])), 1)
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])

    def test_exhausted_push_retries_never_create_publication_evidence(self) -> None:
        result = self.run_step(COMMIT, TEST_PUSH_FAILURES="3")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.calls("git", ["push"])), 3)
        self.assertEqual(len(self.calls("python", ["-m", "tools.finalize_candidate_ledger"])), 3)
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])
        self.assertNotIn("changed=true", self.github_output.read_text())
        self.assertNotIn("candidate_ledger_sha256=", self.github_output.read_text())

    def test_no_change_crawl_archives_prepared_audit_without_a_push_receipt(self) -> None:
        result = self.run_step(COMMIT, TEST_NO_CHANGES="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.calls("python", ["-m", "tools.finalize_candidate_ledger"])), 1)
        self.assertEqual(len(self.calls("python", ["-m", "tools.upload_private_candidate_ledger"])), 1)
        self.assertEqual(self.calls("git", ["push"]), [])
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])
        self.assertIn("changed=false", self.github_output.read_text())
        self.assertNotIn("candidate_ledger_sha256=", self.github_output.read_text())

    def test_rolling_handoff_requires_a_lowercase_digest(self) -> None:
        for digest in ("", "a" * 63, "A" * 64, "a" * 64 + "\nextra"):
            with self.subTest(digest=digest):
                result = self.run_step(HANDOFF, CANDIDATE_LEDGER_SHA256=digest)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.calls("gh", ["workflow"]), [])

    def test_handoff_only_passes_the_digest_on_the_rolling_path(self) -> None:
        digest = "a" * 64
        for enabled in ("false", "true"):
            with self.subTest(enabled=enabled):
                result = self.run_step(HANDOFF, VCIQ_ROLLING_RETENTION_ENABLED=enabled, CANDIDATE_LEDGER_SHA256=digest)
                self.assertEqual(result.returncode, 0, result.stderr)
                args = self.calls("gh", ["workflow"])[-1]["args"]
                self.assertEqual("candidate_ledger_sha256=" + digest in args, enabled == "true")
                self.assertIn("publish_after_reconciliation=true", args)


REAL_PYTHON_ADAPTER = r'''
import hashlib
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
if args[0] in {"-", "-c"}:
    os.execv(sys.executable, [sys.executable, *args])
sys.path.insert(0, os.environ["TEST_PROJECT_ROOT"])

def value(flag):
    return args[args.index(flag) + 1]

def event(kind, **fields):
    with Path(os.environ["TEST_REAL_TRACE"]).open("a") as handle:
        handle.write(json.dumps({"kind": kind, **fields}) + "\n")

class LocalCloud:
    def preflight(self):
        event("cloud-preflight")

    def insert(self, payload):
        target = Path(os.environ["TEST_CLOUD_DIR"]) / (payload["raw_sha256"] + ".json")
        if target.exists():
            assert json.loads(target.read_bytes()) == payload
        else:
            with target.open("x") as handle:
                json.dump(payload, handle)
        event("cloud-insert", digest=payload["raw_sha256"])

    def read(self, digest):
        # Read from disk separately; never return the INSERT input as evidence.
        payload = json.loads((Path(os.environ["TEST_CLOUD_DIR"]) / (digest + ".json")).read_bytes())
        event("cloud-read", digest=digest)
        return payload

if args[:2] == ["-m", "tools.prelisting_collection_report"]:
    # Exercise actual staging/rebase of the derived output; report semantics
    # and raw-ledger validation have independent real fixtures.
    data = Path("public/data/articles.json").read_bytes()
    Path(value("--public-output")).write_text(json.dumps({
        "snapshotArticlesSha256": hashlib.sha256(data).hexdigest(),
        "evidence": {"currentRunKind": "runtime-final-snapshot", "publicationVerified": False},
    }) + "\n")
    event("summary-reconciled", snapshot=hashlib.sha256(data).hexdigest())
elif args[:2] == ["-m", "tools.finalize_candidate_ledger"]:
    from tools.finalize_candidate_ledger import finalize_ledger
    result = finalize_ledger(
        Path(value("--ledger")), Path(value("--snapshot")), value("--commit"),
        Path(value("--output")), Path(value("--archive-dir")), repository_root=Path.cwd(),
    )
    event("finalized", commit=result["commitSha"], digest=result["ledgerBytesSha256"])
    print(json.dumps(result))
elif args[:2] == ["-m", "tools.audit_private_archive_coverage"]:
    from tools.audit_private_archive_coverage import main
    assert "--require-complete" in args
    status = main(args[2:])
    data = Path(value("--ledger")).read_bytes()
    event("coverage-audited", commit=json.loads(data)["publicationBinding"]["commitSha"],
          digest=hashlib.sha256(data).hexdigest(), passed=status == 0)
    raise SystemExit(status)
elif args[:2] == ["-m", "tools.upload_private_candidate_ledger"]:
    from tools.upload_private_candidate_ledger import upload_ledger
    result = upload_ledger(Path(value("--ledger")), Path(value("--restore-dir")),
                           Path(value("--receipt")), client=LocalCloud())
    event("uploaded", commit=result["publicationBinding"]["commitSha"], digest=result["rawSha256"])
    print(json.dumps(result))
elif args[0] == "tools/semantic_data_diff.py":
    print(json.dumps({"changed": True}))
elif args[0] == "tools/update_source_health.py":
    target = Path("public/data/source_health.json")
    payload = json.loads(target.read_bytes())
    if "local-crawl" not in payload["history"]:
        payload["history"].append("local-crawl")
    target.write_text(json.dumps(payload) + "\n")
'''


REAL_ADVANCE_HOOK = r'''
import json
import os
import subprocess
from pathlib import Path

root = Path(os.environ["TEST_REAL_ROOT"])
if Path.cwd().resolve() == Path(os.environ["TEST_WORKER"]).resolve():
    commit = subprocess.check_output([os.environ["TEST_REAL_GIT"], "rev-parse", "HEAD"],
                                     text=True).strip()
    with Path(os.environ["TEST_REAL_TRACE"]).open("a") as handle:
        handle.write(json.dumps({"kind": "push-attempt", "commit": commit}) + "\n")
marker = root / "advance.json"
if marker.exists():
    raise SystemExit(0)
marker.write_text("{}")
competitor = Path(os.environ["TEST_COMPETITOR"])
mode = os.environ["TEST_ADVANCE_MODE"]
if mode == "articles":
    target = competitor / "public/data/articles.json"
    payload = json.loads(target.read_bytes())
    remote = {"id": "remote-only", "sourceId": "fixture", "title": "Remote-only article",
              "publishedAt": "2026-12-03", "source": {"url": "https://publisher.example/remote"}}
    payload["articles"].append(remote)
    payload["articleCount"] = len(payload["articles"])
else:
    target = competitor / "public/data/source_health.json"
    payload = json.loads(target.read_bytes())
    payload["history"].append("concurrent")
target.write_text(json.dumps(payload, indent=2) + "\n")
# Hooks inherit Git's repository variables; clear them for the second worktree.
environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

def git(*args):
    return subprocess.check_output([os.environ["TEST_REAL_GIT"], "-C", str(competitor), *args],
                                   env=environment, stderr=subprocess.STDOUT, text=True).strip()

git("add", str(target.relative_to(competitor)))
git("commit", "-m", "concurrent " + mode)
commit = git("rev-parse", "HEAD")
git("push", "origin", "HEAD:main")
marker.write_text(json.dumps({"commit": commit, "mode": mode}))
'''


class RealGitFrequentRefreshRetryTests(unittest.TestCase):
    """Real fetch/rebase/rejected pushes; real ledger binding and archive codec."""
    def setUp(self) -> None:
        from unittest.mock import patch
        from tools import article_candidate_ledger as audit

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.real_git = shutil.which("git")
        self.assertIsNotNone(self.real_git)
        self.origin = self.root / "origin.git"
        self.worker = self.root / "worker"
        self.competitor = self.root / "competitor"
        self.git("init", "--bare", "--initial-branch=main", str(self.origin))
        self.git("init", "--initial-branch=main", str(self.worker))
        self.git("config", "user.name", "Retry Fixture", cwd=self.worker)
        self.git("config", "user.email", "retry@example.invalid", cwd=self.worker)
        self.git("remote", "add", "origin", str(self.origin), cwd=self.worker)
        self.articles = [
            {"id": name, "sourceId": "fixture", "title": "Article " + name,
             "publishedAt": "2026-12-03", "source": {"url": "https://publisher.example/" + name}}
            for name in ("baseline", "local-new")
        ]
        self.snapshot = self.worker / "public/data/articles.json"
        self.snapshot.parent.mkdir(parents=True)
        (self.worker / "config").mkdir()
        self.snapshot.write_text(json.dumps({"articleCount": 1, "articles": self.articles[:1]}, indent=2) + "\n")
        self.health = self.worker / "public/data/source_health.json"
        self.health.write_text(json.dumps({"history": ["baseline"]}) + "\n")
        for name in ("data_lineage", "pipeline_health"):
            (self.worker / "public/data" / (name + ".json")).write_text("{}\n")
        (self.worker / "config/innovation_listing_candidate_review_queue.json").write_text("{}\n")
        self.git("add", ".", cwd=self.worker)
        self.git("commit", "-m", "baseline", cwd=self.worker)
        self.git("push", "-u", "origin", "main", cwd=self.worker)
        self.git("worktree", "add", "--detach", str(self.competitor), "HEAD", cwd=self.worker)
        self.baseline_blob = self.git("rev-parse", "HEAD:public/data/articles.json", cwd=self.worker)
        self.snapshot.write_text(json.dumps({"articleCount": 2, "articles": self.articles}, indent=2) + "\n")
        self.health.write_text(json.dumps({"history": ["baseline", "local-crawl"]}) + "\n")

        self.private = self.root / "private"
        self.private.mkdir(mode=0o700)
        for name in ("archive", "commits", "cloud"):
            (self.private / name).mkdir(mode=0o700)
        self.raw = self.private / "raw-crawler-ledger.json"
        ledger = audit.CandidateLedger("2026-12-03T00:00:00+00:00")
        ledger.add(self.articles[:1], "baseline")
        ledger.add(self.articles[1:], "crawl-accepted")
        article = self.articles[1]
        ledger.raw(article["sourceId"], 1, article["title"], article["source"]["url"], "parser-accepted", article)
        with patch.dict(os.environ, {"VCIQ_CANDIDATE_LEDGER": str(self.raw)}):
            ledger.finish(self.articles, "crawler-snapshot-written")
        self.raw_before = self.raw.read_bytes()
        self.ca = self.private / "ca.pem"
        self.ca.write_text("fixture CA; no database connection is attempted")
        self.ca.chmod(0o600)
        self.trace = self.private / "trace.jsonl"
        self.output = self.private / "github-output"
        binary = self.root / "bin"
        binary.mkdir()
        launcher = binary / "python"
        launcher.write_text("#!" + sys.executable + "\n" + REAL_PYTHON_ADAPTER)
        launcher.chmod(0o700)
        hooks = self.root / "hooks"
        hooks.mkdir()
        hook = hooks / "pre-push"
        hook.write_text("#!" + sys.executable + "\n" + REAL_ADVANCE_HOOK)
        hook.chmod(0o700)
        self.git("config", "core.hooksPath", str(hooks), cwd=self.worker)
        self.environment = {key: value for key, value in os.environ.items()
                            if not key.startswith(("VCIQ_", "GIT_"))}
        self.environment.update({
            "PATH": str(binary) + os.pathsep + os.environ.get("PATH", ""), "LC_ALL": "C",
            "TEST_PROJECT_ROOT": str(WORKFLOW.parents[2]), "TEST_REAL_ROOT": str(self.root),
            "TEST_REAL_GIT": self.real_git, "TEST_COMPETITOR": str(self.competitor),
            "TEST_WORKER": str(self.worker),
            "TEST_REAL_TRACE": str(self.trace), "TEST_CLOUD_DIR": str(self.private / "cloud"),
            "GITHUB_RUN_ID": "200", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_OUTPUT": str(self.output),
            "VCIQ_ROLLING_RETENTION_ENABLED": "true", "VCIQ_CANDIDATE_PRIVATE_ROOT": str(self.private),
            "VCIQ_CANDIDATE_LEDGER": str(self.raw), "VCIQ_CANDIDATE_BASELINE_BLOB": self.baseline_blob,
            "VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL": "fake-cloud-adapter", "VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT": str(self.ca),
        })

    def git(self, *args: str, cwd: Path | None = None) -> str:
        return subprocess.check_output([self.real_git, *args], cwd=cwd or self.root,
                                       stderr=subprocess.PIPE, text=True).strip()

    def rehearse(self, mode: str) -> tuple[subprocess.CompletedProcess, list[dict]]:
        result = subprocess.run(["bash", "-c", step_script(COMMIT)], cwd=self.worker,
                                env={**self.environment, "TEST_ADVANCE_MODE": mode},
                                text=True, capture_output=True, timeout=45)
        events = [json.loads(line) for line in self.trace.read_text().splitlines()]
        return result, events

    def test_metadata_only_remote_advance_rebinds_and_archives_the_new_commit(self) -> None:
        import hashlib
        from tools.private_candidate_archive_store import restore_archive_row

        result, events = self.rehearse("metadata")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"rejected|cannot lock ref")
        finalized = [event for event in events if event["kind"] == "finalized"]
        audited = [event for event in events if event["kind"] == "coverage-audited"]
        uploaded = [event for event in events if event["kind"] == "uploaded"]
        pushes = [event for event in events if event["kind"] == "push-attempt"]
        self.assertEqual(len(finalized), 2)
        self.assertEqual(len(audited), 2)
        self.assertEqual(len(uploaded), 2)
        self.assertEqual(len(pushes), 2)
        self.assertNotEqual(finalized[0]["commit"], finalized[1]["commit"])
        self.assertNotEqual(finalized[0]["digest"], finalized[1]["digest"])
        self.assertEqual(self.git("--git-dir", str(self.origin), "rev-parse", "main"), finalized[1]["commit"])
        concurrent = json.loads((self.root / "advance.json").read_text())["commit"]
        self.git("merge-base", "--is-ancestor", concurrent, finalized[1]["commit"], cwd=self.worker)
        for prepared, checked, stored, pushed in zip(finalized, audited, uploaded, pushes):
            self.assertTrue(checked["passed"])
            self.assertEqual((prepared["commit"], prepared["digest"]), (checked["commit"], checked["digest"]))
            self.assertEqual((prepared["commit"], prepared["digest"]), (stored["commit"], stored["digest"]))
            self.assertEqual(pushed["commit"], stored["commit"])
            self.assertLess(events.index(prepared), events.index(checked))
            self.assertLess(events.index(checked), events.index(stored))
            self.assertLess(events.index(stored), events.index(pushed))
            bound = self.private / "commits" / prepared["commit"] / "final-bound-ledger.json"
            row = json.loads((self.private / "cloud" / (prepared["digest"] + ".json")).read_bytes())
            self.assertEqual(restore_archive_row(row), bound.read_bytes())
            self.assertEqual(hashlib.sha256(bound.read_bytes()).hexdigest(), prepared["digest"])
            self.assertEqual(json.loads(bound.read_bytes())["snapshotReconciliation"]["unmatchedArticleCount"], 0)
            reports = list(bound.parent.glob("attempt-*/parser-coverage.json"))
            self.assertEqual(len(reports), 1)
            report = json.loads(reports[0].read_bytes())
            self.assertTrue(report["exactParserCoverageComplete"])
            self.assertEqual(report["coverage"]["uniqueCrawlAcceptedIdentities"], 1)
            self.assertEqual(report["coverage"]["matchedRawParserIdentities"], 1)
            self.assertEqual(report["coverage"]["unmatchedRawParserIdentities"], 0)
        health = json.loads(self.git("--git-dir", str(self.origin), "show", "main:public/data/source_health.json"))
        self.assertEqual(health["history"], ["baseline", "concurrent", "local-crawl"])
        receipts = list(self.private.glob("commits/*/attempt-*/push-receipt.json"))
        self.assertEqual(len(receipts), 1)
        self.assertEqual(json.loads(receipts[0].read_bytes())["ledgerBytesSha256"], finalized[1]["digest"])
        self.assertIn("candidate_ledger_sha256=" + finalized[1]["digest"], self.output.read_text())
        self.assertEqual(self.raw.read_bytes(), self.raw_before)

    def test_real_missing_parser_evidence_blocks_storage_and_any_push(self) -> None:
        payload = json.loads(self.raw.read_bytes())
        payload["rawCandidates"] = []
        payload["rawParserIdentityCoverage"] = {
            "uniqueCrawlAcceptedIdentities": 1,
            "matchedRawParserIdentities": 0,
            "unmatchedRawParserIdentities": 1,
        }
        self.raw.write_text(json.dumps(payload))
        missing_before = self.raw.read_bytes()
        remote_before = self.git("--git-dir", str(self.origin), "rev-parse", "main")
        result, events = self.rehearse("metadata")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual([event["kind"] for event in events],
                         ["summary-reconciled", "summary-reconciled", "finalized", "coverage-audited"])
        self.assertFalse(events[-1]["passed"])
        self.assertEqual(list((self.private / "cloud").iterdir()), [])
        self.assertFalse((self.root / "advance.json").exists())
        self.assertEqual(self.git("--git-dir", str(self.origin), "rev-parse", "main"), remote_before)
        reports = list(self.private.glob("commits/*/attempt-*/parser-coverage.json"))
        self.assertEqual(len(reports), 1)
        report = json.loads(reports[0].read_bytes())
        self.assertFalse(report["exactParserCoverageComplete"])
        self.assertEqual(report["coverage"]["unmatchedRawParserIdentities"], 1)
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])
        self.assertFalse(self.output.exists())
        self.assertEqual(self.raw.read_bytes(), missing_before)

    def test_remote_article_advance_aborts_retry_without_publishing_stale_articles(self) -> None:
        result, events = self.rehearse("articles")
        self.assertNotEqual(result.returncode, 0)
        self.assertRegex(result.stderr, r"rejected|cannot lock ref")
        self.assertIn("Remote articles changed since this crawl", result.stdout)
        self.assertEqual(len([event for event in events if event["kind"] == "finalized"]), 1)
        self.assertEqual(len([event for event in events if event["kind"] == "uploaded"]), 1)
        concurrent = json.loads((self.root / "advance.json").read_text())["commit"]
        self.assertEqual(self.git("--git-dir", str(self.origin), "rev-parse", "main"), concurrent)
        remote = json.loads(self.git("--git-dir", str(self.origin), "show", "main:public/data/articles.json"))
        self.assertEqual({article["id"] for article in remote["articles"]}, {"baseline", "remote-only"})
        self.assertEqual(list(self.private.glob("commits/*/attempt-*/push-receipt.json")), [])
        self.assertFalse(self.output.exists())
        self.assertEqual(self.raw.read_bytes(), self.raw_before)


if __name__ == "__main__":
    unittest.main()
