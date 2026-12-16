"""Offline regression coverage for the two generated capital Google feeds."""
from __future__ import annotations

import unittest
from xml.sax.saxutils import escape

from tools import article_publication_gate as gate
from tools import crawl_articles as crawler
from tools import source_evidence, tracking_quality


class CapitalGoogleTest(unittest.TestCase):
    def parse(self, headline, *, publisher="投资界", source="innovation-capital-google-cn",
              host="news.google.com", description=None, keywords=("D轮",), suffix=None):
        spec = {
            "id": f"user-track-{source}", "name": "科创资本 · Google News",
            "platform": "Google News", "sourceLevel": "待交叉验证", "adapter": "rss",
            "sector": "科创资本", "keywords": list(keywords),
            "url": "https://news.google.com/rss/search?q=sample",
        }
        title = f"{headline} - {publisher if suffix is None else suffix}"
        if description is None:
            description = f"<a>{headline}</a>&nbsp;&nbsp;<font>{publisher}</font>"
        body = (
            f"<rss><channel><item><title>{escape(title)}</title>"
            f"<source>{escape(publisher)}</source>"
            f"<description>{escape(description)}</description>"
            f"<link>https://{host}/rss/articles/example</link>"
            "<pubDate>Wed, 16 Dec 2026 09:53:00 GMT</pubDate></item></channel></rss>"
        )
        return spec, crawler.parse_feed_items(body, spec)

    @staticmethod
    def select(spec, items):
        enriched = source_evidence.enrich_article_sources(
            crawler.repair_media_company_attribution(items)
        )
        qualified, quality = tracking_quality.apply_tracking_quality(
            enriched, {"publicDiscovery": [spec]}, cluster=False
        )
        published, _ = gate.filter_publishable_articles(qualified)
        return published, quality

    def test_verified_subject_both_routes_existing_threshold(self):
        for edition in ("cn", "us"):
            for name in ("士泽生物", "士泽生物医药股份有限公司"):
                with self.subTest(edition=edition, name=name):
                    title = f"{name}宣布完成逾3亿元人民币D轮融资，加速研发项目推进"
                    spec, items = self.parse(title, source=f"innovation-capital-google-{edition}")
                    self.assertEqual(items[0]["title"], title)
                    self.assertEqual(items[0]["summary"], title)
                    self.assertEqual(items[0]["company"], "士泽生物")
                    self.assertNotIn("companySlug", items[0])
                    published, quality = self.select(spec, items)
                    self.assertEqual(quality["minimumScore"], 31)
                    self.assertEqual(len(published), 1)
                    self.assertEqual(published[0]["source"]["sourceRole"], "discovery")
                    self.assertEqual(published[0]["source"]["level"], "待交叉验证")
                    self.assertEqual(published[0]["type"], "融资")

    def test_attribution_never_counts_as_a_keyword_or_event(self):
        _, items = self.parse("校园研究交流会举行", publisher="南京航空航天大学",
                              keywords=("航空航天",))
        self.assertEqual(items, [])
        title = "示例企业宣布完成逾3亿元人民币D轮融资，加速关键研发项目和长期市场计划的持续落地进程"
        spec, items = self.parse(title)
        score, _, _ = tracking_quality.score_tracking_article(items[0], spec)
        self.assertEqual(score, 30)  # 9 authority + 15 keyword + 6 financing
        published, quality = self.select(spec, items)
        self.assertFalse(published)
        self.assertEqual(quality["rejectedUserArticles"], 1)

    def test_unknown_competing_and_forward_looking_subjects_stay_unresolved(self):
        for title in (
            "某新公司宣布完成3亿元D轮融资",
            "士泽生物与示例公司完成3亿元D轮融资",
            "士泽生物拟完成D轮融资",
            "士泽生物宣布完成D轮融资计划",
            "士泽生物否认已完成D轮融资",
            "士泽生物宣布完成D轮融资，另一企业同步融资",
            "士泽生物投资的公司已完成D轮融资",
            "示例公司完成D轮融资，士泽生物领投",
        ):
            with self.subTest(title=title):
                spec, items = self.parse(title, description="士泽生物曾参与合作")
                self.assertEqual(items[0]["company"], "科技产业")
                self.assertFalse(self.select(spec, items)[0])

    def test_relevance_and_unambiguous_ownership_are_required(self):
        spec, items = self.parse("士泽生物完成D轮融资")
        self.assertFalse(self.select(spec, [{**items[0], "title": "其他报道", "summary": ""}])[0])
        spec, items = self.parse("士泽生物完成D轮融资，推进OpenAI合作")
        self.assertEqual(items[0]["company"], "科技产业")
        self.assertNotIn("companySlug", items[0])
        self.assertFalse(self.select(spec, items)[0])
        _, items = self.parse("OpenAI完成D轮融资")
        self.assertEqual(items[0]["company"], "OpenAI")

    def test_unrelated_routes_hosts_and_nonmatching_suffix_are_untouched(self):
        title = "士泽生物完成D轮融资"
        for options in (
            {"source": "health-google-cn"},
            {"source": "innovation-capital-bing"},
            {"host": "news.google.com.example.org"},
            {"suffix": "不同来源"},
        ):
            with self.subTest(options=options):
                _, items = self.parse(title, **options)
                self.assertIn(" - ", items[0]["title"])
                self.assertEqual(items[0]["company"], "科技产业")

    def test_real_reference_to_publisher_in_body_is_preserved(self):
        _, items = self.parse("士泽生物完成D轮融资", description="投资界对本轮融资有详细报道")
        self.assertEqual(items[0]["summary"], "投资界对本轮融资有详细报道")


if __name__ == "__main__":
    unittest.main()
