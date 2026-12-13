from __future__ import annotations

import unittest

from tools import article_publication_gate as gate


class ArticlePublicationGateTests(unittest.TestCase):
    def test_signed_wechat_link_cannot_be_primary_or_corroboration(self) -> None:
        signed = "https://mp.weixin.qq.com/s?new=1&signature=abc&src=11&timestamp=1794138303&ver=7076"
        rows = [
            self.article(
                id="signed-primary",
                source={"url": signed, "sourceRole": "primary"},
            ),
            self.article(
                id="signed-media",
                source={"url": signed, "sourceRole": "corroboration"},
            ),
            self.article(
                id="durable-original",
                source={
                    "url": "https://mp.weixin.qq.com/s/hNvk76l8FzVEhglIQqebJg",
                    "sourceRole": "primary",
                },
            ),
        ]
        published, report = gate.filter_publishable_articles(rows)
        self.assertEqual([row["id"] for row in published], ["durable-original"])
        self.assertEqual(report["temporaryWeChatHeld"], 2)
        self.assertEqual(report["primary"], 1)
        self.assertEqual(report["corroboration"], 0)

    @staticmethod
    def article(**overrides) -> dict:
        row = {
            "id": "a",
            "sourceId": "source-a",
            "title": "OpenAI 发布新模型",
            "summary": "OpenAI 发布新模型并公布能力更新。",
            "type": "产品发布",
            "company": "OpenAI",
            "companySlug": "openai",
            "publishedAt": "2026-08-08",
            "source": {
                "url": "https://example.com/a",
                "evidenceGrade": "D",
                "sourceRole": "discovery",
            },
        }
        row.update(overrides)
        return row

    def test_primary_and_corroboration_are_not_restricted(self) -> None:
        primary = self.article(
            id="primary",
            source={"url": "https://openai.com/news/a", "sourceRole": "primary"},
        )
        media = self.article(
            id="media",
            source={"url": "https://techcrunch.com/a", "sourceRole": "corroboration"},
        )
        published, report = gate.filter_publishable_articles([primary, media])
        self.assertEqual([row["id"] for row in published], ["primary", "media"])
        self.assertEqual(report["primary"], 1)
        self.assertEqual(report["corroboration"], 1)

    def test_discovery_without_concrete_entity_is_held(self) -> None:
        row = self.article(company="科技产业", companySlug="", title="AI 行业发布新进展")
        published, report = gate.filter_publishable_articles([row])
        self.assertEqual(published, [])
        self.assertEqual(report["discoveryHeld"], 1)

    def test_discovery_with_generic_event_is_held(self) -> None:
        row = self.article(type="公司动态", qualityScore=90)
        published, _ = gate.filter_publishable_articles([row])
        self.assertEqual(published, [])

    def test_relevant_discovery_with_entity_and_event_is_publishable(self) -> None:
        row = self.article(qualityScore=58)
        published, report = gate.filter_publishable_articles([row])
        self.assertEqual(len(published), 1)
        self.assertEqual(report["discoveryPublished"], 1)

    def test_low_score_discovery_can_be_confirmed_by_independent_primary_source(self) -> None:
        primary = self.article(
            id="primary",
            sourceId="official-openai",
            source={"url": "https://openai.com/news/model", "sourceRole": "primary"},
        )
        discovery = self.article(
            id="discovery",
            sourceId="search-index",
            qualityScore=10,
            title="模型发布事件",
            source={"url": "https://example.net/story", "sourceRole": "discovery"},
        )
        published, _ = gate.filter_publishable_articles([primary, discovery])
        self.assertEqual({row["id"] for row in published}, {"primary", "discovery"})

    def test_same_source_does_not_self_corroborate(self) -> None:
        primary = self.article(
            id="primary",
            sourceId="same-source",
            source={"url": "https://example.com/official", "sourceRole": "primary"},
        )
        discovery = self.article(
            id="discovery",
            sourceId="same-source",
            qualityScore=10,
            title="模型发布事件",
            source={"url": "https://example.com/other", "sourceRole": "discovery"},
        )
        published, _ = gate.filter_publishable_articles([primary, discovery])
        self.assertEqual([row["id"] for row in published], ["primary"])

    def test_false_financing_discovery_is_held_despite_high_score(self) -> None:
        row = self.article(
            title="黑石考虑放弃30亿美元债务融资计划",
            summary="该债务融资计划尚未执行。",
            type="融资",
            company="黑石集团",
            companySlug="blackstone",
            qualityScore=90,
        )
        published, report = gate.filter_publishable_articles([row])
        self.assertEqual(published, [])
        self.assertEqual(report["discoveryHeld"], 1)

    def test_financing_check_does_not_broadly_hold_corroboration(self) -> None:
        row = self.article(
            title="黑石考虑放弃30亿美元债务融资计划",
            summary="该债务融资计划尚未执行。",
            type="融资",
            company="黑石集团",
            companySlug="blackstone",
            source={
                "url": "https://media.example/debt-plan",
                "sourceRole": "corroboration",
            },
        )
        published, report = gate.filter_publishable_articles([row])
        self.assertEqual([item["id"] for item in published], ["a"])
        self.assertEqual(report["corroboration"], 1)

    def test_semantically_invalid_media_cannot_corroborate_discovery(self) -> None:
        invalid_media = self.article(
            id="invalid-media",
            title="Acme considers a debt financing plan",
            summary="No financing has completed.",
            type="融资",
            company="Acme",
            companySlug="acme",
            sourceId="media",
            source={
                "url": "https://media.example/plan",
                "sourceRole": "corroboration",
            },
        )
        discovery = self.article(
            id="discovery",
            title="Startup raises $20M Series A funding",
            summary="The company announced a completed round.",
            type="融资",
            company="Acme",
            companySlug="acme",
            qualityScore=10,
            sourceId="search",
            source={
                "url": "https://search.example/lead",
                "sourceRole": "discovery",
            },
        )
        published, report = gate.filter_publishable_articles(
            [invalid_media, discovery]
        )
        self.assertEqual([item["id"] for item in published], ["invalid-media"])
        self.assertEqual(report["discoveryHeld"], 1)

    def test_named_completed_financing_discovery_is_publishable(self) -> None:
        row = self.article(
            company="桥介数物",
            companySlug="qiaojie-shuwu",
            title="桥介数物完成新一轮亿级融资",
            summary="本轮融资由产业基金领投。",
            type="融资",
            qualityScore=58,
        )
        published, report = gate.filter_publishable_articles([row])
        self.assertEqual([item["id"] for item in published], ["a"])
        self.assertEqual(report["discoveryPublished"], 1)


    def test_observed_commerce_navigation_held_before_authority(self) -> None:
        examples = [
            ("aliexpress", "https://www.aliexpress.com/"),
            ("aliexpress", "https://de.aliexpress.com/"),
            ("aliexpress", "https://mx.aliexpress.com/"),
            ("aliexpress", "https://nl.aliexpress.com/"),
            ("aliexpress", "https://it.aliexpress.com/"),
            ("aliexpress", "https://ko.aliexpress.com/"),
            ("aliexpress", "https://world.aliexpress.com/"),
            ("aliexpress", "https://login.aliexpress.com/"),
            ("aliexpress", "http://csp.aliexpress.com/"),
            ("aliexpress", "https://inbusiness.aliexpress.com/"),
            ("aliexpress", "https://inbusiness.aliexpress.com/category/en/all/index_1.html"),
            ("aliexpress", "https://www.aliexpress.com/p/order/index.html"),
            ("aliexpress", "https://m.aliexpress.com/account.html"),
            ("lazada", "https://open.lazada.com/"),
            ("lazada", "https://www.lazada.com/en/careers"),
            ("alibaba-group", "https://www.alibaba.com/catalogs"),
            ("item-3458fa0c", "https://www.xinhuanet.com/?f=pad"),
            ("item-3458fa0c", "https://www.xinhuanet.com/xhsxw.htm"),
        ]
        rows = [
            self.article(id=f"noise-{i}", sourceId=f"user-source-source-auto-{slug}",
                         source={"url": url, "sourceRole": "primary", "evidenceGrade": "B"})
            for i, (slug, url) in enumerate(examples)
        ]
        published, report = gate.filter_publishable_articles(rows)
        self.assertEqual(published, [])
        self.assertEqual(report["knownNavigationHeld"], 18)
        self.assertEqual(report["temporaryWeChatHeld"], 0)
        self.assertEqual(report["primary"], 0)

    def test_navigation_rule_preserves_owner_sources_real_news_and_unknown_paths(self) -> None:
        rows = [
            self.article(id="deep-article", sourceId="user-source-source-auto-lazada",
                         source={"url": "https://www.lazada.com/en/news/launch-20261213",
                                 "sourceRole": "primary"}),
            self.article(id="query-article", sourceId="user-source-source-auto-aliexpress",
                         source={"url": "https://www.aliexpress.com/?article=123",
                                 "sourceRole": "primary"}),
            self.article(id="owner", sourceId="user-source-owner-custom",
                         source={"url": "https://www.aliexpress.com/", "sourceRole": "primary"}),
            self.article(id="curated", curated=True, sourceId="user-source-source-auto-aliexpress",
                         source={"url": "https://www.aliexpress.com/", "sourceRole": "primary"}),
            self.article(id="xinhua-news", sourceId="user-source-source-auto-item-3458fa0c",
                         source={"url": "https://www.xinhuanet.com/20261213/story/c.html",
                                 "sourceRole": "corroboration"}),
            self.article(id="different-host", sourceId="user-source-source-auto-aliexpress",
                         source={"url": "https://aliexpress.com.example.org/", "sourceRole": "primary"}),
        ]
        published, report = gate.filter_publishable_articles(rows)
        self.assertEqual([row["id"] for row in published], [row["id"] for row in rows])
        self.assertEqual(report["knownNavigationHeld"], 0)

if __name__ == "__main__":
    unittest.main()
