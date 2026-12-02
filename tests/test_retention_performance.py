"""Equivalence guards for precomputed track matching and event features."""
import copy
import unittest
from collections import Counter
from unittest.mock import patch

from tools import enrich_tracking_snapshot as enrichment
from tools import tracking_quality as quality
from tools.article_candidate_ledger import ACTIVE, CandidateLedger
from tests.test_crawler import article


def reference_assign(articles, tracks):
    keyword_counts = enrichment._term_counts(tracks, "keywords")
    company_counts = enrichment._term_counts(tracks, "sampleCompanies")
    people = [enrichment._person_terms(track) for track in tracks]
    normalize = enrichment.taxonomy.normalize_term
    person_counts = Counter()
    for terms in people:
        person_counts.update({normalize(v) for v in terms if normalize(v)})
    matched, backfilled = Counter(), Counter()
    for row in articles:
        text = normalize(enrichment.article_text(row))
        sector = normalize(row.get("sector"))
        row["trackSlugs"] = []
        for track, person_terms in zip(tracks, people):
            direct = sector in {normalize(v) for v in enrichment.taxonomy.name_aliases(track["name"])}
            hit = any(enrichment._contains(text, v) for v in enrichment._matchable_name_terms(track["name"]))
            keyword_hit = any(enrichment._contains(text, v) for v in enrichment._unique_terms(track, "keywords", keyword_counts))
            company_hit = any(enrichment._contains(text, v) for v in enrichment._unique_terms(track, "sampleCompanies", company_counts))
            person_hit = any(enrichment._contains(text, v) for v in person_terms if person_counts[normalize(v)] == 1)
            if direct or hit or keyword_hit or company_hit or person_hit:
                slug = track["slug"]
                row["trackSlugs"].append(slug)
                matched[slug] += 1
                if not direct:
                    backfilled[slug] += 1
    return {**{f"matched:{k}": v for k, v in matched.items()},
            **{f"backfilled:{k}": v for k, v in backfilled.items()}}


def reference_cluster(rows):
    rank = quality._article_rank
    if ACTIVE.get() is not None:
        rank = lambda row: (*quality.publication_priority(row), *quality._article_rank(row), row.get("id", ""))
    representatives = []
    count = 0
    for row in sorted(rows, key=rank, reverse=True):
        winner = next((v for v in representatives if quality._same_event(v, row)), None)
        if winner is None:
            representatives.append(row)
        else:
            quality._merge_related(winner, row)
            quality.record_duplicate(row, winner)
            count += 1
    representatives.sort(key=lambda row: (
        quality._clean(row.get("publishedAt"), 20), int(row.get("importance", 0)),
        int(row.get("qualityScore", 0)), quality._clean(row.get("id"), 120)), reverse=True)
    return representatives, count


class RetentionPerformanceTests(unittest.TestCase):
    def test_precomputed_terms_match_reference_and_do_not_repeat_per_article(self):
        tracks = enrichment.enabled_tracks({"tracks": [
            {"slug": "fusion", "name": "可控核聚变", "keywords": ["通用技术", "高温超导"],
             "sampleCompanies": ["Helion Energy"], "people": ["杨钊"]},
            {"slug": "energy", "name": "新能源", "keywords": ["通用技术", "长时储能"],
             "sampleCompanies": ["宁德时代"], "people": ["王明"]},
            {"slug": "robotics", "name": "机器人 / Robotics", "keywords": ["灵巧手"],
             "sampleCompanies": ["Helion Energy"], "people": []},
        ]})
        rows = [
            {"title": "通用技术", "sector": "其他"},
            {"title": "高温超导磁体", "sector": "新能源"},
            {"title": "Helion Energy", "sector": "其他"},
            {"title": "Robotics benchmark", "sector": "其他"},
            {"title": "研究进展", "authors": ["杨钊"], "sector": "其他"},
            {"title": "长时储能", "company": "宁德时代", "sector": "其他"},
        ] * 12
        old, new = copy.deepcopy(rows), copy.deepcopy(rows)
        expected = reference_assign(old, tracks)
        with patch.object(enrichment, "_unique_terms", wraps=enrichment._unique_terms) as unique:
            actual = enrichment.assign_track_slugs(new, tracks)
        self.assertEqual(actual, expected)
        self.assertEqual(new, old)
        self.assertEqual(unique.call_count, len(tracks) * 2)

    def test_sector_buckets_preserve_winner_order_and_missing_dates(self):
        def row(name, sector, day, source, title):
            value = article(name, "https://example.com/" + name, source)
            value.update(sector=sector, publishedAt=day, title=title)
            return value
        rows = [
            row("official", "AI / AGI", "2026-11-27", "official-a", "Company launches new model"),
            row("user", "AI / AGI", "2026-11-28", "user-source-a", "Company launches new model"),
            row("other-sector", "机器人", "2026-11-28", "user-source-b", "Company launches new model"),
            row("older", "AI / AGI", "2026-11-01", "user-source-c", "Company launches new model"),
            row("unknown-date", "AI / AGI", "unknown", "user-source-d", "Company launches new model"),
            row("unrelated", "AI / AGI", "2026-11-27", "user-source-e", "Research advances battery recycling"),
            row("another-official", "AI / AGI", "2026-11-27", "official-b", "Company launches new model"),
        ]
        for audited in (False, True):
            with self.subTest(audited=audited):
                ledger_a = CandidateLedger("2026-12-02T00:00:00Z") if audited else None
                ledger_b = CandidateLedger("2026-12-02T00:00:00Z") if audited else None
                token = ACTIVE.set(ledger_a)
                try:
                    expected = reference_cluster(copy.deepcopy(rows))
                finally:
                    ACTIVE.reset(token)
                token = ACTIVE.set(ledger_b)
                try:
                    actual = quality.cluster_tracking_articles(copy.deepcopy(rows))
                finally:
                    ACTIVE.reset(token)
                self.assertEqual(actual, expected)
                self.assertGreater(actual[1], 0)
                self.assertIn("other-sector", {r["id"] for r in actual[0]})
                if audited:
                    self.assertEqual(ledger_a.representatives, ledger_b.representatives)
