"""Fourteen-company mixed ledger regressions, using retained real scan receipts."""
import copy
import json
import unittest
from datetime import date
from pathlib import Path
from tools import audit_prelisting_direct_fourteen as f

DOCS = Path(__file__).resolve().parents[1] / "docs"


class TestFourteenSiteLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eleven = json.loads((DOCS / "prelisting-direct-eleven-shadow-20261202.json").read_text(encoding="utf-8"))
        cls.fourth_fixture = json.loads((DOCS / "prelisting-direct-cohort4-shadow-20261202.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.two, self.five, self.third = [copy.deepcopy(self.eleven[k]) for k in ("rawTwo", "rawFive", "rawThird")]
        self.fourth = copy.deepcopy(self.fourth_fixture)
        self.prior = copy.deepcopy(self.eleven["state"])
        self.deep = self.fourth["officialChangelog"]
        self.row = self.deep["sections"][0]
        self.force = next(s for s in self.fourth["sites"] if s["site"] == "force")

    def run_scan(self):
        return f.reconcile(self.two, self.five, self.third, self.fourth, self.prior)

    def baseline(self):
        self.prior = self.run_scan()["nextState"]
        return copy.deepcopy(self.prior)

    def test_migration_preserves_all_previous_sites(self):
        state = f.migrate(self.prior, date(2026,12,2))
        self.assertEqual(state["schemaVersion"], 5)
        self.assertEqual(len(state["articleState"]["sites"]), 13)
        for c, s in self.prior["sites"].items():
            self.assertEqual(state["articleState"]["sites"][c], s)

    def test_first_import_and_repeat(self):
        a = self.run_scan()
        self.assertTrue(a["allBoundedScansComplete"])
        self.assertEqual(a["retainedArticleReceipts"],24)
        self.assertEqual(a["retainedChangelogSections"],1)
        self.assertEqual(sum(s["newUrls"] for s in a["articleSites"]),4)
        self.assertEqual(a["officialChangelog"]["newSections"],1)
        self.prior = a["nextState"]
        b = self.run_scan()
        self.assertEqual(sum(s["newUrls"] for s in b["articleSites"]),0)
        self.assertEqual(sum(s["unchangedUrls"] for s in b["articleSites"]),24)
        self.assertEqual(b["officialChangelog"]["unchangedSections"],1)
        self.assertEqual(a["nextState"],b["nextState"])

    def test_separate_types(self):
        state = self.baseline()
        self.assertNotIn("DeepSeek", state["articleState"]["sites"])
        section = next(iter(state["changelogState"]["entries"].values()))
        self.assertNotIn("publishedAt", section)
        self.assertNotIn("eventDate", section)
        self.assertEqual(section["updateDate"], "2026-11-13")

    def test_changelog_html_only(self):
        self.baseline()
        self.row["htmlSha256"] = "a"*64
        r = self.run_scan()
        self.assertEqual(r["officialChangelog"]["htmlOnlyChangedSections"],1)
        self.assertEqual(r["officialChangelog"]["newPendingObservations"],0)

    def test_changelog_revision_preserves_old(self):
        a = self.baseline()
        self.row["bodySha256"] = "b"*64
        r = self.run_scan()
        self.assertEqual(r["officialChangelog"]["newPendingObservations"],1)
        self.assertEqual(a["changelogState"]["entries"],r["nextState"]["changelogState"]["entries"])
        self.prior = r["nextState"]
        self.row["htmlSha256"] = "c"*64
        self.assertEqual(self.run_scan()["officialChangelog"]["repeatedPendingObservations"],1)

    def test_changelog_title_change(self):
        self.baseline()
        self.row["title"] += " synthetic change"
        self.assertEqual(self.run_scan()["officialChangelog"]["newPendingObservations"],1)

    def test_changelog_rate_limit_preserves(self):
        a = self.baseline()
        self.deep.update(indexFetch={"status":"access_limited","http":"429"},sections=[],sectionRouteVerified=False,status="access_limited")
        for s in (self.two,self.five,self.third,self.fourth):
            s["asOf"]="2026-12-03"
        r=self.run_scan()
        self.assertFalse(r["allBoundedScansComplete"])
        self.assertEqual(r["officialChangelog"]["status"],"access_limited")
        self.assertEqual(a["changelogState"]["entries"],r["nextState"]["changelogState"]["entries"])
        self.assertEqual(a["changelogState"]["lastCompleteBoundedScanAsOf"],r["nextState"]["changelogState"]["lastCompleteBoundedScanAsOf"])

    def test_changelog_empty_preserves(self):
        a=self.baseline()
        self.deep.update(sections=[],sectionRouteVerified=False)
        r=self.run_scan()
        self.assertEqual(r["officialChangelog"]["status"],"no_recent_sections")
        self.assertEqual(a["changelogState"]["entries"],r["nextState"]["changelogState"]["entries"])

    def test_changelog_duplicate_rejected(self):
        self.deep["sections"].append(copy.deepcopy(self.row))
        with self.assertRaises(ValueError):self.run_scan()

    def test_changelog_anchor_date_conflict(self):
        self.row["updateDate"]="2026-11-12"
        with self.assertRaises(ValueError):self.run_scan()

    def test_changelog_article_field_rejected(self):
        self.row["publishedAt"]="2026-11-13"
        with self.assertRaises(ValueError):self.run_scan()

    def test_changelog_gold_rejected(self):
        self.row["goldEligible"]=True
        with self.assertRaises(ValueError):self.run_scan()

    def test_changelog_same_hash_bad_length(self):
        self.baseline()
        self.row["bodyLength"]+=1
        with self.assertRaises(ValueError):self.run_scan()

    def test_changelog_partial_does_not_advance(self):
        a=self.baseline()
        self.deep.update(status="partial",sectionRouteVerified=False,omittedByLimit=1)
        for s in (self.two,self.five,self.third,self.fourth):s["asOf"]="2026-12-03"
        r=self.run_scan()
        self.assertEqual(r["officialChangelog"]["status"],"partial")
        self.assertEqual(a["changelogState"]["lastCompleteBoundedScanAsOf"],r["nextState"]["changelogState"]["lastCompleteBoundedScanAsOf"])

    def test_missing_fourth_date_evidence_rejected(self):
        self.force["articles"][0].pop("detailDateSource")
        with self.assertRaises(ValueError):self.run_scan()

    def test_fourth_missing_index_dates_are_partial(self):
        self.force["scopedDetailUrls"]+=1
        self.force["indexDateMissing"]+=1
        r=self.run_scan()
        self.assertEqual(next(s for s in r["articleSites"] if s["company"]=="原力无限")["status"],"partial")

    def test_fourth_title_mismatch_rejected(self):
        self.force["articles"][0]["indexTitle"]="不一致"
        with self.assertRaises(ValueError):self.run_scan()

    def test_fourth_missing_site_rejected(self):
        self.fourth["sites"].pop()
        with self.assertRaises(ValueError):self.run_scan()

    def test_mixed_scan_date_rejected(self):
        self.fourth["asOf"]="2026-12-03"
        with self.assertRaises(ValueError):self.run_scan()

    def test_mixed_state_cannot_downgrade(self):
        a=self.baseline()
        with self.assertRaises(ValueError):
            f.articles.reconcile(self.two,self.five,a["articleState"],third=self.third)

    def test_changelog_isolated_from_article_failure(self):
        a=self.baseline()
        self.force.update(indexFetch={"status":"access_limited","http":"429"}, articles=[],historicalRouteChecks=[])
        r=self.run_scan()
        self.assertEqual(r["retainedArticleReceipts"],24)
        self.assertEqual(r["officialChangelog"]["unchangedSections"],1)
        self.assertEqual(r["nextState"]["articleState"]["sites"]["原力无限"]["entries"],a["articleState"]["sites"]["原力无限"]["entries"])
