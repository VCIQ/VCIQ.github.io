"""Migration and isolation regressions against frozen real 7+4 site receipts."""
import copy
import json
import unittest
from datetime import date
from pathlib import Path
from tools import audit_prelisting_direct_unified as u

DOCS = Path(__file__).resolve().parents[1] / "docs"


class TestElevenSiteLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seven = json.loads((DOCS / "prelisting-direct-unified-recheck-20261202.json").read_text(encoding="utf-8"))
        cls.four = json.loads((DOCS / "prelisting-direct-cohort3-shadow-20261202.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.two = copy.deepcopy(self.seven["rawTwo"])
        self.five = copy.deepcopy(self.seven["rawFive"])
        self.third = copy.deepcopy(self.four)
        self.prior = copy.deepcopy(self.seven["state"])
        self.mw = next(s for s in self.third["sites"] if s["site"] == "mw")
        self.bx = next(s for s in self.third["sites"] if s["site"] == "bx")
        self.thor = next(s for s in self.third["sites"] if s["site"] == "thor")
        self.qh = next(s for s in self.third["sites"] if s["site"] == "qh")

    def run_scan(self, previous=None):
        return u.reconcile(self.two, self.five, self.prior if previous is None else previous, third=self.third)

    def site(self, result, company):
        return next(s for s in result["sites"] if s["company"] == company)

    def test_migration_preserves_old_exactly(self):
        migrated = u.migrate(self.prior, date(2026, 12, 2), u.ELEVEN_SITES)
        self.assertEqual(migrated["schemaVersion"], 3)
        self.assertEqual(len(migrated["sites"]), 11)
        for c, s in self.prior["sites"].items():
            self.assertEqual(migrated["sites"][c], s)
        self.assertEqual(sum(len(s["entries"]) for s in migrated["sites"].values()), 18)

    def test_real_receipt_import_and_exact_replay(self):
        first = self.run_scan()
        self.assertTrue(first["allBoundedScansComplete"])
        self.assertEqual(len(first["sites"]), 11)
        self.assertEqual(sum(s["newUrls"] for s in first["sites"]), 2)
        self.assertEqual(sum(s["retainedVerifiedUrls"] for s in first["sites"]), 20)
        second = self.run_scan(first)
        self.assertEqual(sum(s["newUrls"] for s in second["sites"]), 0)
        self.assertEqual(sum(s["unchangedUrls"] for s in second["sites"]), 20)
        self.assertEqual(first["nextState"], second["nextState"])

    def test_historical_routes_do_not_enter_ledger(self):
        result = self.run_scan()
        self.assertEqual(self.site(result, "速显微")["filteredDetails"], 8)
        for c in ("邦芯半导体", "青禾晶元", "速显微"):
            self.assertEqual(result["nextState"]["sites"][c]["entries"], {})

    def test_missing_third_company_rejected(self):
        self.third["sites"].pop()
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_duplicate_third_company_rejected(self):
        self.third["sites"][1] = copy.deepcopy(self.third["sites"][0])
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_mixed_day_rejected(self):
        self.third["asOf"] = "2026-12-03"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_schema_downgrade_rejected(self):
        first = self.run_scan()
        with self.assertRaises(ValueError):
            u.reconcile(self.two, self.five, first)

    def test_previous_pending_preserved(self):
        changed = copy.deepcopy(self.five)
        a = changed["sites"][0]["articles"][0]
        a["bodySha256"] = "a" * 64
        prior_with_pending = u.reconcile(self.two, changed, self.prior)["nextState"]
        r = self.run_scan(prior_with_pending)
        self.assertEqual(len(r["nextState"]["sites"][changed["sites"][0]["company"]]["pending"]), 1)

    def test_429_does_not_erase_or_advance(self):
        first = self.run_scan()["nextState"]
        self.mw.update(indexFetch={"status": "access_limited", "http": "429"}, articles=[], historicalRouteChecks=[])
        self.two["asOf"] = self.five["asOf"] = self.third["asOf"] = "2026-12-03"
        r = self.run_scan(first)
        self.assertEqual(self.site(r, "劢微机器人")["status"], "access_limited")
        before, after = first["sites"]["劢微机器人"], r["nextState"]["sites"]["劢微机器人"]
        self.assertEqual(before["entries"], after["entries"])
        self.assertEqual(before["lastCompleteBoundedScanAsOf"], after["lastCompleteBoundedScanAsOf"])

    def test_failed_historical_probe_is_partial(self):
        self.bx["historicalRouteChecks"][0]["status"] = "fetch_error"
        r = self.run_scan()
        self.assertEqual(self.site(r, "邦芯半导体")["status"], "partial")
        self.assertIsNone(r["nextState"]["sites"]["邦芯半导体"]["lastCompleteBoundedScanAsOf"])

    def test_no_historical_detail_is_partial(self):
        self.qh["historicalRouteChecks"] = []
        self.qh["detailRouteVerified"] = True  # claimed flag alone is insufficient
        r = self.run_scan()
        self.assertEqual(self.site(r, "青禾晶元")["status"], "partial")

    def test_historical_gold_rejected(self):
        self.bx["historicalRouteChecks"][0]["goldEligible"] = True
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_historical_wrong_url_rejected(self):
        self.bx["historicalRouteChecks"][0]["url"] = "https://example.org/news"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_historical_date_forgery_rejected(self):
        row = self.bx["historicalRouteChecks"][0]
        row["publishedAt"] = row["indexDate"] = "2026-11-30"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_recent_route_wrong_company_rejected(self):
        self.mw["articles"][0]["company"] = "其他公司"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_new_cohort_body_revision_is_pending(self):
        first = self.run_scan()["nextState"]
        self.mw["articles"][0]["bodySha256"] = "b" * 64
        r = self.run_scan(first)
        self.assertEqual(self.site(r, "劢微机器人")["newPendingObservations"], 1)
        self.assertEqual(r["nextState"]["sites"]["劢微机器人"]["entries"], first["sites"]["劢微机器人"]["entries"])

    def test_detail_only_not_invented_index_date(self):
        self.thor["articles"][0]["indexDate"] = "2026-04-28"
        with self.assertRaises(ValueError):
            self.run_scan()


if __name__ == "__main__":
    unittest.main()
