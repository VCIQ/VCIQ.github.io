import copy
import unittest

from tools import audit_prelisting_direct_incremental as inc


def fixture(day="2026-12-02"):
    sites = []
    urls = {
        "微纳核芯": "https://www.nanocorechip.com/index/news/detail/index?id=66",
        "脑虎科技": "https://www.neuroxess.com/news/test-article/",
    }
    for company, (base, _) in inc.SITES.items():
        row = {"company": company, "url": urls[company], "publishedAt": "2026-11-20",
               "indexDate": "2026-11-20", "title": company+"公开报道",
               "htmlSha256": "1"*64, "bodyLength": 100,
               "categoryHint": "business_or_technical_news", "status": "review_candidate",
               "reviewOnly": True, "goldEligible": False, "canonicalEventId": None,
               "eventDate": None, "financingFactsAdjudicated": False}
        sites.append({"company": company, "indexUrl": base, "indexHttp": 200,
                      "datedDetailUrls": 1, "conflictingIndexDate": 0, "outsideWindow": 0,
                      "withinWindow": 1, "omittedByLimit": 0, "articles": [row]})
    return {"schemaVersion": 1, **inc.FLAGS, "asOf": day, "windowDays": 45,
            "maxDetailsPerSite": 12, "sites": sites}


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.scan = fixture()
        self.first = inc.reconcile_scan(self.scan)
        self.state = self.first["nextState"]

    def test_repeated_receipts_are_not_new_urls(self):
        result = inc.reconcile_scan(fixture("2026-12-03"), self.state)
        self.assertTrue(result["allBoundedScansComplete"])
        self.assertEqual([r["newUrls"] for r in result["sites"]], [0, 0])
        self.assertEqual([r["unchangedUrls"] for r in result["sites"]], [1, 1])

    def test_same_url_hash_change_requires_review_not_new_event(self):
        scan = fixture("2026-12-03")
        scan["sites"][0]["articles"][0]["htmlSha256"] = "2"*64
        r = inc.reconcile_scan(scan, self.state)
        self.assertEqual(r["sites"][0]["changedReceiptUrls"], 1)
        self.assertEqual(r["sites"][0]["newUrls"], 0)
        self.assertEqual(r["canonicalEventIdsAssigned"], 0)

    def test_new_distinct_url_is_only_article_candidate(self):
        scan = fixture("2026-12-03")
        row = scan["sites"][0]["articles"][0]
        row["url"] = row["url"].replace("66", "67")
        r = inc.reconcile_scan(scan, self.state)
        self.assertEqual(r["sites"][0]["newUrls"], 1)
        self.assertEqual(r["sites"][0]["retainedVerifiedUrls"], 2)
        self.assertEqual(r["goldPromotions"], 0)

    def test_failed_index_preserves_state_and_cursor(self):
        scan = fixture("2026-12-03")
        site = scan["sites"][0]
        site.update(indexFetch={"status": "fetch_error", "http": "000"}, articles=[])
        before = copy.deepcopy(self.state)
        r = inc.reconcile_scan(scan, self.state)
        self.assertFalse(r["allBoundedScansComplete"])
        self.assertEqual(r["sites"][0]["status"], "index_failed")
        self.assertEqual(r["sites"][0]["lastCompleteBoundedScanAsOf"], "2026-12-02")
        self.assertEqual(r["nextState"]["sites"][site["company"]]["entries"],
                         before["sites"][site["company"]]["entries"])
        self.assertEqual(self.state, before)

    def test_partial_detail_failure_does_not_advance_cursor(self):
        scan = fixture("2026-12-03")
        scan["sites"][0]["articles"][0]["status"] = "access_limited"
        r = inc.reconcile_scan(scan, self.state)
        self.assertEqual(r["sites"][0]["status"], "partial")
        self.assertEqual(r["sites"][0]["heldOrFailedDetails"], 1)
        self.assertEqual(r["sites"][0]["lastCompleteBoundedScanAsOf"], "2026-12-02")

    def test_rate_limit_and_empty_index_are_not_success(self):
        scan = fixture("2026-12-03")
        scan["sites"][0].update(indexHttp=429, articles=[])
        scan["sites"][1].update(datedDetailUrls=0, withinWindow=0, articles=[])
        r = inc.reconcile_scan(scan, self.state)
        self.assertEqual([x["status"] for x in r["sites"]], ["access_limited", "uncertain_empty_index"])
        self.assertEqual([x["retainedVerifiedUrls"] for x in r["sites"]], [1, 1])

    def test_only_outside_window_is_bounded_success(self):
        scan = fixture("2026-12-03")
        scan["sites"][0].update(outsideWindow=1, withinWindow=0, articles=[])
        r = inc.reconcile_scan(scan, self.state)
        self.assertTrue(r["allBoundedScansComplete"])
        self.assertEqual(r["sites"][0]["retainedVerifiedUrls"], 1)

    def test_conflicting_date_or_truncated_budget_does_not_advance_cursor(self):
        scan = fixture("2026-12-03")
        scan["sites"][0].update(datedDetailUrls=2, conflictingIndexDate=1)
        r = inc.reconcile_scan(scan, self.state)
        self.assertEqual(r["sites"][0]["status"], "partial")
        self.assertEqual(r["sites"][0]["lastCompleteBoundedScanAsOf"], "2026-12-02")

    def test_scope_and_count_corruption_fail_closed(self):
        scan = fixture()
        scan["sites"][0]["articles"][0]["url"] = "https://other.example.com/article"
        with self.assertRaises(ValueError):
            inc.reconcile_scan(scan, self.state)
        scan = fixture()
        scan["sites"][0]["datedDetailUrls"] = 2
        with self.assertRaises(ValueError):
            inc.reconcile_scan(scan, self.state)

    def test_backdated_scan_and_invalid_review_flags_rejected(self):
        with self.assertRaises(ValueError):
            inc.reconcile_scan(fixture("2026-12-01"), self.state)
        scan = fixture()
        scan["sites"][0]["articles"][0]["goldEligible"] = True
        with self.assertRaises(ValueError):
            inc.reconcile_scan(scan, self.state)

    def test_duplicate_urls_rejected(self):
        scan = fixture()
        site = scan["sites"][0]
        site["articles"].append(copy.deepcopy(site["articles"][0]))
        site.update(datedDetailUrls=2, withinWindow=2)
        with self.assertRaises(ValueError):
            inc.reconcile_scan(scan, self.state)


if __name__ == "__main__":
    unittest.main()
