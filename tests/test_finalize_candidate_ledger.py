import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import article_candidate_ledger as audit
from tools import finalize_candidate_ledger as finalize


class FinalizeCandidateLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.repo = self.root / "repository"
        self.repo.mkdir()
        self.private = self.root / "private"
        self.private.mkdir(mode=0o700)
        self.archive = self.private / "archive"
        self.archive.mkdir(mode=0o700)
        self.source = self.private / "crawler.json"
        self.output = self.private / "final.json"
        self.snapshot = self.repo / finalize.SNAPSHOT_PATH
        self.snapshot.parent.mkdir(parents=True)
        self.git("init")
        self.articles = [
            {"id": "article-a", "sourceId": "source-a", "title": "Article A",
             "publishedAt": "2026-12-03", "source": {"url": "https://publisher.example/a"}},
            {"id": "article-b", "sourceId": "source-b", "title": "Article B",
             "publishedAt": "2026-12-03", "source": {"url": "https://publisher.example/b"}},
        ]
        self.commit = self.commit_snapshot(self.articles)
        self.write_source()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.repo), "-c", "user.name=Ledger Test",
             "-c", "user.email=ledger-test@example.invalid", *args],
            stderr=subprocess.DEVNULL, text=True,
        ).strip()

    def commit_snapshot(self, articles, **fields):
        payload = {"articleCount": len(articles), "articles": articles, **fields}
        self.snapshot.write_text(json.dumps(payload, indent=2) + "\n")
        self.git("add", finalize.SNAPSHOT_PATH)
        self.git("commit", "-m", "snapshot fixture", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def write_source(self, *, raw=True):
        ledger = audit.CandidateLedger("2026-12-03T00:00:00+00:00")
        ledger.add(self.articles[:1], "baseline")
        ledger.add(self.articles[1:], "crawl-accepted")
        if raw:
            row = self.articles[1]
            ledger.raw(row["sourceId"], 1, row["title"], row["source"]["url"],
                       "parser-accepted", row)
        with patch.dict(os.environ, {"VCIQ_CANDIDATE_LEDGER": str(self.source)}):
            ledger.finish(self.articles, "crawler-snapshot-written")

    def run_finalizer(self, **changes):
        values = {"ledger_path": self.source, "snapshot_path": self.snapshot,
                  "commit_sha": self.commit, "output_path": self.output,
                  "archive_dir": self.archive, "repository_root": self.repo}
        values.update(changes)
        return finalize.finalize_ledger(**values)

    def test_committed_binding_preserves_input_and_retries_identically(self):
        original = self.source.read_bytes()
        first = self.run_finalizer()
        second = self.run_finalizer()
        self.assertEqual(first["state"], "prepared")
        self.assertEqual(first["archiveOutcome"], "archived")
        self.assertEqual(second["archiveOutcome"], "already-present")
        self.assertEqual(first["ledgerBytesSha256"], second["ledgerBytesSha256"])
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(first["publicationVerified"])
        self.assertFalse(first["deploymentVerified"])
        self.assertFalse(first["productionStorageVerified"])
        self.assertTrue(first["rawParserCoverageComplete"])
        self.assertEqual(first["articleCount"], 2)
        self.assertEqual(first["unmatchedArticleCount"], 0)
        self.assertEqual(first["snapshotBytesSha256"],
                         hashlib.sha256(self.snapshot.read_bytes()).hexdigest())
        self.assertEqual(first["inputLedgerBytesSha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(first["snapshotGitBlobOid"],
                         self.git("rev-parse", self.commit + ":" + finalize.SNAPSHOT_PATH))
        bound = json.loads(self.output.read_text())
        self.assertEqual(bound["snapshotStatus"], "crawler-snapshot-written")
        self.assertEqual(bound["publicationBinding"]["commitSha"], self.commit)
        self.assertEqual(bound["snapshotReconciliation"]["matchedArticleCount"], 2)
        archived = self.archive / (first["ledgerBytesSha256"] + ".json")
        self.assertEqual(archived.read_bytes(), self.output.read_bytes())
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.output.stat().st_nlink, 1)
        self.assertEqual(len(list(self.archive.iterdir())), 1)

    def test_working_byte_drift_and_old_commit_are_rejected(self):
        snapshot = json.loads(self.snapshot.read_text())
        snapshot["generatedAt"] = "a different committed snapshot"
        self.snapshot.write_text(json.dumps(snapshot) + "\n")
        with self.assertRaisesRegex(ValueError, "differs"):
            self.run_finalizer()
        self.git("add", finalize.SNAPSHOT_PATH)
        self.git("commit", "-m", "changed snapshot metadata")
        new_commit = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "differs"):
            self.run_finalizer(commit_sha=self.commit)
        result = self.run_finalizer(commit_sha=new_commit)
        self.assertEqual(result["commitSha"], new_commit)

    def test_unaccounted_final_identity_fails_closed(self):
        extra = copy.deepcopy(self.articles[1])
        extra.update(id="unobserved", sourceId="other-source")
        extra["source"]["url"] = "https://publisher.example/unobserved"
        self.commit = self.commit_snapshot([*self.articles, extra])
        original = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, "unaccounted"):
            self.run_finalizer()
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.archive.iterdir()), [])

    def test_duplicate_article_id_and_exact_identity_are_rejected(self):
        for duplicate in (copy.deepcopy(self.articles[0]), copy.deepcopy(self.articles[1])):
            duplicate["id"] = self.articles[0]["id"]
            with self.subTest(source=duplicate["sourceId"]):
                self.commit = self.commit_snapshot([self.articles[0], duplicate])
                with self.assertRaisesRegex(ValueError, "duplicate article IDs"):
                    self.run_finalizer()
        self.assertFalse(self.output.exists())

    def test_article_count_must_be_an_exact_integer_and_match(self):
        for count in (True, 1, 3):
            with self.subTest(count=count):
                self.commit = self.commit_snapshot(self.articles, articleCount=count)
                with self.assertRaisesRegex(ValueError, "count mismatch"):
                    self.run_finalizer()

    def test_downstream_removal_is_accounted_without_changing_crawler_result(self):
        self.commit = self.commit_snapshot(self.articles[:1])
        original = json.loads(self.source.read_text())
        result = self.run_finalizer()
        bound = json.loads(self.output.read_text())
        self.assertEqual(result["articleCount"], 1)
        self.assertEqual(result["unmatchedArticleCount"], 0)
        self.assertEqual(bound["candidates"][1]["finalStatus"], "retained")
        self.assertEqual(bound["candidates"][1]["snapshotOutcome"],
                         "removed-downstream-or-identity-changed")
        self.assertEqual(json.loads(self.source.read_text()), original)

    def test_recomputes_stale_derived_summaries_and_reports_incomplete_raw_coverage(self):
        self.write_source(raw=False)
        value = json.loads(self.source.read_text())
        value["rawParserIdentityCoverage"] = {"unmatchedRawParserIdentities": 0}
        value["snapshotReconciliation"] = {"articleCount": 999, "unmatchedArticleCount": 0}
        audit.write_private_ledger(self.source, value)
        original = self.source.read_bytes()
        result = self.run_finalizer()
        self.assertEqual(result["unmatchedArticleCount"], 0)
        self.assertFalse(result["rawParserCoverageComplete"])
        self.assertEqual(result["rawParserIdentityCoverage"], {
            "uniqueCrawlAcceptedIdentities": 1, "matchedRawParserIdentities": 0,
            "unmatchedRawParserIdentities": 1})
        self.assertEqual(json.loads(self.output.read_text())["snapshotReconciliation"]["articleCount"], 2)
        self.assertEqual(self.source.read_bytes(), original)

    def test_malformed_candidate_provenance_is_not_silently_credited(self):
        original = json.loads(self.source.read_text())
        for change in ({"origin": "unexplained-rebase-row"},
                       {"articleId": " "}, {"urlSha256": "not-a-digest"}):
            with self.subTest(change=change):
                value = copy.deepcopy(original)
                value["candidates"][0].update(change)
                audit.write_private_ledger(self.source, value)
                with self.assertRaises(ValueError):
                    self.run_finalizer()
        self.assertFalse(self.output.exists())

    def test_existing_output_drift_is_not_overwritten(self):
        first = self.run_finalizer()
        audit.write_private_ledger(self.output, {"altered": True})
        original = self.output.read_bytes()
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.run_finalizer()
        self.assertEqual(self.output.read_bytes(), original)
        self.assertEqual([p.name for p in self.archive.iterdir()],
                         [first["ledgerBytesSha256"] + ".json"])

    def test_archive_failure_leaves_no_final_output_or_staging_file(self):
        original = self.source.read_bytes()
        with patch.object(finalize, "archive_ledger", side_effect=OSError("private storage failed")):
            with self.assertRaises(OSError):
                self.run_finalizer()
        self.assertFalse(self.output.exists())
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(list(self.private.glob(".final-ledger-*")), [])
        self.assertEqual(list(self.archive.iterdir()), [])

    def test_install_failure_keeps_verified_archive_and_retry_can_recover(self):
        original_link = os.link
        def fail_final_install(src, dst, **kwargs):
            if dst == self.output.name:
                raise OSError("final install failed")
            return original_link(src, dst, **kwargs)
        with patch.object(finalize.os, "link", side_effect=fail_final_install):
            with self.assertRaises(OSError):
                self.run_finalizer()
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.private.glob(".final-ledger-*")), [])
        self.assertEqual(len(list(self.archive.iterdir())), 1)
        self.assertEqual(self.run_finalizer()["archiveOutcome"], "already-present")

    def test_insecure_source_archive_and_output_directory_permissions_fail(self):
        for path, original_mode in ((self.source, 0o600), (self.archive, 0o700),
                                    (self.private, 0o700)):
            with self.subTest(path=path.name):
                path.chmod(0o644 if path.is_file() else 0o755)
                try:
                    with self.assertRaises(ValueError):
                        self.run_finalizer()
                finally:
                    path.chmod(original_mode)
        self.assertFalse(self.output.exists())

    def test_private_evidence_cannot_be_written_inside_supplied_repository(self):
        for values in ({"output_path": self.repo / "private.json"},
                       {"ledger_path": self.repo / "private.json"},
                       {"archive_dir": self.repo / "archive"}):
            with self.subTest(values=list(values)):
                with self.assertRaises(ValueError):
                    self.run_finalizer(**values)

    def test_snapshot_alias_and_wrong_path_are_rejected(self):
        alias = self.private / "snapshot-link.json"
        alias.symlink_to(self.snapshot)
        copied = self.repo / "other.json"
        copied.write_bytes(self.snapshot.read_bytes())
        for path in (alias, copied):
            with self.subTest(path=path.name):
                with self.assertRaises(ValueError):
                    self.run_finalizer(snapshot_path=path)

    def test_full_commit_object_is_required(self):
        for commit in ("HEAD", self.commit[:7], self.commit.upper(),
                       self.git("rev-parse", self.commit + "^{tree}")):
            with self.subTest(commit=commit):
                with self.assertRaises(ValueError):
                    self.run_finalizer(commit_sha=commit)

    def test_cli_failure_does_not_disclose_paths_or_exception_details(self):
        result = subprocess.run(
            [sys.executable, "-m", "tools.finalize_candidate_ledger",
             "--ledger", str(self.source), "--snapshot", str(self.snapshot),
             "--commit", "invalid", "--output", str(self.output),
             "--archive-dir", str(self.archive)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["state"], "failed")
        self.assertNotIn(str(self.root), result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
