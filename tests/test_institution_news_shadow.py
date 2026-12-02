import unittest
from urllib.error import HTTPError

from tools import audit_institution_news_live as pilot


class InstitutionNewsShadowTests(unittest.TestCase):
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
