"""Regression coverage for observed corporate-discovery navigation pollution."""
from __future__ import annotations

import unittest
from xml.sax.saxutils import escape

from tools import article_publication_gate as gate
from tools import crawl_articles as crawler
from tools import generic_web_sources as generic


LAZADA = "user-source-source-auto-lazada"
ALIEXPRESS = "user-source-source-auto-aliexpress"
ALIBABA = "user-source-source-auto-alibaba-group"
XINHUA = "user-source-source-auto-item-3458fa0c"
CITIC = "innovation-listing-primary-broker-01-02"
HUATAI = "innovation-listing-primary-broker-05-01"
BAD = (
    (CITIC, "https://www.cs.ecitic.com/newsite"),
    ("innovation-listing-primary-broker-05-02", "https://www.htsc.com.cn/"),
    (HUATAI, "https://www.htsc.com/site-services/?utm_source=bing#top"),
    (LAZADA, "https://open.lazada.com/"),
    (LAZADA, "https://www.lazada.com/"),
    (LAZADA, "https://www.lazada.com/about-us"),
    (LAZADA, "https://www.lazada.com/en/careers"),
    (ALIEXPRESS, "https://www.aliexpress.com/"),
    (ALIEXPRESS, "https://de.aliexpress.com/"),
    (ALIEXPRESS, "https://world.aliexpress.com/"),
    (ALIEXPRESS, "https://login.aliexpress.com/"),
    (ALIEXPRESS, "https://www.aliexpress.com/p/order/index.html"),
    (ALIEXPRESS, "https://m.aliexpress.com/account.html"),
    (ALIEXPRESS, "https://inbusiness.aliexpress.com/category/en/all/index_1.html"),
    (ALIEXPRESS, "https://www.aliexpress.com/s/aff-third-party-landing/aliexpress"),
    (ALIBABA, "https://www.alibaba.com/catalogs"),
    ("official-user-alibaba-group", "https://us.alibaba.com/"),
    (XINHUA, "http://m.xinhuanet.com/index.htm?isappinstalled=0"),
    (XINHUA, "https://www.xinhuanet.com/?f=pad"),
    (XINHUA, "https://www.xinhuanet.com/xhsxw.htm"),
)
CONTROLS = (
    (LAZADA, "https://www.lazada.com/news/2026/company-announcement"),
    (ALIEXPRESS, "https://www.aliexpress.com/news/company-announcement"),
    (ALIBABA, "https://www.alibaba.com/news/company-announcement"),
    (XINHUA, "http://www.xinhuanet.com/20261212/72c5a456ad344808a440ab224f9c342d/c.html"),
    ("unrelated-source", "https://www.aliexpress.com/"),
    (ALIEXPRESS, "https://aliexpress.com.example.org/"),
    (CITIC, "https://www.cs.ecitic.com/newsite/notice/20261216/ipo.pdf"),
    (HUATAI, "https://www.htsc.com/site-services/news/20261216.html"),
    (HUATAI, "https://www.htsc.com.cn/notice/detail?id=13"),
    (HUATAI, "https://www.htsc.com.example.org/site-services"),
    ("unrelated-source", "https://www.htsc.com.cn/"),
)


def spec(source_id: str) -> dict:
    return {"id": source_id, "name": "Example", "platform": "用户公司来源",
            "sourceLevel": "官方披露", "region": "全球", "sector": "新消费",
            "keywords": ["Example"], "company": "Example"}


class KnownSourceNavigationTests(unittest.TestCase):
    def test_observed_routes_and_scope(self) -> None:
        for source_id, url in BAD:
            with self.subTest(source_id=source_id, url=url):
                self.assertTrue(gate.is_known_source_navigation(source_id, url))
        for source_id, url in CONTROLS:
            with self.subTest(source_id=source_id, url=url):
                self.assertFalse(gate.is_known_source_navigation(source_id, url))

    def test_search_feed_rejects_before_source_capacity(self) -> None:
        def item(url: str) -> str:
            return ("<item><title>Example announces results</title><link>"
                    + escape(url)
                    + "</link><pubDate>Fri, 11 Dec 2026 08:00:00 GMT</pubDate></item>")
        for source_id in (ALIEXPRESS, CITIC, HUATAI):
            with self.subTest(source_id=source_id):
                landing = next(url for key, url in BAD if key == source_id)
                control = next(url for key, url in CONTROLS if key == source_id)
                feed = "<rss><channel>" + item(landing) + item(control) + "</channel></rss>"
                rows = crawler.parse_feed_items(feed, {**spec(source_id), "maxItems": 1})
                self.assertEqual([row["source"]["url"] for row in rows], [control])

    def test_html_parser_rejects_even_with_publication_metadata(self) -> None:
        body = ('<meta property="article:published_time" content="2026-12-11">'
                '<h1>Example announces results</h1>')
        self.assertIsNone(generic.parse_article(spec(LAZADA), "https://www.lazada.com/en/careers", body,
                                               crawler, ["Example"]))
        self.assertIsNotNone(generic.parse_article(spec(LAZADA), CONTROLS[0][1], body,
                                                  crawler, ["Example"]))

    def test_existing_rows_held_before_authority_or_sector(self) -> None:
        rows = [
            {"id": str(index), "sourceId": source_id, "title": "Example",
             "publishedAt": "2026-12-11", "sector": "AI / AGI" if index % 2 else "新消费",
             "source": {"url": url, "sourceRole": "primary"}}
            for index, (source_id, url) in enumerate(BAD + CONTROLS)
        ]
        published, report = gate.filter_publishable_articles(rows)
        self.assertEqual([row["id"] for row in published],
                         [str(index) for index in range(len(BAD), len(rows))])
        self.assertEqual(report["knownSourceNavigationHeld"], len(BAD))
        self.assertEqual(report["temporaryWeChatHeld"], 0)
        self.assertEqual(report["primary"], len(CONTROLS))


if __name__ == "__main__":
    unittest.main()
