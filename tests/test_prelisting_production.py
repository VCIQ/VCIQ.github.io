import copy
import json
import unittest
from datetime import date
from unittest.mock import patch

from tools import crawl_articles as crawler
from tools import prelisting_direct_sources as direct
from tests import test_prelisting_direct_observation as qzb_fixture


class RawLedger:
    def __init__(self):
        self.rows = []

    def raw(self, *args, **kwargs):
        self.rows.append((args, kwargs))


class ProductionTests(unittest.TestCase):
    day = date(2026, 12, 5)
    fixture = direct.legacy.ShadowTests

    def setUp(self):
        self.specs = direct.load_registry()
        self.nano = next(s for s in self.specs if s["kind"] == "nano")

    def fetcher(self, detail=None):
        calls = []
        def get(url):
            calls.append(url)
            return (self.fixture.index if url == self.nano["indexUrl"] else
                    self.fixture.article if detail is None else detail), {"status": "ok", "http": "200"}
        return get, calls

    def test_registry_only_approved_routes_and_no_catalog_mutation(self):
        before = (direct.ROOT / "config/company_registry.json").read_bytes()
        self.assertEqual(len(self.specs), 16)
        self.assertEqual(sum(s["family"] != "changelog" for s in self.specs), 15)
        self.assertEqual(len({s["company"] for s in self.specs}), 16)
        self.assertEqual(before, (direct.ROOT / "config/company_registry.json").read_bytes())

    def test_qzb_registered_route_reaches_parser_raw_ledger_and_identity_gate(self):
        spec = next(s for s in self.specs if s["kind"] == "qzb")
        self.assertEqual((spec["company"], spec["family"], spec["sector"], spec["trackSlug"]),
                         ("泉智博", "observation", "机器人", "track-6l9y0y"))
        calls, ledger = [], RawLedger()
        def get(url):
            calls.append(url)
            html = qzb_fixture.index() if url == spec["indexUrl"] else qzb_fixture.detail()
            return html, {"status": "ok", "http": "200"}
        with patch.object(direct, "utc_now", return_value="2026-12-05T10:00:00+00:00"):
            articles, status = direct.collect_one(spec, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(calls, ["https://www.motorevo.cn/news/", qzb_fixture.url()])
        self.assertEqual([status[k] for k in ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted")], [1, 1, 1, 1])
        self.assertEqual(status["scanScope"], "first-index-page-bounded")
        self.assertEqual(status["accepted"], 1)
        article = articles[0]
        self.assertEqual(article["sourceId"], "prelisting-direct-qzb")
        self.assertEqual(article["company"], "泉智博")
        self.assertEqual(crawler.validate_article(article), [])
        self.assertTrue(direct.verified_company_attribution(article))
        self.assertEqual(ledger.rows[0][1]["company_matches"], ["泉智博"])
        self.assertTrue(ledger.rows[0][1]["detail_fetch_succeeded"])
        self.assertEqual(ledger.rows[0][0][3], article["source"]["url"])
        self.assertNotIn("canonicalEventId", article)
        self.assertNotIn("goldEligible", article)
        forged = copy.deepcopy(article)
        forged["source"]["url"] = forged["publicationDateEvidence"]["sourceUrl"] = "https://example.org/news/2026-11-20-1.html"
        self.assertFalse(direct.verified_company_attribution(forged))
        forged = copy.deepcopy(article)
        forged["company"] = "沐创集成电路"
        self.assertFalse(direct.verified_company_attribution(forged))

    def test_qzb_historical_index_creates_no_current_candidate_or_detail_request(self):
        spec = next(s for s in self.specs if s["kind"] == "qzb")
        html = qzb_fixture.index(qzb_fixture.card("2026-06-15", 2) + qzb_fixture.card("2026-05-20", 3))
        calls, ledger = [], RawLedger()
        def get(url):
            calls.append(url)
            self.assertEqual(url, spec["indexUrl"], "old detail must never be requested")
            return html, {"status": "ok", "http": "200"}
        articles, status = direct.collect_one(spec, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual((articles, ledger.rows, calls), ([], [], [spec["indexUrl"]]))
        self.assertEqual(status["status"], "empty")
        self.assertEqual(status["scanScope"], "first-index-page-bounded")
        self.assertTrue(status["discoveryComplete"])
        self.assertEqual(status["indexSummary"]["indexOutsideWindow"], 2)
        self.assertEqual([status[k] for k in ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted", "accepted")], [0, 0, 0, 0, 0])

    def test_thor_detail_date_recovery_is_not_automatic_recency(self):
        spec = next(s for s in self.specs if s["kind"] == "thor")
        detail_url = direct.third.scoped_url("thor", "/about/news_detail/69fab1eda723c74c0dfec468")
        index = ('<div class="_page__news_content__2JB1z">'
                 '<a class="_page__news_item__1H2z7" href="' + detail_url + '">'
                 '2026-12-01 技术活动</a></div>')
        def html(day):
            return ('<div class="_id__details_main__1T892">'
                    '<h3 class="_id__title__2USLj">速显微业务进展</h3>'
                    '<div class="_id__time__7w2ez">发布日期：' + day + '</div>'
                    '<div class="_id__text__3qBLJ">' + "速显微产品研发进展。" * 20
                    + '</div></div>')
        def scan(detail):
            return direct.collect_one(spec, self.day,
                get=lambda url: (index if url == spec["indexUrl"] else detail,
                                 {"status": "ok", "http": "200"}),
                sleep=lambda _: None)
        recent, current_status = scan(html("2026/11/28"))
        self.assertEqual(current_status["indexDateMissing"], 1)
        self.assertEqual(current_status["detailDateRecoveredFromUndatedIndex"], 1)
        self.assertEqual(current_status["detailOutsideWindowCount"], 0)
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]["publicationDateEvidence"]["method"], "detail_only")
        old, historical_status = scan(html("2026/04/28"))
        self.assertEqual(old, [])
        self.assertEqual(historical_status["detailDateRecoveredFromUndatedIndex"], 1)
        self.assertEqual(historical_status["detailOutsideWindowCount"], 1)
        self.assertEqual(historical_status["accepted"], 0)

    def test_actual_details_have_independent_stage_counters_and_raw_identities(self):
        get, calls = self.fetcher()
        ledger = RawLedger()
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(len(calls), 2)
        self.assertEqual([status[k] for k in ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted")], [1, 1, 1, 1])
        article = articles[0]
        args, kwargs = ledger.rows[0]
        self.assertEqual(args[3], article["source"]["url"])
        self.assertEqual(args[5]["id"], article["id"])
        self.assertTrue(kwargs["detail_fetch_succeeded"])
        self.assertEqual(kwargs["company_matches"], ["微纳核芯"])
        self.assertEqual(article["publishedAt"], "2026-11-17")
        self.assertNotIn("canonicalEventId", article)
        self.assertNotIn("goldEligible", article)
        self.assertEqual(crawler.validate_article(article), [])

    def test_date_conflict_is_fetched_but_not_accepted(self):
        get, _ = self.fetcher(self.fixture.article.replace("2026-11-17", "2026-11-18"))
        ledger = RawLedger()
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(articles, [])
        self.assertEqual(status["detailFetchSucceeded"], 1)
        self.assertEqual(status["detailParsedAccepted"], 0)
        self.assertEqual(status["status"], "partial")
        self.assertTrue(ledger.rows[0][1]["detail_fetch_succeeded"])

    def test_dated_company_profile_is_not_new_event_news(self):
        get, _ = self.fetcher(self.fixture.article.replace("微纳核芯完成股份制改造", "微纳核芯公司简介"))
        ledger = RawLedger()
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(articles, [])
        self.assertEqual(status["detailFetchSucceeded"], 1)
        self.assertEqual(status["rejectedByReason"], {"evergreen_company_profile": 1})
        self.assertTrue(ledger.rows[0][1]["detail_fetch_succeeded"])
        # Also migrate already ingested profile-like rows at the shared gate.
        checked = direct.legacy.verify("微纳核芯", "nano", {"url": self.fixture.detail, "indexDate": "2026-11-17"}, self.fixture.article, self.day)
        article = direct.make_article(self.nano, checked, "2026-12-05T08:00:00+00:00")
        article["title"] = "微纳核芯公司简介"
        self.assertEqual(crawler.repair_media_company_attribution([article]), [])

    def test_index_failure_is_unknown_discovery_and_never_reads_history(self):
        with patch.object(direct, "discover", side_effect=AssertionError("must not parse history")):
            articles, status = direct.collect_one(self.nano, self.day,
                get=lambda _: (None, {"status": "access_limited", "http": "429"}))
        self.assertEqual(articles, [])
        self.assertEqual(status["status"], "error")
        self.assertFalse(status["discoveryComplete"])
        self.assertEqual(status["detailAttempted"], 0)

    def test_access_limit_immediately_stops_other_details(self):
        rows = [{"url": self.fixture.detail.replace("67", str(i)), "indexDate": "2026-11-17"} for i in (67, 68, 69)]
        calls, ledger = [], RawLedger()
        def get(url):
            calls.append(url)
            return (self.fixture.index, {"status": "ok"}) if len(calls) == 1 else (None, {"status": "access_limited", "http": "429"})
        with patch.object(direct, "discover", return_value=(rows, {"withinWindow": 3, "datedDetailUrls": 3})):
            articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(articles, [])
        self.assertEqual(len(calls), 2)
        self.assertEqual(status["discovered"], 3)
        self.assertEqual(status["detailAttempted"], 1)
        self.assertEqual([r[1]["detail_fetch_succeeded"] for r in ledger.rows], [False, None, None])

    def test_two_transport_errors_stop_without_retry_storm(self):
        rows = [{"url": self.fixture.detail.replace("67", str(i)), "indexDate": "2026-11-17"} for i in (67, 68, 69)]
        calls = []
        def get(url):
            calls.append(url)
            return (self.fixture.index, {"status": "ok"}) if len(calls) == 1 else (None, {"status": "fetch_error", "http": "500"})
        with patch.object(direct, "discover", return_value=(rows, {"withinWindow": 3, "datedDetailUrls": 3})):
            _, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(len(calls), 3)
        self.assertEqual(status["detailAttempted"], 2)

    def test_outside_window_is_not_downloaded_or_counted_as_current_article(self):
        index = self.fixture.index.replace("2026-11-17", "2026-07-17")
        calls = []
        def get(url):
            calls.append(url)
            return index, {"status": "ok"}
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(articles, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(status["discovered"], 0)
        self.assertEqual(status["indexSummary"]["outsideWindow"], 1)

    def test_changelog_update_dates_do_not_become_article_dates(self):
        deep = next(s for s in self.specs if s["kind"] == "deep")
        section = {"url": direct.fourth.DEEP + "#时间-2026-12-01", "title": "DeepSeek update", "updateDate": "2026-12-01",
                   "bodySha256": "a" * 64, "htmlSha256": "b" * 64, "receiptType": "official_dated_changelog_section"}
        with patch.object(direct.fourth, "deep_sections", return_value=([section], {"status": "complete_bounded_scan"})):
            articles, status = direct.collect_one(deep, self.day, get=lambda _: ("new fetched HTML", {"status": "ok"}))
        self.assertEqual(articles, [])
        self.assertFalse(status["articleEligible"])
        self.assertEqual(status["datedSectionCount"], 1)
        self.assertEqual(status["accepted"], 0)
        self.assertNotIn("publishedAt", status["datedSections"][0])
        self.assertIn("#时间", status["datedSections"][0]["url"])

    def test_repost_is_not_marked_independent_or_primary(self):
        get, _ = self.fetcher()
        articles, _ = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        verified = direct.legacy.verify("微纳核芯", "nano", {"url": self.fixture.detail, "indexDate": "2026-11-17"}, self.fixture.article, self.day)
        verified["originHint"] = "已注明的媒体"
        article = direct.make_article(self.nano, verified, direct.utc_now())
        self.assertEqual(article["source"]["sourceRole"], "corroboration")
        self.assertEqual(article["collectionEvidence"]["contentRelation"], "repost")
        self.assertEqual(article["collectionEvidence"]["originIndependence"], "unverified")

    def test_repeated_fresh_requests_keep_stable_id_and_last_good_history(self):
        get, calls = self.fetcher()
        first, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        second, _ = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(len(calls), 4)
        self.assertEqual(first[0]["id"], second[0]["id"])
        previous = copy.deepcopy(first[0])
        previous["id"] += "-old"
        previous["title"] += "旧动态"
        previous["source"]["url"] += "0"
        status["status"] = "partial"
        merged = crawler.replace_source_batches([previous], first, [status])
        self.assertEqual(len(merged), 2)
        self.assertEqual(len(crawler.replace_source_batches(merged, second, [status])), 2)

    def test_explicit_disable_still_removes_source(self):
        get, _ = self.fetcher()
        rows, _ = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(crawler.replace_source_batches(rows, [], [{"id": self.nano["id"], "status": "disabled"}]), [])

    def test_full_and_frequent_enter_same_production_adapter(self):
        for source in ("all", "news", "company"):
            self.assertIn("prelisting", crawler._selected_groups(source))
        self.assertEqual(crawler._selected_groups("prelisting"), ("prelisting",))
        self.assertNotIn("prelisting", crawler._selected_groups("papers"))


if __name__ == "__main__":
    unittest.main()
