"""Offline regression against retained seven-site live receipts.

No network requests; synthetic mutations are clearly separated from the live fixture.
"""
import copy
import json
import unittest
from datetime import date
from pathlib import Path

from tools import audit_prelisting_direct_unified as u

FIXTURE = Path(__file__).resolve().parents[1] / "docs/prelisting-direct-unified-shadow-20261202.json"


class TestUnifiedDirectLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def setUp(self):
        self.two = copy.deepcopy(self.receipt["rawTwo"])
        self.five = copy.deepcopy(self.receipt["rawFive"])
        self.prior = copy.deepcopy(self.receipt["state"])
        self.site = next(s for s in self.five["sites"] if s["site"] == "cardopt")
        self.article = self.site["articles"][0]
        self.company = self.site["company"]
        self.key = u.identity(self.company, self.article["url"])

    def run_scan(self):
        return u.reconcile(self.two, self.five, self.prior)

    def company_result(self, result):
        return next(s for s in result["sites"] if s["company"] == self.company)

    def test_exact_replay(self):
        r = self.run_scan()
        self.assertTrue(r["allBoundedScansComplete"])
        self.assertEqual(sum(s["newUrls"] for s in r["sites"]), 0)
        self.assertEqual(sum(s["unchangedUrls"] for s in r["sites"]), 18)
        self.assertEqual(sum(s["retainedVerifiedUrls"] for s in r["sites"]), 18)

    def test_first_import(self):
        r = u.reconcile(self.two, self.five)
        self.assertEqual(sum(s["newUrls"] for s in r["sites"]), 18)

    def test_migrate_legacy_state(self):
        previous = copy.deepcopy(self.two)
        for s in previous["sites"]:
            for a in s["articles"]:
                a.pop("bodySha256", None)
                a.pop("bodyFingerprintVersion", None)
        prior = u.old.reconcile_scan(previous)["nextState"]
        r = u.reconcile(self.two, self.five, prior)
        self.assertEqual(sum(s["bodyBaselineInitializedUrls"] for s in r["sites"]), 12)
        self.assertEqual(sum(s["newUrls"] for s in r["sites"]), 6)

    def test_html_only(self):
        self.article["htmlSha256"] = "a" * 64
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["htmlOnlyChangedUrls"], 1)
        self.assertEqual(self.company_result(r)["newPendingObservations"], 0)

    def test_material_change_preserves_baseline(self):
        old = copy.deepcopy(self.prior["sites"][self.company]["entries"][self.key])
        self.article["bodySha256"] = "b" * 64
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["newPendingObservations"], 1)
        self.assertEqual(r["nextState"]["sites"][self.company]["entries"][self.key], old)

    def test_repeat_pending(self):
        self.article["bodySha256"] = "b" * 64
        self.prior = self.run_scan()
        self.article["htmlSha256"] = "c" * 64
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["repeatedPendingObservations"], 1)
        self.assertEqual(self.company_result(r)["pendingObservations"], 1)

    def test_origin_change(self):
        self.article["originHint"] = "合成来源变更"
        self.assertEqual(self.company_result(self.run_scan())["newPendingObservations"], 1)

    def test_date_conflict(self):
        self.article["indexDate"] = "2026-11-21"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_gold_rejected(self):
        self.article["goldEligible"] = True
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_foreign_url_rejected(self):
        self.article["url"] = "https://example.org/news/detail?id=545"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_equal_hash_length_contradiction(self):
        self.article["bodyLength"] += 1
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_fingerprint_downgrade(self):
        self.article.pop("bodySha256")
        self.article.pop("bodyFingerprintVersion")
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_rate_limit(self):
        self.site.update(indexFetch={"status": "access_limited", "http": "429"}, articles=[])
        self.two["asOf"] = self.five["asOf"] = "2026-12-03"
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["status"], "access_limited")
        old = self.prior["sites"][self.company]
        new = r["nextState"]["sites"][self.company]
        self.assertEqual(new["entries"], old["entries"])
        self.assertEqual(new["lastCompleteBoundedScanAsOf"], old["lastCompleteBoundedScanAsOf"])
        self.assertEqual(new["lastAttemptAsOf"], "2026-12-03")

    def test_empty_index(self):
        self.site.update(articles=[], scopedDetailUrls=0, indexDateConflict=0,
                         indexOutsideWindow=0, indexDateMissing=0,
                         eligibleForDetail=0, omittedByLimit=0)
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["status"], "uncertain_empty_index")
        self.assertEqual(self.company_result(r)["retainedVerifiedUrls"], 3)

    def test_missing_company_rejected(self):
        self.five["sites"].pop()
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_recruitment_revision(self):
        self.article.update(status="excluded_recruitment", title="合成招聘标题")
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["newPendingObservations"], 1)
        self.assertEqual(self.company_result(r)["retainedVerifiedUrls"], 3)

    def test_failed_detail(self):
        self.article["status"] = "fetch_error"
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["status"], "partial")
        self.assertEqual(self.company_result(r)["retainedVerifiedUrls"], 3)

    def test_mixed_dates_rejected(self):
        self.five["asOf"] = "2026-12-03"
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_duplicate_url_rejected(self):
        self.site["articles"].append(copy.deepcopy(self.article))
        self.site["scopedDetailUrls"] += 1
        self.site["eligibleForDetail"] += 1
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_pending_survives_failed_scan(self):
        self.article["bodySha256"] = "d" * 64
        self.prior = self.run_scan()["nextState"]
        self.site.update(indexFetch={"status": "access_limited", "http": "429"}, articles=[])
        r = self.run_scan()
        self.assertEqual(self.company_result(r)["pendingObservations"], 1)
        self.assertEqual(self.company_result(r)["retainedVerifiedUrls"], 3)


if __name__ == "__main__":
    unittest.main()
