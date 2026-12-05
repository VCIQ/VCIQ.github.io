"""Synthetic offline evidence must survive only the intended publication gates."""
import copy
import unittest
from datetime import UTC, datetime

from tools import crawl_articles as crawler
from tools import prelisting_direct_sources as adapter


class PrelistingRepostAttributionTests(unittest.TestCase):
    def article(self, *, title="钛媒体 | 杉数科技完成D轮融资"):
        now = datetime.now(UTC)
        spec = next(row for row in adapter.load_registry() if row["kind"] == "cardopt")
        verified = {"status": "review_candidate", "title": title, "originHint": "钛媒体",
            "publishedAt": now.date().isoformat(), "url": "https://www.cardopt.com/news/detail?id=5",
            "bodySha256": "a" * 64, "htmlSha256": "b" * 64, "bodyLength": 200,
            "dateEvidence": "index_and_detail"}
        return adapter.make_article(spec, verified, now.isoformat(timespec="seconds"))

    def assert_ordinary_attribution(self, article):
        self.assertFalse(adapter.verified_company_attribution(article))
        repaired = crawler.repair_media_company_attribution([article])[0]
        self.assertEqual(repaired["company"], crawler.infer_company(article["title"], "")[0])
        self.assertEqual(repaired["source"]["evidenceGrade"], "C")
        self.assertEqual(repaired["source"]["sourceRole"], "corroboration")
        self.assertFalse(repaired.get("curated", False))

    def test_verified_repost_keeps_company_without_source_promotion(self):
        article = self.article()
        original = copy.deepcopy(article)
        self.assertTrue(adapter.verified_company_attribution(article))
        repaired = crawler.repair_media_company_attribution([article])[0]
        self.assertEqual(repaired["company"], "杉数科技")
        self.assertEqual(repaired["source"]["evidenceGrade"], "C")
        self.assertEqual(repaired["source"]["sourceRole"], "corroboration")
        self.assertEqual(repaired["source"]["level"], "媒体报道")
        self.assertFalse(repaired.get("curated", False))
        self.assertEqual(article, original, "publication repair must not mutate the supplied evidence")

    def test_missing_collection_evidence_has_no_identity_exception(self):
        article = self.article()
        article.pop("collectionEvidence")
        self.assert_ordinary_attribution(article)

    def test_wrong_company_has_no_identity_exception(self):
        article = self.article()
        article["company"] = "脑虎科技"
        self.assert_ordinary_attribution(article)

    def test_wrong_domain_has_no_identity_exception(self):
        article = self.article()
        article["source"]["url"] = "https://example.org/news/detail?id=5"
        article["publicationDateEvidence"]["sourceUrl"] = article["source"]["url"]
        self.assert_ordinary_attribution(article)

    def test_date_and_body_proof_are_required(self):
        cases = (
            ("date", lambda row: row["publicationDateEvidence"].update(publishedAt="2000-01-01")),
            ("body hash", lambda row: row["collectionEvidence"].update(bodySha256="invalid")),
            ("HTML hash", lambda row: row["collectionEvidence"].update(htmlSha256="invalid")),
            ("short body", lambda row: row["collectionEvidence"].update(bodyLength=12)),
        )
        for label, mutate in cases:
            with self.subTest(proof=label):
                article = self.article()
                mutate(article)
                self.assert_ordinary_attribution(article)

    def test_company_exception_does_not_bypass_financing_classification(self):
        article = self.article(title="钛媒体 | 杉数科技发布优化求解器新版")
        article["type"] = "融资"
        self.assertTrue(adapter.verified_company_attribution(article))
        self.assertFalse(crawler.financing_event_supported(article["title"], article["summary"]))
        repaired = crawler.repair_media_company_attribution([article])[0]
        self.assertEqual(repaired["company"], "杉数科技")
        self.assertEqual(repaired["type"], "产品发布")
        self.assertEqual(repaired["source"]["evidenceGrade"], "C")
        self.assertEqual(repaired["source"]["sourceRole"], "corroboration")
        self.assertFalse(repaired.get("curated", False))


if __name__ == "__main__":
    unittest.main()
