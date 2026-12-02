"""Regression fixtures for the real prelisting RSS false positives (#696)."""

from __future__ import annotations

import unittest

from tools import article_publication_gate as gate
from tools import source_evidence
from tools import source_performance


SID = "user-source-source-manual-814ff35f231b01e5"
NAVIGATION_ROWS = (
    ("DeepSeek Platform", "https://platform.deepseek.com/", "公司动态"),
    ("DeepSeek", "https://cdn.deepseek.com/", "公司动态"),
    ("DeepSeek | Into the Unknown", "https://www.deepseek.com/", "公司动态"),
    ("DeepSeek | API 开放平台", "https://www.deepseek.com/platform", "公司动态"),
    ("DeepSeek | 深度求索 - DeepSeek官网", "https://deepseekdl.net/", "公司动态"),
    ("DeepSeek | API Platform", "https://www.deepseek.com/en/platform", "公司动态"),
    ("DeepSeek | 探索未至之境 - DeepSeek官网", "https://deepseekmc.net/", "公司动态"),
    ("Download DeepSeek", "https://www.deepseek.com/en/download", "公司动态"),
    ("DeepSeek · GitHub", "https://github.com/deepseek-ai", "公司动态"),
    ("DeepSeek App", "https://download.deepseek.com/", "公司动态"),
    ("DeepSeek V4 Pro 0813 - API Pricing & Benchmarks | OpenRouter", "https://openrouter.ai/deepseek/deepseek-v4-pro-0813", "技术突破"),
    ("DeepSeek - Wikipedia", "https://en.wikipedia.org/wiki/DeepSeek", "公司动态"),
    ("DeepSeek - AI Assistant - Apps on Google Play", "https://play.google.com/store/apps/details?hl=en&id=com.deepseek.chat", "公司动态"),
    ("DeepSeek - AI Assistant - App Store", "https://apps.apple.com/us/app/deepseek-ai-assistant/id6737597349", "公司动态"),
    ("deepseek-ai/DeepSeek-V4-Pro-0813 · Hugging Face", "https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro-0813", "公司动态"),
)


def row(title, url, event_type="公司动态", **overrides):
    article = {
        "id": url,
        "sourceId": SID,
        "title": title,
        "summary": "",
        "company": "DeepSeek",
        "companySlug": "deepseek",
        "type": event_type,
        "publishedAt": "2026-12-01",
        "qualityScore": 90,
        "sourceRole": "corroboration",
        "source": {
            "name": "拟上市重点企业 专项检索 1",
            "url": url,
            "level": "媒体报道",
            "platform": "用户媒体 RSS",
            "sourceRole": "corroboration",
            "evidenceGrade": "C",
        },
    }
    article.update(overrides)
    return article


class PrelistingSearchPublicationTests(unittest.TestCase):
    def test_actual_navigation_rows_are_held_even_with_legacy_media_role(self):
        self.assertEqual(len(NAVIGATION_ROWS), 15)
        rows = [row(*fixture) for fixture in NAVIGATION_ROWS]
        published, report = gate.filter_publishable_articles(rows)
        self.assertEqual(published, [])
        self.assertEqual(report["prelistingSearchSeen"], len(rows))
        self.assertEqual(report["prelistingSearchHeld"], len(rows))

    def test_all_nine_search_ids_override_stale_evidence_roles(self):
        self.assertEqual(len(source_evidence.PRELISTING_SEARCH_SOURCE_IDS), 9)
        for sid in source_evidence.PRELISTING_SEARCH_SOURCE_IDS:
            with self.subTest(source_id=sid):
                article = row("DeepSeek", "https://example.test/", sourceId=sid)
                enriched = source_evidence.enrich_article_sources([article])[0]
                self.assertEqual(enriched["sourceRole"], "discovery")
                self.assertEqual(enriched["source"]["evidenceGrade"], "D")
                self.assertEqual(enriched["source"]["sourceRole"], "discovery")

    def test_unrelated_rss_and_curated_record_keep_their_contract(self):
        media = row("DeepSeek", "https://example.test/", sourceId="other-media")
        curated = row("DeepSeek", "https://example.test/profile", curated=True)
        enriched = source_evidence.enrich_article_sources([media, curated])
        self.assertEqual(enriched[0]["sourceRole"], "corroboration")
        self.assertEqual(enriched[1], curated)
        published, _ = gate.filter_publishable_articles(enriched)
        self.assertEqual(len(published), 2)

    def test_dated_event_articles_still_pass_existing_discovery_gate(self):
        # Original URLs/headlines re-read as known positives, not new Gold facts.
        positives = (
            ("脑虎科技完成7亿元B轮融资", "脑虎科技", "https://www.neuroxess.com/news/naohukejiwancheng7yiyuanblunrongziguotoujulishenchuangtouyuqinzhizibenlingtou/"),
            ("凌川科技完成10亿元B轮融资", "凌川科技", "https://kfqgw.beijing.gov.cn/cxyzkfq/yzal/202611/t20261109_4938448.html"),
            ("蓝点触控宣布完成D3轮融资", "蓝点触控", "https://www.bjnews.com.cn/detail/1794886292129396.html"),
        )
        rows = [
            row(title, url, "融资", company=company, companySlug="")
            for title, company, url in positives
        ]
        rows.append(row(
            "DeepSeek announces new model", "https://example.test/news/model",
            "产品发布",
        ))
        enriched = source_evidence.enrich_article_sources(rows)
        published, report = gate.filter_publishable_articles(enriched)
        self.assertEqual(len(published), len(rows))
        self.assertEqual(report["prelistingSearchHeld"], 0)

    def test_root_page_and_missing_date_are_held_even_with_event_title(self):
        rows = [
            row("DeepSeek 发布新模型", "https://example.test/", "产品发布"),
            row("DeepSeek 发布新模型", "https://example.test/en/platform", "产品发布"),
            row("DeepSeek 发布新模型", "https://example.test/news/model", "产品发布", publishedAt=""),
        ]
        published, report = gate.filter_publishable_articles(rows)
        self.assertEqual(published, [])
        self.assertEqual(report["prelistingSearchHeld"], len(rows))

    def test_post_gate_accounting_no_longer_counts_navigation_as_published(self):
        articles = [row(*fixture) for fixture in NAVIGATION_ROWS]
        statuses = [{"id": SID, "accepted": len(articles)}]
        published, _ = gate.filter_publishable_articles(articles)
        source_performance.annotate_publication_metrics(articles, published, statuses)
        self.assertEqual(statuses[0]["publishedCount"], 0)
        self.assertEqual(statuses[0]["candidateCount"], len(articles))
        self.assertEqual(
            statuses[0]["candidateCount"],
            statuses[0]["duplicateCount"] + statuses[0]["droppedCount"]
            + statuses[0]["withheldCount"] + statuses[0]["publishedCount"],
        )


if __name__ == "__main__":
    unittest.main()
