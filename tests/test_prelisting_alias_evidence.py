"""Offline production-wrapper regressions for observed Gongji URL aliases.

The underlying strict parser already holds a terminal-ID group when a known
alias lacks verified detail evidence. The production wrapper must retain failed
and circuit-stopped attempts when it passes that group to the reconciler.
"""
import unittest

from tools import audit_prelisting_direct_cohort5 as fifth
from tools import prelisting_direct_sources as adapter


class PrelistingAliasEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fifth.Tests()
        self.spec = {"id": "prelisting-direct-gong", "kind": "gong", "family": "cohort5",
            "company": "共绩科技", "sector": "人工智能", "trackSlug": adapter.TRACKS[0],
            "indexUrl": "https://suanli.cn/blog/"}

    def collect(self, index, details):
        calls = []
        def get(url):
            calls.append(url)
            if url == self.spec["indexUrl"]:
                return index, {"status": "ok", "http": "200"}
            if url not in details:
                raise AssertionError("unexpected URL; offline test cannot fetch")
            html = details[url]
            return (html, {"status": "ok", "http": "200"}) if html is not None else (
                None, {"status": "fetch_error", "http": "500"})
        articles, status = adapter.collect_one(self.spec, self.fixture.day, get=get, sleep=lambda _: None)
        return articles, status, calls

    def test_known_alias_fetch_failure_holds_verified_sibling(self):
        sample = self.fixture
        index = sample.card(sample.short) + sample.card(sample.long)
        articles, status, _ = self.collect(index,
            {sample.short: sample.detail(sample.short), sample.long: None})
        self.assertEqual(articles, [], "a failed known alias must reach the strict group reconciler")
        self.assertEqual(status["status"], "partial")
        self.assertEqual(status["accepted"], 0)
        self.assertEqual(status["detailFetchSucceeded"], 1)

    def test_circuit_stopped_alias_also_holds_verified_sibling(self):
        sample = self.fixture
        other_one = fifth.GONG + "2026/" + "0" * 26 + "/" + "d" * 26 + "/"
        other_two = fifth.GONG + "2026/" + "1" * 26 + "/" + "e" * 26 + "/"
        index = "".join(sample.card(url) for url in
            (sample.short, other_one, other_two, sample.long))
        articles, status, calls = self.collect(index,
            {sample.short: sample.detail(sample.short), other_one: None, other_two: None})
        self.assertNotIn(sample.long, calls)
        self.assertEqual(articles, [], "a skipped known alias is not evidence of equivalence")
        self.assertEqual(status["status"], "partial")
        self.assertEqual(status["detailAttempted"], 3)

    def test_two_verified_aliases_keep_one_observed_original(self):
        sample = self.fixture
        index = sample.card(sample.short) + sample.card(sample.long)
        articles, status, calls = self.collect(index,
            {url: sample.detail(url) for url in (sample.short, sample.long)})
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["source"]["url"], adapter.normalize_url(sample.short))
        self.assertEqual(status["rejectedByReason"].get("duplicate_body_alias"), 1)
        self.assertEqual(status["status"], "ok")
        self.assertEqual(set(calls), {self.spec["indexUrl"], sample.short, sample.long})


if __name__ == "__main__":
    unittest.main()
