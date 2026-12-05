"""Synthetic sealed-batch/SQLite end-to-end release tests. No live-run evidence.

The company name exercises the existing 42-company routing contract; every
source, publication and worker report below is an explicitly offline fixture.
"""
from contextlib import redirect_stderr, redirect_stdout
import copy
from datetime import UTC, datetime
import hashlib
from io import StringIO
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.social_review_fixtures import request as decision_request
from tests.social_storage_fixtures import sample
from tools import crawl_articles, enrich_tracking_snapshot, migrate_article_entities
from tools import social_reviewed_publications as public
from tools.article_publication_gate import filter_publishable_articles
from tools.article_observation import apply_incoming_observations, prepare_existing_articles
from tools.snapshot_retention import apply_retention
from tools.source_evidence import enrich_article_sources
from tools.tracking_quality import apply_tracking_quality
from tools.social import reviewed_release_cli as release
from tools.social.batch import seal_batch, write_private
from tools.social.contracts import content_hash, digest, query_id
from tools.social.review import ReviewStore
from tools.social.review_cli import registry_input
from tools.social.signal_store import SignalStore
from tools.social.wechat_html_cli import records as html_records

NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)
COMPANY = "艾利特机器人"
TITLE = COMPANY + "发布仅供离线测试的新型工业机器人样机"
SUMMARY = "离线测试材料：艾利特机器人发布合成样机并说明测试适用范围，相关演示与产品参数仅用于验证审核发布程序，不构成实际公司、真实产品或商业进展的报道。"


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def baseline_fixture():
    """Stable synthetic baseline satisfying the unmodified production gate.

    Do not let future live snapshots age this fixed-date source out of capacity.
    No test sourceStatus or article is written into the repository snapshot.
    """
    rows = []
    for index in range(60):
        rows.append({"id": f"synthetic-base-{index}", "sourceId": f"synthetic-source-{index % 6}",
            "title": f"合成基线企业{index}发布独立测试资料（离线夹具）", "summary": f"第{index}份独立离线测试资料，不是真实机构或事件。",
            "company": f"合成基线企业{index}", "publishedAt": "2026-12-03", "importance": 50,
            "type": ("产品发布", "技术突破", "商业进展", "政策", "财报", "论文")[index % 6],
            "region": "美国" if index % 2 else "中国", "sector": "机器人",
            "source": {"name": f"合成来源{index % 6}", "url": f"https://synthetic{index % 6}.example/article/{index}",
                       "platform": f"合成平台{index % 4}", "level": ("监管文件", "官方披露", "原始材料")[index % 3]}})
    result = {"schemaVersion": 2, "generatedAt": "2026-12-05T09:30:00Z", "articleCount": len(rows), "articles": rows,
              "sourceStatus": [{"id": f"synthetic-source-{i}", "status": "ok", "accepted": 10, "scanned": 10} for i in range(6)]}
    result, _ = apply_retention(result)
    return result


def apply_packet(snapshot, manifest, packet):
    result = copy.deepcopy(snapshot)
    by_id = {r["id"]: r for r in result["articles"] if r["id"] not in packet["removeArticleIds"]}
    by_id.update({r["id"]: r for r in packet["upsertArticles"]})
    result.update(packet["snapshotUpdates"])
    result["articles"] = list(by_id.values())
    result, _ = apply_retention(result)
    return result, {**manifest, "records": [*manifest["records"], *packet["appendPublications"]]}


class SocialReviewedReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.roots = (release.ROOT,)
        for name in ("socket.create_connection", "socket.getaddrinfo", "urllib.request.urlopen"):
            self.enterContext(patch(name, side_effect=AssertionError("offline release test attempted network")))
        self.snapshot = baseline_fixture()
        self.manifest = {"schemaVersion": 1, "kind": "social-reviewed-publications", "records": []}
        self.first, self.first_batch = self.seal(at="2026-12-05T08:00:00Z")
        self.doc, self.batch = self.seal(at="2026-12-05T09:00:00Z")
        self.materialize()
        self.request = self.packet()

    def seal(self, *, at, title=TITLE, platform="xhs", precision="second", native=None):
        jobs, receipts, observations = sample(platform, at=at, keyword="机器人")
        job, receipt, doc = jobs[0], receipts[0], observations[0]
        job["limits"] = {"maxSearchPages": 1, "maxRecords": 1, "maxWallSeconds": 120}
        job["window"] = {"from": None, "to": None, "filterMode": "none"}
        job["queryId"] = query_id(job)
        job["jobId"] = digest({"queryId": job["queryId"], "operation": "search"})
        for row in (receipt, doc):
            row.update({k: job[k] for k in ("queryId", "jobId")})
        doc.update(title=title, titleOrigin="upstream", excerpt=SUMMARY,
                   publishedAt="2026-12-04T09:30:00+08:00" if precision == "second" else None,
                   publishedPrecision=precision, matchedTerms=["机器人"])
        if native:
            doc.update(nativeId=native, signalId=f"{platform}:{doc['contentType']}:{native}",
                       canonicalUrl=f"https://www.xiaohongshu.com/explore/{native}")
        doc["contentHash"] = content_hash(doc)
        relative = "runs/" + doc["runId"] + "/batch"
        bundle = seal_batch(self.root, relative, jobs, receipts, observations, repo_roots=self.roots,
                            created_at=receipt["completedAt"])
        report = {"ok": True, "pipelineComplete": True, "liveExecuted": True, "replayed": False,
            "batchIntegrityChecked": True, "checkpointReconciliationRequired": False,
            "runId": doc["runId"], "manifestHash": bundle.fingerprint, "plannedJobs": 1, "receiptJobs": 1,
            "observations": 1, "jobs": [{"attemptId": doc["attemptId"], "checkpointed": True,
                                        "receiptPresent": True, "status": "ok"}]}
        write_private(self.root, "runs/" + doc["runId"] + "/report.json", encoded(report), self.roots)
        with SignalStore(self.root) as store:
            store.import_batch(bundle)
        return doc, relative

    def materialize(self, decision="accepted"):
        with SignalStore(self.root) as source, ReviewStore(self.root) as review:
            registry = registry_input(self.root, self.roots)
            review.materialize(source, registry)
            self.item = next(v["item"] for v in review.view()["items"] if v["snapshot"]["observation"]["signalId"] == self.doc["signalId"])
            if decision:
                with patch("tools.social.review.stamp", return_value="2026-12-05T09:15:00Z"):
                    review.decide(source, registry, decision_request(self.item, decision), apply=True)

    def proof(self, name, url, *, title=None, published=True):
        body = (f"{title or TITLE}\n合成媒体\n2026-12-04 09:30\n"
                f"2026年12月4日，{COMPANY}发布合成测试样机。{SUMMARY}\n"
                "此保存文本仅为离线回归夹具，并非实际站点的请求结果或公开原文。")
        relative = f"review-evidence/{name}.txt"
        write_private(self.root, relative, body.encode(), self.roots)
        result = {"path": relative, "sha256": hashlib.sha256(body.encode()).hexdigest(), "url": url,
                  "kind": "original_page_text",
                  "checkedAt": "2026-12-05T09:40:00Z", "companyText": COMPANY,
                  "eventDateText": "2026年12月4日", "eventText": f"{COMPANY}发布合成测试样机"}
        if published:
            result.update(title=title or TITLE, publisher="合成媒体", publishedText="2026-12-04 09:30",
                          publicationField="synthetic fixture publication header; no network response")
        return result

    def packet(self):
        return {"schemaVersion": 1, "kind": "social_publication_review",
            "candidateKey": self.item["candidateKey"], "candidateFingerprint": self.item["candidateFingerprint"],
            "batch": self.batch, "firstSeenBatch": self.first_batch, "company": COMPANY,
            "sourceEvidence": self.proof("source-" + self.doc["attemptId"], self.doc["canonicalUrl"], title=self.doc["title"]),
            "targetEvidence": None, "representativeArticleId": None, "eventDate": "2026-12-04",
            "relationship": "originality_unresolved", "summary": SUMMARY, "type": "产品发布",
            "region": "中国", "sector": "机器人", "reviewMethod": "project_authorized_assistant",
            "reviewedBy": "synthetic-test-reviewer", "reviewedAt": "2026-12-05T10:00:00Z"}

    def export(self, request=None, *, expected=None):
        raw = encoded(self.snapshot)
        with SignalStore(self.root, readonly=True) as source, ReviewStore(self.root, readonly=True) as review:
            return release.prepare_release(source, review, request or self.request, raw, encoded(self.manifest),
                                           expected or hashlib.sha256(raw).hexdigest(), now=NOW)

    def assertCode(self, code, request=None, **kwargs):
        with self.assertRaises(public.ReleaseError) as caught:
            self.export(request, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_sealed_offline_fixture_survives_ordinary_postprocessing_and_exact_42_track(self):
        before = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        packet = self.export()
        record = packet["appendPublications"][0]
        self.assertEqual(record["collection"]["method"], "bounded_worker")
        self.assertFalse(packet["collectionCountsChanged"])
        self.assertFalse(packet["productionChanged"])
        proposed, manifest = apply_packet(self.snapshot, self.manifest, packet)
        with patch.object(public, "load_manifest", return_value=public.validate_manifest(manifest)):
            rows = prepare_existing_articles(proposed["articles"], proposed["generatedAt"])
            rows = enrich_article_sources(rows)
            rows = crawl_articles.repair_media_company_attribution(rows)
            rows, _ = apply_tracking_quality(rows, crawl_articles.load_config())
            rows, _ = filter_publishable_articles(rows)
            payload = {**proposed, "articles": rows, "articleCount": len(rows)}
            tracking = json.loads(enrich_tracking_snapshot.TRACKING_PATH.read_bytes())
            payload, _ = migrate_article_entities.migrate(payload, tracking,
                company_route_slugs=migrate_article_entities.load_company_route_slugs(), remove_invalid_dates=True)
            payload = enrich_tracking_snapshot.enrich(payload, tracking)
            payload, _ = apply_retention(payload)
        article = next(r for r in payload["articles"] if r["id"] == record["article"]["id"])
        self.assertEqual(article["company"], COMPANY)
        self.assertIn("robotics", article["trackSlugs"])
        self.assertIn("track-jq5v2n", article["trackSlugs"])
        self.assertEqual((article["source"]["evidenceGrade"], article["sourceRole"]), ("D", "discovery"))
        self.assertFalse(article.get("curated", False))
        self.assertEqual(public.moment(article["firstSeenAt"]), public.moment("2026-12-05T08:00:00Z"))
        self.assertEqual(article["publishedAt"], "2026-12-04")
        self.assertNotEqual(article["firstSeenAt"], record["review"]["reviewedAt"])
        self.assertTrue(crawl_articles.evaluate_quality(payload["articles"], payload["sourceStatus"],
            crawl_articles.load_config()["qualityGate"])["passed"])
        self.assertEqual(before, {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertNotIn(str(self.root), json.dumps(packet))
        self.assertNotIn("review-evidence/", json.dumps(packet))

    def test_accepted_lead_without_publication_event_is_held(self):
        request = {**self.request, "type": "公司动态"}
        self.assertCode("social_release_publication_or_quality_held", request)
        self.assertCode("social_release_publication_or_quality_held", {**self.request, "summary": "仅供测试：优惠购买。"})

    def test_stale_baseline_and_unproven_first_seen_fail_closed(self):
        self.assertCode("social_release_stale_baseline", expected="0" * 64)
        self.assertCode("social_release_batch_not_imported", {**self.request, "firstSeenBatch": self.batch})
        with SignalStore(self.root) as store:
            store.db.execute("UPDATE signals SET first_seen='2026-01-01T00:00:00Z'")
        self.assertCode("social_release_first_seen_evidence")

    def test_release_is_idempotent_after_controlled_patch_and_never_resurrects_expired_rows(self):
        self.snapshot, self.manifest = apply_packet(self.snapshot, self.manifest, self.export())
        replay = self.export()
        self.assertFalse(replay["changed"])
        self.assertEqual(replay["upsertArticles"], [])
        row_id = self.manifest["records"][0]["article"]["id"]
        self.snapshot["articles"] = [r for r in self.snapshot["articles"] if r["id"] != row_id]
        self.snapshot["articleCount"] = len(self.snapshot["articles"])
        self.assertCode("social_release_existing_article_changed_or_expired")

    def test_original_company_date_and_private_payload_are_checked(self):
        for field, value, code in (("url", "https://example.com/not-the-source", "social_release_original_url"),
                                   ("sha256", "f" * 64, "social_release_original_evidence_hash"),
                                   ("companyText", "脑虎科技", "social_release_company_evidence"),
                                   ("publishedText", "2026年12月4日", "social_release_publication_field")):
            request = copy.deepcopy(self.request)
            request["sourceEvidence"][field] = value
            self.assertCode(code, request)
        self.assertCode("social_release_original_date", {**self.request, "eventDate": "2026-12-03"})
        self.assertCode("social_release_public_text", {**self.request, "summary": "/Users/private/credentials"})

    def test_missing_pin_and_changed_content_cannot_use_old_acceptance(self):
        with SignalStore(self.root) as source:
            source.db.execute("DELETE FROM evidence_pins")
        self.assertCode("social_release_evidence_pin")
        self.materialize()
        self.seal(at="2026-12-05T10:00:00Z", title=TITLE + "更新")
        self.assertCode("social_release_evidence_changed")

    def test_pending_or_rejected_revision_cannot_prepare_publication(self):
        with ReviewStore(self.root) as review:
            review.db.execute("UPDATE decisions SET decision='rejected'")
        self.assertCode("social_release_accepted_revision_required")
        with ReviewStore(self.root) as review:
            review.db.execute("DELETE FROM decisions")
        self.assertCode("social_release_accepted_revision_required")

    def test_worker_report_cannot_be_replay_or_uncheckpointed(self):
        path = self.root / "runs" / self.doc["runId"] / "report.json"
        original = json.loads(path.read_bytes())
        for field in ("liveExecuted", "pipelineComplete", "batchIntegrityChecked"):
            report = {**original, field: False}
            path.write_bytes(encoded(report))
            self.assertCode("social_release_live_bounded_receipt_required")
        path.write_bytes(encoded({**original, "replayed": True}))
        self.assertCode("social_release_live_bounded_receipt_required")
        report = copy.deepcopy(original)
        report["jobs"][0]["checkpointed"] = False
        path.write_bytes(encoded(report))
        self.assertCode("social_release_checkpoint_required")

    def test_precise_manifest_guard_rejects_wrong_url_company_time_and_unsupported_grade(self):
        packet = self.export()
        _, manifest = apply_packet(self.snapshot, self.manifest, packet)
        article = next(r for r in packet["upsertArticles"] if r["id"] == packet["appendPublications"][0]["article"]["id"])
        self.assertIsNotNone(public.verified_publication(article, manifest))
        self.assertIsNone(public.verified_publication({**article, "source": "malformed"}, manifest))
        tracks = enrich_tracking_snapshot.enabled_tracks(json.loads(enrich_tracking_snapshot.TRACKING_PATH.read_bytes()))
        for field in ("url", "company", "firstSeenAt", "grade"):
            altered = copy.deepcopy(article)
            if field == "url": altered["source"]["url"] = "https://example.com/evil"
            if field == "company": altered["company"] = "脑虎科技"
            if field == "firstSeenAt": altered["firstSeenAt"] = "2026-12-01T00:00:00Z"
            if field == "grade": altered["source"]["evidenceGrade"] = "B"
            self.assertIsNone(public.verified_publication(altered, manifest))
            if field != "company":
                altered["trackSlugs"] = ["track-jq5v2n"]
                enrich_tracking_snapshot.assign_track_slugs([altered], tracks, social_manifest=manifest)
                self.assertNotIn("track-jq5v2n", altered["trackSlugs"])

    def test_same_event_appends_source_without_new_event_or_first_seen_rewrite(self):
        self.snapshot, self.manifest = apply_packet(self.snapshot, self.manifest, self.export())
        target = next(r for r in self.snapshot["articles"] if r["id"] == self.manifest["records"][0]["article"]["id"])
        first_seen = target["firstSeenAt"]
        self.doc, self.batch = self.seal(at="2026-12-05T09:10:00Z", native="000000000000000000000002")
        self.first_batch = self.batch
        self.materialize()
        self.request = self.packet()
        self.request.update(relationship="same_event_restatement", representativeArticleId=target["id"],
            targetEvidence=self.proof("target", target["source"]["url"], published=False))
        packet = self.export()
        result, manifest = apply_packet(self.snapshot, self.manifest, packet)
        self.assertEqual(len(result["articles"]), len(self.snapshot["articles"]))
        updated = next(r for r in result["articles"] if r["id"] == target["id"])
        self.assertEqual(updated["firstSeenAt"], first_seen)
        self.assertEqual(updated["relatedSources"][-1]["url"], self.doc["canonicalUrl"])
        self.assertEqual(manifest["records"][-1]["event"]["relationship"], "same_event_restatement")
        self.assertEqual(public.moment(manifest["records"][-1]["firstSeenAt"]), public.moment("2026-12-05T09:10:00Z"))
        self.assertCode("social_release_original_date", {**self.request, "eventDate": "2026-12-03"})
        other_event = copy.deepcopy(self.request)
        other_event["targetEvidence"]["eventText"] = SUMMARY[:30]
        self.assertCode("social_release_same_event_shared_fact_required", other_event)
        with patch.object(public, "load_manifest", return_value=manifest):
            refreshed = crawl_articles.replace_source_batches(result["articles"], [], [])
            refreshed, _ = apply_tracking_quality(refreshed, crawl_articles.load_config())
            refreshed, _ = filter_publishable_articles(refreshed)
        preserved = next(r for r in refreshed if r["id"] == target["id"])
        self.assertEqual(preserved["firstSeenAt"], first_seen)
        self.assertTrue(any(s["url"] == self.doc["canonicalUrl"] for s in preserved["relatedSources"]))

    def test_undated_candidate_stays_held(self):
        self.doc, self.batch = self.seal(at="2026-12-05T09:05:00Z", precision="unknown", native="000000000000000000000003")
        self.first_batch = self.batch
        self.materialize()
        self.request = self.packet()
        self.assertCode("social_release_complete_date_required")

    def test_real_source_batch_replacement_restores_only_unchanged_representative_links(self):
        from tools.crawl_official_companies import replace_official_source_batches
        from tools.source_evidence import enrich_source_evidence
        target = copy.deepcopy(self.export()["upsertArticles"][0])
        target.update(id="synthetic-official-elite", sourceId="official-synthetic-elite", sourceRole="primary")
        target["source"] = enrich_source_evidence({"name": "合成官方", "url": "https://synthetic.example/elite/notice",
            "platform": "公司官网", "level": "官方披露"}, source_id=target["sourceId"], explicit_role="primary")
        self.snapshot["articles"].append(target)
        self.snapshot["articleCount"] += 1
        self.request.update(relationship="same_event_restatement", representativeArticleId=target["id"],
                            targetEvidence=self.proof("official-target", target["source"]["url"], published=False))
        result, manifest = apply_packet(self.snapshot, self.manifest, self.export())
        tracks = enrich_tracking_snapshot.enabled_tracks(json.loads(enrich_tracking_snapshot.TRACKING_PATH.read_bytes()))
        fresh = apply_incoming_observations(result["articles"], [target], "2026-12-06T08:00:00Z")
        statuses = [{"id": target["sourceId"], "status": "ok", "accepted": 1}]
        for replace in (crawl_articles.replace_source_batches, replace_official_source_batches):
            replaced = replace(result["articles"], copy.deepcopy(fresh), statuses)
            incoming = next(r for r in replaced if r["id"] == target["id"])
            self.assertNotIn("relatedSources", incoming)
            enrich_tracking_snapshot.assign_track_slugs(replaced, tracks, social_manifest=manifest)
            self.assertEqual(incoming["relatedSources"][0]["url"], self.doc["canonicalUrl"])
            self.assertEqual(public.moment(incoming["firstSeenAt"]), public.moment(target["firstSeenAt"]))
            self.assertEqual(incoming["source"], target["source"])
            self.assertEqual(len(replaced), len(result["articles"]))
            for field in ("id", "summary", "company", "publishedAt"):
                changed = copy.deepcopy(incoming)
                changed.pop("relatedSources")
                changed[field] += "-changed"
                public.restore_reviewed_links(changed, manifest)
                self.assertNotIn("relatedSources", changed)
        empty = replace_official_source_batches(result["articles"], [],
            [{"id": target["sourceId"], "status": "empty", "accepted": 0, "failed": 0}])
        enrich_tracking_snapshot.assign_track_slugs(empty, tracks, social_manifest=manifest)
        self.assertFalse(any(r["id"] == target["id"] for r in empty))

    def test_operator_html_keeps_manual_collection_and_day_precision(self):
        body = ("<!doctype html><meta property='og:title' content='" + TITLE + "'>"
                "<meta property='article:published_time' content='2026-12-04'>"
                "<h1 id='activity-name'>" + TITLE + "</h1><a id='js_name'>合成媒体</a>"
                "<div id='js_content'><p>" + SUMMARY + "</p></div>")
        values = html_records("https://mp.weixin.qq.com/s/synthetic-release-only", "机器人", body,
                              "b" * 64, "a" * 40, datetime(2026, 12, 5, 9, tzinfo=UTC))
        self.doc = values[2][0]
        self.batch = self.first_batch = "operator-html/" + "b" * 64
        bundle = seal_batch(self.root, self.batch, *values, repo_roots=self.roots, created_at="2026-12-05T09:00:00Z")
        with SignalStore(self.root) as source:
            source.import_batch(bundle)
        self.materialize()
        self.request = self.packet()
        packet = self.export()
        record = packet["appendPublications"][0]
        self.assertEqual(record["collection"]["method"], "operator_html")
        self.assertEqual(record["source"]["publishedPrecision"], "day")
        self.assertEqual(record["source"]["publishedAt"], "2026-12-04")
        self.assertEqual(record["review"]["method"], "project_authorized_assistant")

    def test_civil_day_envelope_does_not_invent_timezone_and_seconds_compare_instants(self):
        record = self.export()["appendPublications"][0]
        record["source"].update(publishedAt="2026-12-05", publishedPrecision="day", publishedAtRaw="2026-12-05")
        record["article"]["publishedAt"] = record["event"]["date"] = "2026-12-05"
        record["firstSeenAt"] = record["collection"]["observedAt"] = "2026-12-04T16:05:00Z"
        record["review"].update(sourceCheckedAt="2026-12-04T16:10:00Z", reviewedAt="2026-12-04T16:20:00Z")
        self.assertIs(public.validate_record(record), record)
        self.assertEqual(record["source"]["publishedAt"], "2026-12-05")
        record["source"].update(publishedAt="2026-12-05T00:09:00+08:00", publishedPrecision="second", publishedAtRaw="2026-12-05 00:09")
        self.assertIs(public.validate_record(record), record)
        record["source"]["publishedAt"] = "2026-12-05T00:11:00+08:00"
        record["source"]["publishedAtRaw"] = "2026-12-05 00:11"
        with self.assertRaisesRegex(public.ReleaseError, "social_release_future_publication"):
            public.validate_record(record)

    def test_original_publication_clock_cannot_disagree_or_supply_unseen_seconds(self):
        record = self.export()["appendPublications"][0]
        for raw in ("2026-12-04", "2026-12-04 17:30", "2026-12-04 09:30:01", "2026-12-04 09:30:00Z"):
            changed = copy.deepcopy(record)
            changed["source"]["publishedAtRaw"] = raw
            with self.assertRaisesRegex(public.ReleaseError, "social_release_publication_field"):
                public.validate_record(changed)
        for raw in ("2026-12-04 09:30", "2026年12月4日 09:30:00", "2026-12-04T01:30:00Z"):
            changed = copy.deepcopy(record)
            changed["source"]["publishedAtRaw"] = raw
            self.assertIs(public.validate_record(changed), changed)

    def test_normalized_observation_is_not_an_original_page_capture(self):
        request = copy.deepcopy(self.request)
        raw = encoded(self.doc)
        path = self.root / request["sourceEvidence"]["path"]
        path.write_bytes(raw)
        request["sourceEvidence"]["sha256"] = hashlib.sha256(raw).hexdigest()
        self.assertCode("social_release_normalized_copy_is_not_original", request)

    def test_public_apply_recomputes_bundle_and_invalidates_old_run_and_display(self):
        from tools.apply_social_reviewed_release import prepare_bundle, stage_bundle, ARTICLE_PATH, MANIFEST_PATH, SUMMARY_PATH
        packet = self.export()
        temp = TemporaryDirectory(); self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for name in (ARTICLE_PATH, MANIFEST_PATH, SUMMARY_PATH, "config/user_tracking.json", "config/company_registry.json"):
            path = root / name; path.parent.mkdir(parents=True, exist_ok=True)
            raw = encoded(self.snapshot) if name == ARTICLE_PATH else encoded(self.manifest) if name == MANIFEST_PATH else (release.ROOT / name).read_bytes()
            path.write_bytes(raw)
        before, after, report = prepare_bundle(root, packet)
        self.assertEqual(report["addedArticleCount"], 1)
        summary = json.loads(after[SUMMARY_PATH])
        self.assertTrue(all(row["currentRun"] is None for row in summary["companies"]))
        self.assertIsNone(summary["displayObservedAt"])
        self.assertTrue(all((root / name).read_bytes() == raw for name, raw in before.items()))
        tampered = copy.deepcopy(packet)
        tampered["snapshotUpdates"]["sourceStatus"] = []
        with self.assertRaisesRegex(public.ReleaseError, "social_apply_patch_not_reproducible"):
            prepare_bundle(root, tampered)
        tampered = copy.deepcopy(packet)
        tampered["upsertArticles"][0]["source"]["rawText"] = "unapproved original body"
        with self.assertRaisesRegex(public.ReleaseError, "social_apply_source_fields"):
            prepare_bundle(root, tampered)
        stage_bundle(root, before, after, guard=lambda: None)
        self.assertTrue(all((root / name).read_bytes() == raw for name, raw in after.items()))
        with self.assertRaisesRegex(public.ReleaseError, "social_apply_stale_baseline"):
            prepare_bundle(root, packet)

    def test_staged_file_failure_restores_all_preexisting_bytes(self):
        from tools.apply_social_reviewed_release import stage_bundle
        temp = TemporaryDirectory(); self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        before, after = {"one.json": b"old-one", "two.json": b"old-two"}, {"one.json": b"new-one", "two.json": b"new-two"}
        for path, raw in before.items(): (root / path).write_bytes(raw)
        original_replace, calls = os.replace, []
        def fail_second(source, target):
            calls.append(str(target))
            if len(calls) == 2: raise OSError("synthetic write interruption")
            return original_replace(source, target)
        with patch("tools.apply_social_reviewed_release.os.replace", side_effect=fail_second):
            with self.assertRaises(OSError): stage_bundle(root, before, after, guard=lambda: None)
        self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()}, before)

    def test_baseline_title_copies_are_preserved_by_a_single_review_release(self):
        duplicate = copy.deepcopy(self.snapshot["articles"][0])
        duplicate["id"] += "-other-publisher"
        duplicate["sourceId"] = "synthetic-other-publisher"
        duplicate["source"]["url"] = "https://other-synthetic.example/story"
        self.snapshot["articles"].append(duplicate)
        self.snapshot["articleCount"] += 1
        packet = self.export()
        self.assertEqual(packet["removeArticleIds"], [])
        result, _ = apply_packet(self.snapshot, self.manifest, packet)
        self.assertEqual(result["articleCount"], self.snapshot["articleCount"] + 1)

    def test_native_epoch_publication_is_bound_to_the_real_field_instant(self):
        request = copy.deepcopy(self.request)
        proof = request["sourceEvidence"]
        raw = (self.root / proof["path"]).read_text()
        epoch = str(int(public.moment(self.doc["publishedAt"]).timestamp() * 1000))
        raw = raw.replace(proof["publishedText"], epoch)
        (self.root / proof["path"]).write_text(raw)
        proof.update(kind="native_response_text", publishedText=epoch,
                     publicationField="synthetic native create_time milliseconds; offline fixture",
                     sha256=hashlib.sha256(raw.encode()).hexdigest())
        self.assertEqual(self.export(request)["appendPublications"][0]["source"]["publishedAtRaw"], epoch)
        shifted = raw.replace(epoch, str(int(epoch) + 1000))
        (self.root / proof["path"]).write_text(shifted)
        proof.update(publishedText=str(int(epoch) + 1000), sha256=hashlib.sha256(shifted.encode()).hexdigest())
        self.assertCode("social_release_native_publication_instant", request)

    def test_private_cli_is_readonly_and_emits_only_a_public_packet(self):
        preview = self.root / "public-baseline.json"
        baseline = encoded(self.snapshot); preview.write_bytes(baseline)
        manifest_path = self.root / "public-manifest.json"; manifest_path.write_bytes(encoded(self.manifest))
        write_private(self.root, "publication-review.json", encoded(self.request), self.roots)
        before = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        out, err = StringIO(), StringIO()
        with patch.object(release, "ARTICLES", preview), patch.object(release, "MANIFEST", manifest_path), \
             patch("tools.social.reviewed_release_cli.datetime") as clock, redirect_stdout(out), redirect_stderr(err):
            clock.now.return_value = NOW
            status = release.main(["--state-dir", str(self.root), "--request", "publication-review.json",
                                   "--expected-articles-sha256", hashlib.sha256(baseline).hexdigest()])
        self.assertEqual(status, 0, err.getvalue())
        self.assertEqual(json.loads(out.getvalue())["kind"], "social-reviewed-release-patch")
        self.assertNotIn("review-evidence/", out.getvalue())
        self.assertNotIn("candidateFingerprint", out.getvalue())
        self.assertEqual(before, {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_isolated_apply_guard_rejects_main_dirty_and_changed_head(self):
        from tools.apply_social_reviewed_release import worktree_guard
        temp = TemporaryDirectory(); self.addCleanup(temp.cleanup)
        root = Path(temp.name); repo, checkout = root / "repo", root / "release"
        repo.mkdir()
        def git(cwd, *args):
            return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
        git(repo, "init", "-b", "main")
        git(repo, "config", "user.name", "Synthetic tests")
        git(repo, "config", "user.email", "synthetic@example.invalid")
        (repo / "tracked.txt").write_text("baseline")
        git(repo, "add", "tracked.txt"); git(repo, "commit", "-m", "synthetic baseline")
        head = git(repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(public.ReleaseError, "social_apply_isolated_worktree_required"):
            worktree_guard(repo, head)
        git(repo, "worktree", "add", "-b", "review/social-test", str(checkout), head)
        worktree_guard(checkout, head)
        with self.assertRaisesRegex(public.ReleaseError, "social_apply_head_changed"):
            worktree_guard(checkout, "0" * 40)
        (checkout / "tracked.txt").write_text("changed")
        with self.assertRaisesRegex(public.ReleaseError, "social_apply_clean_worktree_required"):
            worktree_guard(checkout, head)
        git(checkout, "restore", "tracked.txt")
        git(repo, "checkout", "--detach")
        git(checkout, "checkout", "main")
        with self.assertRaisesRegex(public.ReleaseError, "social_apply_release_branch_required"):
            worktree_guard(checkout, head)


if __name__ == "__main__":
    unittest.main()
