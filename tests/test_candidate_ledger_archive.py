import copy
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.article_candidate_ledger import write_private_ledger
from tools.inspect_candidate_ledger_archive import inspect_archive, verify_restored_archive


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
            self.assertFalse(result["fullyReconciled"])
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

    def test_restore_rehearsal_exact_bytes_and_unreconciled_status(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "original"
            restored = Path(folder) / "restored"
            base = {"schemaVersion": 2, "candidates": [{}], "rawCandidates": [{}]}
            write_private_ledger(original / "complete.json", {
                **base, "snapshotReconciliation": {"articleCount": 1,
                    "matchedArticleCount": 1, "unmatchedArticleCount": 0,
                    "unmatchedIdentities": [], "candidateOutcomes": {"retained": 1}}})
            write_private_ledger(original / "incomplete.json", base)
            manifest = inspect_archive(original)
            shutil.copytree(original, restored)
            result = verify_restored_archive(restored, manifest)
            self.assertTrue(result["passed"])
            self.assertEqual(result["matchedFiles"], 2)
            self.assertEqual(result["restoredUnreconciledFiles"], 1)
            self.assertFalse(result["fullyReconciled"])

            # Valid JSON with changed content must still fail byte identity.
            write_private_ledger(restored / "complete.json", {**base, "snapshotStatus": "changed"})
            (restored / "incomplete.json").unlink()
            write_private_ledger(restored / "unexpected.json", base)
            result = verify_restored_archive(restored, manifest)
            self.assertFalse(result["passed"])
            self.assertEqual(result["missingFiles"], 1)
            self.assertEqual(result["unexpectedFiles"], 1)
            self.assertEqual(result["mismatchedFiles"], 1)
            self.assertEqual(verify_restored_archive(original, manifest)["matchedFiles"], 2)

    def test_restore_rejects_tampered_manifest_shape(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "archive"
            write_private_ledger(archive / "ledger.json",
                                 {"schemaVersion": 2, "candidates": [], "rawCandidates": []})
            original = inspect_archive(archive)
            for change in ("traversal", "duplicate", "digest", "total", "failed"):
                manifest = copy.deepcopy(original)
                if change == "traversal":
                    manifest["files"][0]["name"] = "../ledger.json"
                elif change == "duplicate":
                    manifest["files"].append(copy.deepcopy(manifest["files"][0]))
                elif change == "digest":
                    manifest["files"][0]["sha256"] = "not-a-sha256"
                elif change == "total":
                    manifest["totalBytes"] += 1
                else:
                    manifest["passed"] = False
                with self.subTest(change=change), self.assertRaises(ValueError):
                    verify_restored_archive(archive, manifest)

    def test_hardlink_does_not_count_as_independent_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "original"
            restored = Path(folder) / "restored"
            restored.mkdir(mode=0o700)
            target = original / "ledger.json"
            write_private_ledger(target, {"schemaVersion": 2, "candidates": [], "rawCandidates": []})
            manifest = inspect_archive(original)
            os.link(target, restored / "ledger.json")
            result = verify_restored_archive(restored, manifest)
            self.assertFalse(result["passed"])
            self.assertEqual(result["mismatchedFiles"], 1)

    def test_negative_outcome_counts_and_non_array_identities_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "archive"
            write_private_ledger(archive / "bad.json", {
                "schemaVersion": 2, "candidates": [{}], "rawCandidates": [],
                "snapshotReconciliation": {"articleCount": 1, "matchedArticleCount": 0,
                    "unmatchedArticleCount": 1, "unmatchedIdentities": "x",
                    "candidateOutcomes": {"retained": 2, "deduplicated": -1}}})
            self.assertFalse(inspect_archive(archive)["passed"])
