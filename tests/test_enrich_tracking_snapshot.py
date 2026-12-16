from __future__ import annotations

import copy
import json
import unittest

from tools import enrich_tracking_snapshot as enrichment
from tools import prelisting_direct_sources as prelisting


class TrackingSnapshotEnrichmentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = {
            "schemaVersion": 1,
            "tracks": [
                {
                    "slug": "energy",
                    "name": "新能源",
                    "enabled": True,
                    "keywords": ["长时储能"],
                    "people": [],
                    "sampleCompanies": ["宁德时代"],
                },
                {
                    "slug": "fusion",
                    "name": "可控核聚变",
                    "enabled": True,
                    "keywords": ["托卡马克", "高温超导磁体"],
                    "people": ["杨钊"],
                    "sampleCompanies": ["Helion Energy"],
                },
            ],
        }

    def test_existing_articles_are_backfilled_into_new_tracks(self) -> None:
        payload = {
            "schemaVersion": 3,
            "generatedAt": "2026-07-25T06:00:00+00:00",
            "articleCount": 2,
            "articles": [
                {
                    "id": "fusion-technology",
                    "title": "新型托卡马克完成高温超导磁体工程验证",
                    "summary": "项目团队公布最新等离子体实验结果。",
                    "sector": "新能源",
                    "company": "科技产业",
                    "authors": [],
                    "institutions": [],
                    "source": {"name": "公开媒体", "url": "https://example.com/1"},
                },
                {
                    "id": "fusion-company",
                    "title": "Helion Energy公布新一代聚变装置进度",
                    "summary": "公司更新工程建设计划。",
                    "sector": "AI / AGI",
                    "company": "Helion Energy",
                    "authors": [],
                    "institutions": [],
                    "source": {"name": "公司公告", "url": "https://example.com/2"},
                },
            ],
            "sourceStatus": [
                {
                    "id": "user-track-fusion-bing",
                    "status": "ok",
                    "scanned": 8,
                    "accepted": 1,
                },
                {
                    "id": "user-track-fusion-google-cn",
                    "status": "empty",
                    "scanned": 0,
                    "accepted": 0,
                },
                {
                    "id": "user-track-fusion-google-us",
                    "status": "empty",
                    "scanned": 0,
                    "accepted": 0,
                },
                {
                    "id": "user-track-fusion-toutiao",
                    "status": "empty",
                    "scanned": 0,
                    "accepted": 0,
                },
                {
                    "id": "user-track-energy-bing",
                    "status": "empty",
                    "scanned": 0,
                    "accepted": 0,
                },
                {
                    "id": "user-track-energy-google-cn",
                    "status": "empty",
                    "scanned": 0,
                    "accepted": 0,
                },
                {
                    "id": "user-track-energy-google-us",
                    "status": "empty",
                    "scanned": 0,
                    "accepted": 0,
                },
                {
                    "id": "user-track-energy-toutiao",
                    "status": "empty",
                    "scanned": 0,
                    "accepted": 0,
                },
            ],
        }

        enriched = enrichment.enrich(payload, self.config)
        by_id = {article["id"]: article for article in enriched["articles"]}

        self.assertIn("energy", by_id["fusion-technology"]["trackSlugs"])
        self.assertIn("fusion", by_id["fusion-technology"]["trackSlugs"])
        self.assertIn("fusion", by_id["fusion-company"]["trackSlugs"])
        fusion = enriched["trackCoverage"]["fusion"]
        self.assertEqual(fusion["completedSources"], 4)
        self.assertEqual(fusion["matchedArticles"], 2)
        self.assertEqual(fusion["backfilledArticles"], 2)
        self.assertEqual(fusion["distinctSourceUrls"], 2)
        self.assertEqual(fusion["publisherDomainGroups"], 1)
        self.assertEqual(fusion["independentSources"], 1)
        self.assertEqual(fusion["sourceCountBasis"], "publisher-domain-estimate")
        self.assertFalse(fusion["discoveryMetricsComplete"])
        self.assertIsNone(fusion["publishedCount"])
        self.assertEqual(fusion["status"], "ready")
        self.assertEqual(
            enriched["trackingConfigHash"],
            enrichment.tracking_config_hash(
                enrichment.enabled_tracks(self.config)
            ),
        )

    def test_publisher_groups_do_not_count_platforms_or_subdomains_as_independent(self):
        urls = [
            "https://newsroom.amd.com/announcement", "https://ir.amd.com/announcement",
            "https://finance.sina.com.cn/1", "https://finance.sina.cn/2",
            "https://www.other.com.cn/1", "https://www.other.com.cn/1",
            "https://news.google.com/rss/articles/1", "https://x.com/a/status/123",
            "https://[invalid", "",
        ]
        payload = {"articles": [{"sector": "新能源", "source": {"url": url}} for url in urls]}
        row = enrichment.enrich(payload, self.config)["trackCoverage"]["energy"]
        self.assertEqual(row["publisherDomainGroups"], 3)
        self.assertEqual(row["publisherUnresolvedArticles"], 4)

    def test_discovery_outcomes_are_separate_from_cross_source_matches(self):
        statuses = [
            dict(id=f"user-track-energy-{suffix}", status="ok", scanned=scanned,
                 accepted=count, candidateCount=count, publishedCount=0, droppedCount=count,
                 duplicateCount=0, withheldCount=0, lastAttemptAt="2026-12-16T03:17:41+00:00")
            for suffix, scanned, count in (
                ("bing", 0, 0), ("google-cn", 7, 7), ("google-us", 1, 1), ("toutiao", 18, 0)
            )
        ]
        payload = {"sourceStatus": statuses, "articles": [{"sector": "新能源"}]}
        def receipt():
            return enrichment.enrich(payload, self.config)["trackCoverage"]["energy"]
        row = receipt()
        self.assertEqual((row["scanned"], row["accepted"], row["matchedArticles"]), (26, 8, 1))
        self.assertTrue(row["discoveryMetricsComplete"])
        self.assertEqual((row["candidateCount"], row["publishedCount"], row["droppedCount"]), (8, 0, 8))
        statuses[1].update(droppedCount=1, publishedCount=3, duplicateCount=2, withheldCount=1)
        row = receipt()
        self.assertEqual((row["publishedCount"], row["duplicateCount"], row["withheldCount"]), (3, 2, 1))
        statuses[0]["lastAttemptAt"] = "2026-12-15T03:17:41+00:00"
        self.assertIsNone(receipt()["publishedCount"])
        statuses.pop(0)
        self.assertIsNone(receipt()["publishedCount"])

    def test_missing_source_status_is_reported_as_pending(self) -> None:
        payload = {
            "schemaVersion": 3,
            "generatedAt": "2026-07-25T06:00:00+00:00",
            "articles": [],
            "sourceStatus": [],
        }
        enriched = enrichment.enrich(payload, self.config)
        self.assertEqual(
            enriched["trackCoverage"]["fusion"]["status"], "pending"
        )
        self.assertEqual(
            enriched["trackCoverage"]["fusion"]["completedSources"], 0
        )


class VerifiedPrelistingTrackEnrichmentTests(unittest.TestCase):
    """Regression captured from the real 2026-12-05 retained Elibot payload.

    Only the public article metadata and existing collection fingerprints are
    included. The tests neither fetch the source nor create collection evidence.
    """

    def setUp(self):
        self.config = json.loads(enrichment.TRACKING_PATH.read_text(encoding="utf-8"))
        self.article = {
            "id": "prelisting-direct-elibot-a0ba7efc47cbfbda",
            "sourceId": "prelisting-direct-elibot",
            "title": "喷手招不到，产线停不起：一台机器人接下喷涂车间最脏的活",
            "summary": "艾利特机器人官网收录《喷手招不到，产线停不起：一台机器人接下喷涂车间最脏的活》。发布日期与正文已经本轮读取核对，详情见原文。",
            "type": "公司动态", "region": "中国", "sector": "机器人", "company": "艾利特机器人",
            "publishedAt": "2026-11-26", "importance": 76,
            "source": {"name": "艾利特机器人 官方动态", "url": "https://www.elibot.com/about/news/198",
                "level": "官方披露", "platform": "官方网站", "sourceRole": "primary", "evidenceGrade": "B"},
            "trackSlugs": ["robotics"],
            "publicationDateEvidence": {"method": "index_and_detail", "publishedAt": "2026-11-26",
                "sourceUrl": "https://www.elibot.com/about/news/198"},
            "collectionEvidence": {"adapter": "prelisting-direct-v1", "observedAt": "2026-12-05T07:58:00+00:00",
                "bodySha256": "4cc667f9a472a1adc19dceaa2eb8bcd643f44b65637ac36f714292048589a426",
                "bodyLength": 1179,
                "htmlSha256": "9f8513d42268071c5df9f07c57cc7d73569c05d2e861563a85b6003189e1d278",
                "originIndependence": "unverified", "contentRelation": "company_publication"},
        }

    def assign(self, article=None, config=None):
        article = self.article if article is None else article
        tracks = enrichment.enabled_tracks(self.config if config is None else config)
        return enrichment.assign_track_slugs([article], tracks)

    def test_actual_retained_article_reaches_robotics_and_registered_priority_group(self):
        self.assertTrue(prelisting.verified_company_attribution(self.article))
        self.article["trackSlugs"] = ["track-6l9y0y", "unregistered-injected-track"]
        counts = self.assign()
        self.assertEqual(self.article["trackSlugs"], ["robotics", "track-jq5v2n"])
        self.assertEqual(counts["matched:robotics"], 1)
        self.assertEqual(counts.get("backfilled:robotics", 0), 0)
        self.assertEqual(counts["matched:track-jq5v2n"], 1)
        self.assertEqual(counts["backfilled:track-jq5v2n"], 1)

    def test_missing_or_wrong_host_evidence_cannot_preserve_claimed_group(self):
        for problem in ("missing", "wrong-host"):
            with self.subTest(problem=problem):
                article = copy.deepcopy(self.article)
                article["trackSlugs"] = ["track-jq5v2n"]
                if problem == "missing":
                    article.pop("collectionEvidence")
                else:
                    article["source"]["url"] = "https://example.org/about/news/198"
                    article["publicationDateEvidence"]["sourceUrl"] = article["source"]["url"]
                counts = self.assign(article)
                self.assertEqual(article["trackSlugs"], ["robotics"])
                self.assertNotIn("matched:track-jq5v2n", counts)
                self.assertNotIn("backfilled:track-jq5v2n", counts)

    def test_ordinary_shared_company_rule_stays_unchanged(self):
        self.article["sourceId"] = "ordinary-robotics-media"
        self.article["trackSlugs"] = ["track-jq5v2n"]
        counts = self.assign()
        self.assertEqual(self.article["trackSlugs"], ["robotics"])
        self.assertEqual(counts, {"matched:robotics": 1})

    def test_existing_term_match_and_verified_route_count_once(self):
        config = copy.deepcopy(self.config)
        priority = next(track for track in config["tracks"] if track["slug"] == "track-jq5v2n")
        priority["keywords"] = [*priority.get("keywords", []), "喷涂车间"]
        first = self.assign(config=config)
        second = self.assign(config=config)
        self.assertEqual(first, second)
        self.assertEqual(self.article["trackSlugs"].count("track-jq5v2n"), 1)
        self.assertEqual(first["matched:track-jq5v2n"], 1)
        self.assertEqual(first["backfilled:track-jq5v2n"], 1)

    def test_verified_route_does_not_restore_a_disabled_or_unbound_group(self):
        for changed in ("disabled", "company-removed"):
            with self.subTest(changed=changed):
                config = copy.deepcopy(self.config)
                priority = next(track for track in config["tracks"] if track["slug"] == "track-jq5v2n")
                if changed == "disabled":
                    priority["enabled"] = False
                else:
                    priority["sampleCompanies"].remove("艾利特机器人")
                article = copy.deepcopy(self.article)
                self.assign(article, config)
                self.assertNotIn("track-jq5v2n", article["trackSlugs"])


if __name__ == "__main__":
    unittest.main()
