import copy
import unittest

from tools import prelisting_relation_review as review


def fixture():
    sources = [
        {"sourceId": s, "taskId": "task-"+s, "company": ["样本"] if s=="c" else "样本",
         "url": "https://example.test/"+("a" if s=="d" else s)}
        for s in "abcd"
    ]
    topics = [
        {"researchTopicId": "t1", "label": "第一轮", "roundAsReported": "C",
         "amountAsReported": "10亿元", "amountScope": "single_round", "sourceIds": ["a","b","c","d"],
         "disclosedDates": ["2026-11-01"], "exactClosingDate": None, "canonicalEventId": None},
        {"researchTopicId": "t2", "label": "第二轮", "roundAsReported": "C＋轮",
         "amountAsReported": "数亿元", "amountScope": "single_round", "sourceIds": ["c"],
         "disclosedDates": ["2026-11-02"], "exactClosingDate": None, "canonicalEventId": None},
        {"researchTopicId": "t3", "label": "累计", "roundAsReported": "C、C+",
         "amountAsReported": "累计20亿元", "amountScope": "annual_series_total", "sourceIds": ["a"],
         "disclosedDates": [], "exactClosingDate": None, "canonicalEventId": None},
    ]
    owner = {"commentUrl": "https://example.test/review", "commentId": 1}
    catalog = {"researchOnly": True, "notForAutomatedIngestion": True,
               "sources": sources, "companies": [{"company": "样本", "researchTopics": topics}]}
    overlay = {
        "summary": {"goldPromotions": 0, "canonicalEventIdsAssigned": 0},
        "records": [{"taskId": "owner-ab", "taskType": "cross_media_event_identity_review",
                     "company": "样本", "sourceReviewWorkItemIds": ["task-a","task-b"],
                     "sameEventDecision": "same_event", "scopeStatus": "owner_comment_same_event_accepted",
                     "scope": "exact pair only", "ownerReview": owner, "canonicalEventId": None,
                     "fullyAdjudicated": False, "goldEligible": False}],
        "supplementalOwnerRelationNotes": [{"company": "样本",
                     "sourceReviewWorkItemIds": ["task-b","task-c","task-d"],
                     "decision": "same_financing_candidate_for_review", "scope": "group only",
                     "ownerReview": owner, "canonicalEventId": None}],
    }
    return catalog, overlay


class ReviewTests(unittest.TestCase):
    def test_round_suffix_preserved(self):
        self.assertEqual([review.single_round(x) for x in ("C轮", "C＋轮", "C++轮", "C+++轮")],
                         ["C","C+","C++","C+++"])
        self.assertEqual(review.single_round("天使++轮"), "天使++")
        self.assertEqual(review.single_round("Pre-B（战略融资）"), "PRE-B")
        self.assertIsNone(review.single_round("B3、B4"))
        self.assertIsNone(review.single_round("战略融资（本篇未标C）"))

    def test_exact_pair_only_and_no_transitive_approval(self):
        c,o = fixture()
        report = review.build_relation_review(c,o)
        rows = {tuple(x["sourceIds"]): x for x in report["sourcePairReviews"]}
        self.assertEqual(rows[("a","b")]["reviewStatus"], "owner_scoped_same_event_pair")
        self.assertEqual(rows[("a","c")]["reviewStatus"], "same_research_topic_requires_review")
        self.assertEqual(rows[("b","c")]["reviewStatus"], "owner_group_scope_not_pair_approval")
        self.assertEqual(rows[("a","d")]["sourceIndependence"], "same_exact_resource")
        self.assertEqual(rows[("b","c")]["sourceIndependence"], "not_adjudicated")
        self.assertEqual(report["summary"]["ownerExactFrozenPairApprovals"], 1)
        self.assertEqual(report["summary"]["ownerSupplementalRelationScopes"], 1)

    def test_aggregate_round_and_dates_protected(self):
        c,o = fixture()
        report = review.build_relation_review(c,o)
        rows = {tuple(x["researchTopicIds"]): x for x in report["crossTopicReviews"]}
        self.assertIn("distinct_reported_round_labels_keep_separate", rows[("t1","t2")]["reviewReasons"])
        self.assertIn("shared_source_does_not_establish_event_identity", rows[("t1","t2")]["reviewReasons"])
        self.assertIn("aggregate_or_series_not_additive", rows[("t1","t3")]["reviewReasons"])
        self.assertTrue(all(not x["amountAdditionPermitted"] for x in rows.values()))
        self.assertTrue(all(t["exactClosingDate"] is None for x in rows.values() for t in x["topics"]))
        self.assertIsNone(report["summary"]["actualTransactionCount"])
        self.assertIsNone(report["summary"]["actualFinancingAmount"])

    def test_order_independent_and_inputs_preserved(self):
        c,o = fixture()
        before = copy.deepcopy((c,o))
        a = review.build_relation_review(c,o)
        self.assertEqual((c,o), before)
        c["sources"].reverse()
        c["companies"][0]["researchTopics"].reverse()
        for t in c["companies"][0]["researchTopics"]:
            t["sourceIds"].reverse()
        self.assertEqual(a, review.build_relation_review(c,o))

    def test_invalid_source_or_approval_rejected(self):
        c,o = fixture()
        c["companies"][0]["researchTopics"][0]["sourceIds"].append("unknown")
        with self.assertRaises(ValueError):
            review.build_relation_review(c,o)
        c,o = fixture()
        o["records"][0]["sourceReviewWorkItemIds"].append("task-c")
        with self.assertRaises(ValueError):
            review.build_relation_review(c,o)

    def test_no_promotions_or_gold(self):
        c,o = fixture()
        report = review.build_relation_review(c,o)
        for row in report["ownerRelationScopes"] + report["sourcePairReviews"] + report["crossTopicReviews"]:
            self.assertIsNone(row["canonicalEventId"])
            self.assertFalse(row["goldEligible"])
        for key in ("productionWrites", "newFrozenTasks", "goldPromotions", "canonicalEventIdsAssigned"):
            self.assertEqual(report["summary"][key], 0)


if __name__ == "__main__":
    unittest.main()
