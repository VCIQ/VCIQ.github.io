import base64
import copy
import gzip
import hashlib
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import private_candidate_archive_store as store


def ledger_bytes():
    return (json.dumps({
        "schemaVersion": 2,
        "snapshotStatus": "live-shadow-not-published",
        "candidates": [{"snapshotOutcome": "retained"}],
        "rawCandidates": [],
        "rawParserIdentityCoverage": {
            "uniqueCrawlAcceptedIdentities": 0,
            "matchedRawParserIdentities": 0,
            "unmatchedRawParserIdentities": 0,
        },
        "snapshotReconciliation": {
            "articleCount": 1, "matchedArticleCount": 1,
            "unmatchedArticleCount": 0, "unmatchedIdentities": [],
            "candidateOutcomes": {"retained": 1},
        },
        "publicationBinding": {
            "schemaVersion": 1, "state": "prepared",
            "commitSha": "a" * 40, "treeSha": "b" * 40,
            "snapshotPath": "public/data/articles.json", "snapshotGitBlobOid": "c" * 40,
            "snapshotBytesSha256": "d" * 64, "inputLedgerBytesSha256": "e" * 64,
            "rawParserCoverageComplete": True,
        },
        "testNote": "明确的合成存储测试，不是真实新闻。",
    }, ensure_ascii=False, indent=3) + "\n").encode()


class PrivateCandidateArchiveStoreTests(unittest.TestCase):
    def test_exact_bytes_round_trip_and_deterministic_encoding(self):
        raw = ledger_bytes()
        payload = store.prepare_archive_payload(raw)
        self.assertEqual(payload, store.prepare_archive_payload(raw))
        self.assertEqual(store.restore_archive_row(payload), raw)
        self.assertEqual(payload["raw_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertLess(payload["compressed_size_bytes"], payload["raw_size_bytes"])

    def test_requires_prepared_binding_and_complete_reconciliation(self):
        for path, value in [
            (("publicationBinding", "state"), "published"),
            (("publicationBinding", "commitSha"), "bad"),
            (("publicationBinding", "snapshotPath"), "other.json"),
            (("publicationBinding", "rawParserCoverageComplete"), False),
            (("snapshotReconciliation", "unmatchedArticleCount"), 1),
            (("snapshotReconciliation", "candidateOutcomes"), {}),
        ]:
            with self.subTest(path=path):
                ledger = json.loads(ledger_bytes())
                ledger[path[0]][path[1]] = value
                with self.assertRaises(ValueError):
                    store.prepare_archive_payload(json.dumps(ledger).encode())

    def test_rejects_missing_binding_and_duplicate_json_keys(self):
        ledger = json.loads(ledger_bytes())
        del ledger["publicationBinding"]
        with self.assertRaises(ValueError):
            store.prepare_archive_payload(json.dumps(ledger).encode())
        with self.assertRaises(ValueError):
            store.prepare_archive_payload(b'{"schemaVersion":2,"schemaVersion":2}')

    def test_rejects_unknown_binding_fields(self):
        ledger = json.loads(ledger_bytes())
        ledger["publicationBinding"]["privatePath"] = "/private/fixture"
        with self.assertRaises(ValueError):
            store.prepare_archive_payload(json.dumps(ledger).encode())

    def test_readback_rejects_tampered_bytes_hashes_sizes_and_metadata(self):
        original = store.prepare_archive_payload(ledger_bytes())
        mutations = {
            "raw_sha256": "0" * 64,
            "compressed_sha256": "0" * 64,
            "raw_size_bytes": original["raw_size_bytes"] - 1,
            "compressed_size_bytes": original["compressed_size_bytes"] - 1,
            "gzip_base64": original["gzip_base64"][:-4] + "AAAA",
            "publication_binding": {**original["publication_binding"], "commitSha": "f" * 40},
            "article_count": 2,
        }
        for key, value in mutations.items():
            with self.subTest(key=key):
                payload = {**original, key: value}
                with self.assertRaises(ValueError):
                    store.restore_archive_row(payload)

    def test_rejects_boolean_sizes_noncanonical_base64_and_invalid_gzip(self):
        original = store.prepare_archive_payload(ledger_bytes())
        for change in ({"raw_size_bytes": True}, {"compressed_size_bytes": True},
                       {"article_count": True}, {"gzip_base64": original["gzip_base64"] + "\n"}):
            with self.subTest(change=list(change)):
                with self.assertRaises(ValueError):
                    store.restore_archive_row({**original, **change})
        bad = b"not gzip"
        with self.assertRaises(ValueError):
            store.restore_archive_row({**original,
                "compressed_size_bytes": len(bad), "compressed_sha256": hashlib.sha256(bad).hexdigest(),
                "gzip_base64": base64.b64encode(bad).decode()})

    def test_readback_binding_preserves_boolean_and_integer_types(self):
        for complete in (True, False):
            ledger = json.loads(ledger_bytes())
            ledger["publicationBinding"]["rawParserCoverageComplete"] = complete
            if not complete:
                ledger["rawParserIdentityCoverage"].update(
                    uniqueCrawlAcceptedIdentities=1, unmatchedRawParserIdentities=1)
            raw = json.dumps(ledger).encode()
            original = store.prepare_archive_payload(raw)
            self.assertEqual(store.restore_archive_row(original), raw)
            for field, value in (("schemaVersion", True), ("schemaVersion", 1.0),
                                 ("rawParserCoverageComplete", int(complete)),
                                 ("rawParserCoverageComplete", float(complete))):
                with self.subTest(complete=complete, field=field, value_type=type(value).__name__):
                    payload = copy.deepcopy(original)
                    payload["publication_binding"][field] = value
                    with self.assertRaisesRegex(ValueError, "metadata does not match"):
                        store.restore_archive_row(payload)

    def test_bounded_decompression_rejects_a_false_declared_size(self):
        payload = store.prepare_archive_payload(ledger_bytes())
        bomb = gzip.compress(b"x" * 100000, mtime=0)
        payload.update(raw_size_bytes=16, compressed_size_bytes=len(bomb),
            compressed_sha256=hashlib.sha256(bomb).hexdigest(),
            gzip_base64=base64.b64encode(bomb).decode())
        with self.assertRaises(ValueError):
            store.restore_archive_row(payload)

    def test_compressed_payload_budget_is_enforced(self):
        with patch.object(store, "MAX_COMPRESSED_BYTES", 10):
            with self.assertRaises(ValueError):
                store.prepare_archive_payload(ledger_bytes())

    def test_measurement_reports_exact_compressed_size_without_admitting_oversize(self):
        raw = ledger_bytes()
        original = store.prepare_archive_payload(raw)
        self.assertEqual(store.measure_archive_capacity(raw)["compressedSizeBytes"],
                         original["compressed_size_bytes"])
        self.assertTrue(store.measure_archive_capacity(raw)["fitsCompressedBudget"])
        with patch.object(store, "MAX_COMPRESSED_BYTES", original["compressed_size_bytes"] - 1):
            receipt = store.measure_archive_capacity(raw)
            self.assertFalse(receipt["fitsCompressedBudget"])
            self.assertEqual(receipt["rawSizeBytes"], len(raw))
            self.assertEqual(receipt["compressedSizeBytes"], original["compressed_size_bytes"])
            with self.assertRaises(store.ArchiveCapacityError):
                store.prepare_archive_payload(raw)
        self.assertNotIn("testNote", str(receipt))

    def test_measurement_does_not_admit_invalid_prepared_evidence(self):
        invalid = json.loads(ledger_bytes())
        invalid["snapshotReconciliation"]["unmatchedArticleCount"] = 1
        with self.assertRaises(ValueError):
            store.measure_archive_capacity(json.dumps(invalid).encode())

    def test_insert_is_non_overwriting_and_select_is_digest_scoped(self):
        payload = store.prepare_archive_payload(ledger_bytes())
        sql = store.build_insert_sql(payload)
        self.assertIn("ON CONFLICT (raw_sha256) DO NOTHING", sql)
        self.assertNotIn("DO UPDATE", sql)
        self.assertNotIn("DELETE", sql)
        self.assertIn("vciq_private_audit.candidate_ledger_archive", sql)
        select = store.build_select_sql(payload["raw_sha256"])
        self.assertIn("WHERE raw_sha256 = '" + payload["raw_sha256"] + "'", select)
        with self.assertRaises(ValueError):
            store.build_select_sql("x'; DROP TABLE archive;--")
        invalid = copy.deepcopy(payload)
        invalid["publication_binding"]["state"] = "x'; SELECT 1;--"
        with self.assertRaises(ValueError):
            store.build_insert_sql(invalid)

    def test_restore_file_is_private_exact_idempotent_and_non_overwriting(self):
        raw = ledger_bytes()
        payload = store.prepare_archive_payload(raw)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "restored.json"
            receipt = store.restore_archive_to_file(payload, output)
            self.assertEqual(receipt["outcome"], "restored")
            self.assertEqual(output.read_bytes(), raw)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            self.assertEqual(store.restore_archive_to_file(payload, output)["outcome"], "already-present")
            output.write_bytes(b"pre-existing different evidence")
            with self.assertRaises(ValueError):
                store.restore_archive_to_file(payload, output)
            self.assertEqual(output.read_bytes(), b"pre-existing different evidence")
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), ["restored.json"])

    def test_restore_refuses_a_shared_output_directory(self):
        payload = store.prepare_archive_payload(ledger_bytes())
        with tempfile.TemporaryDirectory() as directory:
            shared = Path(directory) / "shared"
            shared.mkdir(mode=0o755)
            shared.chmod(0o755)
            with self.assertRaises(ValueError):
                store.restore_archive_to_file(payload, shared / "restored.json")
            self.assertEqual(list(shared.iterdir()), [])
