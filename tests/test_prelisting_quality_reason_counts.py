"""Synthetic tests only: no raw candidate text, URLs or private ledger data."""
import copy
import unittest

from tools.prelisting_quality_reason_counts import (
    FIELDS, _reason_bucket, public_projection, summarize_quality_reasons,
)


def evaluation(*, score=23, minimum=31, relevant=True, codes=None):
    if codes is None:
        codes = (["irrelevant-to-track"] if not relevant else [])
        if score < minimum:
            codes.append("below-minimum-score")
    return {"score": score, "minimumScore": minimum, "relevant": relevant,
            "gateApplicable": True, "decision": "rejected",
            "occurrences": 1, "reasonCodes": codes}


def candidate(key, items=None):
    d = {"origin": "crawl-accepted", "identity": key,
         "snapshotOutcome": "not-retained-by-crawler", "firstStage": "tracking-quality",
         "privateTitle": "do not publish"}
    if items is not None:
        d["trackingQualityEvaluations"] = items
    return d


def summarize(rows, accepted=None, stage_count=4):
    accepted = set(range(4)) if accepted is None else accepted
    stage = {"Company": {"counts": {"tracking-quality": stage_count}}}
    disposition = {"Company": {"notRetainedByCrawlerCount": stage_count}}
    return summarize_quality_reasons(
        {"candidates": rows}, {"Company": accepted}, disposition, stage,
        ledger_key=lambda x: x.get("identity"),
        first_removal_stage=lambda x: x.get("firstStage"),
    )["Company"], disposition["Company"], stage["Company"]


class QualityReasonProjectionTest(unittest.TestCase):
    def test_reason_categories_are_disjoint_and_conserved(self):
        rows = [candidate(0, [evaluation(score=45, relevant=False)]),
                candidate(1, [evaluation(score=19)]),
                candidate(2, [evaluation(score=19, relevant=False)]),
                candidate(3)]
        value, disp, stages = summarize(rows)
        self.assertEqual(value["counts"], dict(zip(FIELDS, [1, 1, 1, 1])))
        self.assertEqual(sum(value["counts"].values()), 4)
        self.assertEqual(public_projection(value, disp, stages), value)
        self.assertNotIn("privateTitle", str(value))

    def test_duplicate_same_identity_is_counted_once(self):
        x = candidate(0, [evaluation(score=19)])
        value, disp, stages = summarize([x, dict(x)], accepted={0}, stage_count=1)
        self.assertEqual(value["counts"]["belowMinimumOnlyCount"], 1)
        self.assertEqual(public_projection(value, disp, stages), value)

    def test_conflicting_evaluations_return_unknown(self):
        x = candidate(0, [evaluation(score=19), evaluation(score=45, relevant=False)])
        value, _, _ = summarize([x], accepted={0}, stage_count=1)
        self.assertEqual(value["counts"]["unknownCount"], 1)

    def test_no_fake_reason_for_nonrejected_or_malformed_evaluations(self):
        for override in ({"decision": "accepted"}, {"gateApplicable": False},
                         {"score": True}, {"minimumScore": -5},
                         {"reasonCodes": ["private-detail"]},
                         {"reasonCodes": ["below-minimum-score", "below-minimum-score"]},
                         {"occurrences": 0}):
            with self.subTest(override=override):
                item = {**evaluation(score=19), **override}
                self.assertEqual(_reason_bucket(candidate(0, [item])), "unknownCount")

    def test_unknown_if_stage_count_and_observations_differ(self):
        x = candidate(0, [evaluation(score=19)])
        value, _, _ = summarize([x], accepted={0}, stage_count=2)
        self.assertIsNone(value)

    def test_public_projection_rejects_leaks_and_invalid_counts(self):
        x = candidate(0, [evaluation(score=19)])
        value, disp, stages = summarize([x], accepted={0}, stage_count=1)
        for bad in ({"privateScore": 19}, {"counts": {**value["counts"], "unknownCount": -1}},
                    {"counts": {**value["counts"], "unknownCount": True}},
                    {"scope": "unreviewed"}):
            with self.subTest(bad=bad):
                m = copy.deepcopy(value)
                m.update(bad)
                self.assertIsNone(public_projection(m, disp, stages))

    def test_nonquality_stage_does_not_infer_rejection_reason(self):
        x = candidate(0, [evaluation(score=19)])
        x["firstStage"] = "title-dedup"
        value, _, _ = summarize([x], accepted={0}, stage_count=1)
        self.assertIsNone(value)


if __name__ == "__main__":
    unittest.main()
