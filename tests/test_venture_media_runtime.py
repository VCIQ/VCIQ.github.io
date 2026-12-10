from __future__ import annotations

import copy
import json
import subprocess
import unittest
from datetime import date
from unittest.mock import patch

from tools import venture_media_runtime as runtime
from tools import source_health_runtime
from tools import article_candidate_ledger as ledger_module


SPEC = {
    "id": "user-source-source-track-c6s6ma", "name": "投中网",
    "sourceUrl": "https://www.chinaventure.com.cn/rank/210/list.html",
    "url": "https://www.bing.com/search?format=rss&q=example",
    "adapter": "rss", "sourceCategory": "media", "maxItems": 10,
    "sourceLevel": "待交叉验证", "platform": "用户媒体来源",
}
URL = "https://m.chinaventure.com.cn/news/114-20261105-393927.html"
COMPANIES = [{"company": "聚时科技", "aliases": ["聚时科技"],
              "trackSlug": "track-6l9y0y", "companySlug": None}]
FIELDS = {"url": URL, "publisher": "chinaventure",
          "title": "聚时科技完成数亿元人民币股权融资",
          "body": "聚时科技完成C轮股权融资，资金用于技术研发。" * 8,
          "publishedAt": "2026-11-05", "dateEvidence": "article_resource"}


class Crawler:
    @staticmethod
    def normalize_url(url):
        # The caller owns normalization. These fixtures exercise a tracking
        # query/fragment alias without depending on the whole crawler runtime.
        return url.split("?utm_source=", 1)[0].split("#", 1)[0]

    @staticmethod
    def _external_article(spec, **fields):
        return {"id": "parsed", "sourceId": spec["id"],
                "company": fields["company"], "companySlug": "incorrect-inferred",
                "publishedAt": fields["published_at"], "title": fields["title"],
                "summary": fields["summary"],
                "source": {"url": fields["url"], "level": fields["source_level"],
                           "platform": fields["platform"]}}

    @staticmethod
    def _status(sid, name, status, scanned, accepted, **fields):
        return {"id": sid, "name": name, "status": status, "scanned": scanned,
                "accepted": accepted, **fields}


class Transport:
    def __init__(self):
        self.requested = []

    def request(self, url):
        self.requested.append(url)
        return "<html>real detail</html>"


class VentureMediaRuntimeTests(unittest.TestCase):
    def collect(self, rows, *, companies=COMPANIES, fields=FIELDS, clock=lambda: 0):
        transport, audit = Transport(), []
        def record(*args, **kwargs):
            audit.append((args, kwargs))
        with patch.object(runtime, "search_chinaventure", return_value={"rows": rows}), \
             patch.object(runtime.strict, "parse_publisher_detail", return_value=fields):
            articles, receipt = runtime.collect_verified_documents(
                SPEC, Crawler, companies, transport, date(2026, 12, 10),
                audit=record, clock=clock,
            )
        return articles, receipt, transport, audit

    def test_only_exact_existing_routes_are_eligible(self):
        self.assertEqual(runtime.publisher_for_spec(SPEC), "chinaventure")
        for changes in [{"id": "new-source"}, {"sourceUrl": "https://www.chinaventure.com.cn/"},
                        {"sourceCategory": "company"}, {"adapter": "generic_web"},
                        {"sourceLevel": "媒体报道"}, {"sourceLevel": "官方披露"},
                        {"sourceLevel": None}]:
            self.assertEqual(runtime.publisher_for_spec({**SPEC, **changes}), "")
        missing_level = {key: value for key, value in SPEC.items() if key != "sourceLevel"}
        self.assertEqual(runtime.publisher_for_spec(missing_level), "")

    def test_search_date_and_summary_cannot_supply_detail_evidence(self):
        rows = [{"url": URL, "title": FIELDS["title"], "dateHint": "2026-12-10",
                 "outline": "a search snippet", "discoveryUrl": "https://m.chinaventure.com.cn/search.html"}]
        articles, receipt, transport, _ = self.collect(rows)
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["publishedAt"], "2026-11-05")
        self.assertEqual(articles[0]["sourceId"], SPEC["id"])
        self.assertEqual(articles[0]["source"]["level"], "待交叉验证")
        self.assertNotIn("companySlug", articles[0])
        for field in ["qualityScore", "sourceRole", "canonicalEventId", "curated"]:
            self.assertNotIn(field, articles[0])
        self.assertFalse(receipt["discoveryComplete"])
        self.assertEqual(transport.requested, [URL])

    def test_old_detail_stays_rejected_despite_recent_search_date(self):
        articles, _, _, audit = self.collect(
            [{"url": URL, "title": FIELDS["title"], "dateHint": "2026-12-10"}],
            fields={**FIELDS, "publishedAt": "2026-10-01"},
        )
        self.assertEqual(articles, [])
        self.assertTrue(any(args[4] != "parser-accepted" for args, _ in audit))

    def test_unrelated_and_duplicate_rows_do_not_multiply_evidence(self):
        rows = [{"url": URL, "title": FIELDS["title"]},
                {"url": URL, "title": FIELDS["title"]},
                {"url": "https://m.chinaventure.com.cn/news/114-20261106-393928.html",
                 "title": "无关公司的报道"},
                {"url": "https://evil.test/news/114-20261105-393927.html", "title": FIELDS["title"]}]
        articles, _, transport, audit = self.collect(rows)
        self.assertEqual(len(articles), 1)
        self.assertEqual(transport.requested, [URL])
        self.assertEqual({args[4] for args, _ in audit},
                         {"duplicate-url", "no-watchlist-title-mention", "invalid-detail-url", "parser-accepted"})

    def test_no_fixed_known_document_fallback_when_search_is_empty(self):
        articles, receipt, transport, _ = self.collect([])
        self.assertEqual((articles, transport.requested), ([], []))
        self.assertEqual(receipt["discovered"], 0)

    def test_detail_budget_prefers_recent_hints_but_remains_incomplete(self):
        rows = [{"url": f"https://m.chinaventure.com.cn/news/114-20261105-{400000 + i}.html",
                 "title": FIELDS["title"], "dateHint": f"2026-11-{i + 1:02d}"} for i in range(20)]
        _, receipt, transport, audit = self.collect(rows)
        self.assertEqual(receipt["detailAttempts"], 16)
        self.assertTrue(transport.requested[0].endswith("400019.html"))
        self.assertEqual(sum(args[4] == "detail-budget-not-evaluated" for args, _ in audit), 4)
        self.assertFalse(receipt["discoveryComplete"])

    def test_deadline_stops_before_network_and_does_not_claim_complete(self):
        calls = iter([0, 181])
        articles, receipt, transport, _ = self.collect([], clock=lambda: next(calls))
        self.assertEqual((articles, transport.requested), ([], []))
        self.assertIn("discovery-deadline", receipt["errors"])

    def test_access_failure_is_not_retried_for_other_companies(self):
        with patch.object(runtime, "search_chinaventure", side_effect=RuntimeError("robots403")) as search:
            articles, receipt = runtime.collect_verified_documents(
                SPEC, Crawler, COMPANIES * 3, Transport(), date(2026, 12, 10), audit=lambda *a, **k: None
            )
        self.assertEqual(search.call_count, 1)
        self.assertEqual(articles, [])
        self.assertIn("robots403", receipt["errors"])

    def test_supplement_keeps_rss_identity_cap_and_quarantine(self):
        fresh = Crawler._external_article(SPEC, title="聚时科技融资", summary="正文", url=URL,
                                         published_at="2026-11-05", company="聚时科技",
                                         source_level="待交叉验证", platform="用户媒体来源")
        old = {"id": "old", "sourceId": SPEC["id"], "source": {"url": URL}}
        base_status = {"id": SPEC["id"], "status": "ok", "accepted": 1, "scanned": 1}
        original = lambda *args: ([old], copy.deepcopy(base_status))
        with patch.object(runtime, "configured_companies", return_value=COMPANIES), \
             patch.object(runtime, "collect_verified_documents", return_value=(
                 [fresh], {"discovered": 1, "verified": 1, "errors": []})), \
             patch.object(runtime, "PublicTransport"):
            articles, status = runtime.crawl_with_venture_media(SPEC, "bot", Crawler, original)
        self.assertEqual(articles, [fresh])
        self.assertEqual(status["id"], SPEC["id"])
        self.assertEqual(status["accepted"], 1)
        published, replacement = source_health_runtime.withhold_quarantined_publication(
            articles, [status], {SPEC["id"]}
        )
        self.assertEqual((published, replacement), ([], []))
        self.assertTrue(status["publicationWithheld"])

    def test_native_failure_preserves_successful_rss_batch(self):
        row = {"sourceId": SPEC["id"], "source": {"url": URL}}
        original = lambda *a: ([row], {"id": SPEC["id"], "status": "ok", "accepted": 1, "scanned": 1})
        with patch.object(runtime, "configured_companies", side_effect=ValueError("invalid-watchlist")):
            articles, status = runtime.crawl_with_venture_media(SPEC, "bot", Crawler, original)
        self.assertEqual(articles, [row])
        self.assertEqual(status["status"], "ok")
        self.assertIn("invalid-watchlist", status["ventureMediaDiscovery"]["errors"])

    def test_partial_rss_is_not_reported_as_fully_successful(self):
        fresh = {"sourceId": SPEC["id"], "source": {"url": URL}}
        original = lambda *a: ([], {"id": SPEC["id"], "status": "partial", "accepted": 0, "scanned": 1, "failed": 1})
        with patch.object(runtime, "configured_companies", return_value=COMPANIES), \
             patch.object(runtime, "collect_verified_documents", return_value=(
                 [fresh], {"discovered": 1, "verified": 1, "errors": []})):
            articles, status = runtime.crawl_with_venture_media(SPEC, "bot", Crawler, original)
        self.assertEqual(articles, [fresh])
        self.assertEqual(status["status"], "partial")
        self.assertEqual(status["failed"], 1)

    def test_combined_source_cap_applies_after_duplicate_selection(self):
        rows = [{"id": str(i), "sourceId": SPEC["id"], "source": {"url": URL + str(i)}} for i in range(4)]
        duplicate = {**rows[0], "id": "rss-copy"}
        original = lambda *a: ([duplicate, rows[3]], {"id": SPEC["id"], "status": "ok", "accepted": 2, "scanned": 2})
        with patch.object(runtime, "configured_companies", return_value=COMPANIES), \
             patch.object(runtime, "collect_verified_documents", return_value=(
                 rows[:3], {"discovered": 3, "verified": 3, "errors": []})):
            articles, status = runtime.crawl_with_venture_media({**SPEC, "maxItems": 2}, "bot", Crawler, original)
        self.assertEqual(articles, rows[:2])
        self.assertEqual(status["accepted"], 2)
        self.assertEqual(status["id"], SPEC["id"])

    def test_real_ledger_records_parser_acceptance_dedup_and_final_cap_separately(self):
        incoming = [{"id": f"native-{i}", "sourceId": SPEC["id"],
                     "title": FIELDS["title"],
                     "source": {"url": f"https://m.chinaventure.com.cn/news/114-20261105-{400000 + i}.html"}}
                    for i in range(16)]
        duplicate = {**incoming[0], "id": "rss-copy",
                     "source": {"url": incoming[0]["source"]["url"] + "?utm_source=rss#related"}}
        rss_only = {**incoming[0], "id": "rss-only",
                    "source": {"url": "https://m.chinaventure.com.cn/news/114-20261105-500000.html"}}
        for context in (ledger_module.RAW_ACTIVE, ledger_module.PASSIVE_ACTIVE):
            with self.subTest(context=context.name):
                ledger = ledger_module.CandidateLedger("2026-12-10T00:00:00+00:00")
                token = context.set(ledger)
                try:
                    with patch.object(ledger_module, "configured_companies", return_value=COMPANIES):
                        for ordinal, article in enumerate(incoming, 1):
                            ledger_module.record_raw(
                                SPEC["id"], ordinal, article["title"], article["source"]["url"],
                                "parser-accepted", article, parser="venture-media-detail-v1",
                                detail_fetch_attempted=True, detail_fetch_succeeded=True,
                            )
                    original = lambda *a: ([duplicate, rss_only], {
                        "id": SPEC["id"], "status": "ok", "accepted": 2, "scanned": 2,
                    })
                    with patch.object(runtime, "configured_companies", return_value=COMPANIES), \
                         patch.object(runtime, "collect_verified_documents", return_value=(
                             incoming, {"discovered": 16, "verified": 16, "errors": []})):
                        articles, status = runtime.crawl_with_venture_media(SPEC, "bot", Crawler, original)
                finally:
                    context.reset(token)
                self.assertEqual(articles, incoming[:10])
                self.assertEqual(status["accepted"], 10)
                self.assertEqual(status["ventureMediaDiscovery"]["verified"], 16)
                self.assertEqual(len(ledger.raw_candidates), 16)
                self.assertTrue(all(row["parserDecision"] == "parser-accepted"
                                    for row in ledger.raw_candidates))
                decisions = ledger.adapter_decisions
                self.assertEqual(len(decisions), 18)
                self.assertEqual(sum(row["decision"] == "selected" for row in decisions), 10)
                self.assertEqual(sum(row["decision"] == "adapter-cap-not-selected" for row in decisions), 7)
                self.assertEqual(sum(row["decision"] == "duplicate-url" for row in decisions), 1)
                self.assertTrue(all(row["stage"] == "venture-media-final-selection"
                                    and row["sourceId"] == SPEC["id"] for row in decisions))
                duplicate_row = next(row for row in decisions if row["decision"] == "duplicate-url")
                self.assertEqual(duplicate_row["inputIdentity"]["articleId"], "rss-copy")
                self.assertEqual(duplicate_row["representativeIdentity"]["articleId"], "native-0")

    def test_native_result_survives_rss_transport_exception(self):
        fresh = {"sourceId": SPEC["id"], "source": {"url": URL}}
        for exception in (OSError, runtime.ParseError):
            with self.subTest(exception=exception):
                def original(*args):
                    raise exception("rss unavailable")
                with patch.object(runtime, "configured_companies", return_value=COMPANIES), \
                     patch.object(runtime, "collect_verified_documents", return_value=(
                         [fresh], {"discovered": 1, "verified": 1, "errors": []})):
                    articles, status = runtime.crawl_with_venture_media(SPEC, "bot", Crawler, original)
                self.assertEqual(articles, [fresh])
                self.assertEqual(status["status"], "partial")
                self.assertEqual(status["id"], SPEC["id"])
                self.assertIn("rss unavailable", status["error"])

    def test_full_company_budget_fits_two_robots_and_sixteen_details(self):
        companies = [{"company": f"示例企业{i:02d}", "aliases": []} for i in range(42)]
        calls = []
        def run(args, **kwargs):
            url = args[-1]
            calls.append((url, kwargs.get("input")))
            if url.endswith("/robots.txt"):
                status, content_type, body = 404, "text/html", ""
            elif kwargs.get("input") is not None:
                company = json.loads(kwargs["input"])["data"]["keyword"]
                index = int(company[-2:])
                body = json.dumps({"code": 200, "data": {
                    "list": [{"title": company + "完成融资", "url": f"/news/114-20261105-{400000 + index}.html", "crtTimeLable": "2026-11-05"}],
                    "total": 1, "page": {"currentPageNum": 1, "pageSize": 10, "totalPageNum": 1}}})
                status, content_type = 200, "application/json"
            else:
                index = int(url.rsplit("-", 1)[1].removesuffix(".html")) - 400000
                company = companies[index]["company"]
                detail = (company + "完成融资，资金用于研发。") * 8
                body = ('<div class="article_content_mob">'
                        f'<h1 class="maintitle_mob">{company}完成融资</h1>'
                        '<div class="article_resource">2026-11-05 14:02:46 分钟 2 阅读需 351 字数</div>'
                        f'<div class="article_container">{detail}</div></div>'
                        '<section class="related"><h1>另一篇相关文章</h1></section>')
                status, content_type = 200, "text/html"
            response = body.encode() + f"\nVCIQ_CURL_META\t{status}\t{content_type}\t{url}".encode()
            return subprocess.CompletedProcess(args, 0, response, b"")
        transport = runtime.PublicTransport(max_requests=60, runner=run)
        articles, receipt = runtime.collect_verified_documents(
            SPEC, Crawler, companies, transport, date(2026, 12, 10), audit=lambda *a, **k: None, clock=lambda: 0,
        )
        self.assertEqual(transport.request_count, 60)
        self.assertEqual(sum(url.endswith("/robots.txt") for url, body in calls), 2)
        self.assertEqual(receipt["queryCount"], 42)
        self.assertEqual(receipt["detailAttempts"], 16)
        self.assertEqual(len(articles), 16)
        self.assertEqual(receipt["errors"], [])


if __name__ == "__main__":
    unittest.main()
