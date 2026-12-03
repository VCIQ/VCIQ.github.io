import copy
import unittest

from tools.audit_retention_coverage import comparison_receipt, verify_index


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.plan = {"planSha256": "a" * 64, "plannedSources": 4,
                     "shardIndex": None, "selectedSourceIds": ["a", "b", "c", "d"]}
        self.report = {"feedPlan": {"planSha256": "a" * 64, "shardSize": 2,
                                    "shardIndex": 1, "selectedSourceIds": ["c", "d"]},
                       "passed": True, "statusCoverage": {"allSelectedStatusRowsPresent": True},
                       "observedAt": "2026-12-03T02:00:00Z", "inputSha256": "b" * 64,
                       "sources": [{"id": "d", "status": "error", "accepted": 0},
                                   {"id": "c", "status": "ok", "accepted": 2}],
                       "allSelectedSourcesHealthy": False,
                       "rawParserIdentityCoverage": {"uniqueCrawlAcceptedIdentities": 2,
                                                     "matchedRawParserIdentities": 2,
                                                     "unmatchedRawParserIdentities": 0},
                       "reconciliation": {"articleCount": 12, "matchedArticleCount": 12,
                                          "unmatchedArticleCount": 0}}
        self.index = {"schemaVersion": 1, "kind": "feed-shadow-coverage-index",
                      "planSha256": "a" * 64, "plannedSources": 4,
                      "historicalSummaryRanges": [{"start": 0, "stop": 2, "reviewRef": "review"}],
                      "comparisonReceipts": [comparison_receipt(self.report, tested_tree="c" * 40)]}

    def test_coverage_does_not_imply_health_or_full_snapshot(self):
        result = verify_index(self.index, self.plan)
        self.assertEqual(result["distinctComparedSources"], 4)
        self.assertEqual(result["detailedReceiptSourceStatuses"], {"ok": 1, "error": 1})
        self.assertTrue(result["allSourcesCompared"])
        self.assertFalse(result["simultaneousFullSourceSnapshotVerified"])
        self.assertFalse(result["durablePrivateArchiveVerified"])

    def test_overlaps_and_plan_drift_rejected(self):
        index = copy.deepcopy(self.index)
        index["comparisonReceipts"].append(copy.deepcopy(index["comparisonReceipts"][0]))
        with self.assertRaisesRegex(ValueError, "overlap"):
            verify_index(index, self.plan)
        with self.assertRaisesRegex(ValueError, "plan changed"):
            verify_index(self.index, {**self.plan, "planSha256": "d" * 64})

    def test_wrong_source_and_unreconciled_receipt_rejected(self):
        for field, value in (("selectedIdsSha256", "f" * 64),
                             ("finalReconciliation", {"articleCount": 12, "matchedArticleCount": 11,
                                                      "unmatchedArticleCount": 1}),
                             ("allSelectedSourcesHealthy", True)):
            index = copy.deepcopy(self.index)
            index["comparisonReceipts"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_index(index, self.plan)

    def test_failed_capture_not_credited(self):
        with self.assertRaises(ValueError):
            comparison_receipt({**self.report, "passed": False}, tested_tree="c" * 40)
        with self.assertRaises(ValueError):
            comparison_receipt({**self.report, "sources": self.report["sources"][:1]},
                               tested_tree="c" * 40)

    def test_explicit_position_range_receipt_matches_shard_receipt(self):
        report = copy.deepcopy(self.report)
        report["feedPlan"].update(positionRange=[2, 4], shardSize=None, shardIndex=None)
        receipt = comparison_receipt(report, tested_tree="c" * 40)
        self.assertEqual(receipt, self.index["comparisonReceipts"][0])
        report["feedPlan"]["positionRange"] = [1, 4]
        with self.assertRaisesRegex(ValueError, "invalid indexed range"):
            comparison_receipt(report, tested_tree="c" * 40)

    def test_partial_isolated_capture_cannot_earn_coverage(self):
        report = {**self.report, "sourceIsolation": {"complete": False}}
        with self.assertRaisesRegex(ValueError, "incomplete isolated worker"):
            comparison_receipt(report, tested_tree="c" * 40)
