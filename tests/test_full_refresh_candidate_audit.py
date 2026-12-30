"""Passive evidence must not alter requests, limits, retention, or publication."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import stat
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import article_candidate_ledger as ledger
from tools import crawl_articles as crawler
from tools import crawl_official_companies as official
from tools import full_refresh_candidate_audit as audit
from tools import prelisting_collection_report as reporting
from tests.test_prelisting_collection_report import fixtures

NOW = "2026-12-05T10:00:00+00:00"


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        value = datetime.fromisoformat(NOW)
        return value.astimezone(tz) if tz else value.replace(tzinfo=None)


def article(name, source="feed-a", url=None):
    row = copy.deepcopy(fixtures()[2])
    row.update(id=name, sourceId=source, title="DeepSeek " + name,
               summary="公开技术进展", type="技术突破", region="中国", sector="AI / AGI", importance=80)
    row["source"].update(url=url or "https://example.com/" + name,
                         name="Source", level="官方披露", sourceRole="primary")
    return row


class PassiveAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "checkout"
        (self.root / "public/data").mkdir(parents=True)
        (self.root / "config").mkdir()
        self.path = self.root / "public/data/articles.json"
        self.output = self.root / "public/data/prelisting_collection_summary.json"
        self.private = Path(self.temp.name) / "private"
        config, registry, *_ = fixtures()
        (self.root / "config/user_tracking.json").write_text(json.dumps(config))
        (self.root / "config/company_registry.json").write_text(json.dumps(registry))
        self.env = {audit.DIRECTORY_ENV: str(self.private), "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}
        for manager in (patch.dict(os.environ, self.env),
                        patch.object(audit, "ROOT", self.root.resolve()),
                        patch.object(reporting, "ROOT", self.root.resolve()),
                        patch.object(audit, "utc_now", return_value=NOW)):
            manager.start()
            self.addCleanup(manager.stop)
        self.write([article("old")])

    def write(self, rows, **extra):
        payload = {"articleCount": len(rows), "generatedAt": NOW, "articles": rows,
                   "sourceStatus": [], "companyFacts": {}, **extra}
        self.path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
        return payload

    def phase(self, name, incoming, output=None, merge=False, code=0):
        with patch.dict(os.environ, {audit.PHASE_ENV: name}), audit.observe_phase(name, self.path) as observer:
            baseline = json.loads(self.path.read_bytes())["articles"]
            ledger.observe_crawl_accepted(incoming)
            for ordinal, row in enumerate(incoming, 1):
                ledger.record_raw(row["sourceId"], ordinal, row["title"], row["source"]["url"],
                                  "accepted", row, company_matches=["DeepSeek"], detail_fetch_succeeded=True)
            rows = crawler.merge_articles(baseline, incoming) if merge else (output if output is not None else baseline + incoming)
            self.write(rows)
            observer.complete(code)
        return rows

    def init(self):
        audit.initialize(self.path)

    def test_full_refresh_reports_approved_source_stages_without_ledger_promotion(self):
        specs = {"schemaVersion": 1,
                 "scope": "owner-requested-42-company-tracking",
                 "sources": [{"kind": "deep", "company": "DeepSeek",
                              "family": "changelog"}]}
        (self.root / "config/prelisting_direct_sources.json").write_text(json.dumps(specs))
        source_status = [{"id": "prelisting-direct-deep", "company": "DeepSeek",
                          "adapter": "prelisting-direct-v1", "status": "ok",
                          "indexFetch": {"status": "ok", "http": "200", "curlExit": 0,
                                         "privateUrl": "https://x.test/?secret=1"},
                          "lastAttemptAt": NOW, "discovered": 0,
                          "detailAttempted": 0, "detailFetchSucceeded": 0,
                          "detailParsedAccepted": 0, "accepted": 0}]
        self.write([article("old")], sourceStatus=source_status)
        # Missing private producer phases must not hide a valid public source
        # receipt, and must not claim an attributed current-run ledger.
        without_ledger = audit.refresh_summary(self.path, self.output)
        self.assertEqual(without_ledger["embeddedDirectSourceStages"]["sourceCount"], 1)
        self.assertFalse(without_ledger["summary"]["currentRunLedgerBound"])
        self.assertNotIn("privateUrl", self.output.read_text())
        self.assertNotIn("secret=1", self.output.read_text())

        # Run the two actual producer phases, then restamp only the public
        # sourceStatus; the same allowlisted projection must survive both
        # branches of the writer.
        self.init()
        self.phase("core", [article("core-new")])
        self.phase("official", [])
        self.write([article("old"), article("core-new")],
                   sourceStatus=source_status)
        with_ledger = audit.refresh_summary(self.path, self.output)
        self.assertTrue(with_ledger["summary"]["currentRunLedgerBound"])
        self.assertEqual(with_ledger["embeddedDirectSourceStages"]["sourceCount"], 1)
        self.assertEqual(with_ledger["embeddedDirectSourceStages"]["indexFetchSuccessCount"], 1)
        self.assertEqual(with_ledger["embeddedDirectSourceStages"]["articleProducingSourceCount"], 0)
        self.assertNotIn("privateUrl", self.output.read_text())

    def test_two_real_producers_reconcile_without_phase_two_baseline_hiding_new_rows(self):
        self.init()
        self.phase("core", [article("core-new")])
        self.phase("official", [article("official-new", "official-deepseek")])
        report = audit.refresh_summary(self.path, self.output)
        current = report["companies"][0]["currentRun"]
        self.assertEqual((current["retainedCount"], current["retainedNewIdentityCount"]), (2, 2))
        self.assertEqual(current["fetchSucceededCount"], 2)
        self.assertEqual(len(report["companies"]), 42)
        self.assertEqual(report["companies"][0]["snapshotRetainedCount"], 3)
        self.assertTrue(all(row["displayedCount"] is None for row in report["companies"]))
        self.assertFalse(report["evidence"]["publicationVerified"])
        combined = audit.read_document(self.private / "combined.json")
        self.assertEqual([r["articleId"] for r in combined["candidates"] if r["origin"] == "baseline"], ["old"])
        self.assertEqual(combined["snapshotReconciliation"]["unmatchedArticleCount"], 0)
        text = self.output.read_text()
        for sensitive in ("rawCandidates", "urlSha256", "baselineLedgerSha256", "inputIdentities", str(self.private)):
            self.assertNotIn(sensitive, text)
        self.assertEqual(stat.S_IMODE(self.private.stat().st_mode), 0o700)
        for path in self.private.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_final_retention_drops_are_reconciled_against_each_final_write(self):
        self.init()
        self.phase("core", [article("core-new")])
        self.phase("official", [article("official-new", "official-deepseek")])
        self.write([article("old"), article("official-new", "official-deepseek")])
        current = audit.refresh_summary(self.path, self.output)["companies"][0]["currentRun"]
        self.assertEqual(current["crawlAcceptedCount"], 2)
        self.assertEqual((current["retainedCount"], current["retainedNewIdentityCount"]), (1, 1))

    def test_real_hybrid_identity_mapping_explains_snapshot_but_is_not_new_retention(self):
        url = "https://example.com/shared"
        self.write([article("old", "old-source", url)])
        self.init()
        self.phase("core", [article("incoming", "new-source", url)], merge=True)
        self.phase("official", [], merge=True)
        result = audit.refresh_summary(self.path, self.output)
        self.assertIsNotNone(result["companies"][0]["currentRun"])
        self.assertEqual(result["companies"][0]["currentRun"]["retainedCount"], 0)
        self.assertEqual(result["companies"][0]["currentRun"]["retainedNewIdentityCount"], 0)
        combined = audit.read_document(self.private / "combined.json")
        self.assertEqual(combined["snapshotReconciliation"]["unmatchedArticleCount"], 0)
        self.assertTrue(any(r.get("snapshotOutcome") == "deduplicated" for r in combined["candidates"]))

    def test_explicit_merge_representative_chains_across_both_real_phases(self):
        url = "https://example.com/shared"
        self.write([article("old", "baseline-source", url)])
        self.init()
        self.phase("core", [article("core-input", "core-source", url)], merge=True)
        self.phase("official", [article("official-input", "official-source", url)], merge=True)
        public = audit.refresh_summary(self.path, self.output)
        current = public["companies"][0]["currentRun"]
        self.assertEqual(current["crawlAcceptedCount"], 2)
        self.assertEqual((current["retainedCount"], current["retainedNewIdentityCount"]), (0, 0))
        combined = audit.read_document(self.private / "combined.json")
        terminal = dict(zip(("articleId", "sourceId", "urlSha256"),
                            ledger.identity(article("old", "official-source", url))))
        self.assertTrue(all(row["representative"] == terminal for row in combined["candidates"]))
        self.assertEqual(combined["snapshotReconciliation"]["unmatchedArticleCount"], 0)

    def test_later_official_merge_can_restore_an_original_identity(self):
        url = "https://example.com/shared"
        original = article("old", "official-source", url)
        self.write([original])
        self.init()
        self.phase("core", [article("core-input", "core-source", url)], merge=True)
        self.phase("official", [original], merge=True)
        public = audit.refresh_summary(self.path, self.output)
        current = public["companies"][0]["currentRun"]
        self.assertIsNotNone(current)
        self.assertEqual((current["retainedCount"], current["retainedNewIdentityCount"]), (1, 0))
        combined = audit.read_document(self.private / "combined.json")
        self.assertEqual(combined["snapshotReconciliation"]["unmatchedArticleCount"], 0)
        for row in combined["candidates"]:
            if row["articleId"] == "old":
                self.assertNotIn("representative", row)

    def test_same_identity_can_have_different_targets_in_successive_phases(self):
        url = "https://example.com/shared"
        original = article("old", "original-source", url)
        self.write([original])
        self.init()
        self.phase("core", [article("core-input", "core-source", url)], merge=True)
        self.phase("official", [original, article("official-input", "final-source", url)], merge=True)
        public = audit.refresh_summary(self.path, self.output)
        current = public["companies"][0]["currentRun"]
        self.assertIsNotNone(current)
        self.assertEqual((current["retainedCount"], current["retainedNewIdentityCount"]), (0, 0))
        combined = audit.read_document(self.private / "combined.json")
        terminal = dict(zip(("articleId", "sourceId", "urlSha256"),
                            ledger.identity(article("old", "final-source", url))))
        self.assertTrue(all(row["representative"] == terminal for row in combined["candidates"]))
        self.assertEqual(combined["snapshotReconciliation"]["unmatchedArticleCount"], 0)

    def test_later_candidate_does_not_replay_earlier_phase_mapping(self):
        url = "https://example.com/shared"
        incoming = article("core-input", "core-source", url)
        self.write([article("old", "original-source", url)])
        self.init()
        self.phase("core", [incoming], merge=True)
        # Real authoritative replacement removes the hybrid core row before
        # this producer returns the original incoming identity again.
        with patch.dict(os.environ, {audit.PHASE_ENV: "official"}), audit.observe_phase("official", self.path) as observer:
            baseline = json.loads(self.path.read_bytes())["articles"]
            ledger.observe_crawl_accepted([incoming])
            rows = crawler.replace_source_batches(baseline, [incoming],
                [{"id": "core-source", "status": "ok", "accepted": 1}])
            self.write(rows)
            observer.complete(0)
        public = audit.refresh_summary(self.path, self.output)
        current = public["companies"][0]["currentRun"]
        self.assertEqual((current["crawlAcceptedCount"], current["retainedCount"],
                          current["retainedNewIdentityCount"]), (1, 1, 1))
        combined = audit.read_document(self.private / "combined.json")
        self.assertEqual(combined["snapshotReconciliation"]["unmatchedArticleCount"], 0)
        self.assertNotIn("representative", combined["candidates"][-1])

    def test_same_phase_real_merge_restores_identity(self):
        url = "https://example.com/shared"
        original = article("old", "original-source", url)
        replacement = article("old", "temporary-source", url)
        self.write([original])
        self.init()
        with patch.dict(os.environ, {audit.PHASE_ENV: "core"}), audit.observe_phase("core", self.path) as observer:
            ledger.observe_crawl_accepted([replacement])
            rows = crawler.merge_articles([original], [replacement], apply_capacity=False)
            self.assertEqual(ledger.identity(rows[0]), ledger.identity(replacement))
            ledger.observe_crawl_accepted([original])
            rows = crawler.merge_articles(rows, [original], apply_capacity=False)
            self.assertEqual(ledger.identity(rows[0]), ledger.identity(original))
            self.write(rows)
            observer.complete(0)
        self.phase("official", [])
        public = audit.refresh_summary(self.path, self.output)
        self.assertTrue(public["summary"]["currentRunLedgerBound"])
        combined = audit.read_document(self.private / "combined.json")
        self.assertEqual(combined["snapshotReconciliation"]["unmatchedArticleCount"], 0)
        expected = dict(zip(("articleId", "sourceId", "urlSha256"), ledger.identity(original)))
        row = next(r for r in combined["candidates"] if r["sourceId"] == "temporary-source")
        self.assertEqual(row["representative"], expected)
        self.assertEqual(row["snapshotOutcome"], "deduplicated")
        self.assertTrue(all("representative" not in row for row in combined["candidates"]
                            if row["sourceId"] == "original-source"))
        self.assertEqual(public["companies"][0]["currentRun"]["retainedNewIdentityCount"], 0)

    def test_restored_identity_explicitly_lost_to_capacity(self):
        original = article("old", "original-source", "https://example.com/shared")
        replacement = article("old", "temporary-source", "https://example.com/shared")
        self.write([original])
        self.init()
        with patch.dict(os.environ, {audit.PHASE_ENV: "core"}), audit.observe_phase("core", self.path) as observer:
            ledger.observe_crawl_accepted([replacement])
            rows = crawler.merge_articles([original], [replacement], apply_capacity=False)
            ledger.observe_crawl_accepted([original])
            rows = crawler.merge_articles(rows, [original], apply_capacity=False)
            self.assertEqual(ledger.identity(rows[0]), ledger.identity(original))
            ledger.record_stage("capacity-retention", rows, [])
            self.write([])
            observer.complete(0)
        self.phase("official", [])
        public = audit.refresh_summary(self.path, self.output)
        self.assertTrue(public["summary"]["currentRunLedgerBound"])
        combined = audit.read_document(self.private / "combined.json")
        for row in combined["candidates"]:
            if row["sourceId"] == "temporary-source":
                self.assertEqual(row["representative"]["sourceId"], "original-source")
            else:
                self.assertNotIn("representative", row)
            self.assertNotIn(row["snapshotOutcome"], ("retained", "deduplicated"))
    def test_capacity_cycle_requires_unique_winner_and_matching_output(self):
        a, b = article("one"), article("two")
        for winners, snapshot in [([a, b], []), ([a], [article("different")])]:
            observer = audit.PassiveLedger(NOW)
            observer.add([a, b], "baseline")
            observer.duplicate(a, b)
            observer.duplicate(b, a)
            observer.stage("title-dedup", [a, b], winners)
            observer.stage("capacity-retention", winners, [])
            observer._resolve_capacity_cycles(snapshot)
            with self.assertRaisesRegex(ValueError, "cyclic-observed-representative"):
                observer.representative(ledger.identity(a))

    def test_unanchored_cycle_invalidates_phase_without_altering_snapshot(self):
        url = "https://example.com/shared"
        original = article("old", "original-source", url)
        replacement = article("old", "temporary-source", url)
        self.write([original])
        self.init()
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            with patch.dict(os.environ, {audit.PHASE_ENV: "core"}), audit.observe_phase("core", self.path) as observer:
                ledger.observe_crawl_accepted([replacement])
                rows = crawler.merge_articles([original], [replacement], apply_capacity=False)
                ledger.observe_crawl_accepted([original])
                crawler.merge_articles(rows, [original], apply_capacity=False)
                self.write([])
                written = self.path.read_bytes()
                observer.complete(0)
            self.assertEqual(self.path.read_bytes(), written)
        codes = [json.loads(line) for line in errors.getvalue().splitlines()]
        self.assertIn({"fullRefreshCandidateAudit": "phase-recording-unavailable",
                       "reason": "cyclic-observed-representative"}, codes)
        self.assertTrue((self.private / "disabled.json").exists())
        self.assertFalse((self.private / "core.json").exists())
        with contextlib.redirect_stderr(io.StringIO()):
            public = audit.refresh_summary(self.path, self.output)
        self.assertFalse(public["summary"]["currentRunLedgerBound"])
        self.assertTrue(all(row["currentRun"] is None for row in public["companies"]))

    def test_retained_intermediate_is_exact_anchor_not_stale_outgoing_target(self):
        original = article("old", "source-a")
        intermediate = article("middle", "source-b")
        target = article("later", "source-c")
        observer = audit.PassiveLedger(NOW)
        observer.add([original, intermediate, target], "baseline")
        observer.duplicate(original, intermediate)
        observer.duplicate(intermediate, target)
        observer.finish([intermediate], "crawler-snapshot-written",
                        output_path=self.private / "anchor.json")
        receipt = audit.read_document(self.private / "anchor.json")
        old = receipt["candidates"][0]
        expected = dict(zip(("articleId", "sourceId", "urlSha256"), ledger.identity(intermediate)))
        self.assertEqual(old["representative"], expected)
        self.assertEqual(old["finalStatus"], "deduplicated")
        self.assertNotIn("representative", receipt["candidates"][1])

    def test_conflicting_or_cyclic_mappings_within_one_phase_stay_unavailable(self):
        self.init()
        self.phase("core", [article("a"), article("b")])
        self.phase("official", [])
        original = audit.read_document(self.private / "core.json")
        fields = ("articleId", "sourceId", "urlSha256")
        for failure in ("cyclic", "conflicting"):
            with self.subTest(failure=failure):
                phase = copy.deepcopy(original)
                old, first, second = phase["candidates"]
                old["representative"] = {key: first[key] for key in fields}
                if failure == "cyclic":
                    first["representative"] = {key: old[key] for key in fields}
                else:
                    duplicate = copy.deepcopy(old)
                    duplicate["representative"] = {key: second[key] for key in fields}
                    phase["candidates"].append(duplicate)
                ledger.write_private_ledger(self.private / "core.json", phase)
                with contextlib.redirect_stderr(io.StringIO()) as errors:
                    public = audit.refresh_summary(self.path, self.output)
                self.assertTrue(all(row["currentRun"] is None for row in public["companies"]))
                self.assertEqual(json.loads(errors.getvalue())["reason"],
                                 failure + "-observed-representative")
                self.assertNotIn(str(self.private), errors.getvalue())

    def test_failure_diagnostics_allow_only_known_codes_not_exception_text(self):
        for error, code in (
            (ValueError("unaccounted final snapshot identities"), "unaccounted-final-snapshot-identities"),
            (ValueError("private /path auth=secret https://example.com/private"), "audit-validation-error"),
            (FileNotFoundError("/private/ledger.json"), "audit-evidence-missing"),
            (RuntimeError("secret"), "unexpected-audit-error"),
        ):
            with self.subTest(code=code), patch.object(audit, "combine", side_effect=error), \
                 contextlib.redirect_stderr(io.StringIO()) as errors:
                public = audit.refresh_summary(self.path, self.output)
            self.assertEqual(json.loads(errors.getvalue()),
                {"fullRefreshCandidateAudit": "full-candidate-audit-unavailable", "reason": code})
            self.assertTrue(all(row["currentRun"] is None for row in public["companies"]))
            for value in ("auth=", "secret", "/private/", "https://"):
                self.assertNotIn(value, errors.getvalue())

    def test_unknown_final_identity_and_missing_phase_clear_claims_without_failing_summary(self):
        self.init()
        self.phase("core", [article("new")])
        for complete in (False, True):
            if complete:
                self.phase("official", [])
                self.write([article("unobserved")])
            with contextlib.redirect_stderr(io.StringIO()):
                result = audit.refresh_summary(self.path, self.output)
            self.assertTrue(all(row["currentRun"] is None for row in result["companies"]))
            self.assertEqual(result["evidence"]["currentRunUnavailableReason"], "full-candidate-audit-unavailable")

    def test_unobserved_middle_producer_does_not_become_official_baseline(self):
        self.init()
        self.phase("core", [article("core-new")])
        self.write([article("old"), article("core-new"), article("unknown-producer")])
        with contextlib.redirect_stderr(io.StringIO()):
            self.phase("official", [article("official-new")])
            result = audit.refresh_summary(self.path, self.output)
        self.assertIsNone(result["companies"][0]["currentRun"])

    def test_failed_and_mixed_attempt_receipts_cannot_be_reused(self):
        self.init()
        self.phase("core", [article("core-new")])
        self.phase("official", [])
        with patch.dict(os.environ, {"GITHUB_RUN_ATTEMPT": "2"}), contextlib.redirect_stderr(io.StringIO()):
            result = audit.refresh_summary(self.path, self.output)
        self.assertIsNone(result["companies"][0]["currentRun"])
        self.assertEqual(result["evidence"]["privateLedgerStorage"], "runner-temporary-only")

    def test_stale_full_receipts_are_unknown(self):
        self.init()
        self.phase("core", [article("core-new")])
        self.phase("official", [])
        current = json.loads(self.path.read_bytes())
        current["generatedAt"] = "2026-12-05T13:00:01+00:00"
        self.path.write_text(json.dumps(current))
        with contextlib.redirect_stderr(io.StringIO()):
            result = audit.refresh_summary(self.path, self.output)
        self.assertIsNone(result["companies"][0]["currentRun"])

    def test_nonzero_real_producer_exit_keeps_the_audit_unavailable(self):
        self.init()
        with contextlib.redirect_stderr(io.StringIO()):
            self.phase("core", [article("written-but-failed")], code=1)
            result = audit.refresh_summary(self.path, self.output)
        self.assertIsNone(result["companies"][0]["currentRun"])
        self.assertFalse((self.private / "core.json").exists())

    def test_ci_requires_bound_evidence_while_production_summary_stays_fail_soft(self):
        result = {"summary": {"currentRunLedgerBound": False, "companyCount": 42, "snapshotArticleCount": 1}}
        with patch.object(audit, "refresh_summary", return_value=result), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(audit.main(["summary"]), 0)
            self.assertEqual(audit.main(["summary", "--require-current"]), 1)
            result["summary"]["currentRunLedgerBound"] = True
            self.assertEqual(audit.main(["summary", "--require-current"]), 0)

    def test_passive_parser_keeps_max_items_and_production_replacement_semantics(self):
        feed = '<rss><channel>' + ''.join(
            f'<item><title>DeepSeek update {i}</title><link>https://example.com/{i}</link>'
            '<pubDate>Fri, 04 Dec 2026 08:00:00 GMT</pubDate></item>' for i in range(3)) + '</channel></rss>'
        spec = {"id": "media", "name": "Media", "maxItems": 1, "keywords": ["DeepSeek"]}
        expected = crawler.parse_feed_items(feed, spec)
        self.init()
        with patch.dict(os.environ, {audit.PHASE_ENV: "core"}), audit.observe_phase("core", self.path) as observer:
            actual = crawler.parse_feed_items(feed, spec)
            self.assertEqual(actual, expected)
            self.assertEqual(len(observer.ledger.raw_candidates), 1)
            self.assertIsNone(ledger.ACTIVE.get())
            self.assertIsNone(ledger.RAW_ACTIVE.get())
            old, new = article("old"), article("new")
            self.assertEqual(crawler.replace_source_batches([old], [new], [{"id": "feed-a", "status": "ok", "accepted": 1}]), [new])
            observer.complete(0)

    def test_recording_exceptions_do_not_change_producer_outputs_or_request_sequence(self):
        self.init()
        expected = [article("new")]
        calls = []
        with patch.object(ledger.CandidateLedger, "raw", side_effect=ValueError("private token secret")), \
             patch.dict(os.environ, {audit.PHASE_ENV: "core"}), contextlib.redirect_stderr(io.StringIO()) as errors:
            with audit.observe_phase("core", self.path) as observer:
                for row in expected:
                    calls.append(row["source"]["url"])
                    observer.ledger.raw("feed-a", 1, row["title"], row["source"]["url"], "accepted", row)
                ledger.observe_crawl_accepted(expected)
                self.write(expected)
                observer.complete(0)
        self.assertEqual(calls, ["https://example.com/new"])
        self.assertEqual(json.loads(self.path.read_bytes())["articles"], expected)
        self.assertNotIn("secret", errors.getvalue())
        self.assertTrue((self.private / "disabled.json").exists())
        self.assertFalse((self.private / "core.json").exists())

    def test_core_main_observation_leaves_exit_requests_and_snapshot_bytes_unchanged(self):
        def run(enabled):
            self.write([article("old")])
            if enabled:
                self.init()
            calls = []
            def collect(_specs, _agent):
                row = article("new")
                calls.append(row["source"]["url"])
                ledger.record_raw("feed-a", 1, row["title"], row["source"]["url"], "accepted", row)
                return [row], [{"id": "feed-a", "status": "ok", "accepted": 1}], []
            def write(rows, _payload, **kwargs):
                self.write(rows, sourceStatus=kwargs["source_status"], qualityGate=kwargs["quality_gate"])
            with patch.dict(os.environ, {audit.PHASE_ENV: "core" if enabled else ""}), \
                 patch("sys.argv", ["crawler", "--source", "all"]), \
                 patch.object(crawler, "datetime", FixedDatetime), patch.object(crawler, "OUTPUT_PATH", self.path), \
                 patch.object(crawler, "load_config", return_value={"feeds": [{"id": "feed-a"}]}), \
                 patch.object(crawler, "load_existing_payload", side_effect=lambda: json.loads(self.path.read_bytes())), \
                 patch.object(crawler, "_selected_groups", return_value=("feeds",)), \
                 patch.object(crawler, "_crawl_config_group", side_effect=collect), \
                 patch.object(crawler, "evaluate_quality", return_value={"passed": True}), \
                 patch.object(crawler, "write_if_changed", side_effect=write), \
                 contextlib.redirect_stdout(io.StringIO()):
                code = crawler.main()
            return code, calls, self.path.read_bytes()
        without, observed = run(False), run(True)
        self.assertEqual(observed, without)
        self.assertEqual(observed[0], 0)
        self.assertEqual(observed[1], ["https://example.com/new"])
        self.assertEqual([r["id"] for r in json.loads(observed[2])["articles"]], ["new"])
        phase = audit.read_document(self.private / "core.json")
        self.assertEqual([r["articleId"] for r in phase["candidates"] if r["origin"] == "crawl-accepted"], ["new"])

    def test_official_main_observation_preserves_existing_authoritative_replacement(self):
        self.write([article("old", "official-deepseek")])
        self.init()
        self.phase("core", [])
        baseline = self.path.read_bytes()
        approved = self.root / "config/listed.json"
        approved.write_text('{"companies": []}')
        def run(enabled):
            self.path.write_bytes(baseline)
            calls = []
            def collect(_specs, _agent):
                row = article("official-new", "official-deepseek")
                calls.append(row["source"]["url"])
                ledger.record_raw(row["sourceId"], 1, row["title"], row["source"]["url"], "accepted", row)
                return [row], [{"id": row["sourceId"], "status": "ok", "accepted": 1}]
            def write(rows, _payload, **kwargs):
                self.write(rows, sourceStatus=kwargs["source_status"], qualityGate=kwargs["quality_gate"])
            with patch.dict(os.environ, {audit.PHASE_ENV: "official" if enabled else ""}), \
                 patch.object(official, "datetime", FixedDatetime), patch.object(official, "OUTPUT_PATH", self.path), \
                 patch.object(official, "LISTED_INNOVATION_PATH", approved), \
                 patch.object(official, "load_registry", return_value=[SimpleNamespace(slug="deepseek")]), \
                 patch.object(official, "load_config", return_value={}), \
                 patch.object(official, "load_existing_payload", side_effect=lambda: json.loads(self.path.read_bytes())), \
                 patch.object(official, "crawl_all_companies", side_effect=collect), \
                 patch.object(official, "evaluate_quality", return_value={"passed": True}), \
                 patch.object(official, "write_if_changed", side_effect=write), \
                 contextlib.redirect_stdout(io.StringIO()):
                code = official.main()
            return code, calls, self.path.read_bytes()
        self.assertEqual(run(False), run(True))
        self.assertEqual([r["id"] for r in json.loads(self.path.read_bytes())["articles"]], ["official-new"])
        phase = audit.read_document(self.private / "official.json")
        self.assertEqual([r["articleId"] for r in phase["candidates"] if r["origin"] == "crawl-accepted"], ["official-new"])

    def test_official_workers_receive_separate_copied_contexts(self):
        self.init()
        self.phase("core", [])
        calls = []
        def fetch(spec, _agent):
            calls.append(spec.slug)
            row = article(spec.slug, "official-" + spec.slug)
            self.assertIsNotNone(ledger.PASSIVE_ACTIVE.get())
            ledger.record_raw(row["sourceId"], 1, row["title"], row["source"]["url"], "accepted", row)
            return [row], {"id": row["sourceId"], "status": "ok", "accepted": 1}
        specs = [SimpleNamespace(slug="a", name="A"), SimpleNamespace(slug="b", name="B")]
        with patch.dict(os.environ, {audit.PHASE_ENV: "official"}), audit.observe_phase("official", self.path) as observer, \
             patch.object(official, "crawl_company", side_effect=fetch):
            rows, _ = official.crawl_all_companies(specs, "test")
            ledger.observe_crawl_accepted(rows)
            self.write(rows)
            self.assertEqual(len(observer.ledger.raw_candidates), 2)
            observer.complete(0)
        self.assertEqual(sorted(calls), ["a", "b"])

    def test_validation_and_partial_invocations_cannot_overwrite_phase_receipts(self):
        self.init()
        for argv in (["--validate-only"], ["--offline"], ["--rolling-retention"], ["--source", "feeds"], ["--source=company"]):
            with patch.dict(os.environ, {audit.PHASE_ENV: "core"}), patch("sys.argv", ["crawler", *argv]), \
                 patch.object(crawler, "_main", return_value=0):
                self.assertEqual(crawler.main(), 0)
        with patch.dict(os.environ, {audit.PHASE_ENV: "official"}), patch.object(official, "_main", return_value=0):
            self.assertEqual(official.main(["--approved-listed"]), 0)
        self.assertFalse((self.private / "core.json").exists())
        self.assertFalse((self.private / "official.json").exists())
        self.assertFalse((self.private / "disabled.json").exists())

    def test_preserve_only_flag_keeps_full_audit_argv_semantics(self):
        for argv in (
            ["--preserve-source-history"],
            ["--source", "all", "--preserve-source-history"],
            ["--preserve-source-history", "--source=all"],
        ):
            with self.subTest(argv=argv):
                self.assertTrue(crawler._full_refresh_audit_enabled(argv))
        for argv in (
            ["--source", "feeds", "--preserve-source-history"],
            ["--rolling-retention"],
        ):
            with self.subTest(argv=argv):
                self.assertFalse(crawler._full_refresh_audit_enabled(argv))

    def test_frequent_news_single_phase_real_entry_binds_without_archive(self):
        old, incoming = article("old"), article("news")
        self.write([old])
        with patch.dict(os.environ, {audit.SCOPE_ENV: audit.FREQUENT_SCOPE}):
            self.init()
            def produce():
                self.assertIsNotNone(ledger.PASSIVE_ACTIVE.get())
                self.assertIsNone(ledger.ACTIVE.get())
                self.assertIsNone(ledger.RAW_ACTIVE.get())
                ledger.observe_crawl_accepted([incoming])
                ledger.record_raw(incoming["sourceId"], 1, incoming["title"],
                                  incoming["source"]["url"], "accepted", incoming,
                                  company_matches=["DeepSeek"], detail_fetch_succeeded=True)
                self.write([old, incoming])
                return 0
            with patch.dict(os.environ, {audit.PHASE_ENV: "core"}), \
                 patch("sys.argv", ["crawler", "--source", "news", "--preserve-source-history"]), \
                 patch.object(crawler, "OUTPUT_PATH", self.path), patch.object(crawler, "_main", side_effect=produce):
                self.assertEqual(crawler.main(), 0)
            self.assertFalse((self.private / "official.json").exists())
            public = audit.refresh_summary(self.path, self.output)
            self.assertTrue(public["summary"]["currentRunLedgerBound"])
            self.assertFalse(public["evidence"]["publicationVerified"])
            self.assertFalse(public["evidence"]["deploymentVerified"])
            self.assertEqual(public["companies"][0]["currentRun"]["retainedNewIdentityCount"], 1)
            combined = audit.read_document(self.private / "combined.json")
            self.assertEqual(combined["passiveAudit"]["mode"], audit.FREQUENT_MODE)
            self.assertTrue(combined["passiveAudit"]["runKey"].endswith(":frequent-news-refresh"))
            self.assertEqual([p["phase"] for p in combined["passiveAudit"]["producerPhases"]], ["core"])

    def test_frequent_scope_cannot_reuse_full_or_other_attempt_baseline(self):
        self.init()
        with patch.dict(os.environ, {audit.SCOPE_ENV: audit.FREQUENT_SCOPE}):
            with self.assertRaisesRegex(ValueError, "invalid-full-baseline"):
                audit.load_baseline()
        with patch.dict(os.environ, {"GITHUB_RUN_ATTEMPT": "2"}):
            with self.assertRaisesRegex(ValueError, "invalid-full-baseline"):
                audit.load_baseline()

    def test_frequent_input_requires_exact_initialized_bytes(self):
        with patch.dict(os.environ, {audit.SCOPE_ENV: audit.FREQUENT_SCOPE}):
            self.init()
            self.write([article("old")], unexpectedMetadata=True)
            before = self.path.read_bytes()
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                with patch.dict(os.environ, {audit.PHASE_ENV: "core"}), audit.observe_phase("core", self.path) as observer:
                    self.assertIsInstance(observer, audit.DisabledPhase)
                    observer.complete(0)
                public = audit.refresh_summary(self.path, self.output)
            self.assertIn("unobserved-frequent-input-change", errors.getvalue())
            self.assertFalse(public["summary"]["currentRunLedgerBound"])
            self.assertEqual(self.path.read_bytes(), before)

    def test_frequent_final_cannot_resurrect_merely_observed_input(self):
        old, discarded = article("old"), article("discarded")
        with patch.dict(os.environ, {audit.SCOPE_ENV: audit.FREQUENT_SCOPE}):
            self.init()
            self.phase("core", [discarded], output=[old])
            self.write([old, discarded])
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                public = audit.refresh_summary(self.path, self.output)
            self.assertEqual(json.loads(errors.getvalue())["reason"],
                             "unobserved-frequent-final-identity")
            self.assertFalse(public["summary"]["currentRunLedgerBound"])
            self.assertTrue(all(row["currentRun"] is None for row in public["companies"]))

    def test_frequent_only_exact_news_invocation_can_record(self):
        with patch.dict(os.environ, {audit.SCOPE_ENV: audit.FREQUENT_SCOPE}):
            self.init()
            for argv in ([], ["--source", "all"], ["--source", "news"],
                         ["--source", "news", "--rolling-retention"],
                         ["--source", "news", "--preserve-source-history", "--offline"],
                         ["--validate-only"]):
                with self.subTest(argv=argv), patch.dict(os.environ, {audit.PHASE_ENV: "core"}), \
                     patch("sys.argv", ["crawler", *argv]), patch.object(crawler, "_main", return_value=0):
                    self.assertEqual(crawler.main(), 0)
            self.assertFalse((self.private / "core.json").exists())
            self.assertFalse((self.private / "disabled.json").exists())
            self.assertTrue(crawler._frequent_refresh_audit_enabled(
                ["--source=news", "--preserve-source-history"]))

    def test_frequent_official_phase_cannot_supply_or_replace_news_receipt(self):
        with patch.dict(os.environ, {audit.SCOPE_ENV: audit.FREQUENT_SCOPE}):
            self.init()
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                with patch.dict(os.environ, {audit.PHASE_ENV: "official"}), audit.observe_phase("official", self.path) as observer:
                    self.assertIsInstance(observer, audit.DisabledPhase)
                    observer.complete(0)
            self.assertIn("invalid-phase-receipt", errors.getvalue())
            self.assertFalse((self.private / "official.json").exists())
            self.assertTrue((self.private / "disabled.json").exists())

    def test_private_path_and_permissions_fail_closed_without_raw_publication(self):
        with patch.dict(os.environ, {audit.DIRECTORY_ENV: str(ledger.REPOSITORY_ROOT / "public/data/audit-test")}):
            with self.assertRaises(ValueError):
                audit.directory()
        self.private.mkdir(mode=0o755)
        with self.assertRaises(ValueError):
            audit.initialize(self.path)
        with contextlib.redirect_stderr(io.StringIO()):
            result = audit.refresh_summary(self.path, self.output)
        self.assertIsNone(result["companies"][0]["currentRun"])

    def test_public_output_never_follows_a_symlink_outside_the_checkout(self):
        target = Path(self.temp.name) / "unrelated.json"
        target.write_text("preserve\n")
        self.output.symlink_to(target)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(ValueError):
            audit.refresh_summary(self.path, self.output)
        self.assertEqual(target.read_text(), "preserve\n")


class FullAuditWorkflowTests(unittest.TestCase):
    def test_runner_private_directory_is_initialized_in_a_running_step_not_job_context(self):
        for name in ("scheduled-sync.yml", "validate-full-source-refresh.yml"):
            text = (Path(__file__).resolve().parents[1] / ".github/workflows" / name).read_text()
            with self.subTest(workflow=name):
                self.assertNotIn("${{ runner.temp }}", text)
                setup = 'export VCIQ_FULL_AUDIT_DIR="$RUNNER_TEMP/vciq-full-audit-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"'
                propagate = 'echo "VCIQ_FULL_AUDIT_DIR=$VCIQ_FULL_AUDIT_DIR" >> "$GITHUB_ENV"'
                self.assertLess(text.index(setup), text.index(propagate))
                self.assertLess(text.index(propagate), text.index("python -m tools.full_refresh_candidate_audit init"))
                self.assertEqual(text.count("VCIQ_FULL_AUDIT_PHASE:"), 2)

    def test_only_real_crawls_enable_passive_phase_and_final_writes_reconcile(self):
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/scheduled-sync.yml").read_text()
        self.assertEqual(text.count("VCIQ_FULL_AUDIT_PHASE:"), 2)
        self.assertIn("VCIQ_FULL_AUDIT_PHASE: core", text)
        self.assertIn("VCIQ_FULL_AUDIT_PHASE: official", text)
        self.assertLess(text.index("python -m tools.full_refresh_candidate_audit init"), text.index("python tools/prepare_full_refresh.py"))
        self.assertEqual(text.count("python -m tools.full_refresh_candidate_audit summary"), 2)
        self.assertIn(
            "python tools/crawl_with_wechat_registry.py --source all --preserve-source-history",
            text,
        )
        self.assertNotIn("--rolling-retention", text)
        self.assertNotIn("actions/upload-artifact", text)
        self.assertNotIn("CANDIDATE_ARCHIVE_DATABASE_URL", text)

    def test_existing_real_crawl_ci_requires_connected_audit_without_extra_network_runs(self):
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/validate-full-source-refresh.yml").read_text()
        # Exactly one governed crawl: the validation wrapper or the original
        # entrypoint, never both. Check the complete mutually exclusive block
        # rather than counting the old single-line YAML run syntax.
        crawl = text.split("      - name: Crawl every configured public source family\n", 1)[1].split(
            "\n      - name:", 1
        )[0]
        direct = "python tools/crawl_with_wechat_registry.py --source all --preserve-source-history"
        wrapped = 'python -m tools.prelisting_terminal_shadow full --baseline "$baseline" --source all --preserve-source-history'
        self.assertEqual(text.count(direct), 1)
        if "VCIQ_COMPANY_INDEX_VALIDATION:" in crawl:
            self.assertEqual(text.count(wrapped), 1)
            self.assertEqual(
                crawl.split("        run: |\n", 1)[1].strip(),
                '\n'.join((
                    'if [ "$VCIQ_COMPANY_INDEX_VALIDATION" = true ]; then',
                    '            baseline=$(git rev-parse HEAD:public/data/articles.json)',
                    "            " + wrapped,
                    '          else',
                    "            " + direct,
                    '          fi',
                )),
            )
            self.assertLess(text.index("summary --require-current"), text.index("python -m tools.prelisting_terminal_shadow terminal"))
        else:
            self.assertEqual(crawl.split("        run: ", 1)[1].strip(), direct)
            self.assertNotIn(wrapped, text)
        self.assertNotIn("--rolling-retention", text)
        self.assertEqual(text.count("run: python tools/eastmoney_transport.py"), 1)
        self.assertEqual(text.count("VCIQ_FULL_AUDIT_PHASE:"), 2)
        self.assertIn("python -m tools.full_refresh_candidate_audit summary --require-current", text)
        self.assertLess(text.rindex("python tools/finalize_full_refresh.py"), text.index("summary --require-current"))
        artifact = text.split("uses: actions/upload-artifact@v4", 1)[1]
        self.assertIn("path: |\n            public/data/articles.json\n            public/data/prelisting_collection_summary.json", artifact)
        self.assertNotIn("runner.temp", artifact)
        self.assertNotIn("VCIQ_FULL_AUDIT_DIR", artifact)


if __name__ == "__main__":
    unittest.main()
