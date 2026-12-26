import base64
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools.reviewed_rss_projection import (
    MAX_ITEMS, ProjectionConflict, SOURCE, apply_change, feed_hash, normalize_item, public_hash, validate_feed,
)


def empty_feed():
    return {"schemaVersion": 1, "source": SOURCE, "generatedAt": "", "contentHash": feed_hash([], []), "items": [], "tombstones": []}


def item(code="story-one"):
    return {"title": "公众号的产业观察", "summary": "编辑确认的简短摘要，文章观点仍待交叉验证。",
            "href": "https://mp.weixin.qq.com/s/" + code, "source": "示例公众号",
            "publishedAt": "2026-12-07T03:00:00.000Z", "track": "AI / AGI", "eventType": "", "innovation": True}


def change(value=None, action="upsert"):
    return {"schemaVersion": 1, "action": action, "item": value or item()}


class ReviewedRssProjectionTests(unittest.TestCase):
    def test_reviewed_business_track_uses_the_existing_editorial_and_withdrawal_contract(self):
        business = {**item(), "track": "商业", "innovation": False}
        admitted = datetime(2026, 12, 8, tzinfo=timezone.utc)
        later = datetime(2026, 12, 26, tzinfo=timezone.utc)
        published, _ = apply_change(empty_feed(), change(business), "absent", now=admitted)
        row = published["items"][0]
        self.assertEqual((row["track"], row["publishedAt"], row["href"]), ("商业", business["publishedAt"], business["href"]))
        self.assertEqual(validate_feed(published)["items"], [row])
        with self.assertRaisesRegex(ValueError, "last seven days"):
            apply_change(empty_feed(), change(business), "absent", now=later)
        revised, _ = apply_change(published, change({**business, "title": "核对后的商业历史标题"}), public_hash(row), now=later)
        self.assertEqual(revised["items"][0]["publishedAt"], row["publishedAt"])
        with self.assertRaisesRegex(ValueError, "original publication time"):
            apply_change(published, change({**business, "publishedAt": "2026-12-25T03:00:00.000Z"}), public_hash(row), now=later)
        removed, _ = apply_change(published, change({"href": row["href"]}, "withdraw"), public_hash(row))
        self.assertEqual(removed["tombstones"], [{"id": row["id"], "revision": 2, "withdrawn": True}])
        with self.assertRaisesRegex(ValueError, "last seven days"):
            apply_change(removed, change(business), public_hash(removed["tombstones"][0]), now=later)
        with self.assertRaisesRegex(ValueError, "Business-only"):
            apply_change(empty_feed(), change({**business, "innovation": True}), "absent")

    def test_two_articles_from_same_baseline_merge_without_overwriting(self):
        first, _ = apply_change(empty_feed(), change(), "absent")
        second, receipt = apply_change(first, change(item("story-two")), "absent")
        self.assertEqual(len(second["items"]), 2)
        self.assertIn(first["items"][0], second["items"])
        self.assertTrue(receipt["changed"])

    def test_stale_edit_of_same_article_is_rejected(self):
        current, _ = apply_change(empty_feed(), change(), "absent")
        previous_hash = public_hash(current["items"][0])
        edited = {**item(), "title": "另一位编辑刚确认的新标题"}
        current, _ = apply_change(current, change(edited), previous_hash)
        before = copy.deepcopy(current)
        with self.assertRaises(ProjectionConflict):
            apply_change(current, change({**item(), "summary": "过期表单摘要"}), previous_hash)
        self.assertEqual(current, before)

    def test_exact_retry_is_idempotent_despite_old_expected_revision(self):
        first, _ = apply_change(empty_feed(), change(), "absent")
        same, receipt = apply_change(first, change(), "absent")
        self.assertIs(same, first)
        self.assertFalse(receipt["changed"])
        self.assertEqual(same["generatedAt"], first["generatedAt"])

    def test_withdrawal_preserves_other_items_and_is_idempotent(self):
        current, _ = apply_change(empty_feed(), change(), "absent")
        target = current["items"][0]
        current, _ = apply_change(current, change(item("story-two")), "absent")
        request = change({"href": target["href"]}, "withdraw")
        withdrawn, receipt = apply_change(current, request, public_hash(target))
        self.assertEqual([row["href"] for row in withdrawn["items"]], [item("story-two")["href"]])
        repeated, second_receipt = apply_change(withdrawn, request, public_hash(target))
        self.assertFalse(second_receipt["changed"])
        self.assertIs(repeated, withdrawn)
        self.assertEqual(receipt["itemHash"], public_hash(withdrawn["tombstones"][0]))
        self.assertEqual(withdrawn["tombstones"][0]["revision"], 2)
        self.assertEqual(set(withdrawn["tombstones"][0]), {"id", "revision", "withdrawn"})

    def test_stale_withdrawal_cannot_remove_another_editors_update(self):
        current, _ = apply_change(empty_feed(), change(), "absent")
        old_hash = public_hash(current["items"][0])
        current, _ = apply_change(current, change({**item(), "innovation": False}), old_hash)
        with self.assertRaises(ProjectionConflict):
            apply_change(current, change({"href": item()["href"]}, "withdraw"), old_hash)

    def test_feed_hash_is_verified_even_for_idempotent_request(self):
        current, _ = apply_change(empty_feed(), change(), "absent")
        current["contentHash"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "actual items"):
            apply_change(current, change(), "absent")

    def test_private_fields_and_unverified_fact_fields_are_rejected(self):
        for field in ["candidateId", "signalId", "feedUrl", "receipt", "company", "entities", "verified"]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                apply_change(empty_feed(), change({**item(), field: "private"}), "absent")

    def test_url_gate_rejects_feed_urls_credentials_and_temporary_wechat_links(self):
        urls = ["https://rss.example/private-feed", "http://mp.weixin.qq.com/s/story",
                "https://user:password@mp.weixin.qq.com/s/story", "https://mp.weixin.qq.com/s/story#fragment",
                "https://mp.weixin.qq.com/s/story?signature=temporary", "https://mp.weixin.qq.com/s/story?appmsg_token=private",
                "https://mp.weixin.qq.com/s?__biz=x&mid=1",
                "https://mp.weixin.qq.com/s?mid=1&__biz=x&idx=1",
                "https://mp.weixin.qq.com/s?__biz=x&mid=1&idx=1&sn=public-but-noncanonical",
                "https://mp.weixin.qq.com/s/story?scene=1",
                "https://mp.weixin.qq.com/s?__biz=a%EF%BB%BFb&mid=1&idx=1"]
        for href in urls:
            with self.subTest(href=href), self.assertRaises(ValueError):
                apply_change(empty_feed(), change({**item(), "href": href}), "absent")

    def test_signed_wechat_original_retains_sn_without_tracking_fields(self):
        href = ("https://mp.weixin.qq.com/s?__biz=ABC%3D%3D&mid=123&idx=2"
                "&sn=0123456789abcdef0123456789abcdef")
        result, _ = apply_change(empty_feed(), change({**item(), "href": href}), "absent")
        self.assertEqual(result["items"][0]["href"], href)
        legacy_href = href.split("&sn=")[0]
        current, _ = apply_change(empty_feed(), change({**item(), "href": legacy_href}), "absent")
        self.assertEqual(result["items"][0]["id"], current["items"][0]["id"])
        with self.assertRaisesRegex(ValueError, "duplicate article identities"):
            apply_change(current, change({**item(), "href": href}), "absent")
        for invalid in [
            href + "&scene=1",
            href.replace("&sn=", "&sn=bad"),
            href.replace("&sn=", "&sn=0123456789abcdef"),
            href + "&sn=0123456789abcdef0123456789abcdef",
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                apply_change(empty_feed(), change({**item(), "href": invalid}), "absent")

    def test_canonical_long_url_uses_urlsearchparams_encoding(self):
        href = "https://mp.weixin.qq.com/s?__biz=a%2B%2F%3D%7E*&mid=123&idx=1"
        result, _ = apply_change(empty_feed(), change({**item(), "href": href}), "absent")
        self.assertEqual(result["items"][0]["href"], href)
        with self.assertRaises(ValueError):
            apply_change(empty_feed(), change({**item(), "href": href.replace("%7E", "~")}), "absent")

    def test_text_normalization_matches_javascript_whitespace_and_unicode_limits(self):
        result, _ = apply_change(empty_feed(), change({**item(), "summary": " A\ufeffB ", "title": "😀" * 240}), "absent")
        self.assertEqual(result["items"][0]["summary"], "A B")
        self.assertEqual(len(result["items"][0]["title"]), 240)
        for invalid in ["a\ud800b", "a\u0085b", "a\x00b", "<html>", "😀" * 241]:
            with self.subTest(value=repr(invalid)), self.assertRaises(ValueError):
                apply_change(empty_feed(), change({**item(), "title": invalid}), "absent")

    def test_id_is_derived_from_public_url_and_no_identity_is_inferred(self):
        result, _ = apply_change(empty_feed(), change(), "absent")
        public = result["items"][0]
        self.assertRegex(public["id"], r"^rss-[a-f0-9]{24}$")
        self.assertEqual(set(public), {"id", "revision", "title", "summary", "href", "source", "publishedAt", "track", "eventType", "innovation"})
        self.assertEqual(public["revision"], 1)

    def test_withdrawal_prevents_old_absent_request_from_resurrecting_article(self):
        active, _ = apply_change(empty_feed(), change(), "absent")
        withdrawn, _ = apply_change(active, change({"href": item()["href"]}, "withdraw"), public_hash(active["items"][0]))
        with self.assertRaises(ProjectionConflict):
            apply_change(withdrawn, change(), "absent")
        restored, _ = apply_change(withdrawn, change(), public_hash(withdrawn["tombstones"][0]))
        self.assertEqual(restored["items"][0]["revision"], 3)
        self.assertEqual(restored["tombstones"], [])
        with self.assertRaises(ProjectionConflict):
            apply_change(restored, change({"href": item()["href"]}, "withdraw"), public_hash(active["items"][0]))

    def test_capacity_rejects_new_item_without_discarding_existing_items(self):
        rows = [{**normalize_item(item(f"story-{index}")), "revision": 1} for index in range(MAX_ITEMS)]
        current = {**empty_feed(), "generatedAt": "2026-12-07T04:00:00.000Z", "items": rows, "contentHash": feed_hash(rows, [])}
        before = copy.deepcopy(current)
        with self.assertRaisesRegex(ValueError, "item limit"):
            apply_change(current, change(), "absent")
        self.assertEqual(current, before)

    def test_expected_revision_format_is_strict_even_on_noop(self):
        for expected in ["", "missing", "A" * 64, "a" * 63, "a" * 64 + "\n"]:
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                apply_change(empty_feed(), change({"href": item()["href"]}, "withdraw"), expected)

    def test_conflicting_cli_request_leaves_file_bytes_unchanged(self):
        current, _ = apply_change(empty_feed(), change(), "absent")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            path.write_text(json.dumps(current), encoding="utf-8")
            before = path.read_bytes()
            requested = change({**item(), "title": "过期提交"})
            encoded = base64.b64encode(json.dumps(requested).encode()).decode()
            result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "tools/reviewed_rss_projection.py"),
                                     "--path", str(path), "--change-base64", encoded, "--expected-item-hash", "absent", "--write"],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["error"], "rss_item_conflict")
            self.assertEqual(path.read_bytes(), before)

    def test_pages_feed_check_is_read_only(self):
        current, _ = apply_change(empty_feed(), change(), "absent")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            path.write_text(json.dumps(current), encoding="utf-8")
            before = path.read_bytes()
            result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "tools/reviewed_rss_projection.py"),
                                     "--path", str(path), "--check"], capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)["ok"])
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
