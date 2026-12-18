import hashlib
import json
import unittest
import tempfile
from contextlib import ExitStack
from datetime import date, timedelta
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from tools.article_observation import prepare_existing_articles
from tools import crawl_articles as crawler
from tools.prelisting_company_scope import configured_companies
from tools.prelisting_independent_index import build_index, reviewed_stale_event_holds
from tools.prelisting_index_governance import governance_sha256
from tools import prelisting_capacity_handoff as handoff
from tools import crawl_with_wechat_registry, crawl_with_innovation_listing_watchlist


DAY = date(2026, 12, 17)
COMPANIES = configured_companies()


def row(i, *, company=None, age=1, **changes):
    result = dict(id=f"article-{i}", sourceId="test-approved", title=f"事件 {i}",
                  summary="测试用已审核元数据", type="公司动态", region="中国",
                  sector="人工智能", company=company or COMPANIES[0]["company"],
                  publishedAt=(DAY-timedelta(days=age)).isoformat(), importance=81,
                  source={"name": "测试", "url": f"https://example.invalid/{i}",
                          "level": "官方披露"})
    result.update(changes)
    return prepare_existing_articles([result], "2026-12-17T00:00:00Z")[0]


def snapshot(rows, passed=True):
    return json.dumps(dict(articles=rows, articleCount=len(rows),
                           generatedAt="2026-12-17T00:00:00Z",
                           qualityGate={"passed": passed}), ensure_ascii=False).encode()


def build(data, capacity=(), **kwargs):
    return build_index(data, approved_capacity_rows=capacity, companies=COMPANIES,
                       as_of=DAY, governance_sha256=governance_sha256(), **kwargs)


class PrelistingIndependentIndexTest(unittest.TestCase):
    def test_reviewed_old_events_do_not_reenter_through_any_index_origin(self):
        manifest = Path(__file__).resolve().parents[1] / "config/prelisting_index_event_date_reviews.json"
        reviews = json.loads(manifest.read_text(encoding="utf-8"))["reviews"]
        ids, urls = reviewed_stale_event_holds(DAY)
        # This fixture exercises the original three reviewed Force events.
        # New dated reviews may become stale on different days.
        reviews = [r for r in reviews if r["sourceId"] == "prelisting-direct-force"]
        self.assertEqual(len(reviews), 3)
        self.assertTrue({r["articleId"] for r in reviews} <= ids)
        self.assertTrue({r["sourceUrl"] for r in reviews} <= urls)
        self.assertEqual(reviewed_stale_event_holds(date(2026, 9, 23)), (set(), set()))
        candidates = [row(str(i), id=r["articleId"], sourceId=r["sourceId"],
                          source={"name": "原力无限 官方动态", "url": r["sourceUrl"],
                                  "level": "官方披露"}, company="原力无限",
                          title=r["title"], publishedAt="2026-11-09")
                      for i, r in enumerate(reviews)]
        # Even a changed identity at the same exact original URL cannot bypass
        # the reviewed date hold; a different genuine article is not blocked.
        alias = {**candidates[1], "id": "new-alias"}
        unrelated = row("unrelated", company="原力无限", sourceId="prelisting-direct-force")
        data = snapshot([candidates[0], unrelated])
        result = build(data, [alias], revalidated_history=[candidates[2]],
                       blocked_ids=ids, blocked_urls=urls)
        self.assertEqual([r["article"]["id"] for r in result["rows"]], [unrelated["id"]])
        self.assertEqual(json.loads(data)["articles"][0]["publishedAt"], "2026-11-09")

    def test_reviewed_event_upper_bounds_expire_at_45_day_boundary(self):
        ids, _ = reviewed_stale_event_holds(date(2026, 12, 18))
        standard = "prelisting-direct-thor-120f09ac5c39d15d"
        conference = "prelisting-direct-cardopt-a932d4862d500933"
        financing = "prelisting-direct-lingchuanbda-43464f63820621bf"
        self.assertIn(standard, ids)
        self.assertNotIn(conference, ids)
        self.assertNotIn(financing, ids)
        ids, _ = reviewed_stale_event_holds(date(2026, 12, 19))
        self.assertNotIn(conference, ids)
        self.assertNotIn(financing, ids)
        ids, _ = reviewed_stale_event_holds(date(2026, 12, 20))
        self.assertIn(conference, ids)
        self.assertIn(financing, ids)

    def test_invalid_review_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "reviews.json"
            path.write_text('{"schemaVersion":1,"reviews":[{}]}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "event-date review"):
                reviewed_stale_event_holds(DAY, path=path)

    def test_governance_digest_binds_policy_bytes_and_requires_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            manifest = root / "config/prelisting_index_governance.json"
            manifest.write_text('["config/source_health_policy.json"]')
            policy = root / "config/source_health_policy.json"
            policy.write_text('{}')
            original = governance_sha256(root)
            policy.write_text('{}\n')
            self.assertNotEqual(original, governance_sha256(root))
            result = build(snapshot([]))
            self.assertEqual(result["governanceSha256"], governance_sha256())
            self.assertEqual(result["schemaVersion"], 2)
            policy.unlink()
            with self.assertRaises(FileNotFoundError):
                governance_sha256(root)

    def test_wrapper_handoff_uses_production_entrypoints(self):
        data = snapshot([row("core")])
        def successful_entrypoint():
            capture = crawler._PRIVATE_CAPACITY_CAPTURE.get()
            capture.update(coreSnapshotSha256=hashlib.sha256(data).hexdigest(),
                           observedAt="2026-12-17T00:00:00Z", rows=[row("tail")])
            return 0
        for mode, module in (("full", crawl_with_wechat_registry),
                             ("frequent", crawl_with_innovation_listing_watchlist)):
            with self.subTest(mode=mode), patch.object(module, "main", side_effect=successful_entrypoint) as main, patch.object(
                crawler, "OUTPUT_PATH", SimpleNamespace(read_bytes=lambda: data)
            ):
                code, capture, core = handoff.capture_governed_refresh(mode)
                main.assert_called_once_with()
                self.assertEqual((code, core), (0, data))
                self.assertEqual(capture["rows"], [row("tail")])
            self.assertIsNone(crawler._PRIVATE_CAPACITY_CAPTURE.get())

    def test_wrapper_discards_failed_or_mismatched_handoff(self):
        def failed_entrypoint():
            crawler._PRIVATE_CAPACITY_CAPTURE.get()["rows"] = [row("tail")]
            return 1
        with patch.object(crawl_with_wechat_registry, "main", side_effect=failed_entrypoint):
            self.assertEqual(handoff.capture_governed_refresh("full"), (1, {}, b""))
        with patch.object(crawl_with_wechat_registry, "main", return_value=0), patch.object(
            crawler, "OUTPUT_PATH", SimpleNamespace(read_bytes=lambda: snapshot([]))
        ):
            with self.assertRaisesRegex(ValueError, "does not match"):
                handoff.capture_governed_refresh("full")

    def test_private_preparation_runs_real_entity_and_publication_checks(self):
        data = snapshot([row("core", company="非追踪公司")])
        good = row("good")
        old_signed = row("signed", source={
            "name": "测试", "level": "官方披露", "platform": "微信",
            "url": "https://mp.weixin.qq.com/s?src=11&timestamp=1794138303&ver=7076&signature=abc&new=1",
        })
        invalid_date = row("invalid", publishedAt="not-a-date")
        capture = {"coreSnapshotSha256": hashlib.sha256(data).hexdigest(),
                   "observedAt": "2026-12-17T00:00:00Z",
                   "rows": [good, old_signed, invalid_date]}
        result = handoff.prepare_capacity_rows(
            capture, data, tracking={"tracks": []}, company_route_slugs=set(),
            companies=COMPANIES,
        )
        self.assertEqual([r["id"] for r in result["rows"]], [good["id"]])
        self.assertNotIn("snapshotSha256", result)
        self.assertEqual(capture["rows"], [good, old_signed, invalid_date])
        with self.assertRaisesRegex(ValueError, "does not match"):
            handoff.prepare_capacity_rows(capture, snapshot([]), tracking={"tracks": []},
                                          company_route_slugs=set(), companies=COMPANIES)

    def _run_capture(self, args, *, passed=True, governed=True, incoming=True,
                     mismatch=False, strict=True):
        newest, displaced, rejected = row("new", age=0), row("tail", age=2), row("reject", age=1)
        def gate(rows):
            return [r for r in rows if r["id"] != rejected["id"]]
        gate._article_publication_gate = governed
        data = {}
        def write(rows, previous, **kw):
            data["bytes"] = snapshot([] if mismatch else rows, passed)
        with ExitStack() as stack:
            for name, value in {
                "MAX_ARTICLES": 1,
                "OUTPUT_PATH": SimpleNamespace(read_bytes=lambda: data["bytes"]),
                "load_config": lambda: {},
                "load_existing_payload": lambda: json.loads(snapshot([displaced, rejected])),
                "_selected_groups": lambda source: ("company",),
                "crawl_company_news": lambda agent: ([newest] if incoming else [], [], []),
                "repair_media_company_attribution": gate,
                "evaluate_quality": lambda *a: {"passed": passed},
                "write_if_changed": write,
            }.items():
                stack.enter_context(patch.object(crawler, name, value))
            stack.enter_context(patch("sys.argv", ["crawler", *args]))
            with crawler.capture_prelisting_capacity(strict=strict) as capture:
                code = crawler._main()
            return code, capture, data

    def test_private_handoff_after_quality_and_exact_core_snapshot(self):
        for flag in ("--preserve-source-history", "--rolling-retention"):
            with self.subTest(flag=flag):
                code, capture, data = self._run_capture(["--source", "news", flag])
                self.assertEqual(code, 0)
                self.assertEqual([r["id"] for r in capture["rows"]], ["article-tail"])
                self.assertEqual(capture["coreSnapshotSha256"], hashlib.sha256(data["bytes"]).hexdigest())
                self.assertEqual([r["id"] for r in json.loads(data["bytes"])["articles"]], ["article-new"])
        self.assertIsNone(crawler._PRIVATE_CAPACITY_CAPTURE.get())

    def test_private_handoff_refuses_failed_quality_or_empty_crawl(self):
        for options in ({"passed": False}, {"incoming": False}):
            code, capture, _ = self._run_capture(["--preserve-source-history"], **options)
            self.assertEqual(code, 1)
            self.assertEqual(capture, {})

    def test_private_handoff_requires_runtime_gate_and_matching_snapshot(self):
        with self.assertRaisesRegex(ValueError, "governed staged live refresh"):
            self._run_capture(["--preserve-source-history"], governed=False)
        with self.assertRaisesRegex(ValueError, "governed staged live refresh"):
            self._run_capture(["--offline", "--preserve-source-history"])
        with self.assertRaisesRegex(ValueError, "does not match written"):
            self._run_capture(["--preserve-source-history"], mismatch=True)
        self.assertIsNone(crawler._PRIVATE_CAPACITY_CAPTURE.get())

    def test_optional_capture_drift_does_not_fail_successful_crawl(self):
        code, capture, _ = self._run_capture(["--preserve-source-history"],
                                             mismatch=True, strict=False)
        self.assertEqual(code, 0)
        self.assertEqual(capture, {})
        self.assertTrue(crawler._PRIVATE_CAPACITY_STRICT.get())

    def test_real_selector_to_index_boundary(self):
        newer = row("newer", company="非追踪公司", age=0)
        displaced = row("displaced", age=2)
        rejected = row("rejected", age=1)
        tail = []
        with patch.object(crawler, "MAX_ARTICLES", 1), patch.object(
            crawler, "repair_media_company_attribution",
            side_effect=lambda rows: [r for r in rows if r["id"] != rejected["id"]],
        ):
            retained = crawler.select_refresh_candidates(
                [newer, displaced, rejected], [], [],
                "2026-12-17T00:00:00Z", capacity_tail=tail,
            )
        data = snapshot(retained)
        result = build(data, tail)
        self.assertEqual(retained, [newer])
        self.assertEqual([r["article"]["id"] for r in result["rows"]], [displaced["id"]])
        self.assertEqual(result["rows"][0]["origin"], "capacity")
        self.assertEqual(result["snapshotSha256"], hashlib.sha256(data).hexdigest())

    def test_capacity_supplement_keeps_homepage_unchanged(self):
        rows = [row(i, company="非追踪公司") for i in range(1200)]
        data = snapshot(rows)
        old = row("old", age=30)
        result = build(data, [old])
        self.assertEqual(result["articleCount"], 1)
        self.assertEqual(result["rows"][0]["origin"], "capacity")
        self.assertEqual(result["rows"][0]["article"], old)
        self.assertEqual(result["snapshotSha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(snapshot(rows), data)
        self.assertEqual(len(rows), 1200)

    def test_original_date_boundary_and_future(self):
        result = build(snapshot([]), [row(1, age=45), row(2, age=46), row(3, age=-1)])
        self.assertEqual([r["article"]["id"] for r in result["rows"]], ["article-1"])

    def test_withdrawal_and_disabled_source(self):
        result = build(snapshot([row(1)]), [row(2), row(3, sourceId="disabled")],
                       revalidated_history=[row(4)], blocked_ids=["article-1"],
                       blocked_urls=["https://example.invalid/2?utm_source=archive"],
                       disabled_sources=["disabled"])
        self.assertEqual([r["article"]["id"] for r in result["rows"]], ["article-4"])

    def test_current_identity_supersedes_history(self):
        current = row(1, company="非追踪公司")
        result = build(snapshot([current]), [row(1)], revalidated_history=[row(1)])
        self.assertEqual(result["rows"], [])

    def test_url_id_cluster_duplicates(self):
        original = row(1, eventClusterId="known-event")
        copy = row(2, source={**original["source"], "url": "https://example.invalid/1/?utm_source=x"})
        result = build(snapshot([original]), [copy, row(3, eventClusterId="known-event"), row(1)])
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rows"][0]["origin"], "snapshot")

    def test_skipped_snapshot_duplicate_still_reserves_all_identities(self):
        first = {**row("first", age=0), "eventClusterId": "shared-current"}
        skipped = {**row("skipped", age=1), "eventClusterId": "shared-current"}
        # The skipped snapshot row has an independent original URL and ID.
        # Neither a fresh capacity alias nor an old history alias may revive it.
        url_alias = {**row("url-alias", age=2), "source": skipped["source"],
                     "eventClusterId": "different-capacity"}
        id_alias = {**row("id-alias", age=3), "id": skipped["id"],
                    "eventClusterId": "different-history"}
        unrelated = {**row("unrelated", age=4), "eventClusterId": "unrelated-event"}
        data = snapshot([first, skipped])
        result = build(data, [url_alias, unrelated], revalidated_history=[id_alias])
        self.assertEqual({r["article"]["id"] for r in result["rows"]},
                         {first["id"], unrelated["id"]})
        self.assertEqual(json.loads(data)["articles"], [first, skipped])
        self.assertEqual(result["snapshotSha256"], hashlib.sha256(data).hexdigest())

    def test_title_only_not_attribution_and_invalid_source(self):
        result = build(snapshot([]), [row(1, company="非追踪公司", title=COMPANIES[0]["company"]),
                                      row(2, source={"url": "https://user:secret@example.invalid/2", "level": "官方披露"})])
        self.assertEqual(result["rows"], [])

    def test_empty_and_quality_gate_failure(self):
        self.assertEqual(build(snapshot([]))["companyCount"], 42)
        with self.assertRaisesRegex(ValueError, "quality-passed"):
            build(snapshot([], passed=False), [row(1)])

    def test_ceiling_fails_instead_of_silent_eviction(self):
        with patch("tools.prelisting_independent_index.MAX_ROWS", 1):
            with self.assertRaisesRegex(ValueError, "row safety ceiling"):
                build(snapshot([]), [row(1), row(2)])


if __name__ == "__main__":
    unittest.main()
