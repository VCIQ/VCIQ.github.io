import copy
import hashlib
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import article_candidate_ledger as audit
from tools import finalize_candidate_ledger as finalize
from tools import finalize_terminal_candidate_ledger as terminal
from tools import private_candidate_archive_store as store
from tools.upload_private_candidate_ledger import ArchiveUploadError


class MemoryArchive:
    """Only the database transport is fake; Git, codecs and file writes are real."""

    def __init__(self, payload):
        self.rows = {payload["raw_sha256"]: copy.deepcopy(payload)}
        self.calls = []
        self.read_override = None

    def preflight(self):
        self.calls.append(("preflight",))
        return {"preflightPassed": True}

    def read(self, digest):
        self.calls.append(("read", digest))
        if self.read_override is not None:
            override = self.read_override(digest)
            if override is not None:
                return copy.deepcopy(override)
        return copy.deepcopy(self.rows[digest])

    def insert(self, payload):
        self.calls.append(("insert", payload["raw_sha256"]))
        store.restore_archive_row(payload)
        self.rows.setdefault(payload["raw_sha256"], copy.deepcopy(payload))


class FinalizeTerminalCandidateLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.private = self.base / "terminal-private"
        self.private.mkdir(mode=0o700)
        self.source_private = self.base / "source-private"
        self.source_private.mkdir(mode=0o700)
        self.source_archive = self.source_private / "archive"
        self.source_archive.mkdir(mode=0o700)
        self.snapshot = self.repo / finalize.SNAPSHOT_PATH
        self.snapshot.parent.mkdir(parents=True)
        self.git("init")
        self.articles = [{
            "id": "synthetic-article-a", "sourceId": "synthetic-source",
            "title": "Synthetic private archive test",
            "publishedAt": "2026-12-03",
            "source": {"url": "https://synthetic.publisher.example/article-a"},
        }]
        self.snapshot.write_text(json.dumps({
            "articleCount": 1, "articles": self.articles,
        }, indent=2) + "\n")
        self.git("add", finalize.SNAPSHOT_PATH)
        self.git("commit", "-m", "source snapshot fixture")
        self.source_commit = self.git("rev-parse", "HEAD")
        crawler = self.source_private / "crawler.json"
        ledger = audit.CandidateLedger("2026-12-03T00:00:00+00:00")
        ledger.add(self.articles, "crawl-accepted")
        row = self.articles[0]
        ledger.raw(row["sourceId"], 1, row["title"], row["source"]["url"],
                   "parser-accepted", row)
        with patch.dict(os.environ, {"VCIQ_CANDIDATE_LEDGER": str(crawler)}):
            ledger.finish(self.articles, "crawler-snapshot-written")
        prepared = self.source_private / "prepared.json"
        finalize.finalize_ledger(
            crawler, self.snapshot, self.source_commit, prepared, self.source_archive,
            repository_root=self.repo,
        )
        self.source_bytes = prepared.read_bytes()
        self.payload = store.prepare_archive_payload(self.source_bytes)
        self.source_digest = self.payload["raw_sha256"]
        self.client = MemoryArchive(self.payload)
        self.target = self.commit_metadata("terminal metadata update")
        self.receipt = self.private / "terminal-receipt.json"

    def git(self, *args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(self.repo),
             "-c", "user.name=Terminal Ledger Test",
             "-c", "user.email=terminal-ledger-test@example.invalid", *args],
            stderr=subprocess.DEVNULL, text=True,
        ).strip()

    def commit_metadata(self, note):
        (self.repo / "fixture-metadata.txt").write_text(note + "\n")
        self.git("add", "fixture-metadata.txt")
        self.git("commit", "-m", note)
        return self.git("rev-parse", "HEAD")

    def perform(self, **changes):
        kwargs = {
            "source_ledger_sha256": self.source_digest, "commit_sha": self.target,
            "private_dir": self.private, "receipt_path": self.receipt,
            "repository_root": self.repo, "client": self.client,
        }
        kwargs.update(changes)
        return terminal.finalize_terminal_ledger(**kwargs)

    def assert_no_upload_or_receipt(self):
        self.assertFalse(any(call[0] == "insert" for call in self.client.calls))
        self.assertFalse(self.receipt.exists())

    def test_complete_ancestor_chain_rebinds_and_independently_restores(self):
        result = self.perform()
        self.assertEqual(result["sourceCommitSha"], self.source_commit)
        self.assertEqual(result["commitSha"], self.target)
        self.assertEqual(result["sourceLedgerBytesSha256"], self.source_digest)
        self.assertEqual(result["snapshotBytesSha256"],
                         hashlib.sha256(self.snapshot.read_bytes()).hexdigest())
        self.assertEqual(result["articleCount"], 1)
        self.assertTrue(result["archiveVerified"])
        self.assertTrue(result["remoteReadbackVerified"])
        self.assertTrue(result["exactBytesVerified"])
        self.assertTrue(result["rawParserCoverageComplete"])
        self.assertFalse(result["publicationVerified"])
        self.assertFalse(result["deploymentVerified"])
        final_digest = result["ledgerBytesSha256"]
        self.assertNotEqual(final_digest, self.source_digest)
        self.assertEqual(self.client.calls, [
            ("preflight",), ("read", self.source_digest), ("preflight",),
            ("insert", final_digest), ("read", final_digest),
        ])
        final_bytes = store.restore_archive_row(self.client.rows[final_digest])
        final_binding = json.loads(final_bytes)["publicationBinding"]
        self.assertEqual(final_binding["commitSha"], self.target)
        self.assertEqual(final_binding["inputLedgerBytesSha256"], self.source_digest)
        self.assertEqual(
            (self.private / "terminal-remote-restore" / (final_digest + ".json")).read_bytes(),
            final_bytes,
        )
        self.assertEqual(json.loads(self.receipt.read_bytes()), result)
        self.assertEqual(stat.S_IMODE(self.receipt.stat().st_mode), 0o600)
        self.assertNotIn("synthetic.publisher.example", self.receipt.read_text())
        self.assertNotIn(str(self.private), self.receipt.read_text())

    def test_repeating_same_terminal_handoff_is_immutable_and_idempotent(self):
        first = self.perform()
        receipt_before = self.receipt.read_bytes()
        second = self.perform()
        self.assertEqual(first, second)
        self.assertEqual(self.receipt.read_bytes(), receipt_before)
        self.assertEqual(len(self.client.rows), 2)

    def test_same_commit_handoff_is_allowed_with_verified_binding(self):
        self.git("checkout", "--detach", self.source_commit)
        result = self.perform(commit_sha=self.source_commit)
        self.assertEqual(result["commitSha"], result["sourceCommitSha"])
        self.assertTrue(result["archiveVerified"])

    def test_changed_article_bytes_fail_even_with_identical_article_identities(self):
        value = json.loads(self.snapshot.read_text())
        self.snapshot.write_text(json.dumps(value, separators=(",", ":")) + "\n")
        self.git("add", finalize.SNAPSHOT_PATH)
        self.git("commit", "-m", "different article byte serialization")
        target = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(terminal.TerminalFinalizeError, "snapshot changed"):
            self.perform(commit_sha=target)
        self.assert_no_upload_or_receipt()

    def test_dirty_working_snapshot_fails_before_remote_terminal_insert(self):
        self.snapshot.write_bytes(self.snapshot.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "working snapshot differs"):
            self.perform()
        self.assert_no_upload_or_receipt()

    def test_unrelated_commit_with_identical_article_bytes_is_rejected(self):
        self.git("checkout", "--orphan", "unrelated-terminal")
        self.git("commit", "-m", "unrelated history fixture")
        unrelated = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(terminal.TerminalFinalizeError, "ancestry"):
            self.perform(commit_sha=unrelated)
        self.assert_no_upload_or_receipt()

    def test_target_must_be_the_actual_checkout_before_database_access(self):
        with self.assertRaisesRegex(terminal.TerminalFinalizeError, "checked-out"):
            self.perform(commit_sha=self.source_commit)
        self.assertEqual(self.client.calls, [])
        self.assertFalse(self.receipt.exists())

    def test_self_consistent_wrong_source_digest_is_rejected(self):
        source = json.loads(self.source_bytes)
        source["syntheticNote"] = "different archived ledger"
        other = store.prepare_archive_payload(json.dumps(source).encode())
        self.client.rows[self.source_digest] = other
        with self.assertRaisesRegex(terminal.TerminalFinalizeError, "handoff digest"):
            self.perform()
        self.assert_no_upload_or_receipt()

    def test_source_binding_must_match_actual_ancestor_tree_blob_and_bytes(self):
        for key, bad in (
            ("treeSha", "1" * 40), ("snapshotGitBlobOid", "2" * 40),
            ("snapshotBytesSha256", "3" * 64),
        ):
            with self.subTest(field=key):
                source = json.loads(self.source_bytes)
                source["publicationBinding"][key] = bad
                payload = store.prepare_archive_payload(json.dumps(source).encode())
                self.client = MemoryArchive(payload)
                with self.assertRaisesRegex(terminal.TerminalFinalizeError, "binding differs"):
                    self.perform(source_ledger_sha256=payload["raw_sha256"])
                self.assert_no_upload_or_receipt()

    def test_missing_source_commit_fails_without_assuming_shallow_ancestry(self):
        source = json.loads(self.source_bytes)
        source["publicationBinding"]["commitSha"] = "4" * 40
        payload = store.prepare_archive_payload(json.dumps(source).encode())
        self.client = MemoryArchive(payload)
        with self.assertRaisesRegex(terminal.TerminalFinalizeError, "ancestry"):
            self.perform(source_ledger_sha256=payload["raw_sha256"])
        self.assert_no_upload_or_receipt()

    def test_terminal_readback_failure_does_not_create_terminal_receipt(self):
        self.client.read_override = lambda digest: (
            self.payload if digest != self.source_digest else None
        )
        with self.assertRaisesRegex(ArchiveUploadError, "differs from the original"):
            self.perform()
        self.assertTrue(any(call[0] == "insert" for call in self.client.calls))
        self.assertFalse(self.receipt.exists())
        self.assertEqual(list((self.private / "terminal-remote-restore").iterdir()), [])

    def test_invalid_digests_paths_and_permissions_fail_before_database_calls(self):
        for changes in (
            {"source_ledger_sha256": "bad"}, {"commit_sha": "HEAD"},
            {"receipt_path": self.source_private / "outside.json"},
            {"receipt_path": self.private / ("source-" + self.source_digest + ".json")},
        ):
            with self.subTest(changes=list(changes)):
                with self.assertRaises(ValueError):
                    self.perform(**changes)
        self.private.chmod(0o755)
        with self.assertRaises(ValueError):
            self.perform()
        self.private.chmod(0o700)
        link = self.base / "private-link"
        link.symlink_to(self.private, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.perform(private_dir=link)
        self.assertEqual(self.client.calls, [])
        self.assertFalse(self.receipt.exists())

    def test_existing_terminal_receipt_conflict_is_preserved(self):
        previous = b'{"previous":"different terminal evidence"}\n'
        self.receipt.write_bytes(previous)
        self.receipt.chmod(0o600)
        with self.assertRaisesRegex(ArchiveUploadError, "conflicts"):
            self.perform()
        self.assertEqual(self.receipt.read_bytes(), previous)

    def test_cli_failure_redacts_captured_git_and_private_input_details(self):
        args = [
            "--source-ledger-sha256", self.source_digest, "--commit", self.target,
            "--private-dir", str(self.private), "--receipt", str(self.receipt),
        ]
        for error in (
            ValueError("synthetic private secret"),
            subprocess.CalledProcessError(1, ["git", "synthetic private secret"],
                                          output=b"candidate private bytes"),
            ArchiveUploadError("synthetic private secret"),
        ):
            with self.subTest(kind=type(error).__name__):
                out = io.StringIO()
                with patch.object(terminal, "finalize_terminal_ledger", side_effect=error), \
                        patch("sys.stdout", out):
                    self.assertEqual(terminal.main(args), 1)
                status = json.loads(out.getvalue())
                self.assertFalse(status["archiveVerified"])
                self.assertFalse(status["publicationVerified"])
                self.assertNotIn("secret", out.getvalue())
                self.assertNotIn("candidate private bytes", out.getvalue())
                self.assertNotIn(str(self.private), out.getvalue())
        self.assertFalse(self.receipt.exists())


if __name__ == "__main__":
    unittest.main()
