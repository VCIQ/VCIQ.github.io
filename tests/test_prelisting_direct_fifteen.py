"""Fifteen-company ledger regressions from retained real scan receipts."""
import copy
import json
import unittest
from datetime import date
from pathlib import Path
from tools import audit_prelisting_direct_fifteen as f

DOCS = Path(__file__).resolve().parents[1] / "docs"


class TestFifteenCompanyLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = json.loads((DOCS / "prelisting-direct-fourteen-shadow-20261202.json").read_text(encoding="utf-8"))
        cls.new = json.loads((DOCS / "prelisting-direct-cohort5-shadow-20261202.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.scans = [copy.deepcopy(self.old[k]) for k in ("rawTwo", "rawFive", "rawThird", "rawFourth")]
        self.scans.append(copy.deepcopy(self.new))
        self.prior = copy.deepcopy(self.old["state"])
        self.gong = self.scans[-1]["firstParty"]
        self.row = next(r for r in self.gong["articles"] if r["status"] == "review_candidate")
        self.context = next(r for r in self.gong["articles"] if r["status"] == "context_only")
        self.alias = self.gong["aliasReceipts"][0]

    def run_scan(self):
        return f.reconcile(*self.scans, previous=self.prior)

    def baseline(self):
        self.prior = self.run_scan()["nextState"]
        return copy.deepcopy(self.prior)

    def gong_result(self, r):
        return next(s for s in r["articleSites"] if s["company"] == f.COMPANY)

    def test_migration_preserves_fourteen_state(self):
        state = f.migrate(self.prior, date(2026, 12, 2))
        self.assertEqual(state["baseState"], self.prior)
        self.assertEqual(state["gongState"]["entries"], {})
        self.assertEqual(state["gongState"]["contextEntries"], {})

    def test_import_and_exact_replay(self):
        a = self.run_scan()
        self.assertTrue(a["allBoundedScansComplete"])
        self.assertEqual((a["articleCompanyCount"], a["changelogCompanyCount"]), (14, 1))
        self.assertEqual((a["retainedArticleReceipts"], a["retainedChangelogSections"], a["retainedTechnicalContextReceipts"]), (25, 1, 1))
        self.assertEqual(self.gong_result(a)["newUrls"], 1)
        self.assertEqual(self.gong_result(a)["newAliasUrls"], 1)
        self.prior = a["nextState"]
        b = self.run_scan()
        self.assertEqual(a["nextState"], b["nextState"])
        self.assertEqual(sum(s["newUrls"] for s in b["articleSites"]), 0)
        self.assertEqual(self.gong_result(b)["unchangedContextReceipts"], 1)
        self.assertEqual(self.gong_result(b)["newAliasUrls"], 0)

    def test_supplementary_never_ingested(self):
        a = self.run_scan()["nextState"]["gongState"]
        self.assertEqual(len(a["entries"]), 1)
        self.assertEqual(len(a["contextEntries"]), 1)
        self.assertEqual(len(next(iter(a["contextEntries"].values()))["observedUrls"]), 2)

    def test_alias_fingerprint_mismatch(self):
        self.alias["bodySha256"] = "a" * 64
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_alias_wrong_target(self):
        self.alias["retainedUrl"] = self.row["url"]
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_scope_forgery_rejected(self):
        self.context["contentScope"] = "company_operating_update"
        self.context["status"] = "review_candidate"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_gold_rejected(self):
        self.row["goldEligible"] = True
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_index_count_contradiction_rejected(self):
        self.gong["eligibleForDetail"] += 1
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_url_scope_rejected(self):
        self.row["url"] = self.row["url"].replace("suanli.cn", "example.org")
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_html_only_change(self):
        self.baseline()
        self.row["htmlSha256"] = "a" * 64
        r = self.run_scan()
        self.assertEqual(self.gong_result(r)["htmlOnlyChangedUrls"], 1)
        self.assertEqual(self.gong_result(r)["newPendingObservations"], 0)

    def test_material_revision_and_replay_preserve_baseline(self):
        a = self.baseline()
        self.row["bodySha256"] = "b" * 64
        r = self.run_scan()
        self.assertEqual(self.gong_result(r)["newPendingObservations"], 1)
        self.assertEqual(a["gongState"]["entries"], r["nextState"]["gongState"]["entries"])
        self.prior = r["nextState"]
        self.row["htmlSha256"] = "c" * 64
        self.assertEqual(self.gong_result(self.run_scan())["repeatedPendingObservations"], 1)

    def test_context_scope_change_held(self):
        a = self.baseline()
        self.context["title"] = self.context["indexTitle"] = "共绩算力更新"
        self.context["contentScope"] = "company_operating_update"
        self.context["status"] = "review_candidate"
        self.alias["title"] = self.alias["indexTitle"] = self.context["title"]
        self.alias["contentScope"] = self.context["contentScope"]
        r = self.run_scan()
        self.assertEqual(self.gong_result(r)["newPendingObservations"], 1)
        self.assertEqual(r["retainedArticleReceipts"], 25)
        self.assertEqual(a["gongState"]["contextEntries"], r["nextState"]["gongState"]["contextEntries"])

    def test_failed_index_preserves_all(self):
        a = self.baseline()
        self.gong.update(indexFetch={"status":"access_limited","http":"429"}, articles=[],
                         aliasReceipts=[], heldDetails=[], detailRouteVerified=False, status="access_limited")
        for scan in self.scans:
            scan["asOf"] = "2026-12-03"
        r = self.run_scan()
        self.assertEqual(self.gong_result(r)["status"], "access_limited")
        self.assertFalse(r["allBoundedScansComplete"])
        self.assertEqual(a["gongState"]["entries"], r["nextState"]["gongState"]["entries"])
        self.assertEqual(a["gongState"]["contextEntries"], r["nextState"]["gongState"]["contextEntries"])
        self.assertEqual(a["gongState"]["lastCompleteBoundedScanAsOf"], r["nextState"]["gongState"]["lastCompleteBoundedScanAsOf"])

    def test_absent_alias_retains_observation(self):
        a = self.baseline()
        self.gong["aliasReceipts"] = []
        self.gong["scopedDetailUrls"] -= 1
        self.gong["eligibleForDetail"] -= 1
        r = self.run_scan()
        self.assertEqual(a["gongState"]["contextEntries"], r["nextState"]["gongState"]["contextEntries"])

    def test_new_alias_does_not_duplicate_candidate(self):
        self.baseline()
        extra = copy.deepcopy(self.row)
        extra["url"] = extra["url"].replace("/2026/", "/2026/" + "a"*26 + "/")
        extra["pathDepth"] = 3
        extra["retainedUrl"] = self.row["url"]
        extra["status"] = "duplicate_body_alias"
        self.gong["aliasReceipts"].append(extra)
        self.gong["eligibleForDetail"] += 1
        self.gong["scopedDetailUrls"] += 1
        r = self.run_scan()
        self.assertEqual(self.gong_result(r)["newAliasUrls"], 1)
        self.assertEqual(self.gong_result(r)["newUrls"], 0)
        self.assertEqual(r["retainedArticleReceipts"],25)

    def test_different_scan_dates_rejected(self):
        self.scans[-1]["asOf"] = "2026-12-03"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_old_mode_downgrade_rejected(self):
        a = self.baseline()
        with self.assertRaises(ValueError):
            f.base.migrate(a,date(2026,12,2))
