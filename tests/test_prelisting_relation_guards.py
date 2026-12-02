"""Regression of the reusable relation guard layer against pinned real evidence."""
import copy
import json
import unittest
from pathlib import Path
from tools import audit_prelisting_relation_guards as g

ROOT = Path(__file__).resolve().parents[1]


class TestRelationGuards(unittest.TestCase):
    fixtures = None

    @classmethod
    def setUpClass(cls):
        if cls.fixtures is None:
            cls.fixtures = {k:json.loads((ROOT/v).read_text(encoding="utf-8"))
                            for k,v in g.PATHS.items()}

    def setUp(self):
        self.inputs = copy.deepcopy(self.fixtures)

    def build(self):
        return g.build(**self.inputs)

    def topic(self, result, topic_id):
        return next(t for t in result["topicProfiles"] if t["researchTopicId"] == topic_id)

    def source_pair(self, result, ids):
        return next(p for p in result["sourcePairReviews"] if p["sourceIds"] == sorted(ids))

    def test_full_real_catalog_and_repeat(self):
        a=self.build()
        self.assertEqual(a,self.build())
        s=a["summary"]
        self.assertEqual((s["companies"],s["researchTopicsNotTransactions"],s["sourceInventoryRows"]),(42,69,169))
        self.assertEqual((s["sourcePairRows"],s["crossTopicRows"],s["directBridgeRows"],s["crossCompanySharedResourceRows"]),(65,38,12,1))
        self.assertEqual(s["relationRows"],116)
        self.assertEqual(s["preservedExactOwnerPairApprovals"],3)

    def test_no_event_promotions_or_amount_aggregation(self):
        r=self.build()
        for key in g.ZERO:
            self.assertEqual(r[key],0)
        self.assertIsNone(r["summary"]["actualTransactionCount"])
        self.assertIsNone(r["summary"]["actualFinancingAmount"])
        for p in r["sourcePairReviews"]+r["crossTopicReviews"]+r["directBridgeReviews"]+r["sharedResourceReviews"]:
            self.assertIsNone(p["canonicalEventId"])
            self.assertFalse(p["goldEligible"])
            self.assertFalse(p["amountAdditionPermitted"])

    def test_existing_matrix_rebuilt_not_silently_changed(self):
        self.inputs["relations"]["sourcePairReviews"][0]["reviewStatus"]="invented"
        with self.assertRaises(ValueError):
            self.build()

    def test_exact_owner_scope_only(self):
        r=self.build()
        a=self.source_pair(r,["fixed-25","fixed-27"])
        b=self.source_pair(r,["fixed-51","fixed-52"])
        self.assertTrue(a["preservedExactOwnerApproval"])
        self.assertFalse(b["preservedExactOwnerApproval"])
        self.assertIn("owner_group_not_pair_approval",b["guardFlags"])
        self.assertTrue(all(not p["newPairOwnerApproval"] for p in r["directBridgeReviews"]))

    def test_prior_candidate_scope_does_not_promote(self):
        p=self.source_pair(self.build(),["fixed-13","fixed-14"])
        self.assertEqual(p["disposition"],"preserve_owner_candidate_only")
        self.assertFalse(p["preservedExactOwnerApproval"])

    def test_exact_same_url_distinct_company_tasks(self):
        p=self.build()["sharedResourceReviews"][0]
        self.assertEqual(p["sourceIds"],["fixed-06","fixed-22"])
        self.assertEqual(p["companiesBySource"],[["共绩科技"],["开源中国"]])
        self.assertEqual(p["sourceIndependence"],"not_independent_same_resource")

    def test_canonical_related_body_is_not_second_original(self):
        p=self.source_pair(self.build(),["fixed-39","fixed-40"])
        self.assertEqual(p["disposition"],"same_resource_or_related_body_not_independent")
        self.assertEqual(p["sourceIndependence"],"not_independent_same_resource")
        self.assertIn("related_body_not_exact_original",p["sourceAccessClasses"])

    def test_historical_financing_background(self):
        p=self.source_pair(self.build(),["fixed-37","fixed-38"])
        self.assertEqual(p["disposition"],"historical_background_only")
        self.assertFalse(p["reportedFieldMatch"])

    def test_reprint_kept_in_origin_dimension(self):
        p=next(p for p in self.build()["directBridgeReviews"]
               if p["sourceOriginRelation"]=="verified_reprint_containment")
        self.assertEqual(p["sourceIndependence"],"same_content_republication_not_independent")
        self.assertFalse(p["newPairOwnerApproval"])

    def test_plus_rounds_not_collapsed(self):
        for a,b in [("C","C+"),("C+","C++"),("C++","C+++"),("B3","B4"),("天使+","天使++")]:
            self.assertNotEqual(g.round_label(a),g.round_label(b))
        self.assertEqual(g.round_label("B＋轮"),"B+")
        self.assertIsNone(g.round_label("C、C+"))

    def test_aggregate_and_proposal_overlap(self):
        r=self.build()
        a=self.topic(r,"research-qinghe-year-series")
        b=self.topic(r,"research-qinghe-proposal")
        self.assertIn("aggregate_or_series",a["guardFlags"])
        self.assertIn("proposed_amount_not_payment_evidence",b["guardFlags"])
        self.assertIn("overlap_unresolved",a["guardFlags"])
        self.assertTrue(all(p["disposition"]=="resolve_label_or_overlap_keep_separate"
                            for p in r["crossTopicReviews"] if p["company"]=="青禾晶元"))

    def test_combined_amount_scope_keeps_both_flags(self):
        self.assertEqual(g.amount_scope_flags("single_investor_proposed_subscription"),
                         ["single_investor_not_round_total","proposed_amount_not_payment_evidence"])

    def test_sunwoda_payment_scope(self):
        r=self.build()
        a=self.topic(r,"research-sunwoda-c")
        b=self.topic(r,"research-sunwoda-cppp")
        self.assertIn("payment_evidence_scope_limited",a["guardFlags"])
        self.assertIn("proposed_amount_not_payment_evidence",a["guardFlags"])
        self.assertIn("payment_evidence_scope_limited",b["guardFlags"])
        self.assertNotIn("proposed_amount_not_payment_evidence",b["guardFlags"])
        self.assertIsNone(a["exactClosingDate"])
        self.assertIsNone(b["exactClosingDate"])

    def test_round_conflict_not_auto_resolved(self):
        t=self.topic(self.build(),"research-six-07")
        self.assertIn("round_label_conflict",t["guardFlags"])
        self.assertIn("primary_or_round_evidence_unresolved",t["guardFlags"])
        self.assertIsNone(t["singleRoundLabel"])

    def test_outbound_investment_not_own_financing(self):
        t=self.topic(self.build(),"research-six-09")
        self.assertIn("not_established_as_own_financing",t["guardFlags"])

    def test_amount_wording_preserves_qualifier_and_currency(self):
        self.assertEqual(g.normalized_amount_text("本轮 数千万元"),"数千万元")
        self.assertNotEqual(g.normalized_amount_text("近10亿元"),g.normalized_amount_text("10亿元"))
        self.assertNotEqual(g.normalized_amount_text("超10亿元"),g.normalized_amount_text("10亿元"))
        self.assertNotEqual(g.normalized_amount_text("10亿元"),g.normalized_amount_text("10亿美元"))
        self.assertNotEqual(g.normalized_amount_text("10亿元"),g.normalized_amount_text("10亿元人民币"))

    def test_unknown_access_is_fail_closed(self):
        self.assertEqual(g.access_class({"accessEvidence":"mystery"}),"unverified_or_unclassified_access")
        self.assertEqual(g.access_class({"accessEvidence":{"status":"readable","directBodyAvailable":False}}),"lead_or_inaccessible")

    def test_not_infer_same_resource_from_url_normalization(self):
        a={"url":"https://example.org/a?q=1"}
        b={"url":"https://example.org/a?q=2"}
        self.assertEqual(g.resource_relation(a,b),"origin_unresolved")
        self.assertEqual(g.resource_relation({"url":"https://example.org/a/"},{"url":"https://example.org/a"}),"origin_unresolved")

    def test_missing_original_cannot_supply_current_fields(self):
        s=next(s for s in self.inputs["catalog"]["sources"] if s["sourceId"]=="fixed-40")
        c=next(c for c in self.inputs["cards"]["cards"] if c["queueIndex"]==40)
        self.assertIsNone(g.explicit_current_fields(s,c))

    def test_no_round_from_title(self):
        s=next(s for s in self.inputs["catalog"]["sources"] if s["sourceId"]=="fixed-09")
        c=next(c for c in self.inputs["cards"]["cards"] if c["queueIndex"]==9)
        self.assertIsNotNone(g.explicit_current_fields(s,c))
        c["bodySupportedFieldCandidates"]["roundText"]=None
        self.assertIsNone(g.explicit_current_fields(s,c))

    def test_historical_or_cumulative_amount_not_current_match(self):
        s=next(s for s in self.inputs["catalog"]["sources"] if s["sourceId"]=="fixed-09")
        c=next(c for c in self.inputs["cards"]["cards"] if c["queueIndex"]==9)
        c["bodySupportedFieldCandidates"]["amountClaims"][0]["scope"]="multiple_rounds_cumulative"
        self.assertIsNone(g.explicit_current_fields(s,c))

    def test_bridge_approval_injection_rejected(self):
        self.inputs["bridge"]["pairReviews"][0]["newPairOwnerApproval"]=True
        with self.assertRaises(ValueError):
            self.build()

    def test_bridge_wrong_company_rejected(self):
        self.inputs["bridge"]["pairReviews"][0]["company"]="其他企业"
        with self.assertRaises(ValueError):
            self.build()

    def test_matched_fields_still_not_event_identity(self):
        matches=[p for p in self.build()["sourcePairReviews"]
                 if p["disposition"]=="reported_round_and_amount_match_candidate_only"]
        self.assertEqual(len(matches),2)
        self.assertTrue(all(p["reportedFieldMatch"] and not p["newPairOwnerApproval"]
                            and p["canonicalEventId"] is None for p in matches))
