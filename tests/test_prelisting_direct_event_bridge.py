"""Regression tests for the four-company direct-to-existing evidence bridge."""
import copy
import json
import unittest
from pathlib import Path
from tools import audit_prelisting_direct_event_bridge as b

ROOT = Path(__file__).resolve().parents[1]


class TestDirectEventBridge(unittest.TestCase):
    fixtures = None

    @classmethod
    def setUpClass(cls):
        if cls.fixtures is None:
            cls.fixtures = {k: json.loads((ROOT / p).read_text(encoding="utf-8"))
                            for k, p in b.PATHS.items()}

    def setUp(self):
        self.data = copy.deepcopy(self.fixtures)

    def build(self):
        return b.build(**self.data)

    def test_frozen_evidence_counts_and_replay(self):
        r = self.build()
        self.assertEqual(r, self.build())
        self.assertEqual(r["summary"]["pairReviews"], 12)
        self.assertEqual(r["summary"]["capitalArticlesReverified"], 4)
        self.assertEqual(r["summary"]["eventRelationCounts"], {
            "same_reported_financing_candidate":5, "held_original_body_unavailable":1,
            "historical_financing_background":1, "keep_separate_reported_financing":2,
            "separate_nonfinancing_capital_progress":3})
        self.assertEqual(len({x["reviewId"] for x in r["pairReviews"]}), 12)

    def test_owner_scope_not_expanded(self):
        r = self.build()
        self.assertTrue(all(not p["newPairOwnerApproval"] and p["canonicalEventId"] is None
                            and not p["goldEligible"] and not p["amountAdditionPermitted"] for p in r["pairReviews"]))
        self.assertEqual(r["automaticEventMerges"], 0)
        self.assertIsNone(r["summary"]["actualTransactionCount"])

    def test_reprint_origin_not_independent(self):
        p = next(x for x in self.build()["pairReviews"] if x["existingSourceId"] == "remaining-five-shanshu-tmt")
        self.assertEqual(p["sourceIndependence"], "same_content_republication_not_independent")
        self.assertTrue(p["contentComparison"]["publisherContainedInReprint"])

    def test_missing_body_blocks_bridge(self):
        self.data["live"]["receipts"][0]["fetch"]["status"] = "access_limited"
        with self.assertRaises(ValueError):
            self.build()

    def test_changed_body_blocks_bridge(self):
        self.data["live"]["receipts"][0]["bodySha256"] = "a"*64
        with self.assertRaises(ValueError):
            self.build()

    def test_missing_marker_blocks_bridge(self):
        self.data["live"]["receipts"][0]["observedClaimMarkers"] = []
        with self.assertRaises(ValueError):
            self.build()

    def test_reprint_containment_required(self):
        self.data["live"]["publisherComparison"]["comparison"]["publisherContainedInReprint"] = False
        with self.assertRaises(ValueError):
            self.build()

    def test_prior_approval_scope_mismatch(self):
        s = next(x for x in self.data["relations"]["ownerRelationScopes"]
                 if x["scopeId"] == "review-sugarscience-d-202611")
        s["sourceIds"].append("fixed-26")
        with self.assertRaises(ValueError):
            self.build()

    def test_prior_round_conflict_blocks_bridge(self):
        next(c for c in self.data["cards"]["cards"] if c["queueIndex"] == 13)["bodySupportedFieldCandidates"]["roundText"] = "A"
        with self.assertRaises(ValueError):
            self.build()

    def test_unavailable_original_not_promoted(self):
        p = next(x for x in self.build()["pairReviews"] if x["existingSourceId"] == "fixed-26")
        self.assertEqual(p["eventRelationProposal"], "held_original_body_unavailable")

    def test_supplemental_amount_scope_change_rejected(self):
        next(s for s in self.data["supplemental"]["supplementalSources"]
             if s["evidenceId"] == "remaining-five-shanshu-tmt")["amountScope"]["scope"] = "aggregate"
        with self.assertRaises(ValueError):
            self.build()

    def test_nonfinancing_and_historical_amount_separated(self):
        r = self.build()
        nano = next(x for x in r["directArticles"] if x["company"] == "微纳核芯")
        force = next(x for x in r["directArticles"] if x["company"] == "原力无限")
        self.assertIsNone(nano["claimsAsReported"]["amountAsReported"])
        self.assertIsNone(force["claimsAsReported"]["roundAsReported"])
        self.assertEqual(force["claimsAsReported"]["amountAsReported"], "近亿元")
        self.assertEqual(force["claimsAsReported"]["historicalSeriesAmount"], "近10亿元A轮及A+轮合计")
