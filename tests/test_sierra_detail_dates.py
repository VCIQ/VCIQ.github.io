"""Sierra's main byline and linked recommendations must not exchange dates."""
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import patch

from tools import crawl_official_companies as official
from tools.crawl_articles import merge_articles, validate_article


SPEC = next(s for s in official.load_registry() if s.slug == "sierra")
BLOG = "https://sierra.ai/blog"
URL = BLOG + "/team-operations"
STAMP = "2026-12-10T16:00:00.000Z"
TITLE = "How teams coordinate service"
SCHEMA = {"@type": "Article", "mainEntityOfPage": URL, "datePublished": STAMP, "headline": TITLE}
CARD = ('<article><a href="/blog/other-topic"><time datetime="2026-11-13T17:00:00.000Z">'
        'November 13, 2026</time></a></article>')


def page(schema=SCHEMA):
    return (f'<link rel="canonical" href="{URL}"/>'
            f'<meta property="article:published_time" content="{STAMP}"/>'
            f'<script type="application/ld+json">{json.dumps(schema)}</script>'
            f'<main><article><header><h1>{TITLE}</h1></header>'
            '<aside><time>December 10, 2026</time></aside>'
            '<p>We first reviewed the plan on 2024-03-15.</p></article></main>' + CARD)


class SierraPublicationTest(TestCase):
    def parse(self, body, spec=SPEC, url=URL):
        return official._article_from_page(spec, url, body, index_evidence=[
            {"title": TITLE, "publishedAt": "2026-12-10", "method": "official-index-link"},
        ])

    def test_real_link_identity_and_no_duplicate(self):
        row = self.parse(page())
        self.assertEqual(row["source"]["url"], URL)
        self.assertEqual(row["title"], TITLE)
        self.assertEqual(row["publishedAt"], "2026-12-10")
        self.assertEqual(row["sourceId"], "official-sierra")
        self.assertEqual(validate_article(row), [])
        self.assertEqual(len(merge_articles([row], [row])), 1)

    def test_wrong_identity_or_explicit_time_is_rejected_even_with_index(self):
        for field, value in [
            ("@type", "WebSite"), ("headline", "Another article"), ("mainEntityOfPage", URL + "-other"),
            ("datePublished", "2026-12-09T16:00:00.000Z"), ("datePublished", "2026-12-10T17:00:00.000Z"),
        ]:
            with self.subTest(field=field, value=value):
                self.assertIsNone(self.parse(page({**SCHEMA, field: value})))
        for html in (
            page().replace(URL, URL + "-other", 1), page().replace('rel="canonical"', 'rel="alternate"'),
            page().replace("December 10", "December 9"), page().replace("December 10", "Yesterday"),
            page().replace(STAMP, "1999-03-01", 1), page().replace("2026", "2999"),
            page().replace("<main>", '<meta property="og:url" content="https://example.org/"><main>'),
            page().replace("<main>", '<meta property="og:title" content="Another article"><main>'),
            page().replace("<main><article><header>", "<header>").replace("</header>", "</header><main><article>"),
            page().replace("</header>", "</header></article><article>"),
            page().replace("<main>", '<meta name="date" content="2026-12-09"><main>'),
            page().replace("<main>", f'<meta name="article:published_time" content="{STAMP}"><main>'),
            page().replace("</aside>", "<time>December 5, 2026</time></aside>"),
            page().replace("</aside>", "</aside><time>December 5, 2026</time>"),
            page().replace("</main>", CARD + "</main>"),
            page().replace("</main>", ""),
            page().replace("<time>December 10, 2026</time>", "<time></time>").replace(
                "November 13, 2026", "December 10, 2026"),
            page().replace("<time>", "<time hidden>"),
        ):
            with self.subTest(html=html):
                self.assertIsNone(self.parse(html))

    def test_recommendations_must_link_to_other_blog_articles(self):
        for target in ["/blog/team-operations", "/blog/", "https://example.org/blog/post",
                       "/blog/../topic", "/blog/foo?next=2", "/product/other"]:
            with self.subTest(target=target):
                self.assertIsNone(self.parse(page().replace("/blog/other-topic", target)))
        self.assertIsNone(self.parse(page().replace(CARD, '<time datetime="2026-12-01">Elsewhere</time>')))

    def test_domain_window_and_generic_conflicts_are_unchanged(self):
        self.assertIsNone(self.parse(page(), replace(SPEC, slug="other")))
        self.assertIsNone(self.parse(page().replace(URL, "https://sierra.ai.evil.org/blog/one"),
                                     url="https://sierra.ai.evil.org/blog/one"))
        self.assertIsNone(self.parse(page().replace("2026", "2022")))

    def test_dated_links_precede_pinned_navigation_within_the_same_budget(self):
        pinned = "".join(f'<a href="/blog/archive-{i}">Older post {i}</a>' for i in range(12))
        listing = (pinned + '<a href="/blog/first">First<time>December 7, 2026</time></a>'
                   '<a href="/blog/team-operations">Team<time>December 10, 2026</time></a>'
                   '<a href="/blog/team-operations">Duplicate</a>'
                   '<a href="https://example.org/blog/skip">Offsite<time>December 11, 2026</time></a>')
        pages = {BLOG: listing, SPEC.homepage: "<html></html>", URL: page()}
        with patch.object(official, "fetch_text", side_effect=lambda url, *args, **kwargs: pages[url]) as fetch:
            rows, status = official.crawl_company(replace(SPEC, max_items=1), "tests")
        self.assertEqual(status["status"], "ok")
        self.assertEqual([r["source"]["url"] for r in rows], [URL])
        self.assertEqual([c.args[0] for c in fetch.call_args_list], [BLOG, SPEC.homepage, URL])
        elsewhere, _ = official.discover_candidate_urls(
            "https://example.org/blog", listing, ("example.org",), 1,
        )
        self.assertEqual(elsewhere, ["https://example.org/blog/archive-0"])
