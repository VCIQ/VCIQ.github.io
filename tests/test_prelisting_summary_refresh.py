from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_prelisting_collection_report import fixtures
from tools import prelisting_collection_report as reporting


def raw_fixture():
    config, registry, article, data, ledger = fixtures()
    ledger.pop("publicationBinding")
    ledger["snapshotStatus"] = "crawler-snapshot-written"
    for candidate in ledger["candidates"]:
        candidate["finalStatus"] = "retained"
    return config, registry, article, data, ledger


class RuntimeCollectionSummaryTests(unittest.TestCase):
    def test_runtime_reconciliation_preserves_raw_and_never_claims_commit_or_publication(self):
        config, registry, _, data, raw = raw_fixture()
        before = copy.deepcopy(raw)
        bound = reporting._runtime_ledger(raw, json.loads(data), data)
        self.assertEqual(raw, before)
        self.assertEqual(bound["snapshotReconciliation"]["stage"], "runtime-final-snapshot")
        self.assertEqual(bound["publicationBinding"]["snapshotBytesSha256"], reporting.digest(data))
        self.assertIsNone(bound["publicationBinding"]["commitSha"])
        self.assertFalse(bound["publicationBinding"]["publicationVerified"])
        report = reporting.build_report(config, registry, data, raw_ledger=raw)
        public = reporting.public_summary(report)
        self.assertEqual(public["snapshotArticlesSha256"], reporting.digest(data))
        self.assertEqual(public["companies"][0]["currentRun"]["retainedCount"], 1)
        self.assertEqual(public["evidence"], {"scope": "current-run-ledger", "currentRunKind": "runtime-final-snapshot",
            "publicationVerified": False, "deploymentVerified": False})
        self.assertIsNone(public["companies"][0]["displayedCount"])
        self.assertEqual(raw, before)
        # An in-memory runtime binding cannot be presented through --ledger.
        self.assertIsNone(reporting.build_report(config, registry, data, ledger=bound)["companies"][0]["currentRun"])

    def test_final_rebase_bytes_recompute_retention_instead_of_reusing_an_old_hash(self):
        config, registry, _, data, raw = raw_fixture()
        first = reporting.public_summary(reporting.build_report(config, registry, data, raw_ledger=raw))
        changed = json.loads(data)
        changed.update(articles=[], articleCount=0)
        final_bytes = (json.dumps(changed, indent=2) + "\n").encode()
        final = reporting.public_summary(reporting.build_report(config, registry, final_bytes, raw_ledger=raw))
        self.assertNotEqual(first["snapshotArticlesSha256"], final["snapshotArticlesSha256"])
        self.assertEqual(first["companies"][0]["currentRun"]["retainedCount"], 1)
        self.assertEqual(final["companies"][0]["currentRun"]["retainedCount"], 0)
        self.assertEqual(final["companies"][0]["snapshotRetainedCount"], 0)

    def test_failed_stale_future_and_already_bound_ledgers_cannot_be_relabelled_runtime(self):
        for change in (
            {"snapshotStatus": "quality-gate-failed-baseline-retained"},
            {"observedAt": "2026-12-04T05:50:00Z"},
            {"observedAt": "2026-12-05T06:01:00Z"},
            {"publicationBinding": {"commitSha": "a" * 40}},
        ):
            with self.subTest(change=change):
                config, registry, _, data, raw = raw_fixture()
                raw.update(change)
                with self.assertRaisesRegex(ValueError, "current-successful-crawl"):
                    reporting.build_report(config, registry, data, raw_ledger=raw)

    def test_unchanged_articles_use_the_completed_refresh_clock(self):
        config, registry, _, data, raw = raw_fixture()
        snapshot = json.loads(data)
        snapshot["generatedAt"] = "2026-12-01T00:00:00Z"
        snapshot["refreshAudit"] = {"pipelineCompleted": True, "completedAt": "2026-12-05T06:00:00Z"}
        result = reporting.build_report(config, registry, json.dumps(snapshot).encode(), raw_ledger=raw)
        self.assertEqual(result["companies"][0]["currentRun"]["retainedCount"], 1)

    def test_targeted_crawl_does_not_inherit_the_older_full_refresh_clock(self):
        config, registry, _, data, raw = raw_fixture()
        snapshot = json.loads(data)
        snapshot["refreshAudit"] = {"pipelineCompleted": True, "completedAt": "2026-12-05T04:00:00Z"}
        result = reporting.build_report(config, registry, json.dumps(snapshot).encode(), raw_ledger=raw)
        self.assertEqual(result["companies"][0]["currentRun"]["retainedCount"], 1)

    def test_unaccounted_final_identity_aborts_without_rewriting_raw(self):
        config, registry, _, data, raw = raw_fixture()
        before = copy.deepcopy(raw)
        snapshot = json.loads(data)
        snapshot["articles"][0]["source"]["url"] = "https://example.com/different-identity"
        with self.assertRaisesRegex(ValueError, "unaccounted final snapshot identities"):
            reporting.build_report(config, registry, json.dumps(snapshot).encode(), raw_ledger=raw)
        self.assertEqual(raw, before)

    def test_bound_mode_still_requires_the_exact_hash_and_a_commit(self):
        config, registry, _, data, ledger = fixtures()
        valid = reporting.public_summary(reporting.build_report(config, registry, data, ledger=ledger))
        self.assertEqual(valid["evidence"]["currentRunKind"], "committed-snapshot")
        for binding in ({"snapshotBytesSha256": reporting.digest(data), "commitSha": None},
                        {"snapshotBytesSha256": "f" * 64, "commitSha": "a" * 40}):
            ledger["publicationBinding"] = binding
            result = reporting.public_summary(reporting.build_report(config, registry, data, ledger=ledger))
            self.assertIsNone(result["companies"][0]["currentRun"])
            self.assertEqual(result["evidence"]["currentRunKind"], "unavailable")

    def test_index_failure_and_bounded_scan_status_are_public_without_raw_receipts(self):
        config, registry, _, data, raw = raw_fixture()
        snapshot = json.loads(data)
        snapshot["sourceStatus"] = [{"id": "direct", "company": "DeepSeek", "status": "error",
            "lastAttemptAt": "2026-12-05T05:59:00Z", "discovered": 0, "detailAttempted": 0,
            "detailFetchSucceeded": 0, "detailParsedAccepted": 0, "discoveryComplete": False,
            "scanScope": "first-index-page-bounded", "indexFetch": {"status": "access_limited",
            "privateUrl": "https://example.com/?token=secret"}, "error": "private detail"}]
        public = reporting.public_summary(reporting.build_report(config, registry, json.dumps(snapshot).encode(), raw_ledger=raw))
        source = public["companies"][0]["currentRun"]["sourceStageCounters"]["sources"][0]
        self.assertEqual(source["status"], "error")
        self.assertFalse(source["indexFetchSucceeded"])
        self.assertFalse(source["discoveryComplete"])
        self.assertEqual(source["scanScope"], "first-index-page-bounded")
        for private in ("privateUrl", "token=secret", "private detail", "indexFetch\""):
            self.assertNotIn(private, json.dumps(public))

    def test_cli_replaces_previous_run_and_display_counts_and_keeps_private_raw_unchanged(self):
        config, registry, _, data, raw = raw_fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "checkout"
            (root / "public/data").mkdir(parents=True)
            (root / "config").mkdir()
            (root / "config/user_tracking.json").write_text(json.dumps(config))
            (root / "config/company_registry.json").write_text(json.dumps(registry))
            (root / "public/data/articles.json").write_bytes(data)
            output = root / "public/data/prelisting_collection_summary.json"
            private = Path(directory) / "raw.json"
            private.write_text(json.dumps(raw))
            before = private.read_bytes()
            with patch.object(reporting, "ROOT", root), contextlib.redirect_stdout(io.StringIO()):
                reporting.main(["--raw-ledger", str(private), "--public-output", str(output)])
                self.assertEqual(json.loads(output.read_bytes())["companies"][0]["currentRun"]["retainedCount"], 1)
                reporting.main(["--public-output", str(output)])
            self.assertEqual(private.read_bytes(), before)
            public = json.loads(output.read_bytes())
            self.assertEqual(public["evidence"]["currentRunKind"], "unavailable")
            self.assertIsNone(public["batchObservedAt"])
            self.assertTrue(all(row["currentRun"] is None and row["displayedCount"] is None for row in public["companies"]))
            self.assertNotIn("rawCandidates", output.read_text())
            self.assertNotIn("ledgerSha256", output.read_text())


class SummaryWorkflowPublicationTests(unittest.TestCase):
    def test_full_initial_and_rebased_writes_stage_a_fresh_summary(self):
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/scheduled-sync.yml").read_text()
        writer = text.split("- name: Commit semantically changed public data", 1)[1]
        paths = writer.split("DATA_PATHS=(", 1)[1].split(")", 1)[0]
        self.assertIn("public/data/prelisting_collection_summary.json", paths)
        before, after = writer.split('git rebase "$target_ref"', 1)
        report = "python -m tools.full_refresh_candidate_audit summary"
        self.assertLess(before.index(report), before.index("SEMANTIC_JSON="))
        self.assertLess(after.index("python tools/finalize_full_refresh.py"), after.index(report))
        self.assertLess(after.index(report), after.index('git add "${DATA_PATHS[@]}"'))
        self.assertNotIn("--raw-ledger", writer)


if __name__ == "__main__":
    unittest.main()
