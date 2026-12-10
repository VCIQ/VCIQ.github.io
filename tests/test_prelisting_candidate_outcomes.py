"""Synthetic identity reconciliation; no network or private candidate data."""
import copy
import json
import unittest

from tools.article_candidate_ledger import identity
from tools.prelisting_collection_report import (
    CANDIDATE_OUTCOMES, build_report, digest, public_summary,
)


def key(article):
    return dict(zip(("articleId", "sourceId", "urlSha256"), identity(article)))


def article(i, company="DeepSeek"):
    return {"id": "fixture-" + str(i), "sourceId": "fixture", "company": company,
            "title": "Synthetic fixture", "publishedAt": "2026-12-05",
            "source": {"url": "https://example.org/fixture/" + str(i)}}


def fixture():
    config = {"tracks": [
        {"slug": "track-jq5v2n", "name": "拟上市重点企业", "enabled": True,
         "sampleCompanies": ["DeepSeek"] + [f"重点企业{i}" for i in range(1, 20)]},
        {"slug": "track-6l9y0y", "name": "拟上市观察企业", "enabled": True,
         "sampleCompanies": [f"观察企业{i}" for i in range(22)]},
    ]}
    registry = {"companies": [{"name": "DeepSeek", "slug": "deepseek", "aliases": []}]}
    snapshot = [article(1), article(2, "其他企业"), article(9)]
    data = json.dumps({"articleCount": len(snapshot), "articles": snapshot,
                       "generatedAt": "2026-12-05T06:00:00Z"}).encode()
    def row(i, status=None, **extra):
        return {**key(article(i)), "origin": "crawl-accepted",
                "initialClassification": {"company": "DeepSeek"},
                "finalStatus": status, **extra}
    ledger = {"schemaVersion": 2, "observedAt": "2026-12-05T05:50:00Z",
              "publicationBinding": {"snapshotBytesSha256": digest(data), "commitSha": "a" * 40},
              "candidates": [
                  row(1, "retained"), row(1, "shared-identity-retained"),
                  row(2, "retained"),
                  row(3, "deduplicated", representative=key(article(9))),
                  row(4, "deduplicated-representative-not-retained", representative=key(article(10))),
                  row(5, "not-retained"), row(6, "retained"),
                  row(7, "not-retained"), row(7, "retained"),
                  row(8, "deduplicated", representative={"articleId": "malformed"}),
                  {**key(article(9)), "origin": "baseline"},
              ], "rawCandidates": []}
    return config, registry, data, ledger


class CandidateOutcomeCountsTest(unittest.TestCase):
    def run_report(self, ledger=None, missing=False):
        cfg, reg, data, default = fixture()
        return build_report(cfg, reg, data, ledger=None if missing else default if ledger is None else ledger)

    def test_disjoint_unique_identity_buckets_and_conservation(self):
        current = self.run_report()["companies"][0]["currentRun"]
        self.assertEqual(current["crawlAcceptedCount"], 8)
        self.assertEqual(current["retainedCount"], 1)
        self.assertEqual(current["candidateOutcomeCounts"],
                         dict(zip(CANDIDATE_OUTCOMES, (1, 1, 1, 1, 1, 1, 2))))
        self.assertEqual(sum(current["candidateOutcomeCounts"].values()), 8)

    def test_unbound_and_stale_ledgers_are_unknown_not_zero(self):
        self.assertIsNone(self.run_report(missing=True)["companies"][0]["currentRun"])
        ledger = fixture()[-1]
        ledger["publicationBinding"]["snapshotBytesSha256"] = "b" * 64
        self.assertIsNone(self.run_report(ledger)["companies"][0]["currentRun"])

    def test_title_only_discovery_does_not_establish_company_retention(self):
        ledger = fixture()[-1]
        for row in ledger["candidates"]:
            if row.get("articleId") == "fixture-2":
                row["initialClassification"] = {"company": "其他企业"}
        ledger["rawCandidates"] = [{"acceptedIdentity": key(article(2)),
                                    "companyMatches": ["DeepSeek"],
                                    "companyMatchMethod": "exact-alias-title-mention-v1"}]
        current = self.run_report(ledger)["companies"][0]["currentRun"]
        self.assertEqual(current["candidateOutcomeCounts"]["retainedWithoutMatchingCompany"], 1)

    def test_public_projection_is_allowlisted_and_rejects_invalid_counts(self):
        report = self.run_report()
        current = report["companies"][0]["currentRun"]
        projected = public_summary(report)["companies"][0]["currentRun"]
        self.assertEqual(projected["candidateOutcomeCounts"], current["candidateOutcomeCounts"])
        self.assertNotIn("retainedArticleIds", projected)
        self.assertNotIn("fixture-1", json.dumps(projected))
        for bad in ({"unreviewedTitle": "secret"}, {"unknown": True}, {"unknown": -1}, {"unknown": 99}):
            modified = copy.deepcopy(report)
            modified["companies"][0]["currentRun"]["candidateOutcomeCounts"].update(bad)
            self.assertIsNone(public_summary(modified)["companies"][0]["currentRun"]["candidateOutcomeCounts"])

    def test_different_representatives_are_ambiguous(self):
        ledger = fixture()[-1]
        duplicate = copy.deepcopy(next(r for r in ledger["candidates"] if r["articleId"] == "fixture-3"))
        duplicate["representative"] = key(article(1))
        ledger["candidates"].append(duplicate)
        current = self.run_report(ledger)["companies"][0]["currentRun"]
        self.assertEqual(current["candidateOutcomeCounts"]["deduplicatedWithRetainedRepresentative"], 0)
        self.assertEqual(current["candidateOutcomeCounts"]["unknown"], 3)

    def test_zero_observed_accepted_is_distinct_from_missing_ledger(self):
        current = self.run_report()["companies"][1]["currentRun"]
        self.assertEqual(current["crawlAcceptedCount"], 0)
        self.assertEqual(current["candidateOutcomeCounts"], dict.fromkeys(CANDIDATE_OUTCOMES, 0))

if __name__ == "__main__":
    unittest.main()
