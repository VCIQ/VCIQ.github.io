"""Regression coverage for verified prelisting award-only headlines."""
import unittest

from tools.prelisting_direct_sources import make_article


class PrelistingAwardClassificationTests(unittest.TestCase):
    def article(self, title, url, source_id="prelisting-direct-mw", company="劢微机器人"):
        spec = {
            "id": source_id, "company": company,
            "sector": "机器人", "trackSlug": "track-6l9y0y",
        }
        verified = {
            "status": "review_candidate", "publishedAt": "2026-12-29",
            "url": url, "title": title, "bodySha256": "a" * 64,
            "bodyLength": 200, "htmlSha256": "b" * 64,
        }
        return make_article(spec, verified, "2026-12-29T05:00:00+00:00")

    def test_verified_award_notices_are_company_news(self):
        for suffix, title in (
            ("181", "劢微机器人荣获2026工业机器人领先奖"),
            ("180", "劢微机器人再获英美双奖，智能物流实力获国际认可"),
        ):
            with self.subTest(suffix=suffix):
                url = "https://www.mw-robot.com/gongsixinwen/" + suffix
                article = self.article(title, url)
                self.assertEqual((article["type"], article["importance"]), ("公司动态", 76))
                self.assertEqual(article["publishedAt"], "2026-12-29")
                self.assertEqual(article["source"]["url"], url)
                self.assertEqual(article["collectionEvidence"]["bodySha256"], "a" * 64)

    def test_cardopt_verified_award_only_notice(self):
        url = "https://www.cardopt.com/news/detail?id=546"
        title = "杉数科技荣获钛媒体2026 EDGE AWARDS「最佳AI产业公司」！"
        source_id = "prelisting-direct-cardopt"
        article = self.article(title, url, source_id, "杉数科技")
        self.assertEqual((article["type"], article["importance"]), ("公司动态", 76))
        self.assertEqual(article["source"]["url"], url)
        self.assertEqual(article["collectionEvidence"]["bodySha256"], "a" * 64)
        for changed_title, changed_url, changed_source, expected in (
            (title, url + "7", source_id, "技术突破"),
            (title, url, "prelisting-direct-other", "技术突破"),
            ("杉数科技实现技术突破并获奖", url, source_id, "技术突破"),
            ("杉数科技签署新合作协议并获奖", url, source_id, "商业进展"),
        ):
            with self.subTest(title=changed_title, url=changed_url, source=changed_source):
                result = self.article(changed_title, changed_url, changed_source, "杉数科技")
                self.assertEqual(result["type"], expected)

    def test_independent_technical_and_commercial_events_unchanged(self):
        url = "https://www.mw-robot.com/gongsixinwen/181"
        article = self.article("劢微机器人实现技术突破并获奖", url)
        self.assertEqual((article["type"], article["importance"]), ("技术突破", 85))
        article = self.article("劢微机器人签署新合作协议并获奖", url)
        self.assertEqual((article["type"], article["importance"]), ("商业进展", 84))

    def test_correction_does_not_extend_to_other_sources_or_urls(self):
        title = "劢微机器人荣获2026工业机器人领先奖"
        for source_id, url in (
            ("prelisting-direct-other", "https://www.mw-robot.com/gongsixinwen/181"),
            ("prelisting-direct-mw", "https://www.mw-robot.com/gongsixinwen/182"),
        ):
            with self.subTest(source_id=source_id, url=url):
                self.assertEqual(self.article(title, url, source_id)["type"], "技术突破")


if __name__ == "__main__":
    unittest.main()
