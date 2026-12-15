"""Offline checks for Cerebras blog publication dates in the native crawler."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from tools import crawl_articles as crawler
from tools.core_official_adapters import CORE_OFFICIAL_SOURCES


SOURCE = crawler.NewsSource(**next(row for row in CORE_OFFICIAL_SOURCES if row["id"] == "cerebras"))
BASE = SOURCE.index_url + "/"
# Date labels and paths from first-party server-rendered headers, 2026-12-15.
SAMPLES = (
    ("inkling-2", "Dec 11 2026", "2026-12-11"),
    ("what-it-took-to-build-wafer-scale-and-why-it-lasts", "Nov 05 2026", "2026-11-05"),
    ("cerebras-launches-disaggregated-inference", "Nov 17 2026", "2026-11-17"),
)
DATE = "<p>Dec 11 2026</p>"
TITLE = "<h1>Cerebras article headline</h1>"


class CerebrasArticleDates(unittest.TestCase):
    def parse(self, body, url=BASE + "inkling-2"):
        return crawler.parse_news_article(SOURCE, url, body)

    def test_native_index_and_details(self):
        pages = {SOURCE.index_url: "".join(f'<a href="/blog/{p}">read</a>' for p, _, _ in SAMPLES)}
        for path, label, _ in SAMPLES:
            pages[BASE + path] = (
                f'<meta property="og:url" content="{BASE}{path}">'
                '<meta property="og:title" content="Cerebras">'
                '<nav><p>Dec 12 2026</p></nav><main><div class="grid">'
                f'<p class="font-mono text-accent">{label}</p>\n{TITLE}'
                '</div><aside><time datetime="2026-12-13">Other item</time></aside></main>'
            )
        with patch.object(crawler, "fetch_text", side_effect=lambda url, ua: pages[url]):
            articles, status = crawler.crawl_news_source(SOURCE, "test")
        self.assertEqual((status["scanned"], status["accepted"]), (3, 3))
        for item, (path, _, expected) in zip(articles, SAMPLES, strict=True):
            self.assertEqual(item["publishedAt"], expected)
            self.assertEqual(item["title"], "Cerebras article headline")
            self.assertEqual(item["source"]["url"], BASE + path)
            self.assertEqual(crawler.validate_article(item), [])

    def test_only_requested_company_blog_detail(self):
        body = f"<main>{DATE}{TITLE}</main>"
        for url in (
            "https://cerebras.ai/blog/inkling-2",
            "https://www.cerebras.ai.example.com/blog/inkling-2",
            "http://www.cerebras.ai/blog/inkling-2",
            "https://www.cerebras.ai/news/inkling-2",
            BASE, BASE + "tag/news", BASE + "../inkling-2",
        ):
            with self.subTest(url=url):
                self.assertIsNone(self.parse(body, url))
        for url in ("https://example.org/inkling-2", BASE + "different"):
            with self.subTest(canonical=url):
                self.assertIsNone(self.parse(f'<meta property="og:url" content="{url}">{body}'))

    def test_only_plain_unique_adjacent_date(self):
        for fragment in (
            "<p>Dec 11 2026 Nov 05 2026</p>", "<p>Feb 30 2026</p>",
            "<p>Dec 31 2999</p>", "<p>On Dec 11 2026</p>",
            "<p>Foo 11 2026</p>", "<p>Dec <b>11</b> 2026</p>",
            "<div>Dec 11 2026</div>", "<p hidden>Dec 11 2026</p>",
            DATE + "<hr>", DATE + "other", DATE + DATE,
            DATE + "<p>Nov 05 2026</p>", "<div>" + DATE + "</div>",
            TITLE + DATE, "<script>" + DATE + "</script>",
            '<meta property="article:published_time" content="2026-11-03">',
            '<time datetime="2026-11-03">Post date</time>',
        ):
            with self.subTest(fragment=fragment):
                self.assertIsNone(self.parse(f"<main>{fragment}{TITLE}</main>"))

    def test_no_navigation_or_recommendation_dates(self):
        for start, end in (
            ("<nav>", "</nav>"), ("<aside>", "</aside>"), ("<footer>", "</footer>"),
            ('<div role="navigation">', "</div>"),
            ('<section id="recommended-posts">', "</section>"),
            ('<div class="related-posts">', "</div>"),
            ('<a href="/blog/unrelated">', "</a>"),
        ):
            with self.subTest(start=start):
                self.assertIsNone(self.parse(f"<main>{start}{DATE}{TITLE}{end}</main>"))
        self.assertIsNone(self.parse(f"{DATE}{TITLE}"))
        self.assertIsNone(self.parse(f"<main>{TITLE}<aside>{DATE}{TITLE}</aside></main>"))

    def test_first_heading_must_supply_its_own_title(self):
        self.assertIsNone(self.parse(f"<main>{DATE}<h1></h1>{TITLE}</main>"))
        article = self.parse(f"<main>{DATE}{TITLE}<h1>Other article</h1></main>")
        self.assertEqual(article["title"], "Cerebras article headline")

    def test_other_newsrooms_unchanged(self):
        other = replace(SOURCE, id="other")
        body = f"<main>{DATE}{TITLE}</main>"
        self.assertIsNone(crawler.parse_news_article(other, BASE + "inkling-2", body))
        page = '<meta property="article:published_time" content="2026-11-03">' + body
        self.assertEqual(crawler.parse_news_article(other, BASE + "inkling-2", page)["publishedAt"],
                         "2026-11-03")
