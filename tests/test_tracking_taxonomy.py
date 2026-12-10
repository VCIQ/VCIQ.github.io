from __future__ import annotations

import re
import unittest
from collections import Counter
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from tools import crawl_with_tracking as tracking
from tools import tracking_taxonomy as taxonomy
from tools import validate_prelisting_track_routes as validator


class TrackingTaxonomyTests(unittest.TestCase):
    def test_name_aliases_support_arbitrary_bilingual_tracks(self) -> None:
        self.assertEqual(
            taxonomy.name_aliases("AI / AGI"),
            ["AI / AGI", "AI", "AGI"],
        )
        self.assertEqual(
            taxonomy.name_aliases("脑机接口（BCI）"),
            ["脑机接口(BCI)", "脑机接口", "BCI"],
        )

    def test_shared_terms_are_not_unscoped_discovery_terms(self) -> None:
        tracks = [
            {
                "slug": "energy",
                "name": "新能源",
                "keywords": ["聚变能源", "长时储能"],
                "people": [],
                "sampleCompanies": ["Helion Energy", "宁德时代"],
            },
            {
                "slug": "fusion",
                "name": "可控核聚变",
                "keywords": ["聚变能源", "托卡马克"],
                "people": [],
                "sampleCompanies": [
                    "Helion Energy",
                    "Commonwealth Fusion Systems",
                ],
            },
        ]

        sources = taxonomy.generated_track_sources(tracks, tracking)
        by_id = {source["id"]: source for source in sources}

        self.assertEqual(len(sources), 8)
        self.assertEqual(
            set(taxonomy.expected_source_ids("fusion")),
            {
                "user-track-fusion-bing",
                "user-track-fusion-google-cn",
                "user-track-fusion-google-us",
                "user-track-fusion-toutiao",
            },
        )
        for suffix in taxonomy.TRACK_SOURCE_SUFFIXES:
            energy_terms = by_id[f"user-track-energy-{suffix}"]["keywords"]
            fusion_terms = by_id[f"user-track-fusion-{suffix}"]["keywords"]
            self.assertIn("长时储能", energy_terms)
            self.assertIn("托卡马克", fusion_terms)
            self.assertIn("宁德时代", energy_terms)
            self.assertIn("Commonwealth Fusion Systems", fusion_terms)
            self.assertNotIn("聚变能源", energy_terms)
            self.assertNotIn("聚变能源", fusion_terms)
            self.assertNotIn("Helion Energy", energy_terms)
            self.assertNotIn("Helion Energy", fusion_terms)
            self.assertIn("新能源", energy_terms)
            self.assertIn("可控核聚变", fusion_terms)

    def test_install_replaces_legacy_track_term_generation(self) -> None:
        original_track_terms = tracking._track_terms
        original_generated = tracking._generated_track_sources
        try:
            taxonomy.install(tracking)
            terms = tracking._track_terms(
                {
                    "slug": "bci",
                    "name": "脑机接口（BCI）",
                    "keywords": ["神经信号解码"],
                    "people": [],
                    "sampleCompanies": [],
                }
            )
            self.assertIn("脑机接口", terms)
            self.assertIn("BCI", terms)
            self.assertIn("神经信号解码", terms)
            generated = tracking._generated_track_sources(
                [
                    {
                        "slug": "bci",
                        "name": "脑机接口（BCI）",
                        "keywords": ["神经信号解码"],
                        "people": [],
                        "sampleCompanies": [],
                    }
                ]
            )
            self.assertEqual(len(generated), 4)
        finally:
            tracking._track_terms = original_track_terms
            tracking._generated_track_sources = original_generated

    def test_exact_prelisting_watchlists_cover_every_company_twice_with_existing_routes(self) -> None:
        tracks = []
        names_by_slug = {}
        for slug, (label, count) in validator.TARGETS.items():
            names = [f"{label}公司{i:02d}" for i in range(count)]
            names_by_slug[slug] = names
            tracks.append({"slug": slug, "name": label, "keywords": ["Pre-IPO"],
                           "people": [], "sampleCompanies": names})
        shared = [names[0] for names in names_by_slug.values()]
        tracks.append({"slug": "other", "name": "人工智能", "keywords": ["AI"],
                       "people": [], "sampleCompanies": shared + ["独立企业"]})
        sources = {source["id"]: source for source in
                   taxonomy.generated_track_sources(tracks, tracking)}
        self.assertEqual(len(sources), 12)
        for slug, names in names_by_slug.items():
            counts = Counter()
            for suffix in taxonomy.TRACK_SOURCE_SUFFIXES:
                spec = sources[f"user-track-{slug}-{suffix}"]
                self.assertEqual(spec["keywords"], names)
                self.assertEqual(spec["maxItems"], 8)
                if suffix == "toutiao":
                    self.assertEqual(spec["adapter"], "toutiao_feed")
                    continue
                self.assertEqual(spec["sourceLevel"], "待交叉验证")
                query = parse_qs(urlsplit(spec["url"]).query)["q"][0]
                terms = re.findall(r'"([^"]+)"', query)
                self.assertLessEqual(len(terms), 16)
                self.assertTrue(set(terms).issubset(names))
                counts.update(terms)
            self.assertEqual(counts, Counter({name: 2 for name in names}))
        for suffix in taxonomy.TRACK_SOURCE_SUFFIXES:
            other = sources[f"user-track-other-{suffix}"]["keywords"]
            self.assertNotIn(shared[0], other)
            self.assertNotIn(shared[1], other)
            self.assertIn("独立企业", other)
        report = validator.validate({"tracks": tracks})
        self.assertEqual(report["companyCount"], 42)
        self.assertEqual(report["routeCount"], 8)
        for slug, names in names_by_slug.items():
            self.assertEqual(report["routes"][slug]["queryCompanyCoverage"], len(names))
            self.assertEqual(report["routes"][slug]["minimumQueryRoutesPerCompany"], 2)

    def test_real_production_config_has_complete_watchlist_query_coverage(self) -> None:
        report = validator.validate(tracking.load_tracking())
        self.assertEqual(report["routeCount"], 8)
        self.assertEqual(sum(row["queryCompanyCoverage"] for row in report["routes"].values()), 42)
        self.assertTrue(all(row["minimumQueryRoutesPerCompany"] == 2
                            for row in report["routes"].values()))

    def test_prelisting_route_validator_rejects_missing_query_names(self) -> None:
        config = tracking.load_tracking()
        generate = taxonomy.generated_track_sources

        def incomplete(tracks, tracking_module):
            sources = generate(tracks, tracking_module)
            for source in sources:
                if source["id"] == "user-track-track-jq5v2n-bing":
                    source["url"] = tracking_module._bing_rss('("无关企业") (融资)')
            return sources

        with patch.object(taxonomy, "generated_track_sources", incomplete):
            with self.assertRaisesRegex(ValueError, "out-of-scope query terms"):
                validator.validate(config)

    def test_every_track_gets_a_whitelisted_toutiao_source(self) -> None:
        tracks = [
            {
                "slug": "robotics",
                "name": "机器人",
                "keywords": ["具身智能"],
                "people": ["王兴兴"],
                "sampleCompanies": ["宇树科技"],
            }
        ]

        sources = taxonomy.generated_track_sources(tracks, tracking)
        toutiao = [
            source
            for source in sources
            if source["id"] == "user-track-robotics-toutiao"
        ]
        self.assertEqual(len(toutiao), 1)
        spec = toutiao[0]
        self.assertEqual(spec["platform"], "今日头条")
        self.assertEqual(spec["sourceLevel"], "媒体报道")
        self.assertEqual(spec["region"], "中国")
        self.assertEqual(spec["allowedHosts"], ["toutiao.com"])
        self.assertEqual(spec["url"], "https://www.toutiao.com/api/pc/feed/")
        for term in ("机器人", "具身智能", "宇树科技", "王兴兴"):
            self.assertIn(term, spec["keywords"])


if __name__ == "__main__":
    unittest.main()
