"""Offline tests of the runner-private terminal replay, not publication evidence."""
import hashlib
import json
import tempfile
import subprocess
import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from tests.test_prelisting_independent_index import COMPANIES, DAY, row, snapshot
from tools import prelisting_terminal_shadow as shadow
from tools import prelisting_prior_publication as prior
from tools.snapshot_retention import apply_retention


class TerminalShadowTest(unittest.TestCase):
    def test_prior_proof_requires_published_exact_baseline_and_stable_bytes(self):
        from unittest.mock import Mock
        commit, baseline, index_blob = "1"*40, "2"*40, "3"*40
        articles = snapshot([])
        index = json.dumps({"rows": []}).encode()
        provenance = json.dumps({"sourceSha": commit}).encode()
        def read(ref, path):
            return {prior.ARTICLES_PATH: articles, prior.INDEX_PATH: index}.get(path, b"{}")
        def blob(ref, path):
            return baseline if path == prior.ARTICLES_PATH else index_blob
        public = {prior.PROVENANCE: provenance, prior.ARTICLES: articles, prior.INDEX: index}
        with (patch.object(prior, "_provenance", return_value={"runId": "test"}),
              patch.object(prior, "_snapshot"),
              patch.object(prior, "governance_sha256_from_reader", return_value="a"*64),
              patch.object(prior, "companies_for", return_value=COMPANIES),
              patch.object(prior, "_index_expectations") as contract):
            fetch = Mock(side_effect=public.__getitem__)
            result = prior.capture_prior_publication(baseline, fetch=fetch, read=read,
                                                      blob=blob, ancestor=lambda c: c == commit)
            self.assertEqual(result["indexSha256"], hashlib.sha256(index).hexdigest())
            self.assertEqual(result["baselineBlob"], baseline)
            self.assertEqual(result["rows"], [])
            self.assertEqual(fetch.call_count, 6)
            contract.assert_called_once()
            with self.assertRaisesRegex(prior.VerificationError, "not-in-local"):
                prior.capture_prior_publication(baseline, fetch=fetch, read=read,
                                                blob=blob, ancestor=lambda c: False)
            for wrong in (prior.INDEX, prior.ARTICLES, prior.PROVENANCE):
                responses = dict(public)
                if wrong == prior.PROVENANCE:
                    fetch = Mock(side_effect=[provenance, articles, index, articles, index, b"changed"])
                else:
                    responses[wrong] = b"changed"
                    fetch = Mock(side_effect=responses.__getitem__)
                with self.assertRaisesRegex(prior.VerificationError, "changed-or-mismatched"):
                    prior.capture_prior_publication(baseline, fetch=fetch, read=read,
                                                    blob=blob, ancestor=lambda c: True)

    def test_prior_proof_replay_requires_exact_remote_index_and_snapshot(self):
        commit, baseline, index_blob = "1"*40, "2"*40, "3"*40
        data = {prior.ARTICLES_PATH: b"articles", prior.INDEX_PATH: b"index"}
        blobs = {prior.ARTICLES_PATH: baseline, prior.INDEX_PATH: index_blob}
        proof = {"baselineBlob": baseline, "indexBlob": index_blob,
                 "snapshotSha256": hashlib.sha256(data[prior.ARTICLES_PATH]).hexdigest(),
                 "indexSha256": hashlib.sha256(data[prior.INDEX_PATH]).hexdigest()}
        def read(ref, path):
            self.assertEqual(ref, commit)
            return data[path]
        def blob(ref, path):
            self.assertEqual(ref, commit)
            return blobs[path]
        def matches(ref=commit, expected=baseline):
            return prior.prior_publication_matches_baseline(
                proof, expected, ref, read=read, blob=blob)
        self.assertTrue(matches())
        self.assertFalse(matches("HEAD"))
        self.assertFalse(matches("origin/main"))
        self.assertFalse(matches(expected="4"*40))
        blobs[prior.INDEX_PATH] = "5"*40
        self.assertFalse(matches())
        blobs[prior.INDEX_PATH] = index_blob
        data[prior.INDEX_PATH] = b"changed"
        self.assertFalse(matches())
        del data[prior.INDEX_PATH]
        self.assertFalse(matches())

    def test_missing_prior_index_does_not_fetch_or_restore(self):
        from unittest.mock import Mock
        fetch = Mock()
        missing = Mock(side_effect=subprocess.CalledProcessError(128, "git"))
        self.assertIsNone(prior.capture_prior_publication("b"*40, fetch=fetch, blob=missing))
        fetch.assert_not_called()

    def test_prior_receipt_cannot_be_relabelled_to_different_baseline(self):
        core = snapshot([])
        capture = {"observedAt": "2026-12-17T00:00:00Z", "rows": [],
                   "coreSnapshotSha256": hashlib.sha256(core).hexdigest()}
        with self.assertRaisesRegex(ValueError, "prior publication baseline changed"):
            shadow.make_handoff(capture, core, "a"*64, "b"*40,
                                prior_publication={"baselineBlob": "c"*40})
        proof = {"baselineBlob": "b"*40, "rows": [row("prior")]}
        env = shadow.make_handoff(capture, core, "a"*64, "b"*40, prior_publication=proof)
        self.assertEqual(env["priorPublication"], proof)
        self.assertEqual(env["handoffSha256"], shadow._digest({k:v for k,v in env.items()
                                                              if k != "handoffSha256"}))

    def test_atomic_staging_checks_final_inputs_and_keeps_old_file(self):
        final = b'{"articles": []}'
        result = {"snapshotSha256": hashlib.sha256(final).hexdigest(),
                  "governanceSha256": "a"*64, "rows": []}
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "index.json"
            target.write_bytes(b"previous")
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                shadow.stage_verified_index(target, result, final,
                    read_snapshot=lambda: b"different", read_policy=lambda: "a"*64)
            self.assertEqual(target.read_bytes(), b"previous")
            with patch.object(shadow, "governance_sha256", return_value="a"*64):
                # A drift during the atomic write must not replace the old file.
                reads = iter([final, b"different"])
                with self.assertRaisesRegex(ValueError, "inputs changed"):
                    shadow.stage_verified_index(target, result, final,
                        read_snapshot=lambda: next(reads), read_policy=lambda: "a"*64)
            self.assertEqual(list(Path(folder).iterdir()), [target])
            self.assertEqual(target.read_bytes(), b"previous")
            shadow.stage_verified_index(target, result, final,
                read_snapshot=lambda: final, read_policy=lambda: "a"*64)
            self.assertEqual(json.loads(target.read_bytes()), result)

    def test_receipt_binds_exact_bytes_and_separates_coverage(self):
        final = b'{"articles": []}'
        result = {"snapshotSha256": hashlib.sha256(final).hexdigest(),
                  "governanceSha256": "a"*64, "articleCount": 4,
                  "rows": [{"company": "A", "origin": "snapshot"},
                           {"company": "A", "origin": "capacity"},
                           {"company": "B", "origin": "capacity"},
                           {"company": "C", "origin": "history"}]}
        raw = json.dumps(result).encode()
        receipt = shadow.index_receipt(raw, final, "a"*64)
        self.assertEqual(receipt["indexSha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(receipt["governanceSha256"], "a"*64)
        self.assertEqual(receipt["indexBytes"], len(raw))
        self.assertEqual(receipt["companyCount"], 3)
        self.assertEqual(receipt["snapshotCompanyCount"], 1)
        self.assertEqual(receipt["capacityCompanyCount"], 2)
        self.assertEqual(receipt["capacityOnlyCompanyCount"], 1)
        self.assertEqual(receipt["historyCount"], 1)
        self.assertNotEqual(shadow.index_receipt(raw+b" ", final, "a"*64)["indexSha256"],
                            receipt["indexSha256"])
        for current, policy in ((b"changed", "a"*64), (final, "b"*64)):
            with self.assertRaisesRegex(ValueError, "receipt inputs changed"):
                shadow.index_receipt(raw, current, policy)

    def test_production_terminal_cannot_stage_validation_index(self):
        with patch.dict(shadow.os.environ, {"GITHUB_WORKFLOW": "Scheduled sync",
                                           "GITHUB_EVENT_NAME": "schedule"}):
            with self.assertRaisesRegex(ValueError, "isolated read-only"):
                shadow.terminal_cli("b"*40, "initial", stage_index=True)

    def test_production_stage_context_is_explicit_and_main_only(self):
        valid = {"VCIQ_PRELISTING_INDEX_PUBLISH": "true",
                 "GITHUB_REF": "refs/heads/main",
                 "GITHUB_WORKFLOW": "Refresh public intelligence",
                 "GITHUB_EVENT_NAME": "schedule"}
        with patch.dict(shadow.os.environ, valid, clear=True):
            shadow._require_production_stage_context()
        for changed in ({"VCIQ_PRELISTING_INDEX_PUBLISH": "false"},
                        {"GITHUB_REF": "refs/heads/feature"},
                        {"GITHUB_WORKFLOW": "Validate article rolling retention (shadow only)"},
                        {"GITHUB_EVENT_NAME": "pull_request"}):
            with patch.dict(shadow.os.environ, {**valid, **changed}, clear=True):
                with self.assertRaisesRegex(ValueError, "opted-in main"):
                    shadow.terminal_cli("b"*40, "initial", stage_production=True)

    def test_staging_modes_are_mutually_exclusive(self):
        with self.assertRaisesRegex(ValueError, "mutually exclusive"):
            shadow.terminal_cli("b"*40, "initial", stage_index=True, stage_production=True)

    def test_optional_preflight_failure_runs_original_crawler_once(self):
        with patch.object(shadow, "private_directory", side_effect=OSError("unavailable")), \
             patch.object(shadow.handoff, "governed_entrypoint") as entrypoint, \
             patch.object(shadow.handoff, "capture_governed_refresh") as capture, \
             patch.object(shadow.sys, "argv", ["shadow"]):
            entrypoint.return_value.main.return_value = 0
            self.assertEqual(shadow.capture_cli("frequent", "b"*40, ["--source", "news"]), 0)
            entrypoint.return_value.main.assert_called_once_with()
            capture.assert_not_called()

    def test_phase_one_capture_never_carries_prior_publication(self):
        core = snapshot([row("core")])
        capture = {"rows": [], "observedAt": "2026-12-17T00:00:00Z",
                   "coreSnapshotSha256": hashlib.sha256(core).hexdigest()}
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(shadow, "private_directory", return_value=Path(folder) / "private"), \
             patch.object(shadow, "governance_sha256", return_value="a"*64), \
             patch.object(shadow.handoff, "capture_governed_refresh", return_value=(0, capture, core)), \
             patch.dict(shadow.os.environ, {"VCIQ_PRELISTING_INDEX_PUBLISH": "true"}), \
             patch.object(shadow.sys, "argv", ["shadow"]):
            self.assertEqual(shadow.capture_cli("frequent", "b"*40, []), 0)
            envelope = json.loads((Path(folder) / "private/handoff.json").read_text())
            self.assertNotIn("priorPublication", envelope)

    def test_duplicate_capture_never_reuses_prior_handoff(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(shadow, "private_directory", return_value=Path(folder)), \
             patch.object(shadow.handoff, "governed_entrypoint") as entrypoint, \
             patch.object(shadow.sys, "argv", ["shadow"]):
            with self.assertRaisesRegex(ValueError, "duplicate independent index capture"):
                shadow.capture_cli("full", "b"*40, [])
            entrypoint.assert_not_called()

    def test_real_gate_replay_and_version_rejection(self):
        base = json.loads(snapshot([row("core", company="非追踪公司")]))
        final, _ = apply_retention(base)
        final_bytes = json.dumps(final, ensure_ascii=False).encode()
        core_bytes = snapshot(base["articles"])
        capture = {"observedAt": "2026-12-17T00:00:00Z",
                   "coreSnapshotSha256": hashlib.sha256(core_bytes).hexdigest(),
                   "rows": []}
        envelope = shadow.make_handoff(capture, core_bytes, "a"*64, "b"*40)
        args = dict(baseline="b"*40, policy="a"*64, final_policy="c"*64,
                    day=DAY, tracking={"tracks": []}, companies=COMPANIES,
                    company_route_slugs=set(), quarantined=set())
        result = shadow.build_shadow(envelope, final_bytes, **args)
        self.assertEqual(result["snapshotSha256"], hashlib.sha256(final_bytes).hexdigest())
        self.assertEqual(result["articleCount"], 0)
        self.assertEqual(json.loads(final_bytes), final)
        for change in ({"baseline": "d"*40}, {"policy": "d"*64}):
            with self.assertRaisesRegex(ValueError, "versions changed"):
                shadow.build_shadow(envelope, final_bytes, **{**args, **change})
        corrupted = deepcopy(envelope)
        corrupted["capture"]["rows"].append(row("injected"))
        with self.assertRaisesRegex(ValueError, "versions changed"):
            shadow.build_shadow(corrupted, final_bytes, **args)
        with self.assertRaisesRegex(ValueError, "terminal retention"):
            shadow.build_shadow(envelope, core_bytes, **args)

    def test_fresh_direct_subset_disabled_quarantined_and_history_held(self):
        final, _ = apply_retention(json.loads(snapshot([])))
        final["sourceStatus"] = [{"id": "disabled", "status": "disabled"},
                                 {"id": "final-held", "publicationWithheld": True}]
        final_bytes = json.dumps(final).encode()
        core_payload = json.loads(snapshot([]))
        core_payload["sourceStatus"] = [{"id": "core-held", "publicationWithheld": True}]
        core = json.dumps(core_payload).encode()
        now = "2026-12-17T00:00:00Z"
        rows = [row("approved", sourceId="prelisting-direct-approved", lastVerifiedAt=now),
                row("disabled", sourceId="disabled", lastVerifiedAt=now),
                row("quarantine", sourceId="quarantine", lastVerifiedAt=now),
                row("core-held", sourceId="core-held", lastVerifiedAt=now),
                row("final-held", sourceId="final-held", lastVerifiedAt=now),
                row("stale-body", sourceId="prelisting-direct-stale-body", lastVerifiedAt=now),
                row("future-body", sourceId="prelisting-direct-future-body", lastVerifiedAt=now),
                row("missing-body", sourceId="prelisting-direct-missing-body", lastVerifiedAt=now),
                row("reclassified", sourceId="prelisting-direct-reclassified", lastVerifiedAt=now),
                row("history", lastVerifiedAt="2026-12-16T00:00:00Z")]
        for candidate in rows:
            candidate["collectionEvidence"] = {"observedAt": now}
        rows[5]["collectionEvidence"]["observedAt"] = "2026-12-16T23:59:59Z"
        rows[6]["collectionEvidence"]["observedAt"] = "2026-12-17T01:00:00Z"
        rows[7].pop("collectionEvidence")
        cap = {"observedAt": now, "coreSnapshotSha256": hashlib.sha256(core).hexdigest(),
               "rows": rows}
        envelope = shadow.make_handoff(cap, core, "a"*64, "b"*40)
        # Synthetic direct-route verification isolates the final selection rule;
        # this does not establish that any real source passed current review.
        with patch.object(shadow.handoff, "prepare_capacity_rows", return_value={"rows": rows}), \
             patch.object(shadow.prelisting_direct_sources, "verified_company_attribution",
                          side_effect=lambda r: r["company"] == COMPANIES[0]["company"]), \
             patch.object(shadow.migrate_article_entities, "migrate", side_effect=lambda p,*a,**k:(p, {})), \
             patch.object(shadow.enrich_tracking_snapshot, "enrich", side_effect=lambda p,*a:p), \
             patch.object(shadow.source_evidence, "enrich_article_sources", side_effect=lambda r:r), \
             patch.object(shadow.article_publication_gate, "filter_publishable_articles",
                          side_effect=lambda rows: ([{**r, "company": COMPANIES[1]["company"]}
                              if r["id"] == "article-reclassified" else r for r in rows], {})):
            result = shadow.build_shadow(envelope, final_bytes, baseline="b"*40,
                policy="a"*64, final_policy="c"*64, day=DAY, tracking={},
                companies=COMPANIES, company_route_slugs=set(), quarantined={"quarantine"},
                now=datetime.fromisoformat(now.replace("Z", "+00:00")))
        self.assertEqual([r["article"]["id"] for r in result["rows"]], ["article-approved"])
        self.assertEqual(result["rows"][0]["origin"], "capacity")


class PriorOriginalRecheckTest(unittest.TestCase):
    def test_actual_parser_current_original_and_no_duplicate_requests(self):
        from tools import prelisting_history_recheck as history
        from unittest.mock import Mock
        spec = next(s for s in history.direct.load_registry() if s["kind"] == "cardopt")
        original = "https://www.cardopt.com/news/detail?id=981"
        current = "https://www.cardopt.com/news/detail?id=982"
        body = ("杉数科技公司公开发布的技术研究与产品进展，详细内容和应用案例。" * 10)
        def page(title, date_text="2026-12-16"):
            return (f'<h1 class="public_title">{title}</h1><div class="date">{date_text}</div>'
                    f'<div class="new_content">{body}</div>')
        html = page("杉数科技发布技术研究")
        old = history.direct.make_article(spec, history.direct.verify(
            spec, {"url": original, "indexDate": None}, html, DAY),
            "2026-12-16T00:00:00Z")
        index = f'<div class="list_flex"><a href="{current}">2026-12-16</a></div>'
        fake = Mock(side_effect=lambda url: (index if url == spec["indexUrl"] else html,
                                               {"status": "ok"}))
        capture = {}
        def crawl(**kw):
            return history.direct.crawl_all(**kw, day=DAY, sleep=lambda _: None)
        rows, statuses, errors = history.observe_crawl(
            ledger=None, capture=capture, crawl=crawl, specs=[spec], get=fake)
        self.assertEqual(len(rows), 1)
        self.assertEqual(statuses[0]["status"], "ok")
        self.assertEqual(errors, [])
        self.assertEqual(fake.call_count, 2)
        self.assertIn(history._url(current), capture["listedUrls"][spec["id"]])
        # Prior public rows have passed terminal evidence enrichment.
        # Derived display labels must not cause false original mismatch.
        old["source"].update(evidenceLabel="官方披露",
                             evidencePolicy="展示标签说明",
                             sourceRoleLabel="一手来源")
        prior = {"rows": [{"company": old["company"], "origin": "capacity", "article": old}]}
        context = {"directScan": capture, "currentInputUrls": [], "rows": []}
        core = {"articles": rows, "sourceStatus": statuses}
        result = history.recheck_prior(prior, context, core, DAY,
                                      specs=[spec], get=fake, sleep=lambda _: None)
        self.assertEqual(result["attemptCount"], 1)
        self.assertEqual(len(result["matchedRows"]), 1)
        self.assertEqual(fake.call_count, 3)
        self.assertFalse(result["currentWithdrawalVerified"])
        # No original recheck if current listing contains the URL (even if
        # it was skipped before detail fetching), or any input/hold covers it.
        for changed in (
            {**context, "currentInputUrls": [history._url(original)]},
            {**context, "currentInputUrls": [original + "&utm_experiment=prior"]},
            {**context, "directScan": {**capture, "requestedUrls": [
                original + "&utm_experiment=prior"]}},
            {**context, "directScan": {**capture, "listedUrls": {
                spec["id"]: [history._url(original)]}}},
            {**context, "directScan": {**capture, "sourceStatus": [
                {**statuses[0], "status": "partial"}]}},
            {**context, "directScan": {}},
        ):
            probe = Mock()
            result = history.recheck_prior(prior, changed, core, DAY,
                                          specs=[spec], get=probe, sleep=lambda _: None)
            self.assertEqual(result["attemptCount"], 0)
            probe.assert_not_called()
        probe = Mock()
        history.recheck_prior(prior, context, core, DAY, specs=[spec],
                             blocked_sources={spec["id"]}, get=probe, sleep=lambda _: None)
        probe.assert_not_called()
        changed_authority = deepcopy(prior)
        changed_authority["rows"][0]["article"]["source"]["evidenceGrade"] = "C"
        result = history.recheck_prior(changed_authority, context, core, DAY,
                                      specs=[spec], get=fake, sleep=lambda _: None)
        self.assertEqual(result["matchedRows"], [])
        self.assertEqual(result["outcomes"], {"held-changed-original": 1})
        changed = Mock(return_value=(page("杉数科技修改公告"), {"status": "ok"}))
        result = history.recheck_prior(prior, context, core, DAY,
                                      specs=[spec], get=changed, sleep=lambda _: None)
        self.assertEqual(result["matchedRows"], [])
        self.assertEqual(result["outcomes"], {"held-changed-original": 1})


if __name__ == "__main__":
    unittest.main()
