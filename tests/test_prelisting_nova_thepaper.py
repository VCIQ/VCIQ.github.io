"""Artificial HTML only. Never store publisher text or enable collection."""
import json
import unittest
from datetime import timedelta
from unittest.mock import patch

from tools import prelisting_nova_thepaper as nova


class NovaTests(unittest.TestCase):
    def setUp(self):
        meta = {"@type": "NewsArticle", "headline": nova.TITLE, "datePublished": nova.STAMP,
                "mainEntityOfPage": {"@id": nova.URL}, "author": {"name": "杨漾"},
                "publisher": {"name": "澎湃新闻"}}
        body = "人工测试 诺瓦聚变 诺瓦一号 首次等离子体点亮 物理实验阶段"
        self.page = (f'<link rel="canonical" href="{nova.URL}"/>'
                     f'<meta property="og:url" content="{nova.URL}"/>'
                     f'<script type="application/ld+json">{json.dumps(meta, ensure_ascii=False)}</script>'
                     f'<h1>{nova.TITLE}</h1><time dateTime="{nova.STAMP}">2026-12-29 14:01</time>'
                     f'<div class="cententWrap__UojXm">{body}</div>')
        self.enterContext(patch.object(nova, "BODY_SHA", nova.digest(body)))

    def test_exact_identity_and_window(self):
        self.assertEqual(nova.review(nova.URL, self.page, nova.DAY)["status"], "held")
        with patch.object(nova, "HTML_SHA", nova.digest(self.page)):
            for offset, expected in [(-1, "outside_window"), (0, "review_candidate"),
                                     (45, "review_candidate"), (46, "outside_window")]:
                row = nova.review(nova.URL, self.page, nova.DAY + timedelta(days=offset))
                self.assertEqual(row["status"], expected)
            self.assertEqual(nova.review(nova.URL + "1", self.page, nova.DAY)["status"], "held")
            self.assertEqual(nova.review(nova.URL, self.page + " ", nova.DAY)["status"], "held")

    def test_field_drift_even_with_rebound_page(self):
        for old in ("杨漾", "澎湃新闻", nova.STAMP, nova.URL, "14:01", "cententWrap__UojXm",
                    "人工测试", "NewsArticle", "<h1>"):
            changed = self.page.replace(old, "changed", 1)
            with self.subTest(field=old), patch.object(nova, "HTML_SHA", nova.digest(changed)):
                self.assertEqual(nova.review(nova.URL, changed, nova.DAY)["status"], "held")

    def test_registered_document_and_attribution(self):
        from tools import prelisting_direct_sources as direct
        spec, = [s for s in direct.load_registry() if s["kind"] == "novathepaper"]
        self.assertEqual(spec["indexUrl"], nova.URL)
        page = self.page.replace("人工测试", "人工测试" * 30)
        body = "人工测试" * 30 + " 诺瓦聚变 诺瓦一号 首次等离子体点亮 物理实验阶段"
        with patch.object(nova, "HTML_SHA", nova.digest(page)), patch.object(nova, "BODY_SHA", nova.digest(body)):
            checked = direct.verify_reviewed_document(spec, page, nova.DAY)
            self.assertEqual(checked["status"], "review_candidate")
            row = direct._make_reviewed_document_article(spec, checked, "2026-12-30T00:00:00Z")
            self.assertTrue(direct.verified_company_attribution(row))
            self.assertEqual(row["type"], "公司动态")
            self.assertNotIn("canonicalEventId", row)
            row["collectionEvidence"]["bodySha256"] = "0" * 64
            self.assertFalse(direct.verified_company_attribution(row))
