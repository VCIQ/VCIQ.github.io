"""Regression coverage for real Chinese-market RSS date formats (#696)."""

import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tools import crawl_articles as crawler


def feed(*rows):
    return "<rss><channel>" + "".join(
        f"<item><title>{title}</title><link>https://media.example/{index}</link>"
        f"<description>测试候选内容</description><pubDate>{date}</pubDate></item>"
        for index, (title, date) in enumerate(rows)
    ) + "</channel></rss>"


SPEC = {
    "id": "localized-rss-regression",
    "name": "Test RSS",
    "url": "https://media.example/rss",
    "adapter": "rss",
    "platform": "Bing 搜索",
    "sourceLevel": "待交叉验证",
    "region": "中国",
    "sector": "拟上市重点企业",
    "keywords": ["示例科技"],
    "strictTitleKeywords": True,
    "maxItems": 8,
}


class LocalizedRSSDateTests(unittest.TestCase):
    def test_localized_rss_formats_observed_in_bing(self):
        for value, expected in (
            ("周三, 28 10月 2026 16:54:00 GMT", "2026-10-28"),
            ("周三, 28 10月 2026 08:26:00 GMT", "2026-10-28"),
            ("周四, 09 7月 2026 02:16:00 GMT", "2026-07-09"),
            ("星期三，28 10月 2026 08:26:00 UTC", "2026-10-28"),
        ):
            with self.subTest(value=value):
                self.assertEqual(crawler.normalize_date(value), expected)

    def test_localized_dates_keep_validation_for_calendar_time_and_future(self):
        future = datetime.now(ZoneInfo("Asia/Taipei")).date() + timedelta(days=2)
        for value in (
            "周三, 31 2月 2026 08:26:00 GMT",
            "周三, 28 13月 2026 08:26:00 GMT",
            "周三, 28 10月 2026 25:26:00 GMT",
            "周三, 28 10月 2026 08:66:00 GMT",
            "周三, 28 10月 2026 08:26:00 XYZ",
            f"周三, {future.day} {future.month}月 {future.year} 08:26:00 GMT",
            "10月28日",
        ):
            with self.subTest(value=value):
                self.assertIsNone(crawler.normalize_date(value))

    def test_standard_date_formats_unchanged(self):
        self.assertEqual(crawler.normalize_date("Wed, 28 Oct 2026 16:54:00 GMT"), "2026-10-28")
        self.assertEqual(crawler.normalize_date("2026年10月28日"), "2026-10-28")
        self.assertEqual(crawler.normalize_date("2026-10-28"), "2026-10-28")

    def test_feed_retains_matching_localized_candidate_but_rejects_invalid_and_unrelated(self):
        body = feed(
            ("示例科技发布新产品", "周三, 28 10月 2026 16:54:00 GMT"),
            ("无关公司融资", "周三, 28 10月 2026 16:54:00 GMT"),
            ("示例科技发布新产品", "周三, 31 2月 2026 08:26:00 GMT"),
        )
        articles = crawler.parse_feed_items(body, SPEC)
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["publishedAt"], "2026-10-28")
        self.assertEqual(articles[0]["sourceId"], SPEC["id"])

    def test_raw_rss_entry_count_distinguishes_filtered_from_empty(self):
        body = feed(
            ("无关公司融资", "周三, 28 10月 2026 16:54:00 GMT"),
            ("另一个无关公司", "周三, 28 10月 2026 16:54:00 GMT"),
        )
        with patch.object(crawler, "fetch_text", return_value=body):
            articles, status = crawler._crawl_config_source(SPEC, "test-agent")
        self.assertEqual(articles, [])
        self.assertEqual(status["status"], "empty")
        self.assertEqual(status["rssRawEntries"], 2)
        self.assertEqual(status["accepted"], 0)
        with patch.object(crawler, "fetch_text", return_value=feed()):
            _, status = crawler._crawl_config_source(SPEC, "test-agent")
        self.assertEqual(status["rssRawEntries"], 0)

    def test_raw_count_includes_unaccepted_entries_and_preserves_legacy_counters(self):
        body = feed(
            ("示例科技发布新产品", "周三, 28 10月 2026 16:54:00 GMT"),
            ("无关公司融资", "周三, 28 10月 2026 16:54:00 GMT"),
        )
        with patch.object(crawler, "fetch_text", return_value=body):
            articles, status = crawler._crawl_config_source(SPEC, "test-agent")
        self.assertEqual(len(articles), 1)
        self.assertEqual(status["rssRawEntries"], 2)
        self.assertEqual(status["scanned"], 1)
        self.assertEqual(status["accepted"], 1)


if __name__ == "__main__":
    unittest.main()
