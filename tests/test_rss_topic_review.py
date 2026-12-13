"""Actual SQLite/offline regressions for the independent RSS topic inventory."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from tools.social import rss_topic_review as topic
from tools.social import wechat_rss_import as rss
from tools.social.batch import build_batch, read_batch
from tools.social.contracts import ContractError, canonical_bytes, content_hash, digest, query_id
from tools.social.guard import GuardError
from tools.social.lead_builder import company_index
from tools.social.review import ReviewStore
from tools.social.signal_store import SignalStore

COMPANIES = {"companies": [{"slug": "example", "name": "示例科技", "aliases": []}]}
REGISTRY = company_index(COMPANIES)
COMMIT = "a" * 40


class TopicReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.repo, self.root = base / "repo", base / "state"
        self.repo.mkdir(mode=0o700); self.root.mkdir(mode=0o700)
        (self.repo / "config").mkdir()
        (self.repo / "config/production.json").write_text('{"enabled":false}')
        self.roots = (self.repo,)
        self.runtime = {"schemaVersion": 1, "kind": "runtime_config", "enabled": False,
                        "mode": "shadow", "publish": False,
                        "platforms": {name: {"enabled": False} for name in ("wechat", "xhs", "wb", "bili", "zhihu")},
                        "stateDir": str(self.root), "mediacrawlerDir": None,
                        "profileRoot": str(self.root / "profiles"), "interactiveAuthAllowed": False}
        self.write("runtime.json", self.runtime)
        self.write("shadow.stop", b'{"stop":true}\n')
        titles = ["示例科技正式发布新模型", "研究甲模型", "研究乙论文", "旧版模型", "校园招聘", "一件事"]
        candidates = [{"id": "c-" + str(i), "url": "https://mp.weixin.qq.com/s?__biz=MzExample%3D%3D&mid=" + str(1000+i) + "&idx=1&sn=example-signature",
                       "title": title, "publishedAt": "2026-12-04T08:00:00+00:00", "linkStructure": "durable",
                       "holdReasons": [], "originalVerified": False, "factVerified": False} for i, title in enumerate(titles)]
        evidence = {"schemaVersion": 1, "initial": [{"type": "source", "sourceId": "wechat-rss-example",
                    "configuredName": "示例公众号", "feedUrl": "https://wechat2rss.xlab.app/feed/" + "a"*40 + ".xml",
                    "observedAt": "2026-12-06T03:00:00+00:00", "productionEnabled": False,
                    "status": "parsed", "transport": {"status": "ok", "httpStatus": 200},
                    "feed": {"identityStatus": "name-matched", "candidates": candidates}}]}
        self.write("evidence/input.json", evidence)
        imported = rss.import_private_evidence(self.root, "evidence/input.json", REGISTRY, vciq_commit=COMMIT, apply=True, repo_roots=self.roots)
        self.run_id = imported["runId"]
        self.bundle = read_batch(self.root, "rss-imports/" + self.run_id + "/batch", repo_roots=self.roots)
        self.docs = {d["title"]: d for d in self.bundle.records("observations.jsonl")}
        labels = ["近期研究技术主题待归属", "近期研究技术主题待归属", "历史背景待审", "招聘活动推广背景待审", "标题信息不足待人工浏览"]
        rows = []
        for i, label in enumerate(labels, 1):
            doc = self.docs[titles[i]]
            rows.append({"candidateId": "c-" + str(i), "sourceId": "wechat-rss-example", "sourceDisplayName": "示例公众号",
                         "articleKey": topic._article_key(doc["canonicalUrl"]), "title": doc["title"],
                         "publishedAt": doc["publishedAt"], "canonicalUrl": doc["canonicalUrl"],
                         "routingRecommendation": label, "routingReason": "标题线索需核对", "nextReviewStep": "核对原文及实际主体",
                         "topicLiteralHits": ["研究"] if i <= 2 else [], "heuristic": True,
                         **{k: False for k in ("companyConfirmed", "publisherCompanyBindingCreated", "originalVerified", "factVerified", "inCurrentCompanyQueue", "dbWritten", "reviewDecisionWritten")}})
        self.routing = {"schemaVersion": 1, "mode": "offline-heuristic-supplement-routing",
                        "generatedFrom": {"rssInputSha256": hashlib.sha256((self.root / "evidence/input.json").read_bytes()).hexdigest()},
                        "summary": {"allImportedArticleCount": 6, "currentQueueUniqueArticles": 1,
                                    "supplementArticleCount": 5, "uniqueSupplementArticleKeys": 5,
                                    "overlapWithCurrentQueueArticleKeys": 0, "unionArticleKeyCount": 6,
                                    "routingCounts": {labels[0]: 2, labels[2]: 1, labels[3]: 1, labels[4]: 1}},
                        "items": rows}
        self.write("routing.json", self.routing)
        for name in ("socket.create_connection", "socket.socket.connect", "urllib.request.urlopen", "subprocess.Popen"):
            self.enterContext(patch(name, side_effect=AssertionError("network/subprocess forbidden")))

    def write(self, relative, value):
        p = self.root / relative
        p.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        p.write_bytes(value if isinstance(value, bytes) else canonical_bytes(value))
        p.chmod(0o600)
        return p

    def sync(self, **kwargs):
        return topic.sync_topics(self.root, "routing.json", runtime_config="runtime.json", run_id=self.run_id, repo_roots=self.roots, **kwargs)

    def page(self, **kwargs):
        with topic.TopicReviewStore(self.root, repo_roots=self.roots) as store:
            return store.view(**kwargs)

    def counts(self):
        with SignalStore(self.root, repo_roots=self.roots, readonly=True) as source:
            return source.counts()

    def decide_main(self):
        with SignalStore(self.root, repo_roots=self.roots) as source, ReviewStore(self.root, repo_roots=self.roots) as review:
            page = review.view(); item = page["items"][0]["item"]
            request = {"schemaVersion": 1, "kind": "decision_request", "requestId": str(uuid4()),
                       "candidateKey": item["candidateKey"], "candidateFingerprint": item["candidateFingerprint"],
                       "decision": "accepted", "reviewedBy": "fixture-reviewer", "note": "只确认进入待交叉核验流程",
                       "seenQueueVersion": page["queueVersion"]}
            review.decide(source, REGISTRY, request, apply=True)

    def add_stronger(self):
        doc = copy.deepcopy(self.docs["研究甲模型"])
        job = copy.deepcopy(self.bundle.records("jobs.jsonl")[0])
        receipt = copy.deepcopy(self.bundle.records("query_receipts.jsonl")[0])
        job.update(provider="public-wechat-index", operation="search", runId=str(uuid4()), attemptId=str(uuid4()))
        job["queryId"] = query_id(job); job["jobId"] = digest({"queryId": job["queryId"], "operation": job["operation"]})
        observed = "2026-12-06T06:00:00+00:00"
        receipt.update({k: job[k] for k in ("provider", "runId", "attemptId", "jobId", "queryId")})
        receipt.update(startedAt=observed, completedAt=observed, completeness="exhausted", stopReason="exhausted",
                       pageReceipts=[{"pageIndex": 1, "schemaValid": True, "contentItems": 1, "processed": True, "hasMore": False}])
        receipt["counts"].update(searchItems=1, rawRows=1, emittedRows=1)
        doc.update({k: job[k] for k in ("runId", "attemptId", "jobId", "queryId")})
        doc.update(accessStatus="verified_public", textScope="article_excerpt", observedAt=observed, excerpt="原文研究甲模型的完整技术信息。")
        doc["contentHash"] = content_hash(doc)
        with SignalStore(self.root, repo_roots=self.roots) as source:
            source.import_batch(build_batch([job], [receipt], [doc], created_at=observed))
        return doc

    def next_batch(self, *, duplicate_index=None, changed_title=None, category="近期研究技术主题待归属"):
        evidence = json.loads((self.root / "evidence/input.json").read_text())
        candidate = copy.deepcopy(evidence["initial"][0]["feed"]["candidates"][duplicate_index if duplicate_index is not None else 1])
        if duplicate_index is None:
            candidate["id"] = "incremental-new"
            candidate["url"] = candidate["url"].replace("mid=1001", "mid=9999")
            candidate["title"] = "新增独立研究主题"
        if changed_title is not None: candidate["title"] = changed_title
        evidence["initial"][0]["observedAt"] = "2026-12-06T05:00:00+00:00"
        evidence["initial"][0]["feed"]["candidates"] = [candidate]
        relative = "evidence/incremental-" + str(uuid4()) + ".json"
        self.write(relative, evidence)
        imported = rss.import_private_evidence(self.root, relative, REGISTRY, vciq_commit=COMMIT, apply=True, repo_roots=self.roots)
        run_id = imported["runId"]
        bundle = read_batch(self.root, "rss-imports/" + run_id + "/batch", repo_roots=self.roots)
        doc = bundle.records("observations.jsonl")[0]
        with ReviewStore(self.root, repo_roots=self.roots, readonly=True) as main:
            covered = {e["signalId"] for row in main.view()["items"] for e in row["item"]["evidence"]}
        excluded = doc["signalId"] in covered
        routing = copy.deepcopy(self.routing)
        routing["generatedFrom"]["rssInputSha256"] = hashlib.sha256((self.root / relative).read_bytes()).hexdigest()
        suggestion = copy.deepcopy(self.routing["items"][0])
        suggestion.update(candidateId=candidate["id"], title=doc["title"], publishedAt=doc["publishedAt"],
                          canonicalUrl=doc["canonicalUrl"], articleKey=topic._article_key(doc["canonicalUrl"]),
                          routingRecommendation=category)
        routing["items"] = [] if excluded else [suggestion]
        n = len(routing["items"])
        routing["summary"] = {"allImportedArticleCount": 1, "currentQueueUniqueArticles": int(excluded),
                              "supplementArticleCount": n, "uniqueSupplementArticleKeys": n,
                              "overlapWithCurrentQueueArticleKeys": 0, "unionArticleKeyCount": 1,
                              "routingCounts": {category: 1} if n else {}}
        routing_path = "routing-" + run_id + ".json"
        self.write(routing_path, routing)
        return run_id, routing_path, doc

    def sync_next(self, batch, **kwargs):
        run_id, routing, _ = batch
        return topic.sync_topics(self.root, routing, runtime_config="runtime.json", run_id=run_id, repo_roots=self.roots, **kwargs)

    def test_preview_is_zero_write_and_does_not_create_store(self):
        before = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = self.sync()
        after = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after); self.assertEqual(result["itemCount"], 5)
        self.assertFalse(result["writesPerformed"]); self.assertFalse(result["evidencePinned"])
        self.assertFalse((self.root / topic.DB_NAME).exists())

    def test_apply_pins_persists_and_preserves_main_decision_and_source_records(self):
        self.decide_main()
        main_before = (self.root / "reviews.sqlite3").read_bytes()
        counts = self.counts(); result = self.sync(apply=True)
        self.assertEqual(result["insertedItems"], 5); self.assertEqual(result["insertedEvidencePins"], 5)
        self.assertEqual((self.root / "reviews.sqlite3").read_bytes(), main_before)
        now = self.counts()
        self.assertEqual({k: v for k, v in counts.items() if k != "evidence_pins"}, {k: v for k, v in now.items() if k != "evidence_pins"})
        self.assertEqual(now["evidence_pins"], counts["evidence_pins"] + 5)
        self.assertEqual((self.root / "shadow.stop").read_bytes(), b'{"stop":true}\n')
        self.assertEqual((self.root / topic.DB_NAME).stat().st_mode & 0o777, 0o600)

    def test_replay_has_zero_inserts_and_stable_dataset(self):
        first = self.sync(apply=True)
        before = {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")}
        replay = self.sync(replay=True)
        self.assertEqual(first["datasetId"], replay["datasetId"])
        self.assertEqual(first["topicVersion"], replay["topicVersion"])
        self.assertTrue(replay["replayed"]); self.assertFalse(replay["changed"])
        self.assertEqual(replay["insertedItems"], 0); self.assertEqual(replay["insertedEvidencePins"], 0)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")})

    def test_pagination_filters_and_fixed_safe_fields(self):
        self.sync(apply=True)
        before = {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")}
        default = self.page(limit=1)
        self.assertEqual(default["total"], 2); self.assertEqual(default["catalogTotal"], 5); self.assertEqual(default["nextOffset"], 1)
        self.assertEqual(default["categoryCounts"], {"recent-topic": 2, "history": 1, "promotion": 1, "insufficient": 1})
        nxt = self.page(limit=1, offset=1)
        self.assertNotEqual(default["items"][0]["itemKey"], nxt["items"][0]["itemKey"])
        self.assertEqual(default["topicVersion"], nxt["topicVersion"]); self.assertIsNone(nxt["nextOffset"])
        self.assertEqual(self.page(category="all")["total"], 5)
        for category in ("history", "promotion", "insufficient"):
            self.assertEqual(self.page(category=category)["total"], 1)
        for item in self.page(category="all")["items"]:
            self.assertIsNone(item["companyId"])
            self.assertEqual(item["status"], "pending-attribution")
            for key in ("entityConfirmed", "factVerified", "originalVerified", "publish"): self.assertFalse(item[key])
            self.assertNotIn("sn=", item["canonicalUrl"])
            self.assertEqual(item["mainQueueCoverageStatus"], "not-in-main-review")
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")})

    def test_invalid_pagination_and_unknown_category_rejected(self):
        self.sync(apply=True)
        for kwargs in ({"offset": -1}, {"offset": True}, {"limit": 0}, {"limit": 101}, {"limit": False}, {"category": "arbitrary"}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ContractError, "topic_page_bounds"):
                self.page(**kwargs)

    def test_routing_cannot_replace_observed_title_url_date_source_or_identity(self):
        modifications = [("title", "伪造标题"), ("canonicalUrl", "https://evil.invalid/"), ("publishedAt", "2027-01-01T00:00:00+00:00"),
                         ("sourceDisplayName", "伪造官方公司"), ("candidateId", "missing")]
        for key, value in modifications:
            with self.subTest(key=key):
                altered = copy.deepcopy(self.routing); altered["items"][0][key] = value
                self.write("routing.json", altered)
                before = self.counts()
                with self.assertRaises(ContractError): self.sync(apply=True)
                self.assertEqual(before, self.counts()); self.assertFalse((self.root / topic.DB_NAME).exists())

    def test_verified_or_company_confirmed_routing_is_rejected(self):
        for key in ("factVerified", "originalVerified", "companyConfirmed", "publisherCompanyBindingCreated"):
            altered = copy.deepcopy(self.routing); altered["items"][0][key] = True
            self.write("routing.json", altered)
            with self.subTest(key=key), self.assertRaisesRegex(ContractError, "topic_routing_verification_forbidden"):
                self.sync(apply=True)
        self.assertFalse((self.root / topic.DB_NAME).exists())

    def test_missing_or_duplicate_article_cannot_pass_with_adjusted_counts(self):
        altered = copy.deepcopy(self.routing); altered["items"].pop()
        for key in ("supplementArticleCount", "uniqueSupplementArticleKeys"): altered["summary"][key] = 4
        self.write("routing.json", altered)
        with self.assertRaisesRegex(ContractError, "topic_exact_difference"): self.sync(apply=True)
        altered = copy.deepcopy(self.routing); altered["items"][1] = copy.deepcopy(altered["items"][0])
        self.write("routing.json", altered)
        with self.assertRaisesRegex(ContractError, "topic_duplicate_candidate"): self.sync(apply=True)

    def test_batch_tombstone_hash_conflict_fails_before_pinning(self):
        with SignalStore(self.root, repo_roots=self.roots) as source:
            with source.transaction(): source.db.execute("UPDATE batches SET manifest_hash=? WHERE run_id=?", ("f"*64, self.run_id))
        before = self.counts()
        with self.assertRaisesRegex(ContractError, "topic_batch_not_imported"): self.sync(apply=True)
        self.assertEqual(before, self.counts())

    def test_stored_observation_or_version_conflict_is_rejected(self):
        with SignalStore(self.root, repo_roots=self.roots) as source:
            with source.transaction(): source.db.execute("UPDATE observations SET payload_hash=? WHERE signal_id=?", ("f"*64, self.docs["研究甲模型"]["signalId"]))
        with self.assertRaisesRegex(ContractError, "topic_source_observation_conflict"): self.sync(apply=True)

    def test_pin_interruption_leaves_no_visible_catalog_and_retry_completes(self):
        original = SignalStore.pin_evidence; seen = []
        def interrupted(store, *args):
            if len(seen) == 2: raise RuntimeError("simulated process interruption")
            result = original(store, *args); seen.append(args); return result
        before_main = (self.root / "reviews.sqlite3").read_bytes()
        with patch.object(SignalStore, "pin_evidence", interrupted), self.assertRaises(RuntimeError): self.sync(apply=True)
        self.assertFalse((self.root / topic.DB_NAME).exists())
        result = self.sync(apply=True)
        self.assertEqual(result["insertedEvidencePins"], 3); self.assertEqual(result["insertedItems"], 5)
        self.assertEqual(before_main, (self.root / "reviews.sqlite3").read_bytes())

    def test_stop_and_runtime_changes_fail_without_topic_publication(self):
        original = SignalStore.pin_evidence; modified = []
        def change_runtime(store, *args):
            result = original(store, *args)
            if not modified:
                altered = copy.deepcopy(self.runtime); altered["enabled"] = True
                self.write("runtime.json", altered); modified.append(True)
            return result
        with patch.object(SignalStore, "pin_evidence", change_runtime), self.assertRaisesRegex(GuardError, "topic_disabled_runtime_required"):
            self.sync(apply=True)
        self.assertFalse((self.root / topic.DB_NAME).exists())
        self.assertEqual((self.root / "shadow.stop").read_bytes(), b'{"stop":true}\n')

    def test_main_queue_race_is_detected_and_external_decision_preserved(self):
        original = SignalStore.pin_evidence; changed = []
        def change_main(store, *args):
            result = original(store, *args)
            if not changed: self.decide_main(); changed.append(True)
            return result
        with patch.object(SignalStore, "pin_evidence", change_main), self.assertRaisesRegex(ContractError, "topic_main_queue_changed"):
            self.sync(apply=True)
        self.assertFalse((self.root / topic.DB_NAME).exists())
        with ReviewStore(self.root, repo_roots=self.roots, readonly=True) as main:
            self.assertEqual(main.view()["items"][0]["item"]["status"], "accepted")

    def test_newer_original_and_expanded_main_queue_do_not_change_replay_identity(self):
        initial = self.sync(apply=True)
        stronger = self.add_stronger()
        expanded = company_index({"companies": COMPANIES["companies"] + [{"slug": "research-a", "name": "研究甲", "aliases": []}]})
        with SignalStore(self.root, repo_roots=self.roots) as source, ReviewStore(self.root, repo_roots=self.roots) as main:
            main.materialize(source, expanded)
        before_main = (self.root / "reviews.sqlite3").read_bytes()
        replay = self.sync(replay=True)
        self.assertEqual(initial["datasetId"], replay["datasetId"]); self.assertEqual(replay["insertedItems"], 0)
        self.assertEqual(before_main, (self.root / "reviews.sqlite3").read_bytes())
        item = next(i for i in self.page(category="all")["items"] if i["signalId"] == stronger["signalId"])
        self.assertEqual(item["contentHash"], self.docs["研究甲模型"]["contentHash"])
        self.assertEqual(item["sourceRevisionStatus"], "historical-rss-snapshot-newer-source-available")
        self.assertEqual(item["mainQueueCoverageStatus"], "also-in-main-review")
        self.assertFalse(item["factVerified"])
        with SignalStore(self.root, repo_roots=self.roots, readonly=True) as source:
            self.assertEqual(source.get_signal(stronger["signalId"])["latest"]["contentHash"], stronger["contentHash"])

    def test_changed_routing_after_import_cannot_replace_dataset(self):
        self.sync(apply=True)
        before = (self.root / topic.DB_NAME).read_bytes()
        altered = copy.deepcopy(self.routing); altered["items"][0]["routingReason"] = "不同规则建议"
        self.write("routing.json", altered)
        with self.assertRaisesRegex(ContractError, "topic_dataset_conflict"): self.sync(replay=True)
        self.assertEqual(before, (self.root / topic.DB_NAME).read_bytes())

    def test_missing_pin_prevents_view_and_replay_without_silent_repair(self):
        self.sync(apply=True)
        item = self.page()["items"][0]
        with SignalStore(self.root, repo_roots=self.roots) as source:
            with source.transaction(): source.db.execute("DELETE FROM evidence_pins WHERE reference_id=?", (topic.pin_reference(item),))
        with self.assertRaisesRegex(ContractError, "topic_evidence_not_pinned"): self.page()
        before = self.counts()
        with self.assertRaisesRegex(ContractError, "topic_evidence_not_pinned"): self.sync(replay=True)
        self.assertEqual(before, self.counts())

    def test_missing_readonly_store_and_missing_replay_do_not_create_files(self):
        with self.assertRaisesRegex(ContractError, "topic_store_missing"):
            topic.TopicReviewStore(self.root, repo_roots=self.roots)
        with self.assertRaisesRegex(ContractError, "topic_replay_missing"): self.sync(replay=True)
        self.assertFalse((self.root / topic.DB_NAME).exists())

    def test_noncanonical_stop_or_public_input_permissions_are_rejected(self):
        self.write("shadow.stop", b'{"stop": true}')
        with self.assertRaisesRegex(GuardError, "topic_canonical_stop_required"): self.sync()
        self.write("shadow.stop", b'{"stop":true}\n')
        (self.root / "routing.json").chmod(0o644)
        with self.assertRaisesRegex(GuardError, "private_file_permissions_required"): self.sync()

    def test_topic_item_tamper_is_rejected_by_view(self):
        self.sync(apply=True)
        with topic.TopicReviewStore(self.root, repo_roots=self.roots, readonly=False) as store:
            row = store.db.execute("SELECT item_key,item_json FROM topic_items WHERE category='recent-topic' LIMIT 1").fetchone()
            item = json.loads(row[1]); item["title"] = "伪造已核实新闻"
            with store.transaction(): store.db.execute("UPDATE topic_items SET item_json=? WHERE item_key=?", (canonical_bytes(item).decode(), row[0]))
        with self.assertRaisesRegex(ContractError, "topic_item_conflict"): self.page()

    def test_cli_preview_and_safe_error(self):
        args = ["--state-dir", str(self.root), "--runtime-config", str(self.root / "runtime.json"), "--routing", "routing.json", "--run-id", self.run_id]
        output = io.StringIO()
        with patch.object(topic, "ROOT", self.repo), redirect_stdout(output): self.assertEqual(topic.main(args), 0)
        self.assertEqual(json.loads(output.getvalue())["itemCount"], 5)
        errors = io.StringIO()
        with patch.object(topic, "ROOT", self.repo), patch.object(topic, "sync_topics", side_effect=RuntimeError("Cookie=PRIVATE_SECRET")), redirect_stderr(errors):
            self.assertEqual(topic.main(args), 2)
        self.assertNotIn("PRIVATE_SECRET", errors.getvalue()); self.assertNotIn(str(self.root), errors.getvalue())

    def test_replay_and_preview_reject_actual_row_tamper_even_with_intact_hash_columns(self):
        self.sync(apply=True)
        with topic.TopicReviewStore(self.root, repo_roots=self.roots, readonly=False) as store:
            row = store.db.execute("SELECT item_key,observation_json FROM topic_items ORDER BY item_key LIMIT 1").fetchone()
            observation = json.loads(row[1]); observation["title"] = "损坏的冻结材料"
            with store.transaction():
                store.db.execute("UPDATE topic_items SET observation_json=? WHERE item_key=?", (canonical_bytes(observation).decode(), row[0]))
        before = {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")}
        with self.assertRaisesRegex(ContractError, "topic_saved_item_conflict"): self.sync(replay=True)
        with self.assertRaisesRegex(ContractError, "topic_saved_item_conflict"): self.sync()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")})

    def test_rewritten_original_input_and_cross_references_cannot_impersonate_committed_run(self):
        original = json.loads((self.root / "evidence/input.json").read_text())
        original["initial"][0]["feed"]["candidates"][1]["url"] = original["initial"][0]["feed"]["candidates"][1]["url"].replace("mid=1001", "mid=9999")
        self.write("evidence/input.json", original)
        changed_sha = hashlib.sha256((self.root / "evidence/input.json").read_bytes()).hexdigest()
        prefix = "rss-imports/" + self.run_id + "/projection.json"
        projection = json.loads((self.root / prefix).read_text())
        projection["inputRef"]["sha256"] = changed_sha
        for row in projection["rows"]: row["inputRef"]["sha256"] = changed_sha
        self.write(prefix, projection)
        changed = copy.deepcopy(self.routing); changed["generatedFrom"]["rssInputSha256"] = changed_sha
        self.write("routing.json", changed)
        before = self.counts()
        with self.assertRaisesRegex(ContractError, "topic_input_run_binding"): self.sync(apply=True)
        self.assertEqual(before, self.counts()); self.assertFalse((self.root / topic.DB_NAME).exists())

    def test_projection_cannot_swap_two_raw_candidate_identities(self):
        prefix = "rss-imports/" + self.run_id + "/projection.json"
        projection = json.loads((self.root / prefix).read_text())
        projection["rows"][1]["signalId"], projection["rows"][2]["signalId"] = projection["rows"][2]["signalId"], projection["rows"][1]["signalId"]
        self.write(prefix, projection)
        with self.assertRaisesRegex(ContractError, "topic_projection_observation"): self.sync(apply=True)
        self.assertFalse((self.root / topic.DB_NAME).exists())

    def test_new_dataset_appends_without_modifying_old_items_or_main_queue(self):
        first = self.sync(apply=True)
        with topic.TopicReviewStore(self.root, repo_roots=self.roots) as store:
            old = [tuple(r) for r in store.db.execute("SELECT * FROM topic_items WHERE dataset_id=? ORDER BY item_key", (first["datasetId"],))]
        batch = self.next_batch()
        before_main = (self.root / "reviews.sqlite3").read_bytes()
        second = self.sync_next(batch, apply=True)
        self.assertNotEqual(first["datasetId"], second["datasetId"])
        with topic.TopicReviewStore(self.root, repo_roots=self.roots) as store:
            self.assertEqual(old, [tuple(r) for r in store.db.execute("SELECT * FROM topic_items WHERE dataset_id=? ORDER BY item_key", (first["datasetId"],))])
        page = self.page(category="all")
        self.assertEqual(page["datasetCount"], 2); self.assertEqual(page["total"], 6)
        self.assertEqual(page["totalMemberships"], 6)
        self.assertEqual(before_main, (self.root / "reviews.sqlite3").read_bytes())

    def test_same_signal_content_across_datasets_is_one_card_with_both_memberships(self):
        self.sync(apply=True)
        batch = self.next_batch(duplicate_index=1)
        second = self.sync_next(batch, apply=True)
        page = self.page(category="all")
        self.assertEqual(page["total"], 5); self.assertEqual(page["totalMemberships"], 6)
        matching = [i for i in page["items"] if i["signalId"] == batch[2]["signalId"]]
        self.assertEqual(len(matching), 1); self.assertEqual(matching[0]["datasetMembershipCount"], 2)
        self.assertEqual(matching[0]["selectedDatasetId"], second["datasetId"])
        self.assertFalse(matching[0]["originalVerified"]); self.assertFalse(matching[0]["factVerified"])

    def test_latest_committed_routing_is_chosen_before_category_filter(self):
        self.sync(apply=True)
        batch = self.next_batch(duplicate_index=1, category="历史背景待审")
        self.sync_next(batch, apply=True)
        recent, history = self.page(), self.page(category="history")
        self.assertEqual(recent["total"], 1); self.assertEqual(history["total"], 2)
        self.assertNotIn(batch[2]["signalId"], {i["signalId"] for i in recent["items"]})
        self.assertIn(batch[2]["signalId"], {i["signalId"] for i in history["items"]})
        self.assertEqual(self.page(category="all")["total"], 5)

    def test_distinct_content_revision_is_retained_and_old_revision_marked_historical(self):
        self.sync(apply=True)
        batch = self.next_batch(duplicate_index=1, changed_title="研究甲模型的新版本")
        self.sync_next(batch, apply=True)
        revisions = [i for i in self.page(category="all")["items"] if i["signalId"] == batch[2]["signalId"]]
        self.assertEqual(len(revisions), 2)
        self.assertEqual({i["contentHash"] for i in revisions}, {self.docs["研究甲模型"]["contentHash"], batch[2]["contentHash"]})
        old = next(i for i in revisions if i["title"] == "研究甲模型")
        self.assertEqual(old["sourceRevisionStatus"], "historical-rss-snapshot-newer-source-available")
        self.assertEqual(self.page(category="all")["total"], 6)

    def test_each_dataset_replays_independently_without_new_import_order_or_snapshots(self):
        first = self.sync(apply=True)
        batch = self.next_batch(duplicate_index=1, category="历史背景待审")
        second = self.sync_next(batch, apply=True)
        before = {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")}
        page_version = self.page(category="all")["topicVersion"]
        one, two = self.sync(replay=True), self.sync_next(batch, replay=True)
        self.assertEqual(one["datasetVersion"], first["datasetVersion"])
        self.assertEqual(two["datasetVersion"], second["datasetVersion"])
        self.assertEqual(one["insertedItems"], 0); self.assertEqual(two["insertedItems"], 0)
        self.assertEqual(page_version, self.page(category="all")["topicVersion"])
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.glob("*.sqlite3")})

    def test_empty_exact_difference_records_empty_dataset_without_hiding_old_topics(self):
        self.sync(apply=True)
        batch = self.next_batch(duplicate_index=0)
        result = self.sync_next(batch, apply=True)
        self.assertEqual(result["itemCount"], 0); self.assertEqual(result["insertedItems"], 0)
        self.assertEqual(result["sourceArticleCount"], 1); self.assertEqual(result["excludedArticleCount"], 1)
        self.assertEqual(self.page(category="all")["total"], 5)
        self.assertEqual(self.page()["datasetCount"], 2)
        self.assertTrue(self.sync_next(batch, replay=True)["replayed"])

    def test_same_run_routing_conflict_stays_rejected_with_multiple_datasets(self):
        self.sync(apply=True)
        batch = self.next_batch()
        self.sync_next(batch, apply=True)
        before = (self.root / topic.DB_NAME).read_bytes()
        altered = copy.deepcopy(self.routing); altered["items"][0]["routingReason"] = "替换旧路由"
        self.write("routing.json", altered)
        with self.assertRaisesRegex(ContractError, "topic_dataset_conflict"): self.sync(apply=True)
        self.assertEqual(before, (self.root / topic.DB_NAME).read_bytes())

    def test_corrupted_sql_identity_cannot_hide_an_older_card_during_deduplication(self):
        self.sync(apply=True)
        batch = self.next_batch()
        second = self.sync_next(batch, apply=True)
        old = self.docs["研究甲模型"]
        with topic.TopicReviewStore(self.root, repo_roots=self.roots, readonly=False) as store:
            with store.transaction():
                store.db.execute("UPDATE topic_items SET signal_id=?,content_hash=? WHERE dataset_id=?", (old["signalId"], old["contentHash"], second["datasetId"]))
        with self.assertRaisesRegex(ContractError, "topic_item_conflict"): self.page(category="all")

    def test_corrupted_old_membership_is_checked_even_when_new_routing_would_hide_it(self):
        first = self.sync(apply=True)
        batch = self.next_batch(duplicate_index=1, category="历史背景待审")
        self.sync_next(batch, apply=True)
        with topic.TopicReviewStore(self.root, repo_roots=self.roots, readonly=False) as store:
            row = store.db.execute("SELECT item_key,item_json FROM topic_items WHERE dataset_id=? AND signal_id=?", (first["datasetId"], batch[2]["signalId"])).fetchone()
            item = json.loads(row[1]); item["routingReason"] = "损坏旧路由"
            with store.transaction():
                store.db.execute("UPDATE topic_items SET item_json=? WHERE dataset_id=? AND item_key=?", (canonical_bytes(item).decode(), first["datasetId"], row[0]))
        with self.assertRaisesRegex(ContractError, "topic_item_conflict"): self.page(category="history")

    def test_explicit_draft_is_rejected_even_if_other_counts_happen_to_match(self):
        altered = copy.deepcopy(self.routing); altered["draft"] = True; altered["applyReady"] = False
        self.write("routing.json", altered)
        with self.assertRaisesRegex(ContractError, "topic_routing_draft"): self.sync(apply=True)


if __name__ == "__main__": unittest.main()
