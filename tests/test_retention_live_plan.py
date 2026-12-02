"""Inventory and bounded capture contracts; no live network calls."""
import unittest

from tools.audit_article_retention_live import plan_feed_sources, source_status_coverage


class LivePlanTests(unittest.TestCase):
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

    def test_status_coverage_detects_missing_duplicate_and_unexpected(self):
        specs, _ = plan_feed_sources(self.config())
        coverage = source_status_coverage(specs, [{"id": "a"}, {"id": "a"}, {"id": "unexpected"}])
        self.assertEqual(coverage["missingStatusIds"], ["b", "c"])
        self.assertEqual(coverage["duplicateStatusIds"], ["a"])
        self.assertEqual(coverage["unexpectedStatusIds"], ["unexpected"])
        self.assertFalse(coverage["allSelectedStatusRowsPresent"])
        self.assertTrue(source_status_coverage(specs, [{"id": s["id"], "status": "error"} for s in specs])["allSelectedStatusRowsPresent"])
