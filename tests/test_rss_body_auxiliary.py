"""Offline parser and actual SQLite regressions; all transport is injected."""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from xml.sax.saxutils import escape

from tests import test_rss_topic_review as topic_fixture
from tools.social import rss_body_auxiliary as body
from tools.social.contracts import ContractError, canonical_bytes, digest
from tools.social.guard import GuardError
from tools.social.rss_topic_review import TopicReviewStore

NOW = "2026-12-06T18:00:00+00:00"


class BodyAuxiliaryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = topic_fixture.TopicReviewTests(methodName="runTest")
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.fixture.sync(apply=True)
        self.root, self.roots = self.fixture.root, self.fixture.roots
        self.calls = 0
        self.plan = self.make_current_plan()
        self.fixture.write("body-plans/pilot.json", self.plan)
        self.bodies = {t["canonicalUrl"]: "<p>研究模型与企业 Agent。" + "模型推理技术 " * 70 + "NEVERPERSISTTAIL</p>" for t in self.plan["targets"]}
        self.raw_override = None
        self.transport_status = "ok"

    def make_current_plan(self):
        with TopicReviewStore(self.root, repo_roots=self.roots) as store:
            page = store.view(category="recent-topic")
        selected = sorted(page["items"], key=lambda x: (-body._instant(x["publishedAt"]).timestamp(), x["signalId"], x["contentHash"]))[:2]
        return body.make_plan([{k: x[k] for k in ("sourceId", "signalId", "contentHash", "canonicalUrl")} |
                              {"sourceRunId": x["selectedSourceRunId"], "candidateId": x["rssCandidateId"]} for x in selected])

    def frozen(self, target):
        with body.SignalStore(self.root, repo_roots=self.roots, readonly=True) as store:
            row = store.db.execute("SELECT payload_json FROM observations WHERE signal_id=? AND content_hash=? ORDER BY observed_at LIMIT 1", (target["signalId"], target["contentHash"])).fetchone()
        return json.loads(row[0])

    def xml(self, *, duplicate=None, description=False, changed_metadata=False):
        entries = []
        for target in self.plan["targets"]:
            doc = self.frozen(target)
            title = doc["title"] + ("新修订" if changed_metadata else "")
            field = "description" if description else "content:encoded"
            def entry(payload):
                return "<item><title>" + escape(title) + "</title><link>" + escape(target["canonicalUrl"]) + "</link><pubDate>" + doc["publishedAt"] + "</pubDate><" + field + ">" + escape(payload) + "</" + field + "></item>"
            entries.append(entry(self.bodies[target["canonicalUrl"]]))
            if duplicate and len(entries) == 1:
                entries.append(entry(self.bodies[target["canonicalUrl"]] if duplicate == "identical" else "另一篇冲突模型正文"))
        return ('<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><title>示例公众号</title>' + "".join(entries) + "</channel></rss>").encode()

    def transport(self, url, consumer, *, timeout_seconds):
        self.calls += 1
        raw = self.raw_override if self.raw_override is not None else self.xml()
        for offset in range(0, len(raw), 37):
            consumer(raw[offset:offset+37])
        return {"status": self.transport_status, "requests": 1, "httpStatus": 200,
                "curlExitCode": 0 if self.transport_status == "ok" else 28,
                "bytes": len(raw), "decompressedBytesAccepted": len(raw), "timeoutSeconds": timeout_seconds}

    def run_body(self, **kwargs):
        return body.run_auxiliary(self.root, "body-plans/pilot.json", runtime_config="runtime.json",
                                  repo_roots=self.roots, transport=self.transport, clock=lambda: NOW, **kwargs)

    def lookup(self, pairs=None):
        with body.BodyAuxiliaryStore(self.root, repo_roots=self.roots) as store:
            return store.lookup(pairs if pairs is not None else [{k: t[k] for k in ("signalId", "contentHash")} for t in self.plan["targets"]])

    def unchanged_files(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p.name != body.DB_NAME and p.name != "orchestration.lock"}

    def test_missing_readonly_index_is_zero_write(self):
        before = self.unchanged_files()
        self.assertEqual(self.lookup()["items"], [])
        self.assertIsNone(self.lookup([])["bodyVersion"])
        self.assertFalse((self.root / body.DB_NAME).exists())
        self.assertEqual(before, self.unchanged_files())

    def test_preview_validates_real_binding_without_writes(self):
        before = self.unchanged_files()
        result = self.run_body()
        self.assertEqual(result["targetCount"], 2)
        self.assertEqual(result["maximumNetworkRequests"], 1)
        self.assertFalse(result["writesPerformed"])
        self.assertFalse((self.root / body.DB_NAME).exists())
        self.assertEqual(self.calls, 0)
        self.assertEqual(before, self.unchanged_files())

    def test_live_apply_caps_excerpts_preserves_all_prior_databases(self):
        before = self.unchanged_files()
        result = self.run_body(live=True, apply=True)
        self.assertEqual(result["availableItems"], 2)
        self.assertEqual(self.calls, 1)
        self.assertEqual(before, self.unchanged_files())
        items = self.lookup()["items"]
        self.assertEqual(len(items), 2)
        for item in items:
            self.assertEqual(item["excerptChars"], 240)
            self.assertTrue(item["excerptTruncated"])
            self.assertEqual(item["excerptSha256"], hashlib.sha256(item["excerpt"].encode()).hexdigest())
            self.assertEqual(item["bodyObservedAt"], NOW)
            self.assertNotEqual(item["bodyObservedAt"], item["frozenSnapshotObservedAt"])
            self.assertEqual(item["linkageScope"], "article-identity")
            self.assertTrue(all(item[k] is False for k in body.FALSE_FIELDS))
        self.assertNotIn(b"NEVERPERSISTTAIL", (self.root / body.DB_NAME).read_bytes())
        self.assertEqual((self.root / body.DB_NAME).stat().st_mode & 0o777, 0o600)

    def test_replay_and_repeated_apply_do_not_refetch_or_write(self):
        first = self.run_body(live=True, apply=True)
        before = (self.root / body.DB_NAME).read_bytes()
        again = self.run_body(live=True, apply=True)
        replay = self.run_body(replay=True)
        self.assertEqual(self.calls, 1)
        self.assertEqual(again["networkRequests"], 0)
        self.assertEqual(replay["networkRequests"], 0)
        self.assertEqual(first["bodyVersion"], replay["bodyVersion"])
        self.assertEqual(before, (self.root / body.DB_NAME).read_bytes())

    def test_target_order_and_whitespace_do_not_create_new_intent(self):
        original = copy.deepcopy(self.plan)
        reordered = copy.deepcopy(self.plan)
        reordered["targets"].reverse()
        self.fixture.write("body-plans/pilot.json", json.dumps(reordered, indent=4).encode())
        self.assertEqual(self.run_body()["intentId"], original["intentId"])
        self.assertEqual(body.make_plan(reordered["targets"]), original)

    def test_fresh_uuid_cannot_repeat_same_targets(self):
        changed = copy.deepcopy(self.plan)
        changed["intentId"] = str(uuid4())
        self.fixture.write("body-plans/pilot.json", changed)
        with self.assertRaisesRegex(ContractError, "body_plan_deterministic_identity"):
            self.run_body(live=True, apply=True)
        self.assertEqual(self.calls, 0)
        self.assertFalse((self.root / body.DB_NAME).exists())

    def test_partial_transport_has_receipt_but_no_visible_excerpts(self):
        self.raw_override = self.xml()[:-14]
        self.transport_status = "timeout"
        result = self.run_body(live=True, apply=True)
        self.assertEqual(result["availableItems"], 0)
        self.assertEqual(result["outcomeCounts"], {"feed-not-accepted": 2})
        self.assertEqual(self.lookup()["items"], [])
        self.assertEqual(self.run_body(replay=True)["networkRequests"], 0)
        self.assertEqual(self.calls, 1)

    def test_http_ok_truncated_xml_is_not_published(self):
        self.raw_override = self.xml()[:-14]
        self.assertEqual(self.run_body(live=True, apply=True)["availableItems"], 0)
        self.assertEqual(self.lookup()["items"], [])

    def test_dtd_rejection_is_not_published(self):
        self.raw_override = b'<!DOCTYPE rss [<!ENTITY x "injected">]>' + self.xml()
        self.assertEqual(self.run_body(live=True, apply=True)["availableItems"], 0)
        self.assertEqual(self.lookup()["items"], [])

    def test_crash_after_claim_cannot_refetch_same_intent(self):
        def crash(*args, **kwargs):
            self.calls += 1
            raise KeyboardInterrupt("simulated process interruption")
        with self.assertRaises(KeyboardInterrupt):
            body.run_auxiliary(self.root, "body-plans/pilot.json", runtime_config="runtime.json", repo_roots=self.roots,
                               live=True, apply=True, transport=crash, clock=lambda: NOW)
        repeat = self.run_body(live=True, apply=True)
        self.assertFalse(repeat["complete"])
        self.assertEqual(repeat["networkRequests"], 0)
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.lookup()["items"], [])

    def test_identical_duplicate_is_not_a_second_body(self):
        self.raw_override = self.xml(duplicate="identical")
        self.assertEqual(self.run_body(live=True, apply=True)["availableItems"], 2)
        self.assertEqual(len(self.lookup()["items"]), 2)

    def test_conflicting_duplicate_is_held_not_last_wins(self):
        self.raw_override = self.xml(duplicate="different")
        result = self.run_body(live=True, apply=True)
        self.assertEqual(result["availableItems"], 1)
        self.assertEqual(result["outcomeCounts"]["conflicting-feed-items"], 1)
        self.assertEqual(len(self.lookup()["items"]), 1)

    def test_changed_metadata_is_new_rss_revision(self):
        self.raw_override = self.xml(changed_metadata=True)
        self.run_body(live=True, apply=True)
        self.assertEqual({i["revisionComparison"] for i in self.lookup()["items"]}, {"new-rss-revision"})

    def test_description_fallback_and_hidden_markup(self):
        for key in self.bodies:
            self.bodies[key] = '<script>NEVER_SCRIPT</script><style>NEVER_STYLE</style><svg>NEVER_SVG</svg><p>科研模型与推理</p>'
        self.raw_override = self.xml(description=True)
        self.run_body(live=True, apply=True)
        for item in self.lookup()["items"]:
            self.assertEqual(item["excerpt"], "科研模型与推理")
            self.assertEqual(item["bodyField"], "description")
            self.assertFalse(item["excerptTruncated"])
            self.assertEqual(item["bodyTextSha256"], item["excerptSha256"])
        stored = (self.root / body.DB_NAME).read_bytes()
        self.assertNotIn(b"NEVER_SCRIPT", stored)
        self.assertNotIn(b"NEVER_SVG", stored)

    def test_sensitive_excerpt_is_withheld(self):
        for key in self.bodies:
            self.bodies[key] = '<p>password=do-not-store-this-example 模型消息</p>'
        result = self.run_body(live=True, apply=True)
        self.assertEqual(result["outcomeCounts"], {"sensitive-excerpt-withheld": 2})
        self.assertEqual(self.lookup()["items"], [])
        self.assertNotIn(b"do-not-store-this-example", (self.root / body.DB_NAME).read_bytes())

    def test_not_present_is_not_empty_or_success(self):
        self.raw_override = '<rss><channel><title>示例公众号</title></channel></rss>'.encode()
        result = self.run_body(live=True, apply=True)
        self.assertEqual(result["outcomeCounts"], {"not-present-in-feed-window": 2})
        self.assertEqual(self.lookup()["items"], [])

    def test_wrong_feed_name_is_held(self):
        self.raw_override = self.xml().replace("示例公众号".encode(), "另一个公众号".encode())
        result = self.run_body(live=True, apply=True)
        self.assertEqual(result["outcomeCounts"], {"feed-not-accepted": 2})

    def test_global_version_is_independent_of_lookup_pairs(self):
        self.run_body(live=True, apply=True)
        all_items = self.lookup()
        self.assertEqual(self.lookup([])["bodyVersion"], all_items["bodyVersion"])
        self.assertEqual(self.lookup([])["items"], [])
        pair = [{k: self.plan["targets"][0][k] for k in ("signalId", "contentHash")}]
        self.assertEqual(self.lookup(pair)["bodyVersion"], all_items["bodyVersion"])

    def test_receipt_json_tamper_fails_before_lookup_selection(self):
        self.run_body(live=True, apply=True)
        with sqlite3.connect(self.root / body.DB_NAME) as db:
            row = db.execute("SELECT receipt_id,receipt_json FROM body_receipts").fetchone()
            value = json.loads(row[1]); value["items"][0]["excerpt"] = "被改写"
            db.execute("UPDATE body_receipts SET receipt_json=? WHERE receipt_id=?", (json.dumps(value), row[0]))
        with self.assertRaises(ContractError):
            self.lookup([])
        with self.assertRaises(ContractError):
            self.run_body(replay=True)

    def test_sql_source_index_tamper_cannot_hide_receipt(self):
        self.run_body(live=True, apply=True)
        with sqlite3.connect(self.root / body.DB_NAME) as db:
            db.execute("UPDATE body_receipts SET source_id='wechat-rss-other'")
        with self.assertRaises(ContractError):
            self.lookup()

    def test_failed_transport_cannot_be_relabelled_success_even_with_new_checksum(self):
        self.run_body(live=True, apply=True)
        with sqlite3.connect(self.root / body.DB_NAME) as db:
            row = db.execute("SELECT receipt_id,receipt_json FROM body_receipts").fetchone()
            value = json.loads(row[1]); value["transport"]["status"] = "timeout"
            db.execute("UPDATE body_receipts SET receipt_json=?,receipt_hash=? WHERE receipt_id=?", (json.dumps(value), digest(value), row[0]))
        with self.assertRaisesRegex(ContractError, "body_receipt_transport_consistency"):
            self.lookup([])

    def test_success_receipt_requires_zero_exit_and_complete_byte_count(self):
        self.run_body(live=True, apply=True)
        with sqlite3.connect(self.root / body.DB_NAME) as db:
            row = db.execute("SELECT receipt_id,receipt_json FROM body_receipts").fetchone()
        original = json.loads(row[1])
        for field, replacement in (("curlExitCode", 28), ("bytes", original["transport"]["bytes"] - 1)):
            with self.subTest(field=field):
                value = copy.deepcopy(original); value["transport"][field] = replacement
                with sqlite3.connect(self.root / body.DB_NAME) as db:
                    db.execute("UPDATE body_receipts SET receipt_json=?,receipt_hash=? WHERE receipt_id=?", (json.dumps(value), digest(value), row[0]))
                with self.assertRaisesRegex(ContractError, "body_receipt_transport_consistency"):
                    self.lookup([])

    def test_existing_source_input_tamper_fails_replay(self):
        self.run_body(live=True, apply=True)
        evidence = json.loads((self.root / "evidence/input.json").read_text())
        evidence["initial"][0]["feed"]["candidates"][1]["url"] = evidence["initial"][0]["feed"]["candidates"][1]["url"].replace("1001", "9999")
        self.fixture.write("evidence/input.json", evidence)
        with self.assertRaises(ContractError):
            self.run_body(replay=True)

    def test_latest_topic_selection_is_required(self):
        changed = copy.deepcopy(self.plan["targets"])
        doc = self.fixture.docs["旧版模型"]
        changed[0].update(signalId=doc["signalId"], contentHash=doc["contentHash"], canonicalUrl=doc["canonicalUrl"], candidateId="c-3")
        self.fixture.write("body-plans/pilot.json", body.make_plan(changed))
        with self.assertRaisesRegex(ContractError, "body_not_latest_two_recent_topics"):
            self.run_body()
        self.assertEqual(self.calls, 0)

    def test_live_apply_pair_and_stop_runtime_guards(self):
        with self.assertRaisesRegex(ContractError, "body_explicit_live_apply_required"):
            self.run_body(apply=True)
        self.fixture.write("shadow.stop", b'{"stop":false}\n')
        with self.assertRaises(GuardError):
            self.run_body(live=True, apply=True)
        self.assertEqual(self.calls, 0)

    def test_stop_change_after_reservation_is_detected_before_request(self):
        original = body.BodyAuxiliaryStore.reserve
        def reserve_then_change(store, binding, created_at):
            original(store, binding, created_at)
            self.fixture.write("shadow.stop", b'{"stop":false}\n')
        with patch.object(body.BodyAuxiliaryStore, "reserve", reserve_then_change):
            with self.assertRaises(GuardError):
                self.run_body(live=True, apply=True)
        self.assertEqual(self.calls, 0)
        self.assertEqual(self.lookup()["items"], [])

    def test_plan_path_cannot_leave_state(self):
        with self.assertRaises(GuardError):
            body.run_auxiliary(self.root, "../pilot.json", runtime_config="runtime.json", repo_roots=self.roots)

    def test_future_same_article_new_sealed_run_keeps_both_receipts(self):
        self.run_body(live=True, apply=True)
        old_version = self.lookup()["bodyVersion"]
        batch = self.fixture.next_batch(duplicate_index=1)
        self.fixture.sync_next(batch, apply=True)
        new_plan = self.make_current_plan()
        self.assertNotEqual(self.plan["intentId"], new_plan["intentId"])
        self.plan = new_plan
        self.fixture.write("body-plans/pilot.json", self.plan)
        for key in self.bodies:
            self.bodies[key] = "第二次独立抓取的模型正文"
        result = self.run_body(live=True, apply=True)
        self.assertEqual(result["availableItems"], 2)
        self.assertEqual(self.calls, 2)
        self.assertNotEqual(self.lookup()["bodyVersion"], old_version)
        self.assertEqual(len(self.lookup()["items"]), 2)
        self.assertEqual({x["excerpt"] for x in self.lookup()["items"]}, {"第二次独立抓取的模型正文"})
        with body.BodyAuxiliaryStore(self.root, repo_roots=self.roots) as store:
            self.assertEqual(store.view()["receiptCount"], 2)

    def test_regrouping_sources_cannot_refetch_already_reserved_source_targets(self):
        self.run_body(live=True, apply=True)
        evidence = json.loads((self.root / "evidence/input.json").read_text())
        source = evidence["initial"][0]
        source.update(sourceId="wechat-rss-other", configuredName="另一个公众号",
                      feedUrl="https://wechat2rss.xlab.app/feed/" + "b" * 40 + ".xml",
                      observedAt="2026-12-06T05:00:00+00:00")
        source["feed"]["candidates"] = source["feed"]["candidates"][1:3]
        for i, candidate in enumerate(source["feed"]["candidates"]):
            candidate["id"] = "other-" + str(i)
            candidate["url"] = candidate["url"].replace("mid=100" + str(i+1), "mid=200" + str(i+1))
            candidate["title"] = "另一源研究主题" + str(i)
        self.fixture.write("evidence/other.json", evidence)
        imported = topic_fixture.rss.import_private_evidence(self.root, "evidence/other.json", topic_fixture.REGISTRY,
                        vciq_commit=topic_fixture.COMMIT, apply=True, repo_roots=self.roots)
        bundle = topic_fixture.read_batch(self.root, "rss-imports/" + imported["runId"] + "/batch", repo_roots=self.roots)
        docs = {d["title"]: d for d in bundle.records("observations.jsonl")}
        routing = copy.deepcopy(self.fixture.routing)
        routing["generatedFrom"]["rssInputSha256"] = hashlib.sha256((self.root / "evidence/other.json").read_bytes()).hexdigest()
        routing["items"] = []
        for candidate in source["feed"]["candidates"]:
            doc = docs[candidate["title"]]
            row = copy.deepcopy(self.fixture.routing["items"][0])
            row.update(candidateId=candidate["id"], sourceId=source["sourceId"], sourceDisplayName=source["configuredName"],
                       title=doc["title"], canonicalUrl=doc["canonicalUrl"], publishedAt=doc["publishedAt"],
                       articleKey=topic_fixture.topic._article_key(doc["canonicalUrl"]))
            routing["items"].append(row)
        routing["summary"] = {"allImportedArticleCount": 2, "currentQueueUniqueArticles": 0, "supplementArticleCount": 2,
                              "uniqueSupplementArticleKeys": 2, "overlapWithCurrentQueueArticleKeys": 0, "unionArticleKeyCount": 2,
                              "routingCounts": {"近期研究技术主题待归属": 2}}
        self.fixture.write("other-routing.json", routing)
        topic_fixture.topic.sync_topics(self.root, "other-routing.json", runtime_config="runtime.json",
                                       run_id=imported["runId"], repo_roots=self.roots, apply=True)
        with TopicReviewStore(self.root, repo_roots=self.roots) as store:
            items = store.view(category="recent-topic")["items"]
        targets = [{k: i[k] for k in ("sourceId", "signalId", "contentHash", "canonicalUrl")} |
                   {"sourceRunId": i["selectedSourceRunId"], "candidateId": i["rssCandidateId"]} for i in items]
        regrouped = body.make_plan(targets)
        self.assertNotEqual(regrouped["intentId"], self.plan["intentId"])
        self.fixture.write("body-plans/pilot.json", regrouped)
        # This is a real four-topic, two-source plan, not an invented target.
        body._prepare(regrouped, self.root, self.roots)
        before = (self.root / body.DB_NAME).read_bytes()
        with self.assertRaisesRegex(ContractError, "body_source_targets_already_reserved"):
            self.run_body(live=True, apply=True)
        self.assertEqual(self.calls, 1)
        self.assertEqual(before, (self.root / body.DB_NAME).read_bytes())


class BodyParserTests(unittest.TestCase):
    def test_optional_consumer_preserves_default_metadata_and_sees_duplicates(self):
        entry = '<item><title>模型</title><link>https://mp.weixin.qq.com/s/Ab_cd-1234</link><description>模型正文</description></item>'
        raw = ('<rss><channel><title>示例公众号</title>' + entry * 2 + '</channel></rss>').encode()
        spec = {"id": "wechat-rss-example", "name": "示例公众号"}
        observed = body._instant(NOW)
        default = body.audit.parse_feed(raw, spec, observed)
        seen = []
        parser = body.audit.StreamingFeedParser(spec, observed, item_consumer=lambda item: seen.append(body.audit.child_text(item, "title")))
        for offset in range(0, len(raw), 11):
            parser.feed(raw[offset:offset+11])
        self.assertEqual(default, parser.close())
        self.assertEqual(seen, ["模型", "模型"])

    def test_xhtml_script_nodes_suppressed_without_losing_text_boundaries(self):
        item = ET.fromstring('<entry xmlns="http://www.w3.org/2005/Atom"><content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml"><p>模型</p><script>hidden</script><p>训练</p></div></content></entry>')
        value = body._body(item)
        self.assertEqual(value["excerpt"], "模型 训练")
        self.assertEqual(value["bodyFieldHashScope"], "serialized-body-element-utf8")

    def test_unicode_codepoint_bound_and_full_text_hash_are_separate(self):
        raw = "<p>" + "🧪模型" * 100 + "</p>"
        item = ET.fromstring("<item><description>" + escape(raw) + "</description></item>")
        value = body._body(item)
        self.assertEqual(len(value["excerpt"]), 240)
        self.assertEqual(value["bodyTextChars"], 300)
        self.assertEqual(value["bodyTextSha256"], hashlib.sha256(("🧪模型" * 100).encode()).hexdigest())
        self.assertEqual(value["bodyFieldSha256"], hashlib.sha256(raw.encode()).hexdigest())

    def test_unclosed_script_is_conservatively_omitted(self):
        item = ET.fromstring("<item><description>" + escape("<p>可见</p><script>不能显示") + "</description></item>")
        self.assertEqual(body._body(item)["excerpt"], "可见")


if __name__ == "__main__":
    unittest.main()
