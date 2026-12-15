from __future__ import annotations

import json
import unittest
from pathlib import Path

from tools import core_official_adapters, crawl_articles


class CoreOfficialAdaptersTests(unittest.TestCase):
    def test_install_adds_core_companies_without_duplicates(self) -> None:
        class NewsSource:
            def __init__(
                self,
                source_id,
                name,
                index_url,
                company,
                company_slug,
                region,
                sector,
                path_prefixes,
            ):
                self.id = source_id
                self.name = name
                self.index_url = index_url
                self.company = company
                self.company_slug = company_slug
                self.region = region
                self.sector = sector
                self.path_prefixes = path_prefixes

        source_type = NewsSource

        class FakeCrawler:
            NEWS_SOURCES = (
                source_type(
                    "openai",
                    "OpenAI",
                    "",
                    "OpenAI",
                    "openai",
                    "美国",
                    "AI / AGI",
                    ("/index/",),
                ),
            )
            NewsSource = source_type

            @staticmethod
            def crawl_news_source(*_args, **_kwargs):
                return [], {}

        core_official_adapters.install(FakeCrawler)
        first_ids = [source.id for source in FakeCrawler.NEWS_SOURCES]
        self.assertIn("deepseek", first_ids)
        self.assertIn("bytedance", first_ids)
        self.assertIn("google-deepmind", first_ids)
        self.assertIn("minimax", first_ids)
        self.assertIn("zhipu-ai", first_ids)
        self.assertIn("unitree", first_ids)
        self.assertIn("spacex", first_ids)
        self.assertIn("cerebras", first_ids)
        self.assertIn("scale-ai", first_ids)
        self.assertEqual(len(first_ids), len(set(first_ids)))

        first_crawl = FakeCrawler.crawl_news_source
        core_official_adapters.install(FakeCrawler)
        second_ids = [source.id for source in FakeCrawler.NEWS_SOURCES]
        self.assertEqual(first_ids, second_ids)
        self.assertIs(first_crawl, FakeCrawler.crawl_news_source)

    def test_adapter_set_keeps_core_count_bounded(self) -> None:
        self.assertGreaterEqual(len(core_official_adapters.CORE_OFFICIAL_SOURCES), 10)
        self.assertLessEqual(len(core_official_adapters.CORE_OFFICIAL_SOURCES), 16)
        self.assertTrue(
            all(row["path_prefixes"] for row in core_official_adapters.CORE_OFFICIAL_SOURCES)
        )

    def test_current_first_party_newsroom_routes_are_explicit(self) -> None:
        sources = {
            row["id"]: row for row in core_official_adapters.CORE_OFFICIAL_SOURCES
        }
        self.assertEqual(
            sources["google-deepmind"]["index_url"],
            "https://deepmind.google/blog/",
        )
        self.assertEqual(
            sources["google-deepmind"]["path_prefixes"],
            ("/blog/",),
        )
        self.assertEqual(
            sources["spacex"]["index_url"],
            "https://ir.spacex.com/updates/",
        )
        self.assertIn(
            "/updates/releases-details/",
            sources["spacex"]["path_prefixes"],
        )
        self.assertIn(
            "/updates/releases/details/",
            sources["spacex"]["path_prefixes"],
        )
        self.assertTrue(core_official_adapters._SPACEX_BOOTSTRAP_RELEASE_URLS)
        self.assertTrue(
            all(
                core_official_adapters._spacex_release_url_allowed(url)
                for url in core_official_adapters._SPACEX_BOOTSTRAP_RELEASE_URLS
            )
        )

    def test_deepseek_newsroom_routes_and_article_dates(self) -> None:
        row = next(
            item for item in core_official_adapters.CORE_OFFICIAL_SOURCES
            if item["id"] == "deepseek"
        )
        index = "https://www.deepseek.com/news/"
        self.assertEqual(row["index_url"], index)
        self.assertEqual(row["path_prefixes"], ("/news/",))
        path = Path(__file__).resolve().parents[1] / "config" / "official_company_sources.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        company = next(c for c in registry["companies"] if c["slug"] == "deepseek")
        self.assertIn(index, company["newsUrls"])
        self.assertNotIn("https://api-docs.deepseek.com/news/", company["newsUrls"])

        source = crawl_articles.NewsSource(**row)
        listing = """
          <a href="/news/">更多</a>
          <a href="/news/deepseek-v4-1-flash/">发布</a>
          <a href="/news/deepseek-v4-1-flash/#more">更多</a>
          <a href="https://other.example/news/copy/">转载</a>
          <a href="/pricing/">价格</a>
        """
        urls = crawl_articles.discover_news_urls(source, listing)
        self.assertEqual(urls, [crawl_articles.normalize_url(index + "deepseek-v4-1-flash/")])
        title = "<h1>DeepSeek V4.1 Flash 发布说明</h1>"
        meta = '<meta property="article:published_time" content="2026-09-10">'
        article = crawl_articles.parse_news_article(source, urls[0], meta + title)
        self.assertIsNotNone(article)
        self.assertEqual(article["publishedAt"], "2026-09-10")
        self.assertIsNone(crawl_articles.parse_news_article(source, urls[0], title))

    def test_unitree_listing_parser_uses_first_party_index_metadata(self) -> None:
        body = """
        <html><body>
          <a href="/news/38">
            Kung Fu Meets Spring, Unitree SFG Robots Present Cyber Real Kung Fu
            2026-05-31 Media Coverage
          </a>
          <a href="/news/40/">
            Unitree Announces H2 Plus, an NVIDIA Isaac GR00T Reference Humanoid Robot
            for Academic Research 2026-06-01 Media Coverage
          </a>
          <a href="/products/g1">G1</a>
          <a href="https://example.com/news/999">Untrusted 2026-06-02</a>
        </body></html>
        """
        entries = core_official_adapters._parse_unitree_listing_entries(body)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["publishedAt"], "2026-06-01")
        self.assertEqual(entries[0]["url"], "https://www.unitree.com/news/40/")
        self.assertIn("H2 Plus", entries[0]["title"])
        self.assertEqual(entries[1]["publishedAt"], "2026-05-31")
        self.assertEqual(entries[1]["url"], "https://www.unitree.com/news/38")

    def test_spacex_release_allowlist_rejects_non_first_party_urls(self) -> None:
        allowed = (
            "https://ir.spacex.com/updates/releases-details/2026/SpaceX-Results/default.aspx",
            "https://ir.spacex.com/updates/releases/details/2026/SpaceX-Results/default.aspx",
        )
        for url in allowed:
            with self.subTest(url=url):
                self.assertTrue(core_official_adapters._spacex_release_url_allowed(url))

        rejected = (
            "https://example.com/updates/releases-details/2026/SpaceX-Results/default.aspx",
            "http://ir.spacex.com/updates/releases-details/2026/SpaceX-Results/default.aspx",
            "https://ir.spacex.com/updates/",
            "https://ir.spacex.com/financials/sec-filings-details/default.aspx",
        )
        for url in rejected:
            with self.subTest(url=url):
                self.assertFalse(core_official_adapters._spacex_release_url_allowed(url))

    def test_spacex_release_link_expansion_keeps_only_strict_first_party_paths(self) -> None:
        current = core_official_adapters._SPACEX_BOOTSTRAP_RELEASE_URLS[0]
        newer = (
            "https://ir.spacex.com/updates/releases-details/2026/"
            "SpaceX-Posts-Second-Quarter-2026-Results/default.aspx"
        )
        body = f"""
        <html><body>
          <a href="{newer}">New result</a>
          <a href="https://example.com/updates/releases-details/2026/Fake/default.aspx">Fake</a>
          <a href="/financials/sec-filings-details/default.aspx?FilingId=1">SEC</a>
        </body></html>
        """
        self.assertEqual(
            core_official_adapters._spacex_release_links(body, current),
            [newer],
        )

    def test_spacex_bootstrap_publishes_only_after_first_party_fetch(self) -> None:
        seeds = list(core_official_adapters._SPACEX_BOOTSTRAP_RELEASE_URLS)
        newer = (
            "https://ir.spacex.com/updates/releases-details/2026/"
            "SpaceX-Posts-Second-Quarter-2026-Results/default.aspx"
        )
        evil = (
            "https://example.com/updates/releases-details/2026/"
            "Fake-SpaceX-Release/default.aspx"
        )
        fetches: list[str] = []
        parsed: list[str] = []

        class Source:
            id = "spacex"
            name = "SpaceX"
            index_url = "https://ir.spacex.com/updates/"
            company = "SpaceX"
            company_slug = "spacex"
            region = "美国"
            sector = "商业航天"

        class FakeCrawler:
            MAX_NEWS_PER_SOURCE = 10

            @staticmethod
            def normalize_url(url):
                return url

            @staticmethod
            def crawl_news_source(_source, _user_agent):
                raise RuntimeError("no dated articles parsed from 0 discovered links")

            @staticmethod
            def fetch_text(url, _user_agent):
                fetches.append(url)
                if url == seeds[0]:
                    return f'<html><a href="{newer}">new</a><a href="{evil}">evil</a></html>'
                if url in seeds[1:] or url == newer:
                    return "<html>first-party SpaceX release</html>"
                raise AssertionError(f"unexpected fetch: {url}")

            @staticmethod
            def parse_news_article(_source, url, body):
                parsed.append(url)
                if "first-party" not in body and url != seeds[0]:
                    return None
                return {"sourceId": "spacex", "source": {"url": url}}

            @staticmethod
            def _status(source_id, name, status, scanned, accepted, **kwargs):
                return {
                    "id": source_id,
                    "name": name,
                    "status": status,
                    "scanned": scanned,
                    "accepted": accepted,
                    **kwargs,
                }

        core_official_adapters._install_spacex_bootstrap_adapter(FakeCrawler)
        articles, status = FakeCrawler.crawl_news_source(Source(), "test-agent")
        self.assertGreaterEqual(len(articles), 2)
        self.assertTrue(all(item["sourceId"] == "spacex" for item in articles))
        self.assertIn(seeds[0], fetches)
        self.assertIn(newer, fetches)
        self.assertNotIn(evil, fetches)
        self.assertIn(newer, parsed)
        self.assertEqual(status["urlDiscovery"], "verified-first-party-bootstrap")
        self.assertTrue(status["firstPartyFetched"])
        self.assertGreaterEqual(status["expandedReleaseLinks"], 1)


if __name__ == "__main__":
    unittest.main()
