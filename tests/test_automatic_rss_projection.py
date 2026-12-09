import base64
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.automatic_rss_projection import (
    SOURCE, apply_projection, enabled_tracks, validate_feed,
)
from tools.reviewed_rss_projection import ProjectionConflict, feed_hash, strict_json

ROOT = Path(__file__).resolve().parents[1]
TRACKS = {"AI / AGI", "新材料", "可控核聚变"}


def item(key="one", **extra):
    return {"title": "合成材料技术进展", "summary": "", "href": f"https://mp.weixin.qq.com/s/{key}",
            "source": "合成公众号", "publishedAt": "2026-12-01T01:00:00.000Z", "track": "新材料",
            "eventType": "Technology", "innovation": True, **extra}


def seed():
    return {"schemaVersion": 1, "source": SOURCE, "generatedAt": "", "contentHash": feed_hash([], []), "items": [], "tombstones": []}


def projection(items=None, observed="2026-12-07T01:00:00.000Z"):
    return {"schemaVersion": 1, "source": SOURCE, "observedAt": observed, "items": [item()] if items is None else items}


class AutomaticRssProjectionTests(unittest.TestCase):
    def test_committed_seed_and_current_enabled_tracks(self):
        tracks = enabled_tracks(ROOT / "config/user_tracking.json")
        self.assertIn("新材料", tracks)
        self.assertIn("可控核聚变", tracks)
        validate_feed(strict_json((ROOT / "public/data/automatic-rss.json").read_text()), tracks)

    def test_batch_creates_stable_url_ids_and_never_mutates_inputs(self):
        before, request = seed(), projection([item(), item("two")])
        frozen = copy.deepcopy((before, request))
        result, receipt = apply_projection(before, request, TRACKS)
        self.assertTrue(receipt["changed"])
        self.assertEqual(len(result["items"]), 2)
        self.assertTrue(all(row["revision"] == 1 for row in result["items"]))
        self.assertTrue(all(row["id"].startswith("rss-") and len(row["id"]) == 28 for row in result["items"]))
        self.assertEqual((before, request), frozen)
        self.assertEqual(result["tombstones"], [])
        self.assertEqual(result["generatedAt"], request["observedAt"])

    def test_noop_retains_committed_bytes_timestamp_and_revisions(self):
        current, _ = apply_projection(seed(), projection([item(), item("two")]), TRACKS)
        newer, receipt = apply_projection(current, projection([item("two"), item()], "2026-12-07T03:00:00.000Z"), TRACKS)
        self.assertFalse(receipt["changed"])
        self.assertEqual(newer, current)
        replay, replay_receipt = apply_projection(current, projection([item(), item("two")]), TRACKS)
        self.assertFalse(replay_receipt["changed"])
        self.assertEqual(replay, current)

    def test_old_round_and_same_observation_different_content_are_rejected(self):
        current, _ = apply_projection(seed(), projection(), TRACKS)
        for observed in ["2026-12-07T00:59:59.000Z", current["generatedAt"]]:
            with self.assertRaises(ProjectionConflict):
                apply_projection(current, projection([item(summary="另一次筛选")], observed), TRACKS)

    def test_new_round_replaces_only_automatic_set_and_increments_changed_revision(self):
        current, _ = apply_projection(seed(), projection([item(), item("removed")]), TRACKS)
        updated, _ = apply_projection(current, projection([item(summary="新的有据摘要"), item("new")], "2026-12-07T02:00:00.000Z"), TRACKS)
        by_url = {row["href"]: row for row in updated["items"]}
        self.assertEqual(by_url[item()["href"]]["revision"], 2)
        self.assertEqual(by_url[item("new")["href"]]["revision"], 1)
        self.assertNotIn(item("removed")["href"], by_url)
        self.assertEqual(updated["tombstones"], [])

    def test_authorized_empty_selection_can_remove_automatic_items(self):
        current, _ = apply_projection(seed(), projection(), TRACKS)
        result, receipt = apply_projection(current, projection([], "2026-12-07T02:00:00.000Z"), TRACKS)
        self.assertTrue(receipt["changed"])
        self.assertEqual(result["items"], [])
        self.assertEqual(result["tombstones"], [])

    def test_source_timestamp_schema_duplicates_and_private_fields_fail_closed(self):
        invalid = [
            {**projection(), "source": "wechat-rss-editorial"},
            {**projection(), "schemaVersion": True},
            {**projection(), "profile": {"actor": "private"}},
            {**projection(), "observedAt": "2026-12-07T01:00:00Z"},
            projection([item(), item()]),
            projection([item(signalId="private")]), projection([item(title="token=private")]),
            projection([item(track="未知赛道")]), projection([item(innovation="true")]),
            projection([item(href="https://rss.example/private-feed")]),
            projection([item(href="https://mp.weixin.qq.com/s/one?scene=1")]),
        ]
        for request in invalid:
            with self.subTest(request=request):
                with self.assertRaises(ValueError):
                    apply_projection(seed(), request, TRACKS)

    def test_automatic_projection_accepts_signed_wechat_originals(self):
        href = ("https://mp.weixin.qq.com/s?__biz=ABC%3D%3D&mid=123&idx=2"
                "&sn=0123456789abcdef0123456789abcdef")
        result, _ = apply_projection(seed(), projection([item(href=href)]), TRACKS)
        self.assertEqual(result["items"][0]["href"], href)
        self.assertEqual(result["items"][0]["revision"], 1)
        unsigned = href.split("&sn=")[0]
        previous, _ = apply_projection(seed(), projection([item(href=unsigned)]), TRACKS)
        self.assertEqual(result["items"][0]["id"], previous["items"][0]["id"])
        with self.assertRaisesRegex(ValueError, "duplicate article identities"):
            apply_projection(seed(), projection([item(href=unsigned), item(href=href)]), TRACKS)

    def test_current_feed_hash_extra_fields_and_tombstones_are_verified_even_for_noop(self):
        current, _ = apply_projection(seed(), projection(), TRACKS)
        for invalid in [
            {**current, "contentHash": "0" * 64}, {**current, "private": "receipt"},
            {**current, "tombstones": [{"id": current["items"][0]["id"], "revision": 2, "withdrawn": True}]},
            {**current, "source": "wechat-rss-editorial"},
        ]:
            with self.assertRaises(ValueError):
                apply_projection(invalid, projection(), TRACKS)

    def test_cli_bounds_input_and_preserves_real_manual_file(self):
        manual = (ROOT / "public/data/reviewed-rss.json").read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "automatic.json"
            path.write_text(json.dumps(seed()))
            encoded = base64.b64encode(json.dumps(projection(), ensure_ascii=False).encode()).decode()
            command = [sys.executable, "tools/automatic_rss_projection.py", "--path", str(path), "--projection-base64", encoded, "--write"]
            first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
            self.assertTrue(json.loads(first.stdout)["changed"])
            saved = path.read_bytes()
            second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
            self.assertFalse(json.loads(second.stdout)["changed"])
            self.assertEqual(saved, path.read_bytes())
            command[-2] = "A" * 60_001
            invalid = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn("budget", json.loads(invalid.stdout)["message"])
            self.assertEqual(saved, path.read_bytes())
        self.assertEqual((ROOT / "public/data/reviewed-rss.json").read_bytes(), manual)

    def test_enabled_registry_is_dynamic_and_disabled_tracks_are_not_automatic_targets(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "tracks.json"
            path.write_text(json.dumps({"tracks": [{"name": "新材料", "enabled": True}, {"name": "AI / AGI", "enabled": False}]}))
            tracks = enabled_tracks(path)
            self.assertEqual(tracks, {"新材料"})
            with self.assertRaises(ValueError):
                apply_projection(seed(), projection([item(track="AI / AGI")]), tracks)

    def test_business_editorial_category_respects_commercial_interest_and_innovation_boundary(self):
        business = item("business", track="商业", innovation=False)
        result, _ = apply_projection(seed(), projection([business]), TRACKS | {"商业模式创新"})
        self.assertEqual(result["items"][0]["track"], "商业")
        self.assertFalse(result["items"][0]["innovation"])
        validate_feed(result, TRACKS)
        with self.assertRaises(ValueError):
            apply_projection(seed(), projection([business]), TRACKS)
        with self.assertRaises(ValueError):
            apply_projection(seed(), projection([{**business, "innovation": True}]), TRACKS | {"新消费"})

    def test_historical_track_can_be_removed_after_catalog_disable_without_weakening_new_inputs(self):
        current, _ = apply_projection(seed(), projection(), TRACKS)
        validate_feed(current, set())
        with self.assertRaises(ValueError):
            apply_projection(current, projection(observed="2026-12-07T02:00:00.000Z"), set())
        updated, receipt = apply_projection(current, projection([], "2026-12-07T02:00:00.000Z"), set())
        self.assertTrue(receipt["changed"])
        self.assertEqual(updated["items"], [])

    def test_item_and_formatted_byte_cap_fail_without_eviction(self):
        with self.assertRaises(ValueError):
            apply_projection(seed(), projection([item(str(index)) for index in range(501)]), TRACKS)
        rows = [item(str(index), title="材" * 240, summary="文" * 700, source="源" * 160,
                     href="https://mp.weixin.qq.com/s?__biz=" + "q" * 1000 + f"&mid={index}&idx=1") for index in range(500)]
        with self.assertRaisesRegex(ValueError, "byte limit"):
            apply_projection(seed(), projection(rows), TRACKS)

    def test_workflow_validates_latest_main_only_stages_automatic_file_and_hands_off(self):
        workflow = (ROOT / ".github/workflows/publish-automatic-rss.yml").read_text()
        self.assertIn("git reset --hard origin/main", workflow)
        self.assertIn("for attempt in 1 2 3", workflow)
        self.assertIn("git add -- public/data/automatic-rss.json", workflow)
        self.assertNotIn("git add -- public/data/reviewed-rss.json", workflow)
        self.assertNotIn("--force", workflow)
        self.assertIn("queue: max", workflow)
        self.assertIn("cancel-in-progress: false", workflow)
        self.assertIn("TRIGGERING_ACTOR", workflow)
        self.assertIn("Publish automatic RSS homepage articles", (ROOT / ".github/workflows/publish-validated-data.yml").read_text())
        self.assertIn("python tools/automatic_rss_projection.py --check", (ROOT / ".github/workflows/pages.yml").read_text())


if __name__ == "__main__":
    unittest.main()
