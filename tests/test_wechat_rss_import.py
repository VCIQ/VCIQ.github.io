"""Private RSS ingestion regressions using temporary SQLite and no network."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import socket
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from tools.social import wechat_rss_import as rss
from tools.social.batch import build_batch, seal_batch
from tools.social.contracts import ContractError, content_hash, digest, query_id, validate
from tools.social.guard import GuardError, protected_snapshot
from tools.social.lead_builder import company_index
from tools.social.review import ReviewStore
from tools.social.shadow_state import run_lock
from tools.social.signal_store import SignalStore

COMMIT = "a" * 40
FEED = "https://wechat2rss.xlab.app/feed/" + "a" * 40 + ".xml"
LONG = "https://mp.weixin.qq.com/s?__biz=MzExample%3D%3D&mid=12345&idx=1&sn=public-share-signature"
COMPANIES = {"companies": [{"slug": "example-tech", "name": "示例科技", "aliases": []}]}
REGISTRY = company_index(COMPANIES)


def candidate(url=LONG, title="示例科技正式发布新模型", cid="one", **changes):
    return {
        "id": cid, "url": url, "title": title, "publishedAt": "2026-12-04T08:00:00+00:00",
        "linkStructure": rss.classify_wechat_article_url(url),
        "holdReasons": [], "originalVerified": False, "factVerified": False, **changes,
    }


def source(rows=None, sid="wechat-rss-example", observed="2026-12-06T03:00:00+00:00", **changes):
    return {
        "type": "source", "sourceId": sid, "configuredName": "示例公众号",
        "feedUrl": FEED, "productionEnabled": False, "observedAt": observed,
        "status": "parsed", "transport": {"status": "ok", "httpStatus": 200},
        "feed": {"identityStatus": "name-matched", "candidates": rows or [candidate()]}, **changes,
    }


def evidence(rows=None):
    return {"schemaVersion": 1, "initial": [source(rows)]}


def project(document, registry=REGISTRY, **kwargs):
    raw = json.dumps(document, ensure_ascii=False).encode()
    return rss.build_projection(
        document, registry, evidence_sha256=hashlib.sha256(raw).hexdigest(),
        input_ref="evidence/input.json", vciq_commit=COMMIT, **kwargs,
    )


def stronger_original(observed="2026-12-06T04:00:00+00:00"):
    plan = project(evidence())
    job = copy.deepcopy(plan["jobs"][0])
    receipt = copy.deepcopy(plan["receipts"][0])
    observation = copy.deepcopy(plan["observations"][0])
    job.update(provider="public-wechat-index", operation="search", runId=str(uuid4()), attemptId=str(uuid4()))
    job["queryId"] = query_id(job)
    job["jobId"] = digest({"queryId": job["queryId"], "operation": job["operation"]})
    receipt.update({key: job[key] for key in ("provider", "runId", "attemptId", "jobId", "queryId")})
    receipt.update(startedAt=observed, completedAt=observed, completeness="exhausted", stopReason="exhausted",
                   pageReceipts=[{"pageIndex": 1, "schemaValid": True, "contentItems": 1,
                                  "processed": True, "hasMore": False}])
    receipt["counts"]["searchItems"] = 1
    observation.update({key: job[key] for key in ("runId", "attemptId", "jobId", "queryId")})
    observation.update(accessStatus="verified_public", textScope="article_excerpt", observedAt=observed,
                       excerpt="独立原文核验得到的更完整正文。")
    observation["contentHash"] = content_hash(observation)
    return build_batch([job], [receipt], [observation], created_at=observed), observation


class ProjectionTests(unittest.TestCase):
    def test_full_raw_link_is_referenced_not_copied_into_sanitized_batch(self):
        doc = evidence()
        before = copy.deepcopy(doc)
        plan = project(doc)
        observation = plan["observations"][0]
        row = plan["projection"]["rows"][0]
        self.assertEqual(doc, before)
        self.assertEqual(observation["accessStatus"], "unverified")
        self.assertEqual(observation["evidence"], {"grade": "D", "role": "discovery", "verification": "unverified"})
        self.assertNotIn("sn=", observation["canonicalUrl"])
        self.assertNotIn("sn=", json.dumps(plan["projection"]))
        self.assertEqual(row["originalUrlSha256"], hashlib.sha256(LONG.encode()).hexdigest())
        self.assertTrue(row["rawOriginalPreservedInInput"])
        self.assertFalse(row["originalVerified"])
        self.assertFalse(row["factVerified"])
        self.assertEqual(plan["jobs"][0]["provider"], "wechat-rss")
        self.assertEqual(plan["jobs"][0]["operation"], "import-rss")
        self.assertEqual(plan["receipts"][0]["counts"]["searchItems"], 0)
        self.assertEqual(plan["receipts"][0]["pageReceipts"], [])

    def test_http_rd_only_creates_unverified_https_candidate(self):
        original = LONG.replace("https:", "http:") + "#rd"
        plan = project(evidence([candidate(original)]))
        row, observation = plan["projection"]["rows"][0], plan["observations"][0]
        self.assertTrue(row["originalURL"].startswith("http://"))
        self.assertTrue(row["originalURL"].endswith("#rd"))
        self.assertTrue(row["httpsVerificationCandidate"].startswith("https://"))
        self.assertFalse(row["httpsVerificationCandidate"].endswith("#rd"))
        self.assertEqual(row["linkStatus"], "unverified")
        self.assertEqual(observation["accessStatus"], "unverified")
        self.assertIn("normalized-original-awaiting-verification", row["holdReasons"])
        self.assertFalse(row["originalVerified"])

    def test_temporary_link_does_not_become_a_durable_original(self):
        url = "https://mp.weixin.qq.com/s?signature=expired&timestamp=123"
        plan = project(evidence([candidate(url)]))
        row = plan["projection"]["rows"][0]
        self.assertEqual(row["linkStatus"], "temporary")
        self.assertIsNone(row["httpsVerificationCandidate"])
        self.assertIsNone(plan["observations"][0]["canonicalUrl"])
        self.assertTrue(plan["observations"][0]["nativeId"].startswith("rss-unresolved-"))
        self.assertNotIn("signature=", json.dumps(plan["projection"]))

    def test_same_article_with_tracking_variants_is_one_observation(self):
        rows = [candidate(LONG + "&from=a", cid="a"), candidate(LONG + "&from=b", cid="b")]
        plan = project(evidence(rows))
        self.assertEqual(len(plan["observations"]), 1)
        self.assertEqual(len(plan["projection"]["rows"]), 2)
        self.assertEqual(plan["receipts"][0]["counts"]["duplicateRows"], 1)

    def test_duplicate_identity_parameters_are_not_treated_as_known_identity(self):
        plan = project(evidence([candidate(LONG + "&mid=777", cid="a")]))
        self.assertIsNone(plan["observations"][0]["canonicalUrl"])
        self.assertEqual(plan["projection"]["rows"][0]["linkStatus"], "unverified")

    def test_future_date_preserved_as_evidence_but_not_asserted_as_publication(self):
        future = "2027-01-01T00:00:00+00:00"
        plan = project(evidence([candidate(publishedAt=future)]))
        self.assertIsNone(plan["observations"][0]["publishedAt"])
        self.assertEqual(plan["observations"][0]["publishedPrecision"], "unknown")
        self.assertEqual(plan["projection"]["rows"][0]["publishedAt"], future)
        self.assertIn("future-date", plan["projection"]["rows"][0]["holdReasons"])

    def test_bounded_followup_selects_latest_observation_per_source(self):
        old = source(status="timeout", transport={"status": "timeout"})
        new = source(observed="2026-12-06T04:00:00+00:00")
        doc = {"schemaVersion": 1, "initial": [old], "boundedFollowup": [new]}
        plan = project(doc)
        self.assertEqual(len(plan["observations"]), 1)
        self.assertEqual(plan["observations"][0]["observedAt"], new["observedAt"])
        doc["boundedFollowup"].append(source(observed="2026-12-05T04:00:00+00:00"))
        newer = project(doc)["observations"][0]
        self.assertEqual(newer["observedAt"], plan["observations"][0]["observedAt"])
        self.assertEqual(newer["contentHash"], plan["observations"][0]["contentHash"])

    def test_fake_search_page_and_verified_access_are_rejected_by_contracts(self):
        plan = project(evidence())
        receipt = copy.deepcopy(plan["receipts"][0])
        receipt["counts"]["searchItems"] = 1
        receipt["pageReceipts"] = [{"pageIndex": 1, "schemaValid": True, "contentItems": 1,
                                   "processed": True, "hasMore": False}]
        with self.assertRaises(ContractError):
            validate(receipt, expected_kind="query_receipt")
        forged = copy.deepcopy(plan["observations"])
        forged[0]["accessStatus"] = "verified_public"
        with self.assertRaisesRegex(ContractError, "wechat_rss_access_status"):
            build_batch(plan["jobs"], plan["receipts"], forged, created_at=plan["createdAt"])

    def test_true_verified_flag_is_rejected_not_silently_downgraded(self):
        for key in ("originalVerified", "factVerified"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ContractError, "rss_candidate_verification_forbidden"):
                    project(evidence([candidate(**{key: True})]))

    def test_short_aliases_do_not_match_inside_other_names(self):
        registry = company_index({"companies": [
            {"slug": "max", "name": "MAX", "aliases": []},
            {"slug": "ps", "name": "PS", "aliases": []},
            {"slug": "ram", "name": "RAM", "aliases": []},
        ]})
        plan = project(evidence([candidate(title="MiniMax发布DeepSeek与NeurIPS对比，CRAM新技术")]), registry)
        self.assertEqual(plan["summary"]["reviewCandidatesFromImportedTitles"], 0)

    def test_comparison_title_does_not_confirm_company_subject(self):
        registry = company_index({"companies": [{"slug": "deepseek", "name": "DeepSeek", "aliases": []}]})
        plan = project(evidence([candidate(title="新模型有美版DeepSeek那味儿了")]), registry)
        proposal = rss.build_leads(plan["observations"][0], registry)[0]
        self.assertIsNone(proposal["item"]["subject"]["companyId"])
        self.assertEqual(proposal["item"]["subject"]["resolution"], "unresolved")
        self.assertFalse(proposal["snapshot"]["factVerified"])

    def test_exact_evidence_projection_is_deterministic(self):
        first, second = project(evidence()), project(evidence())
        self.assertEqual(first["runId"], second["runId"])
        self.assertEqual(first["bundle"].fingerprint, second["bundle"].fingerprint)


class PrivateImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name).resolve()
        self.repo, self.state = base / "repo", base / "state"
        self.repo.mkdir(mode=0o700)
        self.state.mkdir(mode=0o700)
        (self.repo / "config").mkdir()
        (self.repo / "config" / "production.json").write_text('{"enabled":false}', encoding="utf-8")
        self.write("shadow.stop", {"stop": True})
        self.write("evidence/input.json", evidence())
        self.runtime = {
            "schemaVersion": 1, "kind": "runtime_config", "enabled": False, "mode": "shadow",
            "publish": False, "platforms": {p: {"enabled": False} for p in ("wechat", "xhs", "wb", "bili", "zhihu")},
            "stateDir": str(self.state), "mediacrawlerDir": None, "profileRoot": str(self.state / "profiles"),
            "interactiveAuthAllowed": False,
        }
        self.write("runtime.json", self.runtime)
        self.write("companies.json", COMPANIES)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, relative, value):
        target = self.state / relative
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        target.write_bytes(json.dumps(value, ensure_ascii=False).encode())
        target.chmod(0o600)
        return target

    def run_import(self, apply=False):
        return rss.import_private_evidence(self.state, "evidence/input.json", REGISTRY,
                                           vciq_commit=COMMIT, apply=apply, repo_roots=(self.repo,))

    def test_preview_does_not_create_database_projection_or_lock(self):
        before = {str(p.relative_to(self.state)) for p in self.state.rglob("*")}
        result = self.run_import()
        after = {str(p.relative_to(self.state)) for p in self.state.rglob("*")}
        self.assertEqual(before, after)
        self.assertFalse(result["writesPerformed"])
        self.assertEqual(result["inputCandidates"], 1)

    def test_replay_before_apply_rejects_without_creating_content_or_projection(self):
        before_input = (self.state / "evidence/input.json").read_bytes()
        before_stop = (self.state / "shadow.stop").read_bytes()
        before_production = protected_snapshot(self.repo)
        with patch.object(rss, "_current_plan", side_effect=AssertionError("replay cannot create a fresh plan")):
            for apply in (False, True):
                with self.subTest(apply=apply):
                    with self.assertRaisesRegex(ContractError, "rss_replay_requires_existing_plan"):
                        rss.import_private_evidence(self.state, "evidence/input.json", REGISTRY,
                            vciq_commit=COMMIT, apply=apply, require_existing=True,
                            repo_roots=(self.repo,))
        for name in ("rss-imports", "signals.sqlite3", "reviews.sqlite3"):
            self.assertFalse((self.state / name).exists(), name)
        self.assertEqual((self.state / "evidence/input.json").read_bytes(), before_input)
        self.assertEqual((self.state / "shadow.stop").read_bytes(), before_stop)
        self.assertEqual(protected_snapshot(self.repo), before_production)

    def test_cli_replay_before_apply_is_rejected_then_apply_and_replay_succeed(self):
        argv = ["--state-dir", str(self.state), "--runtime-config", str(self.state / "runtime.json"),
                "--evidence", "evidence/input.json", "--companies", "companies.json", "--vciq-commit", COMMIT]
        with patch.object(rss, "ROOT", self.repo):
            with patch.object(sys, "stderr", new_callable=io.StringIO) as stderr:
                self.assertEqual(rss.main(["replay", *argv]), 2)
            self.assertEqual(json.loads(stderr.getvalue())["error"], "rss_replay_requires_existing_plan")
            for name in ("rss-imports", "signals.sqlite3", "reviews.sqlite3"):
                self.assertFalse((self.state / name).exists(), name)
            results = []
            for command in ("apply", "replay"):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(rss.main([command, *argv]), 0)
                results.append(json.loads(out.getvalue()))
        self.assertFalse(results[0]["existingImportPlan"])
        self.assertTrue(results[1]["existingImportPlan"])
        self.assertTrue(results[1]["ingestion"]["duplicate"])
        self.assertEqual(results[0]["runId"], results[1]["runId"])
        for key in ("insertedSignals", "insertedVersions", "insertedObservations"):
            self.assertEqual(results[1]["ingestion"][key], 0)

    def test_apply_enters_existing_review_and_replay_does_not_duplicate(self):
        before_input = (self.state / "evidence/input.json").read_bytes()
        before_stop = (self.state / "shadow.stop").read_bytes()
        before_production = protected_snapshot(self.repo)
        with patch.object(socket, "create_connection", side_effect=AssertionError("network forbidden")):
            first = self.run_import(apply=True)
            with SignalStore(self.state, repo_roots=(self.repo,), readonly=True) as store:
                counts = store.counts()
            second = self.run_import(apply=True)
            with SignalStore(self.state, repo_roots=(self.repo,), readonly=True) as store:
                self.assertEqual(store.counts(), counts)
            with ReviewStore(self.state, repo_roots=(self.repo,), readonly=True) as reviews:
                page = reviews.view()
        self.assertEqual(first["ingestion"]["insertedSignals"], 1)
        self.assertTrue(second["ingestion"]["duplicate"])
        self.assertEqual(second["ingestion"]["insertedObservations"], 0)
        self.assertEqual(first["review"]["queueVersion"], second["review"]["queueVersion"])
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["items"][0]["item"]["status"], "pending")
        self.assertFalse(page["items"][0]["snapshot"]["factVerified"])
        self.assertEqual(page["items"][0]["snapshot"]["observation"]["accessStatus"], "unverified")
        self.assertEqual((self.state / "evidence/input.json").read_bytes(), before_input)
        self.assertEqual((self.state / "shadow.stop").read_bytes(), before_stop)
        self.assertEqual(protected_snapshot(self.repo), before_production)
        for path in self.state.rglob("*"):
            if path.is_file():
                self.assertEqual(path.stat().st_mode & 0o077, 0, str(path))
            if path.is_dir():
                self.assertEqual(path.stat().st_mode & 0o077, 0, str(path))

    def test_cross_feed_duplicate_is_one_signal_with_two_observations(self):
        doc = evidence()
        doc["initial"].append(source(sid="wechat-rss-another"))
        self.write("evidence/input.json", doc)
        result = self.run_import(apply=True)
        self.assertEqual(result["ingestion"]["insertedSignals"], 1)
        self.assertEqual(result["ingestion"]["insertedObservations"], 2)
        self.assertEqual(result["ingestion"]["insertedVersions"], 1)

    def test_background_material_stays_in_signals_without_forced_review(self):
        self.write("evidence/input.json", evidence([candidate(title="一文看懂示例科技是什么")]))
        result = self.run_import(apply=True)
        self.assertEqual(result["ingestion"]["insertedSignals"], 1)
        self.assertEqual(result["review"]["candidateCount"], 0)

    def test_verified_existing_original_is_not_overwritten_by_rss_title(self):
        plan = project(evidence())
        job, receipt, observation = (copy.deepcopy(plan["jobs"][0]), copy.deepcopy(plan["receipts"][0]),
                                      copy.deepcopy(plan["observations"][0]))
        job.update(provider="public-wechat-index", operation="search", runId=str(uuid4()), attemptId=str(uuid4()))
        job["queryId"] = query_id(job)
        job["jobId"] = digest({"queryId": job["queryId"], "operation": job["operation"]})
        receipt.update({key: job[key] for key in ("provider", "runId", "attemptId", "jobId", "queryId")})
        receipt.update(completeness="exhausted", stopReason="exhausted",
                       pageReceipts=[{"pageIndex": 1, "schemaValid": True, "contentItems": 1,
                                      "processed": True, "hasMore": False}])
        receipt["counts"]["searchItems"] = 1
        observation.update({key: job[key] for key in ("runId", "attemptId", "jobId", "queryId")})
        observation.update(accessStatus="verified_public", textScope="article_excerpt",
                           excerpt="示例科技已核验的原文正文，不能由RSS标题覆盖。")
        observation["contentHash"] = content_hash(observation)
        bundle = build_batch([job], [receipt], [observation], created_at=plan["createdAt"])
        with SignalStore(self.state, repo_roots=(self.repo,)) as store:
            store.import_batch(bundle)
            original = store.get_signal(observation["signalId"])
        result = self.run_import(apply=True)
        with SignalStore(self.state, repo_roots=(self.repo,), readonly=True) as store:
            self.assertEqual(store.get_signal(observation["signalId"]), original)
        self.assertEqual(result["richerObservationsPreserved"], 1)
        self.assertEqual(result["ingestion"]["insertedSignals"], 0)

    def test_missing_stop_marker_prevents_any_import(self):
        (self.state / "shadow.stop").unlink()
        with self.assertRaises(ContractError):
            self.run_import(apply=True)
        self.assertFalse((self.state / "signals.sqlite3").exists())
        self.assertFalse((self.state / "rss-imports").exists())

    def test_replay_after_stronger_original_reuses_immutable_batch(self):
        first = self.run_import(apply=True)
        projection_path = self.state / first["projectionRelative"]
        projection_before = projection_path.read_bytes()
        bundle, observation = stronger_original()
        with SignalStore(self.state, repo_roots=(self.repo,)) as store:
            store.import_batch(bundle)
            original = store.get_signal(observation["signalId"])
            before = store.counts()
        replay = self.run_import(apply=True)
        self.assertTrue(replay["existingImportPlan"])
        self.assertTrue(replay["ingestion"]["duplicate"])
        self.assertEqual(projection_path.read_bytes(), projection_before)
        with SignalStore(self.state, repo_roots=(self.repo,), readonly=True) as store:
            # Materialization may pin the newly available richer revision for
            # review; the replay must not insert content/observations again.
            after = store.counts()
            for key in ("batches", "attempts", "signals", "versions", "observations"):
                self.assertEqual(after[key], before[key])
            self.assertEqual(store.get_signal(observation["signalId"]), original)

    def test_generic_store_guard_rolls_back_before_any_insert(self):
        # Simulate an older rich observation arriving via a non-coordinator API
        # after the RSS plan was prepared. Its content must still be protected.
        incoming = project(evidence())["bundle"]
        original, observation = stronger_original(observed="2026-12-06T02:00:00+00:00")
        with SignalStore(self.state, repo_roots=(self.repo,)) as store:
            store.import_batch(original)
            before = store.counts()
            with self.assertRaisesRegex(ContractError, "store_rss_richer_observation"):
                store.import_batch(incoming)
            self.assertEqual(store.counts(), before)
            self.assertEqual(store.get_signal(observation["signalId"])["latest"]["accessStatus"], "verified_public")

    def test_projection_only_interruption_can_resume_and_seal(self):
        with patch.object(rss, "seal_batch", side_effect=OSError("simulated interrupted seal")):
            with self.assertRaises(OSError):
                self.run_import(apply=True)
        self.assertFalse((self.state / "signals.sqlite3").exists())
        result = self.run_import(apply=True)
        self.assertTrue(result["existingImportPlan"])
        self.assertEqual(result["ingestion"]["insertedSignals"], 1)

    def test_existing_permissive_output_directory_is_rejected_without_chmod(self):
        path = self.state / "rss-imports"
        path.mkdir(mode=0o755)
        path.chmod(0o755)
        with self.assertRaisesRegex(GuardError, "rss_private_directory_permissions"):
            self.run_import(apply=True)
        self.assertEqual(path.stat().st_mode & 0o777, 0o755)
        self.assertFalse((self.state / "signals.sqlite3").exists())

    def test_tampered_saved_projection_cannot_authorize_replay(self):
        first = self.run_import(apply=True)
        path = self.state / first["projectionRelative"]
        saved = json.loads(path.read_text())
        saved["originalVerified"] = True
        path.write_text(json.dumps(saved), encoding="utf-8")
        with self.assertRaisesRegex(ContractError, "rss_projection_conflict"):
            self.run_import(apply=True)

    def test_poisoned_input_fails_before_database_or_projection_write(self):
        self.write("evidence/input.json", evidence([candidate(originalVerified=True)]))
        with self.assertRaises(ContractError):
            self.run_import(apply=True)
        self.assertFalse((self.state / "signals.sqlite3").exists())
        self.assertFalse((self.state / "rss-imports").exists())

    def test_existing_coordinator_lock_blocks_apply(self):
        with run_lock(self.state, (self.repo,)):
            with self.assertRaisesRegex(ContractError, "shadow_run_busy"):
                self.run_import(apply=True)
        self.assertFalse((self.state / "signals.sqlite3").exists())
        self.assertFalse((self.state / "rss-imports").exists())

    def test_repository_cannot_be_used_as_private_state(self):
        with self.assertRaises(GuardError):
            rss.import_private_evidence(self.repo, "input.json", REGISTRY, vciq_commit=COMMIT, repo_roots=(self.repo,))

    def test_cli_preview_apply_replay_and_disabled_runtime_gate(self):
        argv = ["--state-dir", str(self.state), "--runtime-config", str(self.state / "runtime.json"),
                "--evidence", "evidence/input.json", "--companies", "companies.json", "--vciq-commit", COMMIT]
        outputs = []
        with patch.object(rss, "ROOT", self.repo):
            for command in ("preview", "apply", "replay"):
                out = io.StringIO()
                with redirect_stdout(out):
                    code = rss.main([command, *argv])
                self.assertEqual(code, 0)
                outputs.append(json.loads(out.getvalue()))
            self.assertFalse(outputs[0]["applied"])
            self.assertTrue(outputs[1]["applied"])
            self.assertTrue(outputs[2]["ingestion"]["duplicate"])
            self.runtime["platforms"]["wechat"]["enabled"] = True
            self.write("runtime.json", self.runtime)
            with patch.object(sys, "stderr", new_callable=io.StringIO) as stderr:
                self.assertEqual(rss.main(["apply", *argv]), 2)
            self.assertEqual(json.loads(stderr.getvalue())["error"], "rss_import_requires_disabled_runtime")


if __name__ == "__main__":
    unittest.main()
