"""Inventory and bounded capture contracts; no live network calls."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import audit_article_retention_live as live
from tools import article_candidate_ledger as audit
from tools import crawl_articles as crawler
from tools.audit_article_retention_live import plan_feed_sources, source_status_coverage


class LivePlanTests(unittest.TestCase):
    def test_identical_rejected_bing_links_require_distinct_domains_and_full_receipts(self):
        from tools.article_candidate_ledger import CandidateLedger
        specs = [{"id": sid, "url": "https://www.bing.com/search?format=rss",
                  "allowedHosts": [host]} for sid, host in
                 [("a", "a.example"), ("b", "b.example"), ("c", "c.example"),
                  ("d", "a.example"), ("e", "e.example")]]
        statuses = [{"id": spec["id"], "status": "empty", "rssRawEntries": 3}
                    for spec in specs]
        ledger = CandidateLedger("2026-12-03T03:00:00Z")
        for spec in specs:
            sid = spec["id"]
            for ordinal in range(1, 4):
                url = "https://other.example/" + str(ordinal)
                if sid == "c":
                    url += "/different"
                reason = "keyword-mismatch" if sid == "e" and ordinal == 3 else "host-not-allowed"
                ledger.raw(sid, ordinal, "title", url, reason)
        groups = live.cross_source_host_rejections(specs, statuses, ledger)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["sourceIds"], ["a", "b", "d"])
        self.assertEqual(groups[0]["distinctAllowlistCount"], 2)
        self.assertEqual(groups[0]["rawOccurrencesPerSource"], 3)
        self.assertNotIn("https://", json.dumps(groups))
        statuses[1]["rssRawEntries"] = 4
        self.assertEqual(live.cross_source_host_rejections(specs, statuses, ledger), [])

    def test_repeated_full_entry_initialization_preserves_plan(self):
        # A fresh interpreter avoids leaking the persistent adapter installers
        # into unrelated unit tests. Derive the first plan rather than pinning
        # counts to a particular registry version.
        script = """
from tools import audit_article_retention_live as live, crawl_articles as crawler
from unittest.mock import patch
from tools import crawl_with_innovation_listing_watchlist as entry
first = live.inspect_plan([])
second = live.inspect_plan([])
assert first == second
assert first['identicalDuplicateEntries'] == 0
base = crawler.load_config()
def abort():
    assert len(crawler.load_config()['feeds']) >= len(base['feeds'])
    raise RuntimeError('synthetic abort')
with patch.object(crawler, 'main', side_effect=abort):
    try:
        entry.main()
    except RuntimeError as exc:
        assert str(exc) == 'synthetic abort'
    else:
        raise AssertionError('expected abort')
assert crawler.load_config() == base
assert live.inspect_plan([]) == first
"""
        result = subprocess.run([sys.executable, "-c", script],
                                cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])

    def config(self):
        a = {"id": "a", "url": "https://example.com/a"}
        return {"feeds": [dict(a), {"id": "b", "url": "https://example.com/b"},
                          {"id": "disabled", "enabled": False}],
                "publicDiscovery": [dict(a), {"id": "c", "adapter": "generic_web"}],
                "xProfiles": [{"id": "x"}], "papers": [{"id": "p", "enabled": False}]}

    def test_identical_duplicates_removed_and_shards_partition_plan(self):
        cfg = self.config()
        specs, plan = plan_feed_sources(cfg)
        self.assertEqual(plan["configuredFeedEntries"], 4)
        self.assertEqual(plan["uniqueEnabledFeedSources"], 3)
        self.assertEqual(plan["identicalDuplicateEntries"], 1)
        self.assertEqual([s["id"] for s in specs], ["a", "b", "c"])
        self.assertEqual(plan["excludedFromFeedPlan"]["xProfiles"], 1)
        parts = [plan_feed_sources(cfg, shard_size=2, shard_index=i) for i in range(2)]
        self.assertEqual([s["id"] for rows, _ in parts for s in rows], ["a", "b", "c"])
        self.assertTrue(all(p["planSha256"] == plan["planSha256"] for _, p in parts))
        cfg["feeds"].reverse()
        self.assertEqual(plan_feed_sources(cfg)[1]["planSha256"], plan["planSha256"])

    def test_conflicting_duplicate_fails_closed(self):
        cfg = self.config()
        cfg["publicDiscovery"][0]["url"] = "https://example.com/different"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            plan_feed_sources(cfg)

    def test_invalid_selection_rejected(self):
        cfg = self.config()
        for kwargs in ({"shard_size": 0, "shard_index": 0}, {"shard_size": 2},
                       {"shard_size": 2, "shard_index": 2},
                       {"source_ids": ["disabled"]}, {"source_ids": ["a"], "shard_size": 1, "shard_index": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                plan_feed_sources(cfg, **kwargs)

    def test_position_range_preserves_full_plan_fingerprint(self):
        cfg = self.config()
        _, full = plan_feed_sources(cfg)
        specs, plan = plan_feed_sources(cfg, position_range=(1, 3))
        self.assertEqual([s["id"] for s in specs], ["b", "c"])
        self.assertEqual(plan["planSha256"], full["planSha256"])
        self.assertEqual(plan["positionRange"], [1, 3])
        for kwargs in ({"position_range": (-1, 2)}, {"position_range": (1, 4)},
                       {"position_range": (2, 2)}, {"position_range": (0, 1), "source_ids": ["a"]},
                       {"position_range": (0, 1), "shard_size": 1, "shard_index": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                plan_feed_sources(cfg, **kwargs)

    def test_source_completion_logs_preserve_collector_outcomes(self):
        import io
        from contextlib import redirect_stderr
        def original(spec, agent):
            if spec["id"] == "b":
                raise RuntimeError("private exception detail")
            return [], {"id": spec["id"], "status": "empty", "accepted": 0}
        def group(specs, agent):
            status = crawler._crawl_config_source(specs[0], agent)
            with self.assertRaises(RuntimeError):
                crawler._crawl_config_source(specs[1], agent)
            return status[0], [status[1]], ["error"]
        logs = io.StringIO()
        with patch.object(crawler, "_crawl_config_source", new=original), \
             patch.object(crawler, "_crawl_config_group", new=group), redirect_stderr(logs):
            rows, statuses, errors = live.collect_group("feeds", [{"id": "a"}, {"id": "b"}], "agent")
            self.assertIs(crawler._crawl_config_source, original)
        self.assertEqual(statuses, [{"id": "a", "status": "empty", "accepted": 0}])
        self.assertEqual(errors, ["error"])
        messages = [json.loads(line.split(" ", 1)[1]) for line in logs.getvalue().splitlines()]
        self.assertEqual([r["id"] for r in messages], ["a", "a", "b", "b"])
        self.assertEqual(messages[-1]["exceptionType"], "RuntimeError")
        self.assertNotIn("private exception detail", logs.getvalue())

    def test_status_coverage_detects_missing_duplicate_and_unexpected(self):
        specs, _ = plan_feed_sources(self.config())
        coverage = source_status_coverage(specs, [{"id": "a"}, {"id": "a"}, {"id": "unexpected"}])
        self.assertEqual(coverage["missingStatusIds"], ["b", "c"])
        self.assertEqual(coverage["duplicateStatusIds"], ["a"])
        self.assertEqual(coverage["unexpectedStatusIds"], ["unexpected"])
        self.assertFalse(coverage["allSelectedStatusRowsPresent"])
        self.assertTrue(source_status_coverage(specs, [{"id": s["id"], "status": "error"} for s in specs])["allSelectedStatusRowsPresent"])

    def test_per_source_diagnostics_distinguish_empty_and_filtered(self):
        ids = ["zero", "filtered", "unknown", "untraced", "error", "accepted", "missing", "duplicate"]
        specs = [{"id": sid} for sid in ids]
        statuses = [
            {"id": "zero", "status": "empty", "accepted": 0, "rssRawEntries": 0},
            {"id": "filtered", "status": "empty", "accepted": 0, "rssRawEntries": 1},
            {"id": "unknown", "status": "empty", "accepted": 0},
            {"id": "untraced", "status": "empty", "accepted": 0, "rssRawEntries": 1},
            {"id": "error", "status": "error", "accepted": 0},
            {"id": "accepted", "status": "ok", "accepted": 1, "rssRawEntries": 1},
            {"id": "duplicate", "status": "empty", "accepted": 0},
            {"id": "duplicate", "status": "empty", "accepted": 0},
        ]
        ledger = audit.CandidateLedger("2026-12-02T00:00:00Z")
        ledger.raw("filtered", 1, "private title", "https://example.com/private",
                   "keyword-mismatch")
        ledger.raw("accepted", 1, "title", "https://example.com/other", "parser-accepted")
        payload = {"candidates": [
            {"origin": "crawl-accepted", "sourceId": "accepted",
             "snapshotOutcome": "not-retained-by-crawler", "removedAt": "classification-and-publication"},
            {"origin": "baseline", "sourceId": "accepted", "snapshotOutcome": "retained"},
        ]}
        rows = {row["id"]: row for row in live.source_diagnostics(specs, statuses, ledger, payload)}
        self.assertEqual(rows["zero"]["diagnosis"], "reported-zero-rss-entries")
        self.assertEqual(rows["filtered"]["diagnosis"], "raw-candidates-no-accepted-output")
        self.assertEqual(rows["filtered"]["rawDecisions"], {"keyword-mismatch": 1})
        self.assertEqual(rows["unknown"]["diagnosis"], "empty-output-raw-volume-unknown")
        self.assertEqual(rows["untraced"]["diagnosis"], "positive-rss-count-no-parser-receipts")
        self.assertEqual(rows["error"]["diagnosis"], "source-error")
        self.assertEqual(rows["missing"]["diagnosis"], "missing-or-duplicate-status")
        self.assertEqual(rows["duplicate"]["diagnosis"], "missing-or-duplicate-status")
        self.assertEqual(rows["accepted"]["snapshotOutcomes"], {"not-retained-by-crawler": 1})
        self.assertEqual(rows["accepted"]["removedAtCounts"], {"classification-and-publication": 1})
        self.assertNotIn("private title", json.dumps(rows))
        self.assertNotIn("example.com", json.dumps(rows))

    def test_media_adapter_diagnostics_expose_counts_without_raw_urls(self):
        ledger = audit.CandidateLedger("2026-12-03T02:40:00Z")
        audit_row = {"sourceId": "media", "source": {"url": "https://example.com/private"}}
        ledger.adapter("professional-media-link-discovery", "media", 1,
                       audit_row, "below-score")
        status = {"id": "media", "status": "empty", "accepted": 0,
                  "adapter": "professional-media-v1", "transportRequests": 2,
                  "candidateArticles": 0, "rejectedOutsideRegistry": 0,
                  "failed": 0, "strategies": ["public-search-rss", "original-site"]}
        row = live.source_diagnostics([{"id": "media"}], [status], ledger)[0]
        self.assertEqual(row["diagnosis"], "empty-output-raw-volume-unknown")
        self.assertEqual(row["reportedTransportRequests"], 2)
        self.assertEqual(row["reportedCandidateArticles"], 0)
        self.assertEqual(row["adapterDecisionCounts"],
                         {"professional-media-link-discovery": {"below-score": 1}})
        self.assertNotIn("https://example.com", json.dumps(row))

    def test_missing_baseline_url_counts_only_exact_surviving_representative(self):
        from tests.test_crawler import article
        old = article("old", "https://example.com/old", "feed-a")
        new = article("new", "https://example.com/new", "feed-b")
        ledger = audit.CandidateLedger("2026-12-02T00:00:00Z")
        ledger.add([old], "baseline")
        ledger.duplicate(old, new)
        ledger.finish([new], "test")
        summary = live.baseline_loss_diagnostics([old], [new], ledger)
        self.assertEqual(summary, {"missingBaselineUrls": 1,
                                   "reasonCounts": {"representative-retained": 1}})
        missing = live.baseline_loss_diagnostics([old], [], ledger)
        self.assertNotIn("representative-retained", missing["reasonCounts"])
        unknown = live.baseline_loss_diagnostics([old], [], audit.CandidateLedger("2026-12-02T00:00:00Z"))
        self.assertEqual(unknown["reasonCounts"], {"no-baseline-ledger-identity": 1})

    def test_company_group_only_collects_explicit_sources(self):
        original = crawler.NEWS_SOURCES
        specs, plan = live.plan_capture_sources({}, ["openai"], group="company")
        self.assertEqual(plan["selectedSourceIds"], ["openai"])
        self.assertIn("not separate official company registry", plan["scopeLimit"])
        def collect(_):
            self.assertEqual([s.id for s in crawler.NEWS_SOURCES], ["openai"])
            return [], [], []
        with patch.object(crawler, "crawl_company_news", side_effect=collect):
            live.collect_group("company", specs, "test")
        self.assertIs(crawler.NEWS_SOURCES, original)

    def test_shared_x_handle_does_not_merge_tracking_ids(self):
        cfg = {"xProfiles": [{"id": "one", "handle": "Example"},
                             {"id": "two", "handle": "example"}]}
        specs, plan = live.plan_capture_sources(cfg, group="x")
        self.assertEqual(len(specs), 2)
        self.assertEqual(plan["sharedHandleGroups"], 1)
        self.assertEqual(plan["uniqueHandles"], 1)

    def test_empty_capture_has_explicit_health_and_no_comparison(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(live.entry, "main", side_effect=lambda: crawler.main()), \
             patch.object(crawler, "load_config", return_value={"feeds": [{"id": "a"}]}), \
             patch.object(crawler, "load_existing_payload", return_value={"articles": [], "sourceStatus": []}), \
             patch.object(live, "collect_group", return_value=([], [{"id": "a", "status": "error", "failed": 1}], [])):
            result = live.capture_and_compare(["a"], Path(folder) / "ledger.json")
        self.assertFalse(result["passed"])
        self.assertFalse(result["allSelectedSourcesHealthy"])
        self.assertFalse(result["rawParserCoverageComplete"])
        self.assertEqual(result["sourceStatusErrorCount"], 1)
        self.assertEqual(result["collectionExceptionCount"], 0)
        self.assertTrue(result["statusCoverage"]["allSelectedStatusRowsPresent"])
        self.assertIn("comparison not performed", result["blocker"])

    def test_company_detail_parser_receipts_preserve_output(self):
        source = crawler.NewsSource("example", "Example", "https://example.com/news",
                                    "Example", "example", "美国", "AI / AGI", ("/news/",))
        pages = {"https://example.com/news": '<a href="/news/one">One</a><a href="/news/two">Two</a>',
                 "https://example.com/news/one": '<meta property="og:title" content="Example launches model"><meta property="article:published_time" content="2026-07-23T12:00:00Z">',
                 "https://example.com/news/two": '<h1>Undated article example</h1>'}
        with patch.object(crawler, "fetch_text", side_effect=lambda url, *_: pages[url]), \
             patch.object(crawler, "NEWS_SOURCES", (source,)):
            expected = crawler.crawl_company_news("test")
            ledger = audit.CandidateLedger("2026-12-02T00:00:00Z")
            token = audit.RAW_ACTIVE.set(ledger)
            try:
                actual = crawler.crawl_company_news("test")
            finally:
                audit.RAW_ACTIVE.reset(token)
        self.assertEqual(actual, expected)
        self.assertEqual([r["parserDecision"] for r in ledger.raw_candidates],
                         ["parser-accepted", "detail-parse-rejected"])
        self.assertEqual(ledger.raw_candidates[0]["acceptedIdentity"]["articleId"], actual[0][0]["id"])

    def test_x_json_receipt_survives_worker_context(self):
        spec = {"id": "x-test", "name": "Example", "handle": "example",
                "region": "美国", "maxItems": 2}
        entries = [{"content": {"tweet": {"id_str": "1", "created_at": "Thu Jul 23 12:00:00 +0000 2026",
                                          "full_text": "A new research result for developers."}}},
                   {"content": {"tweet": {"id_str": "2", "full_text": "Short"}}}]
        body = '<script id="__NEXT_DATA__">' + json.dumps({"props": {"pageProps": {"timeline": {"entries": entries}}}}) + '</script>'
        with patch.object(crawler, "fetch_text", return_value=body):
            expected = crawler.crawl_x([spec], "test")
            ledger = audit.CandidateLedger("2026-12-02T00:00:00Z")
            token = audit.RAW_ACTIVE.set(ledger)
            try:
                actual = crawler.crawl_x([spec], "test")
            finally:
                audit.RAW_ACTIVE.reset(token)
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual[0]), 1)
        self.assertEqual([r["parserDecision"] for r in ledger.raw_candidates],
                         ["parser-accepted", "missing-id-short-text-or-invalid-date"])
