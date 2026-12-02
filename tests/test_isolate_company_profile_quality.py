import copy
import unittest
from datetime import UTC, datetime

from tools import onboard_company_candidates as onboarding
from tools.crawl_venture_profiles import evaluate_quality
from tools.isolate_company_profile_quality import IsolationError, isolate_first_profile_quality


NOW = datetime(2026, 12, 2, 2, 25, tzinfo=UTC)


def candidate(slug):
    return {"decisionKey": slug, "name": slug.title(), "aliases": [slug.title()],
            "score": 75, "articleCount": 3, "sourceCount": 2,
            "sourceArticleIds": ["a", "b"], "sourceUrls": ["https://example.com/news"],
            "eventTypes": ["产品发布"]}


def decision(c):
    slug = c["decisionKey"]
    return {"status": "accepted", "reviewedBy": "VCIQ", "note": "approved identity",
            "onboarding": {"status": "requested", "mode": "create",
                "evidenceFingerprint": onboarding.evidence_fingerprint(c),
                "profile": {"slug": slug, "name": c["name"], "region": "美国",
                    "sector": "AI", "stage": "成长期", "status": "运营中",
                    "summary": "为企业客户提供可审计的人工智能软件和数据基础设施服务。",
                    "product": "企业人工智能平台与数据工具。",
                    "homepage": f"https://{slug}.example.com/",
                    "newsUrls": [f"https://{slug}.example.com/news"]}}}


def profile(row, thin=False):
    slug = row["slug"]
    return {"slug": slug, "name": row["name"], "status": "partial",
            "background": "企业人工智能平台", "technology": "人工智能",
            "products": [], "team": [], "evidenceScore": 60 if thin else 75,
            "warnings": [], "sources": [{"url": f"https://{slug}.example.com/{i}"} for i in range(2)]}


def snapshot(rows, thin=()):
    profiles = {r["slug"]: profile(r, r["slug"] in thin) for r in rows}
    # Runtime products are normalized strings, not objects.
    for slug in profiles:
        profiles[slug]["products"] = ["下一代防火墙", "云计算平台"]
    statuses = [{"kind": "company", "slug": s, "status": "partial",
                 "fetchedPages": 2, "acceptedSections": 2 if s in thin else 4}
                for s in sorted(profiles)]
    return {"schemaVersion": 2, "companies": profiles, "institutions": {},
            "sourceStatus": statuses,
            "qualityGate": evaluate_quality(profiles, {}, len(profiles), 0, statuses)}


def fixture(order=("verizon", "infineon"), thin=("infineon",), existing=False):
    cs = [candidate(s) for s in order]
    base_registry = {"companies": []}
    base_sources = {"companies": []}
    if existing:
        c = candidate("existing")
        _, base_registry, base_sources, _ = onboarding.process_onboarding(
            {"candidates": [c]}, {"decisions": {"existing": decision(c)}},
            base_registry, base_sources, now=NOW)
    candidates = {"candidates": cs}
    prepared = {"decisions": {c["decisionKey"]: decision(c) for c in cs}}
    decisions, registry, sources, report = onboarding.process_onboarding(
        candidates, prepared, base_registry, base_sources, now=NOW)
    return dict(candidates=candidates, prepared_decisions=prepared, base_registry=base_registry,
                base_sources=base_sources, base_snapshot=snapshot(base_registry["companies"]),
                staged_decisions=decisions, staged_registry=registry, staged_sources=sources,
                staged_report=report, staged_snapshot=snapshot(registry["companies"], thin))


class IsolationTests(unittest.TestCase):
    def test_mixed_batch_keeps_only_passing_slug(self):
        data = fixture(existing=True)
        before = copy.deepcopy(data)
        result = isolate_first_profile_quality(**data)
        self.assertEqual(data, before)
        self.assertEqual(result["report"]["publishedSlugs"], ["verizon"])
        self.assertEqual(set(result["report"]["profileQualityHolds"]), {"infineon"})
        self.assertEqual(set(result["snapshot"]["companies"]), {"existing", "verizon"})
        self.assertEqual({r["slug"] for r in result["officialSources"]["companies"]},
                         {"existing", "verizon"})
        hold = result["decisions"]["decisions"]["infineon"]
        self.assertEqual(hold["status"], "accepted")
        self.assertEqual(hold["onboarding"]["status"], "failed")
        self.assertEqual(hold["onboarding"]["publishedSlug"], "")
        self.assertEqual(hold["onboarding"]["evidenceFingerprint"],
                         data["prepared_decisions"]["decisions"]["infineon"]["onboarding"]["evidenceFingerprint"])
        self.assertEqual(result["snapshot"]["companies"]["existing"],
                         data["base_snapshot"]["companies"]["existing"])

    def test_reverse_order_same_publication_and_hold(self):
        a = isolate_first_profile_quality(**fixture())
        b = isolate_first_profile_quality(**fixture(order=("infineon", "verizon")))
        self.assertEqual(a["report"]["publishedSlugs"], b["report"]["publishedSlugs"])
        self.assertEqual(a["report"]["profileQualityHolds"], b["report"]["profileQualityHolds"])

    def test_all_fail_keeps_existing_and_no_false_publication(self):
        result = isolate_first_profile_quality(**fixture(thin=("infineon", "verizon"), existing=True))
        self.assertEqual(result["report"]["publishedCount"], 0)
        self.assertEqual(set(result["snapshot"]["companies"]), {"existing"})
        self.assertEqual(len(result["report"]["profileQualityHolds"]), 2)

    def test_all_pass(self):
        result = isolate_first_profile_quality(**fixture(thin=()))
        self.assertEqual(result["report"]["publishedSlugs"], ["infineon", "verizon"])
        self.assertEqual(result["report"]["profileQualityHolds"], {})

    def test_known_raw_crawl_projection_and_unexpected_metadata(self):
        data = fixture(existing=True)
        data["base_snapshot"]["researchModelVersion"] = 3
        data["staged_snapshot"]["schemaVersion"] = 1
        result = isolate_first_profile_quality(**data)
        self.assertEqual(result["report"]["publishedSlugs"], ["verizon"])
        self.assertEqual(result["snapshot"]["schemaVersion"], 1)
        self.assertNotIn("researchModelVersion", result["snapshot"])
        data["base_snapshot"]["unexpectedMetadata"] = "must not drop"
        with self.assertRaisesRegex(IsolationError, "metadata"):
            isolate_first_profile_quality(**data)

    def test_global_gate_failure_aborts(self):
        data = fixture()
        data["staged_snapshot"]["qualityGate"]["passed"] = False
        with self.assertRaisesRegex(IsolationError, "global"):
            isolate_first_profile_quality(**data)

    def test_wrong_official_host_is_not_a_local_hold(self):
        data = fixture()
        data["staged_snapshot"]["companies"]["infineon"]["sources"] = [
            {"url": "https://other.example.org/a"}, {"url": "https://other.example.org/b"}]
        with self.assertRaisesRegex(IsolationError, "non-local"):
            isolate_first_profile_quality(**data)

    def test_stale_review_evidence_aborts(self):
        data = fixture()
        data["candidates"]["candidates"][0]["score"] = 81
        with self.assertRaisesRegex(IsolationError, "replay failed"):
            isolate_first_profile_quality(**data)

    def test_unrelated_profile_change_aborts(self):
        data = fixture(existing=True)
        data["staged_snapshot"]["companies"]["existing"]["background"] = "changed"
        with self.assertRaisesRegex(IsolationError, "unrelated"):
            isolate_first_profile_quality(**data)

    def test_missing_status_aborts(self):
        data = fixture()
        data["staged_snapshot"]["sourceStatus"].pop()
        with self.assertRaisesRegex(IsolationError, "sourceStatus"):
            isolate_first_profile_quality(**data)

    def test_report_count_cannot_be_forged(self):
        data = fixture()
        data["staged_report"]["publishedCount"] = 3
        with self.assertRaisesRegex(IsolationError, "report"):
            isolate_first_profile_quality(**data)


if __name__ == "__main__":
    unittest.main()
