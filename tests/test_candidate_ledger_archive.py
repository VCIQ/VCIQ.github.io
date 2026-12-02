import tempfile
import unittest
from pathlib import Path

from tools.article_candidate_ledger import write_private_ledger
from tools.inspect_candidate_ledger_archive import inspect_archive


class ArchivePreflightTests(unittest.TestCase):
    def test_reconciled_and_incomplete_ledgers_are_distinguished(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "archive"
            base = {"schemaVersion": 2, "snapshotStatus": "shadow",
                    "candidates": [{}], "rawCandidates": [{}]}
            write_private_ledger(archive / "complete.json", {**base, "snapshotReconciliation": {
                "articleCount": 1, "matchedArticleCount": 1, "unmatchedArticleCount": 0,
                "unmatchedIdentities": [], "candidateOutcomes": {"retained": 1}}})
            write_private_ledger(archive / "incomplete.json", base)
            result = inspect_archive(archive)
            self.assertTrue(result["passed"])
            self.assertEqual(result["validFiles"], 2)
            self.assertEqual(result["reconciledFiles"], 1)
            self.assertEqual(result["unreconciledFiles"], 1)
            self.assertEqual(len(result["files"][0]["sha256"]), 64)

    def test_invalid_permissions_and_symlink_fail_preflight(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "archive"
            target = archive / "bad.json"
            write_private_ledger(target, {"schemaVersion": 2, "candidates": [], "rawCandidates": []})
            target.chmod(0o644)
            (archive / "link.json").symlink_to(target)
            result = inspect_archive(archive)
            self.assertFalse(result["passed"])
            self.assertEqual(result["validFiles"], 0)

    def test_inconsistent_reconciliation_is_not_valid(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "archive"
            write_private_ledger(archive / "bad.json", {"schemaVersion": 2, "candidates": [],
                "rawCandidates": [], "snapshotReconciliation": {
                    "articleCount": 2, "matchedArticleCount": 1, "unmatchedArticleCount": 0,
                    "unmatchedIdentities": [], "candidateOutcomes": {}}})
            result = inspect_archive(archive)
            self.assertFalse(result["passed"])
            self.assertIn("inconsistent-reconciliation", result["files"][0]["errors"])
