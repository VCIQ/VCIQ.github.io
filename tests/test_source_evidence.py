from __future__ import annotations

import unittest

from tools.source_evidence import (
    article_source_grade_index,
    classify_source_evidence,
    classify_source_role,
    enrich_article_sources,
    enrich_source_evidence,
    validate_source_evidence,
)


class SourceEvidenceTests(unittest.TestCase):
    def test_regulatory_sources_are_grade_a(self) -> None:
        self.assertEqual(
            classify_source_evidence(
                level="监管文件",
                platform="SEC",
                url="https://www.sec.gov/Archives/sample",
            ),
            "A",
        )
        self.assertEqual(
            classify_source_evidence(
                level="官方披露",
                platform="公告",
                url="https://static.cninfo.com.cn/sample.pdf",
            ),
            "A",
        )

    def test_first_party_sources_are_grade_b_and_primary(self) -> None:
        source = enrich_source_evidence(
            {
                "name": "Google DeepMind",
                "url": "https://deepmind.google/blog/sample",
                "level": "官方披露",
                "platform": "官方网站",
            },
            source_id="official-google",
        )
        self.assertEqual(source["evidenceGrade"], "B")
        self.assertEqual(source["sourceRole"], "primary")
        self.assertIn("主体官方", source["evidenceLabel"])

    def test_media_and_database_sources_are_grade_c_and_corroboration(self) -> None:
        source = enrich_source_evidence(
            {
                "name": "TechCrunch",
                "url": "https://techcrunch.com/story",
                "level": "媒体报道",
                "platform": "专业媒体",
            },
            source_id="techcrunch",
        )
        self.assertEqual(source["evidenceGrade"], "C")
        self.assertEqual(source["sourceRole"], "corroboration")
        self.assertEqual(source["sourceRoleLabel"], "交叉核验参考来源")
        self.assertEqual(
            classify_source_evidence(
                level="数据库记录",
                platform="OpenAlex",
            ),
            "C",
        )

    def test_discovery_indexes_are_grade_d_even_when_named_like_media(self) -> None:
        self.assertEqual(
            classify_source_evidence(
                level="待交叉验证",
                platform="用户追踪",
                source_name="媒体线索",
            ),
            "D",
        )

    def test_auto_media_and_search_sources_are_discovery_even_when_grade_c(self) -> None:
        self.assertEqual(
            classify_source_role(
                grade="C",
                source_id="user-source-source-auto-media-example-com",
                platform="Example Media",
                url="https://example.com/story",
            ),
            "discovery",
        )
        self.assertEqual(
            classify_source_role(
                grade="C",
                source_id="user-track-ai-google-us",
                platform="Google",
                url="https://example.com/story",
            ),
            "discovery",
        )
        self.assertEqual(
            classify_source_role(
                grade="C",
                source_id="finance-media-index",
                platform="金融媒体",
                url="https://reuters.com/example",
            ),
            "discovery",
        )

    def test_runtime_source_id_overrides_preliminary_media_role(self) -> None:
        # `_source()` may enrich a media row before sourceId exists, producing a
        # preliminary corroboration role.  Once the stable runtime ID is known,
        # automatic media must be reclassified as discovery.
        rows = enrich_article_sources(
            [
                {
                    "sourceId": "user-source-source-auto-media-example-com",
                    "source": {
                        "name": "Example Media",
                        "url": "https://example.com/story",
                        "level": "媒体报道",
                        "platform": "Example Media",
                        "sourceRole": "corroboration",
                    },
                }
            ]
        )
        self.assertEqual(rows[0]["source"]["evidenceGrade"], "C")
        self.assertEqual(rows[0]["source"]["sourceRole"], "discovery")

    def test_direct_wechat_is_corroboration_not_search_discovery(self) -> None:
        self.assertEqual(
            classify_source_role(
                grade="C",
                source_id="user-track-wechat-ai",
                platform="微信",
                url="https://mp.weixin.qq.com/s/example",
            ),
            "corroboration",
        )

    def test_explicit_portfolio_role_survives_article_enrichment(self) -> None:
        rows = enrich_article_sources(
            [
                {
                    "sourceId": "professional-media-tail",
                    "sourceRole": "discovery",
                    "source": {
                        "name": "Tail Media",
                        "url": "https://tail.example/story",
                        "level": "媒体报道",
                        "platform": "Tail Media",
                        "sourceRole": "discovery",
                    },
                }
            ]
        )
        self.assertEqual(rows[0]["source"]["evidenceGrade"], "C")
        self.assertEqual(rows[0]["source"]["sourceRole"], "discovery")
        self.assertEqual(rows[0]["sourceRole"], "discovery")
        self.assertEqual(validate_source_evidence(rows[0]["source"]), [])

    def test_explicit_prelisting_repost_keeps_media_grade_after_enrichment(self):
        from copy import deepcopy

        row = {
            "sourceId": "prelisting-direct-cardopt",
            "company": "杉数科技",
            "type": "融资",
            "publishedAt": "2026-11-23",
            "source": {"name": "杉数科技 官方动态", "level": "媒体报道",
                       "platform": "官方网站", "url": "https://www.cardopt.com/news/detail?id=5",
                       "evidenceGrade": "C", "sourceRole": "corroboration"},
            "collectionEvidence": {"adapter": "prelisting-direct-v1", "contentRelation": "repost",
                                   "originHint": "钛媒体", "originIndependence": "unverified"},
        }
        for stale in (False, True):
            with self.subTest(stale=stale):
                item = deepcopy(row)
                if stale:
                    item["sourceRole"] = "primary"
                    item["source"].update(evidenceGrade="B", sourceRole="primary")
                before = deepcopy(item)
                actual = enrich_article_sources([item])[0]
                self.assertEqual(item, before)
                self.assertEqual(actual["source"]["evidenceGrade"], "C")
                self.assertEqual(actual["source"]["sourceRole"], "corroboration")
                self.assertEqual(actual["sourceRole"], "corroboration")
                self.assertEqual(actual["source"]["platform"], "官方网站")
                self.assertEqual(actual["collectionEvidence"], before["collectionEvidence"])
                self.assertEqual(actual["company"], before["company"])
                self.assertEqual(actual["type"], before["type"])
                self.assertEqual(actual["publishedAt"], before["publishedAt"])
                self.assertEqual(validate_source_evidence(actual["source"]), [])
                self.assertEqual(enrich_article_sources([actual])[0], actual)

    def test_prelisting_repost_never_promotes_discovery_or_changes_unrelated_rows(self):
        from copy import deepcopy
        row = {
            "sourceId": "prelisting-direct-cardopt",
            "source": {"level": "媒体报道", "platform": "官方网站",
                       "url": "https://www.cardopt.com/news/detail?id=5"},
            "collectionEvidence": {"adapter": "prelisting-direct-v1",
                                   "contentRelation": "repost", "originHint": "媒体"},
        }
        for field in ("source", "article"):
            item = deepcopy(row)
            if field == "source":
                item["source"]["sourceRole"] = "discovery"
            else:
                item["sourceRole"] = "discovery"
            actual = enrich_article_sources([item])[0]
            self.assertEqual(actual["source"]["evidenceGrade"], "C")
            self.assertEqual(actual["sourceRole"], "discovery")
        for mutation in (
            lambda r: r["collectionEvidence"].update(contentRelation="company_publication"),
            lambda r: r["collectionEvidence"].update(adapter="other"),
            lambda r: r["collectionEvidence"].update(originHint=""),
            lambda r: r.update(sourceId="official-other"),
            lambda r: r.update(curated=True),
            lambda r: r["source"].update(level="官方披露"),
        ):
            item = deepcopy(row)
            mutation(item)
            self.assertEqual(enrich_article_sources([item])[0]["source"]["evidenceGrade"], "B")

    def test_reviewed_document_roles_do_not_claim_independence(self):
        from copy import deepcopy

        for relation, source_id, platform in (
            ("repost", "prelisting-direct-lingchuanbda", "专业媒体"),
            ("participant_report", "prelisting-direct-xinlianzjfh", "投资机构报道"),
        ):
            with self.subTest(relation=relation):
                row = {
                    "sourceId": source_id,
                    "sourceRole": "corroboration",
                    "source": {"level": "媒体报道", "platform": platform,
                               "url": "https://example.com/story",
                               "sourceRole": "corroboration",
                               "sourceRoleLabel": "独立交叉验证来源"},
                    "collectionEvidence": {"adapter": "prelisting-direct-v1",
                                           "contentRelation": relation,
                                           "originHint": "原始报道",
                                           "originIndependence": "unverified"},
                }
                before = deepcopy(row)
                actual = enrich_article_sources([row])[0]
                self.assertEqual(row, before)
                self.assertEqual(actual["source"]["evidenceGrade"], "C")
                self.assertEqual(actual["sourceRole"], "corroboration")
                self.assertEqual(actual["source"]["sourceRole"], "corroboration")
                self.assertEqual(actual["source"]["sourceRoleLabel"], "交叉核验参考来源")
                self.assertEqual(actual["collectionEvidence"], before["collectionEvidence"])
                self.assertEqual(enrich_article_sources([actual])[0], actual)
                self.assertEqual(validate_source_evidence(actual["source"]), [])

    def test_article_index_keeps_strongest_observed_grade(self) -> None:
        payload = {
            "articles": [
                {
                    "sourceId": "source-a",
                    "source": {"evidenceGrade": "D"},
                },
                {
                    "sourceId": "source-a",
                    "source": {"evidenceGrade": "C"},
                },
            ]
        }
        self.assertEqual(article_source_grade_index(payload), {"source-a": "C"})


if __name__ == "__main__":
    unittest.main()
