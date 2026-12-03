import unittest
import copy
import socket
import ssl
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from tools import audit_institution_news_live as pilot


class InstitutionNewsShadowTests(unittest.TestCase):
    def test_strict_policy_only_changes_evidence_envelope(self):
        incoming = [{"id": "source-one", "sourceId": "user-source-shadow-institution-newsroom-qiming",
                     "title": "Example institution announcement", "summary": "Same captured content.",
                     "publishedAt": "2026-12-02", "sector": "风险投资",
                     "source": {"url": "https://www.qimingvc.com/cn/news/example",
                                "level": "媒体报道", "name": "启明创投"}}]
        original = copy.deepcopy(incoming)
        rows = pilot.strict_policy_rows(incoming)
        self.assertEqual(incoming, original)
        self.assertEqual(pilot.audit.identity(rows[0]), pilot.audit.identity(original[0]))
        self.assertEqual(rows[0]["source"]["level"], "待交叉验证")
        self.assertEqual(rows[0]["source"]["evidenceGrade"], "D")
        self.assertEqual(rows[0]["sourceRole"], "discovery")
        for field in ("title", "summary", "publishedAt", "sector"):
            self.assertEqual(rows[0][field], original[0][field])

    def test_counterfactual_reconciles_separate_ledger_and_requires_review(self):
        stamp = "2026-12-03T03:00:00Z"
        article = {"id": "one", "sourceId": "user-source-shadow-test",
                   "title": "Example", "publishedAt": "2026-12-02",
                   "source": {"url": "https://www.qimingvc.com/cn/news/example",
                              "level": "媒体报道"}}
        captured = pilot.audit.CandidateLedger(stamp)
        captured.raw(article["sourceId"], 1, article["title"],
                     article["source"]["url"], "parser-accepted", article)
        original_raw = copy.deepcopy(captured.raw_candidates)
        def compare(payload, rows, statuses, observed_at, ledger):
            self.assertEqual(observed_at, stamp)
            self.assertEqual(rows[0]["source"]["level"], "待交叉验证")
            self.assertEqual(ledger.raw_candidates, original_raw)
            ledger.add(rows, "crawl-accepted")
            ledger.finish([], "test")
            return {"rolling": {"crawlerQualityPassed": True, "finalQualityPassed": True,
                                "uniqueArticleIds": True, "retentionErrors": []}}, {"articles": [], "articleCount": 0}
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "strict.json"
            with patch.object(pilot, "compare_batch", side_effect=compare):
                result = pilot.strict_policy_comparison({"articles": []}, [article], [],
                                                        stamp, captured, target)
            self.assertTrue(target.exists())
            self.assertTrue(result["comparisonPassed"])
            self.assertTrue(result["manualReviewRequired"])
            self.assertFalse(result["publicationAuthorized"])
            self.assertEqual(result["rawParserIdentityCoverage"]["matchedRawParserIdentities"], 1)
            self.assertEqual(captured.raw_candidates, original_raw)
            self.assertEqual(article["source"]["level"], "媒体报道")

    def test_transient_retry_is_bounded_and_does_not_retry_403(self):
        calls = []
        def fetch(url):
            calls.append(url)
            if url == "permanent":
                raise HTTPError(url, 403, "forbidden", {}, None)
            if calls.count(url) == 1:
                raise HTTPError(url, 504, "timeout", {}, None)
            return "body"
        transport = pilot.BoundedNewsroomTransport(fetch, retry_transient=True,
                                                    request_budget=3, sleep=lambda _: None)
        self.assertEqual(transport("transient"), "body")
        with self.assertRaises(HTTPError):
            transport("permanent")
        with self.assertRaises(TimeoutError):
            transport("extra")
        self.assertEqual(calls, ["transient", "transient", "permanent"])
        self.assertEqual([r["status"] for r in transport.attempts], ["error", "ok", "error"])
        self.assertEqual(transport.attempts[0]["failureCategory"], "http-status")
        self.assertEqual(transport.attempts[2]["httpStatus"], 403)

    def test_failure_receipts_do_not_disclose_exception_text(self):
        for reason, expected in ((socket.gaierror(-2, "private-host"), "dns-resolution"),
                                 (ssl.SSLError("private-tls"), "tls-error"),
                                 (TimeoutError("private-url"), "timeout"),
                                 (ConnectionRefusedError("private-endpoint"), "connection-error"),
                                 ("private-proxy", "url-error-unspecified")):
            receipt = pilot.failure_receipt(URLError(reason))
            self.assertEqual(receipt["failureCategory"], expected)
            self.assertNotIn("private-", str(receipt))

    def test_matrix_index_failure_is_not_successful_empty_capture(self):
        def fetch(_):
            raise URLError(socket.gaierror(-2, "private-host"))
        report = pilot.run_source("matrix", {}, 5, fetch)
        self.assertEqual(report["status"], "index-error")
        self.assertEqual(report["failureCategory"], "dns-resolution")
        self.assertFalse(report["captureComplete"])
        self.assertEqual(report["proposedAccepted"], 0)

    def test_matrix_failed_details_are_incomplete_not_checked(self):
        index = pilot.SOURCES["matrix"][1]
        def fetch(url):
            if url == index:
                return '<div class="newslist"><a href="/5161.html">news</a></div>'
            raise TimeoutError("private-detail")
        report = pilot.run_source("matrix", {"id": "test"}, 5, fetch)
        self.assertEqual(report["status"], "detail-error")
        self.assertFalse(report["captureComplete"])
        self.assertEqual(report["attempted"], 1)
        self.assertEqual(report["fetched"], 0)
        self.assertEqual(report["results"][0]["failureCategory"], "timeout")

    def test_empty_index_is_completed_capture_not_network_failure(self):
        report = pilot.run_source("matrix", {"id": "test"}, 5,
                                  lambda _: '<div class="newslist"></div>')
        self.assertEqual(report["status"], "checked")
        self.assertTrue(report["captureComplete"])
        self.assertEqual(report["proposedAccepted"], 0)

    def test_missing_index_template_is_not_empty_capture(self):
        report = pilot.run_source("matrix", {"id": "test"}, 5,
                                  lambda _: '<html><h1>Unexpected page</h1></html>')
        self.assertEqual(report["status"], "index-unrecognized")
        self.assertEqual(report["failureCategory"], "index-template-missing")
        self.assertFalse(report["captureComplete"])
        spec = {"id": "test", "name": "Test"}
        self.assertEqual(pilot.shadow_status(spec, report, [])["status"], "error")

    def test_qiming_discovers_only_real_news_links(self):
        body = (
            '<a href="/cn/newsroom?page=1">next</a>'
            '<a data-node-id="12" href="/cn/news/featured">featured</a>'
            '<div class="news-list">'
            '<a data-node-id="7704" href="/cn/news/lingchuan">one</a>'
            '<a data-node-id="7704" href="/cn/news/lingchuan">repeat</a>'
            '<a data-node-id="7" href="https://other.example/cn/news/wrong">wrong</a></div>'
        )
        self.assertEqual(pilot.newsroom_links("qiming", body),
                         ["https://www.qimingvc.com/cn/news/lingchuan"])

    def test_matrix_numbered_details_not_pagination(self):
        body = '<div class="newslist"><a href="/news/page/2">2</a><a href="/5161.html">news</a><a href="/5159.html">news</a></div>'
        self.assertEqual(pilot.newsroom_links("matrix", body), [
            "https://www.matrixpartners.com.cn/5161.html", "https://www.matrixpartners.com.cn/5159.html"
        ])

    def test_qiming_explicit_day_first_date(self):
        url = "https://www.qimingvc.com/en/node/7704"
        body = '<h2>Example AI news</h2><div class="news-source"><span class="date-display-single">04/11/2026</span></div><div class="news-main">Body</div><span class="date-display-single">05/11/2026</span>'
        self.assertEqual(pilot.qiming_date(url, body), "2026-11-04")
        cn = "https://www.qimingvc.com/cn/news/example"
        self.assertEqual(pilot.qiming_date(cn, body.replace("04/11/2026", "2026/11/04")), "2026-11-04")
        self.assertIsNone(pilot.qiming_date("https://www.qimingvc.com/cn/newsroom", body))
        self.assertIsNone(pilot.qiming_date(url, body + '<div class="news-source">05/11/2026</div>'))
        self.assertIsNone(pilot.qiming_date(url, body.replace("04/11/2026", "31/02/2026")))
        self.assertIsNone(pilot.qiming_date(url, body.replace("04/11/2026", "11/2026")))
        self.assertIsNone(pilot.qiming_date(url, body.replace("04/11/2026", "01/01/2099")))
        credited = body.replace("04/11/2026</span></div>", "04/11/2026</span> | 36氪</div>")
        self.assertEqual(pilot.qiming_date(url, credited), "2026-11-04")
        self.assertIsNone(pilot.qiming_date(url, credited + '<div class="news-source"><span class="date-display-single">05/11/2026</span></div>'))

    def test_shadow_source_is_separate_and_not_promoted_to_primary(self):
        original = {"id": "team", "name": "Core team", "sourceLevel": "原始材料",
                    "sourceCategory": "person", "keywords": ["AI"]}
        proposed = pilot.shadow_newsroom_spec("qiming", original)
        self.assertEqual(original["id"], "team")
        self.assertEqual(original["sourceLevel"], "原始材料")
        self.assertTrue(proposed["id"].startswith("user-source-shadow-"))
        self.assertEqual(proposed["sourceLevel"], "媒体报道")
        self.assertEqual(proposed["url"], pilot.SOURCES["qiming"][1])

    def test_no_date_from_arbitrary_text_or_other_host(self):
        body = '<h2>News</h2><div class="news-main">04/11/2026</div>'
        self.assertIsNone(pilot.qiming_date("https://www.qimingvc.com/cn/news/news", body))
        self.assertFalse(pilot.detail_url("qiming", "https://www.qimingvc.com.evil.example/en/node/7704"))
        self.assertFalse(pilot.detail_url("matrix", "https://www.matrixpartners.com.cn/news/page/2"))

    def test_same_body_comparison_does_not_bypass_keywords(self):
        index = pilot.SOURCES["qiming"][1]
        links = {
            "ai": '<title>Example AI funding</title><h2>Example AI funding</h2>',
            "other": '<title>Example football news</title><h2>Example football news</h2>',
        }
        pages = {index: '<div class="news-list">' + "".join(
            f'<a data-node-id="{i}" href="/cn/news/{key}">{key}</a>'
            for i, key in enumerate(links, 1)
        ) + '</div>'}
        for key, heading in links.items():
            pages[f"https://www.qimingvc.com/cn/news/{key}"] = (
                heading + '<div class="news-source">2026/11/04</div>'
                '<div class="news-main"><p>Unrelated text.</p></div>'
                '<span class="date-display-single">2026/11/06</span>'
            )
        spec = {"id": "test-source", "name": "Example", "keywords": ["AI"],
                "strictTitleKeywords": True, "sector": "风险投资", "region": "中国",
                "sourceLevel": "媒体报道"}
        report = pilot.run_source("qiming", spec, 2, pages.__getitem__)
        self.assertEqual(report["attempted"], 2)
        self.assertEqual(report["fetched"], 2)
        self.assertEqual(report["legacyAccepted"], 0)
        self.assertEqual(report["proposedAccepted"], 1)
        self.assertEqual(report["results"][0]["proposedDate"], "2026-11-04")
        self.assertEqual(report["results"][1]["publisherDate"], "2026-11-04")
        self.assertFalse(report["results"][1]["proposedAccepted"])


if __name__ == "__main__":
    unittest.main()
