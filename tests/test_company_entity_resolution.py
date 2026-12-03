from __future__ import annotations

import unittest
from unittest.mock import patch

from tools import resolve_company_entities as resolver
from tools.resolve_company_entities import build_registry, resolve_article, resolve_payload


REGISTRY = build_registry(
    {
        "companies": [
            {
                "slug": "openai",
                "name": "OpenAI",
                "homepage": "https://openai.com/about/",
                "newsUrls": ["https://openai.com/news/"],
                "aliases": ["ChatGPT"],
            },
            {
                "slug": "bytedance",
                "name": "字节跳动",
                "homepage": "https://www.bytedance.com/zh/",
                "aliases": ["ByteDance"],
            },
            {
                "slug": "doubao",
                "name": "豆包",
                "homepage": "https://www.doubao.com/",
                "newsUrls": ["https://seed.bytedance.com/zh/"],
                "aliases": ["Doubao"],
            },
            {
                "slug": "meta",
                "name": "Meta",
                "homepage": "https://about.meta.com/",
                "aliases": [],
            },
            {
                "slug": "scale-ai",
                "name": "Scale AI",
                "homepage": "https://scale.com/",
                "aliases": ["Scale"],
            },
        ]
    }
)


def article(**overrides):
    payload = {
        "id": "a-1",
        "title": "行业动态",
        "summary": "公开市场信息",
        "company": "科技产业",
        "source": {"name": "媒体", "url": "https://example.com/story"},
    }
    payload.update(overrides)
    return payload


class CompanyEntityResolutionTests(unittest.TestCase):
    def test_explicit_slug_is_publishable(self):
        resolved, changed = resolve_article(article(companySlug="openai"), REGISTRY)
        self.assertTrue(changed)
        self.assertEqual(resolved["companySlugs"], ["openai"])
        self.assertEqual(resolved["companyMatch"]["method"], "explicit-slug")
        self.assertEqual(resolved["company"], "OpenAI")

    def test_official_domain_is_publishable(self):
        resolved, _ = resolve_article(
            article(source={"name": "OpenAI", "url": "https://openai.com/news/product"}),
            REGISTRY,
        )
        self.assertEqual(resolved["companySlugs"], ["openai"])
        self.assertEqual(resolved["companyMatch"]["method"], "official-domain")

    def test_specific_brand_domain_outranks_parent_domain(self):
        resolved, _ = resolve_article(
            article(
                source={
                    "name": "Doubao Seed",
                    "url": "https://seed.bytedance.com/zh/technology/example",
                }
            ),
            REGISTRY,
        )
        self.assertEqual(resolved["companySlugs"], ["doubao"])

    def test_exact_structured_company_is_publishable(self):
        resolved, _ = resolve_article(article(company="ByteDance"), REGISTRY)
        self.assertEqual(resolved["companySlugs"], ["bytedance"])
        self.assertEqual(resolved["companyMatch"]["method"], "structured-company")

    def test_multiple_structured_mentions_are_preserved(self):
        resolved, _ = resolve_article(
            article(mentionedCompanies=["OpenAI", "字节跳动"]),
            REGISTRY,
        )
        self.assertEqual(resolved["companySlugs"], ["openai", "bytedance"])
        self.assertEqual(len(resolved["companyMatches"]), 2)

    def test_free_text_mentions_are_candidates_only(self):
        resolved, _ = resolve_article(
            article(
                title="OpenAI 与 Scale AI 发布新的合作计划",
                summary="两家公司公布了进一步合作安排。",
            ),
            REGISTRY,
        )
        self.assertNotIn("companySlugs", resolved)
        self.assertEqual(resolved["companyCandidateSlugs"], ["openai", "scale-ai"])

    def test_short_ambiguous_names_are_not_text_candidates(self):
        resolved, _ = resolve_article(
            article(title="Meta 与 Scale 相关指标上升", summary="行业统计口径更新。"),
            REGISTRY,
        )
        self.assertNotIn("companySlugs", resolved)
        self.assertNotIn("companyCandidateSlugs", resolved)

    def test_disallowed_route_is_not_reintroduced_from_structured_text(self):
        resolved, _ = resolve_article(
            article(company="OpenAI", companySlug="openai"),
            REGISTRY,
            allowed_slugs={"bytedance"},
        )
        self.assertNotIn("companySlug", resolved)
        self.assertNotIn("companySlugs", resolved)

    def test_payload_resolution_is_idempotent(self):
        payload = {"articles": [article(company="OpenAI")], "articleCount": 1}
        first, first_report = resolve_payload(payload, REGISTRY)
        second, second_report = resolve_payload(first, REGISTRY)
        self.assertEqual(first_report["changedArticles"], 1)
        self.assertEqual(second_report["changedArticles"], 0)
        self.assertEqual(first, second)

    def test_prepared_aliases_preserve_ambiguity_boundaries_and_allowed_slugs(self):
        registry = build_registry({"companies": [
            {"slug": "a", "name": "Example AI", "aliases": ["Shared Name", "中科示例", "ABC-DEF"]},
            {"slug": "b", "name": "Another Company", "aliases": ["Shared Name", "Short", "AI示例公司"]},
        ]})
        rows = [
            article(title="Example AI announces update"),
            article(title="XExample AICompany"),
            article(title="Shared Name reported an update"),
            article(title="中科示例公布产品"),
            article(title="abc-def 和 AI示例公司"),
            article(title="Short"),
            article(title="ai示例公司"),
            article(title="中科示例", company="Example AI"),
        ]
        for allowed in (None, {"a"}, set()):
            with self.subTest(allowed=allowed):
                payload = {"articles": rows, "articleCount": len(rows)}
                with patch.object(resolver, "_prepare_text_aliases",
                                  wraps=resolver._prepare_text_aliases) as prepare:
                    result, report = resolve_payload(payload, registry, allowed)
                self.assertEqual(prepare.call_count, 1)
                self.assertEqual(result["articleCount"], len(rows))
                for raw, resolved in zip(rows, result["articles"]):
                    text = " ".join([resolver.clean(raw.get("title"), 500),
                                     resolver.clean(raw.get("summary"), 2000)])
                    accepted = set(resolved.get("companySlugs", []))
                    expected = set()
                    for key, entities in registry.by_alias.items():
                        if len(entities) != 1:
                            continue
                        entity = entities[0]
                        if entity.slug in accepted or not resolver._entity_allowed(entity, allowed):
                            continue
                        if any(resolver.normalize_identity(alias) == key
                               and resolver._safe_text_alias(alias)
                               and resolver._text_contains_alias(text, alias)
                               for alias in entity.aliases):
                            expected.add(entity.slug)
                    self.assertEqual(resolved.get("companyCandidateSlugs", []),
                                     sorted(expected, key=lambda slug: registry.by_slug[slug].order))
                self.assertEqual(report["changedArticles"],
                                 sum(a != b for a, b in zip(rows, result["articles"])))


if __name__ == "__main__":
    unittest.main()
