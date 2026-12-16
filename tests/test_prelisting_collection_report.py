from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.article_candidate_ledger import CandidateLedger, identity
from tools.prelisting_company_scope import companies_for, title_company_mentions
from tools.prelisting_collection_report import build_report, digest, public_summary
from tools.source_health_summary import reconcile_retained_snapshot
from tools.tracking_taxonomy import expected_source_ids
from tools import finalize_frequent_refresh, finalize_full_refresh


def fixtures():
    config = {"tracks": [
        {"slug": "track-jq5v2n", "name": "拟上市重点企业", "enabled": True,
         "sampleCompanies": ["DeepSeek"] + [f"重点企业{i}" for i in range(1, 20)]},
        {"slug": "track-6l9y0y", "name": "拟上市观察企业", "enabled": True,
         "sampleCompanies": [f"观察企业{i}" for i in range(22)]},
    ]}
    registry = {"companies": [{"name": "DeepSeek", "slug": "deepseek",
                                "aliases": ["DeepSeek", "深度求索"]}]}
    article = {"id": "a", "sourceId": "s", "company": "DeepSeek", "companySlug": "deepseek",
               "title": "DeepSeek 更新", "publishedAt": "2026-12-05",
               "source": {"url": "https://example.com/a", "platform": "官方网站"}}
    data = json.dumps({"articleCount": 1, "generatedAt": "2026-12-05T06:00:00Z",
                       "articles": [article]}).encode()
    key = identity(article)
    encoded = dict(zip(("articleId", "sourceId", "urlSha256"), key))
    ledger = {"schemaVersion": 2, "observedAt": "2026-12-05T05:50:00Z",
              "publicationBinding": {"snapshotBytesSha256": digest(data), "commitSha": "a" * 40},
              "candidates": [{**encoded, "origin": "crawl-accepted",
                              "initialClassification": {"company": "DeepSeek", "companySlug": "deepseek"}}],
              "rawCandidates": [{"sourceId": "s", "urlSha256": key[2], "acceptedIdentity": encoded,
                                 "companyMatches": ["DeepSeek"],
                                 "companyMatchMethod": "adapter-declared-canonical-company-v1"}]}
    return config, registry, article, data, ledger


class InnovationRouteAuditTest(unittest.TestCase):
    def setUp(self):
        self.config, self.registry, _, data, _ = fixtures()
        self.snapshot = json.loads(data)
        self.ids = expected_source_ids("innovation-capital")
        self.cn, self.us = self.ids[1:3]
        self.statuses = self.snapshot["sourceStatus"] = [
            dict(id=route, lastAttemptAt="2026-12-05T05:55:00Z", candidateCount=n,
                 droppedCount=n, publishedCount=0, duplicateCount=0, withheldCount=0)
            for route, n in zip(self.ids, (0, 8, 3, 0))]
        items = [dict(id=f"private-{i}", title="private-title",
                      sourceId=self.cn if i < 8 else self.us,
                      source={"url": f"https://private.invalid/{i}"}) for i in range(11)]
        ledger = CandidateLedger("2026-12-05T05:50:00Z")
        ledger.add(self.snapshot["articles"], "baseline")
        ledger.add(items, "crawl-accepted")
        for i, item in enumerate(items[:8]):
            ledger.quality(item, score=20 if i >= 3 else 60, minimum_score=31,
                           relevant=3 <= i < 5, gate_applicable=True, rejected=True)
        ledger.stage("tracking-quality", items, items[8:])
        ledger.stage("article-publication-gate", items[8:], items[10:])
        ledger.stage("capacity-retention", items[10:], [])
        with patch.dict("os.environ", {"VCIQ_CANDIDATE_LEDGER": ""}):
            ledger.finish(self.snapshot["articles"], "crawler-snapshot-written")
        self.raw = dict(schemaVersion=2, observedAt=ledger.observed_at,
                        snapshotStatus="crawler-snapshot-written", candidates=ledger.rows, rawCandidates=[])

    def diagnostic(self):
        data = json.dumps(self.snapshot).encode()
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            report = build_report(self.config, self.registry, data, raw_ledger=self.raw)
        self.assertTrue(report["summary"]["currentRunLedgerBound"])
        self.assertNotIn("innovationRouteAudit", json.dumps(public_summary(report)))
        output = errors.getvalue()
        for private in ("private-", "private.invalid", "urlSha256", "reasonCodes", "minimumScore"):
            self.assertNotIn(private, output)
        return json.loads(output)["innovationRouteAudit"]

    def test_eleven_losses_reconcile_without_publishing_evidence(self):
        routes = self.diagnostic()
        self.assertEqual(set(routes), set(self.ids))
        self.assertEqual(sum(row["sourceReceipt"]["droppedCount"] for row in routes.values()), 11)
        for row in routes.values():
            losses = row["identityFirstLossOrOutcome"]
            self.assertEqual(sum(losses.values()), row["ledgerIdentityCount"])
            self.assertEqual(row["unmatchedDroppedCount"], 0)
            self.assertEqual(sum(row["trackingQualityReasons"].values()), losses.get("tracking-quality", 0))
        self.assertEqual(routes[self.cn]["trackingQualityReasons"],
                         dict(irrelevantOnlyCount=3, belowMinimumOnlyCount=2, bothCount=3, unknownCount=0))
        self.assertEqual(routes[self.us]["identityFirstLossOrOutcome"],
                         {"article-publication-gate": 2, "capacity-retention": 1, "unknown": 0})

    def test_shared_identities_conflicting_reasons_and_reappearance_stay_unknown(self):
        rows = self.raw["candidates"]
        rows.append(dict(rows[1], origin="baseline"))
        rows[2]["trackingQualityEvaluations"][0]["reasonCodes"] = ["private-reason"]
        rows[3]["stages"].append(dict(stage="private-stage", inputOccurrences=0, outputOccurrences=1))
        row = self.diagnostic()[self.cn]
        self.assertEqual(row["identityFirstLossOrOutcome"], {"tracking-quality": 6, "unknown": 2})
        self.assertEqual(row["trackingQualityReasons"]["unknownCount"], 1)

    def test_mixed_or_mismatched_batches_do_not_guess_dropped_identities(self):
        self.statuses[1].update(droppedCount=7, duplicateCount=1)
        self.statuses[2].update(candidateCount=4, droppedCount=4)
        routes = self.diagnostic()
        for route, count in ((self.cn, 7), (self.us, 4)):
            self.assertEqual(routes[route]["unmatchedDroppedCount"], count)
        self.assertEqual(routes[self.us]["ledgerAcceptedCount"], 3)

    def test_incomplete_stale_estimated_and_invalid_receipts_do_not_become_zero(self):
        self.statuses[1]["candidateMetricEstimated"] = True
        self.statuses[2]["duplicateCount"] = True
        routes = self.diagnostic()
        self.assertIsNone(routes[self.cn]["sourceReceipt"])
        self.assertIsNone(routes[self.us]["sourceReceipt"])
        for status in self.statuses:
            status["lastAttemptAt"] = "2026-12-05T04:00:00Z"
        self.assertIsNone(self.diagnostic()[self.ids[0]])
        self.statuses.pop()
        self.assertIsNone(self.diagnostic()[self.cn]["sourceReceipt"])

    def test_frequent_without_source_clocks_keeps_bound_ledger_separate(self):
        for status in self.statuses:
            status.pop("lastAttemptAt")
        routes = self.diagnostic()
        self.assertIsNone(routes[self.cn]["sourceReceipt"])
        self.assertIsNone(routes[self.cn]["unmatchedDroppedCount"])
        self.assertEqual(routes[self.cn]["identityFirstLossOrOutcome"]["tracking-quality"], 8)
        self.assertIsNone(routes[self.ids[0]])

    def test_repeated_identity_counts_once_and_is_not_assigned_a_reason(self):
        rows = self.raw["candidates"]
        rows.append(dict(rows[-1]))
        row = self.diagnostic()[self.us]
        self.assertEqual(row["ledgerAcceptedCount"], 4)
        self.assertEqual(row["ledgerIdentityCount"], 3)
        self.assertEqual(row["identityFirstLossOrOutcome"], {"article-publication-gate": 2, "unknown": 1})
        self.assertEqual(row["unmatchedDroppedCount"], 3)

    def test_retention_deduplication_and_downstream_loss_are_distinct_from_rejection(self):
        rows = self.raw["candidates"]
        rows[-1]["finalStatus"] = "retained"
        rows[-2]["representative"] = {k: rows[0][k] for k in ("articleId", "sourceId", "urlSha256")}
        self.snapshot["articles"].append({"id": "private-8", "sourceId": self.us,
                                          "source": {"url": "https://private.invalid/8"}})
        self.snapshot["articleCount"] += 1
        self.statuses[2].update(droppedCount=1, duplicateCount=1, publishedCount=1)
        row = self.diagnostic()[self.us]
        self.assertEqual(row["identityFirstLossOrOutcome"], {
            "unknown": 0, "retained": 1, "deduplicated": 1, "removed-downstream-or-identity-changed": 1})
        self.assertEqual(sum(row["trackingQualityReasons"].values()), 0)
        self.assertEqual(row["unmatchedDroppedCount"], 1)

    def test_diagnostic_failure_cannot_fail_a_valid_report_or_echo_exception(self):
        with patch("tools.prelisting_collection_report._innovation_route_counts",
                   side_effect=RuntimeError("private-credentials")):
            self.assertIsNone(self.diagnostic())


class PrelistingCollectionReportTest(unittest.TestCase):
    def report(self, **kwargs):
        config, registry, _, data, _ = fixtures()
        return build_report(config, registry, data, **kwargs)

    def test_missing_or_stale_ledger_never_becomes_zero_current_crawl(self):
        report = self.report()
        self.assertEqual(len(report["companies"]), 42)
        self.assertIsNone(report["companies"][0]["currentRun"])
        self.assertEqual(report["companies"][0]["snapshotRetainedCount"], 1)
        ledger = fixtures()[-1]
        ledger["publicationBinding"]["snapshotBytesSha256"] = "f" * 64
        report = self.report(ledger=ledger)
        self.assertIsNone(report["summary"]["companiesWithCurrentRunRetention"])
        self.assertIn("current-run-ledger-not-bound-to-snapshot", report["companies"][0]["incompleteReasons"])

    def test_candidate_dispositions_reconcile_without_leaking_private_details(self):
        config, registry, _, data, ledger = fixtures()
        kept = ledger["candidates"][0]
        kept["snapshotOutcome"] = "retained"
        cases = [
            ("duplicate", "deduplicated"),
            ("filtered", "not-retained-by-crawler"),
            ("changed", "removed-downstream-or-identity-changed"),
        ]
        for key, outcome in cases:
            row = {"origin": "crawl-accepted", "articleId": key,
                   "sourceId": "private-" + key,
                   "urlSha256": digest(("https://example.com/" + key).encode()),
                   "initialClassification": {"company": "DeepSeek", "companySlug": "deepseek"},
                   "snapshotOutcome": outcome,
                   "privateTitle": "private evidence must not be public"}
            if outcome == "deduplicated":
                row["representative"] = {field: kept[field] for field in
                    ("articleId", "sourceId", "urlSha256")}
            ledger["candidates"].append(row)
        summary = public_summary(build_report(config, registry, data, ledger=ledger))
        curr = summary["companies"][0]["currentRun"]
        fate = curr["candidateDisposition"]
        self.assertEqual(curr["crawlAcceptedCount"], 4)
        self.assertEqual(curr["retainedCount"], 1)
        self.assertEqual(fate["acceptedIdentityCount"], 4)
        self.assertEqual(fate["retainedIdentityCount"], 1)
        self.assertEqual(fate["retainedAsOriginalCompanyCount"], 1)
        self.assertEqual(fate["retainedElsewhereOrUnattributedCount"], 0)
        self.assertEqual(fate["deduplicatedIdentityCount"], 1)
        self.assertEqual(fate["deduplicatedToOriginalCompanyCount"], 1)
        self.assertEqual(fate["deduplicatedElsewhereOrUnattributedCount"], 0)
        self.assertEqual(fate["notRetainedByCrawlerCount"], 1)
        self.assertEqual(fate["removedDownstreamOrIdentityChangedCount"], 1)
        self.assertIn("not-quality-or-financing-adjudication", fate["scope"])
        for secret in ("privateTitle", "private evidence", "https://example.com/duplicate",
                       "private-duplicate", "urlSha256", "representative"):
            self.assertNotIn(secret, json.dumps(summary))
        ledger["candidates"][1].pop("representative")
        self.assertIsNone(public_summary(build_report(
            config, registry, data, ledger=ledger))["companies"][0]["currentRun"]["candidateDisposition"])

    def test_unverified_candidate_disposition_stays_unknown(self):
        config, registry, _, data, ledger = fixtures()
        self.assertIsNone(public_summary(build_report(
            config, registry, data, ledger=ledger))["companies"][0]["currentRun"]["candidateDisposition"])
        ledger["candidates"][0]["snapshotOutcome"] = "not-retained-by-crawler"
        self.assertIsNone(public_summary(build_report(
            config, registry, data, ledger=ledger))["companies"][0]["currentRun"]["candidateDisposition"])

    def test_retained_global_identity_must_not_masquerade_as_company_retention(self):
        config, registry, article, _, ledger = fixtures()
        # The same source/article URL identity survives in the final public
        # snapshot, but the final classification is not this original company.
        article["company"] = "科技产业"
        article["companySlug"] = None
        snapshot = json.dumps({"articles": [article], "articleCount": 1}).encode()
        ledger["publicationBinding"]["snapshotBytesSha256"] = digest(snapshot)
        ledger["candidates"][0]["snapshotOutcome"] = "retained"
        public = public_summary(build_report(config, registry, snapshot, ledger=ledger))
        deep = public["companies"][0]["currentRun"]
        self.assertEqual(deep["retainedCount"], 0)
        self.assertEqual(deep["candidateDisposition"]["retainedIdentityCount"], 1)
        self.assertEqual(deep["candidateDisposition"]["retainedAsOriginalCompanyCount"], 0)
        self.assertEqual(deep["candidateDisposition"]["retainedElsewhereOrUnattributedCount"], 1)
        self.assertNotIn("科技产业", json.dumps(deep["candidateDisposition"]))

    def test_raw_attributed_identity_disposition_uses_the_same_accepted_set(self):
        config, registry, _, data, ledger = fixtures()
        row = ledger["candidates"][0]
        row["initialClassification"] = {"company": "科技产业"}
        row["snapshotOutcome"] = "retained"
        report = build_report(config, registry, data, ledger=ledger)
        current = public_summary(report)["companies"][0]["currentRun"]
        self.assertEqual(current["crawlAcceptedCount"], 1)
        self.assertEqual(current["retainedCount"], 1)
        self.assertEqual(current["candidateDisposition"]["retainedAsOriginalCompanyCount"], 1)
        # The same observed identity can be attributed to another company by
        # a raw mention; that is not structured final coverage for that company.
        ledger["rawCandidates"][0]["companyMatches"].append("重点企业1")
        other = public_summary(build_report(config, registry, data, ledger=ledger))["companies"][1]["currentRun"]
        self.assertEqual(other["crawlAcceptedCount"], 1)
        self.assertEqual(other["retainedCount"], 0)
        self.assertEqual(other["candidateDisposition"]["retainedElsewhereOrUnattributedCount"], 1)

    def test_raw_only_deduplicated_candidate_is_counted(self):
        config, registry, _, data, ledger = fixtures()
        kept = ledger["candidates"][0]
        kept["snapshotOutcome"] = "retained"
        other = {"articleId": "synthetic-duplicate", "sourceId": "fixture",
                 "urlSha256": digest(b"https://example.com/duplicate")}
        ledger["candidates"].append({**other, "origin": "crawl-accepted",
            "initialClassification": {"company": "科技产业"}, "snapshotOutcome": "deduplicated",
            "representative": {k: kept[k] for k in ("articleId", "sourceId", "urlSha256")}})
        ledger["rawCandidates"].append({"sourceId": "fixture",
            "urlSha256": other["urlSha256"], "acceptedIdentity": other,
            "companyMatches": ["DeepSeek"], "companyMatchMethod": "exact-alias-title-mention-v1"})
        current = public_summary(build_report(config, registry, data, ledger=ledger))["companies"][0]["currentRun"]
        self.assertEqual(current["crawlAcceptedCount"], 2)
        self.assertEqual(current["retainedCount"], 1)
        self.assertEqual(current["candidateDisposition"]["deduplicatedToOriginalCompanyCount"], 1)
        ledger["candidates"][-1]["snapshotOutcome"] = "not-retained-by-crawler"
        self.assertIsNone(public_summary(build_report(config, registry, data, ledger=ledger))["companies"][0]["currentRun"]["candidateDisposition"])

    def test_candidate_disposition_public_projection_rejects_untrusted_fields(self):
        config, registry, _, data, ledger = fixtures()
        ledger["candidates"][0]["snapshotOutcome"] = "retained"
        report = build_report(config, registry, data, ledger=ledger)
        import copy
        self.assertIsNotNone(public_summary(report)["companies"][0]["currentRun"]["candidateDisposition"])
        for change in ({"privateTitle": "must-not-leak"}, {"retainedIdentityCount": True},
                       {"retainedIdentityCount": -1}, {"retainedIdentityCount": 9},
                       {"scope": "unreviewed"}):
            with self.subTest(change=change):
                bad = copy.deepcopy(report)
                bad["companies"][0]["currentRun"]["candidateDisposition"].update(change)
                projected = public_summary(bad)["companies"][0]["currentRun"]
                self.assertIsNone(projected["candidateDisposition"])
                self.assertNotIn("must-not-leak", json.dumps(projected))

    def removal_fixture(self):
        cfg, reg, _, data, ledger = fixtures()
        ledger["candidates"][0]["snapshotOutcome"] = "retained"
        row = {"origin": "crawl-accepted", "articleId": "private-test-identity",
               "sourceId": "private-test-source", "urlSha256": digest(b"https://example.org/held"),
               "initialClassification": {"company": "科技产业"},
               "finalStatus": "not-retained", "snapshotOutcome": "not-retained-by-crawler",
               "removedAt": "tracking-quality", "stages": [
                   {"stage": "classification-repair", "inputOccurrences": 1, "outputOccurrences": 1},
                   {"stage": "tracking-quality", "inputOccurrences": 1, "outputOccurrences": 0}],
               "trackingQualityEvaluations": [{"privateScore": 19}]}
        ledger["candidates"].append(row)
        ledger["rawCandidates"].append({"sourceId": row["sourceId"], "urlSha256": row["urlSha256"],
            "acceptedIdentity": {k: row[k] for k in ("articleId", "sourceId", "urlSha256")},
            "companyMatches": ["DeepSeek"], "companyMatchMethod": "exact-alias-title-mention-v1"})
        return cfg, reg, data, ledger, row

    def test_crawler_removal_stage_binds_to_accepted_dispositions(self):
        cfg, reg, data, ledger, _ = self.removal_fixture()
        current = public_summary(build_report(cfg, reg, data, ledger=ledger))["companies"][0]["currentRun"]
        self.assertEqual(current["candidateDisposition"]["notRetainedByCrawlerCount"], 1)
        counts = current["crawlerRemovalStages"]["counts"]
        self.assertEqual(counts["tracking-quality"], 1)
        self.assertEqual(sum(counts.values()), 1)
        for secret in ("private-test-identity", "private-test-source", "privateScore", "https://example.org/held"):
            self.assertNotIn(secret, json.dumps(current))

    def test_tracking_quality_reason_counts_bind_to_removal_stage(self):
        config, registry, data, ledger, row = self.removal_fixture()
        row["trackingQualityEvaluations"] = [{
            "score": 19, "minimumScore": 31, "relevant": False,
            "gateApplicable": True, "decision": "rejected",
            "reasonCodes": ["irrelevant-to-track", "below-minimum-score"],
            "occurrences": 1, "privateTitle": "must-never-leak",
        }]
        current = public_summary(build_report(
            config, registry, data, ledger=ledger))["companies"][0]["currentRun"]
        self.assertEqual(current["trackingQualityReasonCounts"]["counts"]["bothCount"], 1)
        self.assertEqual(current["crawlerRemovalStages"]["counts"]["tracking-quality"], 1)
        self.assertNotIn("must-never-leak", json.dumps(current))
        self.assertNotIn("19", json.dumps(current["trackingQualityReasonCounts"]))
        row["trackingQualityEvaluations"] = [{"privateScore": 19}]
        current = public_summary(build_report(
            config, registry, data, ledger=ledger))["companies"][0]["currentRun"]
        self.assertEqual(current["trackingQualityReasonCounts"]["counts"]["unknownCount"], 1)

    def test_removal_stage_missing_mismatched_or_reappearing_is_unknown(self):
        import copy
        cfg, reg, data, ledger, row = self.removal_fixture()
        for change in (
            {"stages": []}, {"removedAt": "source-quarantine"},
            {"stages": [{"stage": "unknown-private-stage", "inputOccurrences": 1, "outputOccurrences": 0}],
             "removedAt": "unknown-private-stage"},
            {"stages": row["stages"] + [{"stage": "title-dedup", "inputOccurrences": 1, "outputOccurrences": 1}]},
            {"stages": [{"stage": "tracking-quality", "inputOccurrences": True, "outputOccurrences": 0}]},
        ):
            with self.subTest(change=change):
                trial = copy.deepcopy(ledger)
                trial["candidates"][-1].update(change)
                current = public_summary(build_report(cfg, reg, data, ledger=trial))["companies"][0]["currentRun"]
                self.assertEqual(current["crawlerRemovalStages"]["counts"]["unknown"], 1)
                self.assertNotIn("unknown-private-stage", json.dumps(current))

    def test_conflicting_removal_stage_rows_are_unknown(self):
        cfg, reg, data, ledger, row = self.removal_fixture()
        ledger["candidates"].append({**row, "removedAt": "source-quarantine",
            "stages": [{"stage": "source-quarantine", "inputOccurrences": 1, "outputOccurrences": 0}]})
        current = public_summary(build_report(cfg, reg, data, ledger=ledger))["companies"][0]["currentRun"]
        self.assertEqual(current["crawlerRemovalStages"]["counts"]["unknown"], 1)

    def test_removal_stage_projection_rejects_extra_fields_and_nonconservation(self):
        import copy
        cfg, reg, data, ledger, _ = self.removal_fixture()
        report = build_report(cfg, reg, data, ledger=ledger)
        for change in ({"private-stage": 1}, {"tracking-quality": True},
                       {"tracking-quality": -1}, {"tracking-quality": 2}):
            with self.subTest(change=change):
                bad = copy.deepcopy(report)
                bad["companies"][0]["currentRun"]["crawlerRemovalStages"]["counts"].update(change)
                current = public_summary(bad)["companies"][0]["currentRun"]
                self.assertIsNone(current["crawlerRemovalStages"])
                self.assertNotIn("private-stage", json.dumps(current))
        ledger["publicationBinding"]["snapshotBytesSha256"] = "0" * 64
        self.assertIsNone(public_summary(build_report(cfg, reg, data, ledger=ledger))["companies"][0]["currentRun"])

    def test_embedded_direct_source_stages_do_not_claim_a_bound_candidate_ledger(self):
        config, registry, _, data, _ = fixtures()
        snapshot = json.loads(data)
        specs = [{"kind": "cardopt", "family": "expanded", "company": "重点企业1"},
                 {"kind": "deep", "family": "changelog", "company": "DeepSeek"}]
        def source(kind, name, count):
            return {"id": "prelisting-direct-" + kind, "company": name,
                    "adapter": "prelisting-direct-v1", "status": "ok",
                    "lastAttemptAt": "2026-12-05T05:56:00Z",
                    "indexFetch": {"status": "ok", "http": "200", "curlExit": 0,
                                   "privateUrl": "https://example.com?token=secret"},
                    "discovered": count, "detailAttempted": count,
                    "detailFetchSucceeded": count, "detailParsedAccepted": count,
                    "accepted": count, "rejectedByReason": {},
                    "privateRawCandidate": "must-not-leak"}
        snapshot["sourceStatus"] = [source("cardopt", "重点企业1", 1),
                                    source("deep", "DeepSeek", 0)]
        report = build_report(config, registry, json.dumps(snapshot).encode(),
                              direct_source_specs=specs)
        summary = public_summary(report)
        stage = summary["embeddedDirectSourceStages"]
        self.assertEqual(stage["sourceCount"], 2)
        self.assertEqual(stage["indexFetchSuccessCount"], 2)
        self.assertEqual(stage["articleProducingSourceCount"], 1)
        self.assertEqual(stage["detailParsedAcceptedCount"], 1)
        self.assertFalse(summary["summary"]["currentRunLedgerBound"])
        self.assertIsNone(summary["companies"][0]["currentRun"])
        self.assertIn("not-current-run-ledger", stage["scope"])
        for forbidden in ("privateUrl", "privateRawCandidate", "token=secret",
                          "rawCandidates", "candidateLedger"):
            self.assertNotIn(forbidden, json.dumps(summary))

        old = snapshot["sourceStatus"][0]
        old.update(status="empty", discovered=0, detailAttempted=0,
                   detailFetchSucceeded=0, detailParsedAccepted=0, accepted=0,
                   indexSummary={"scopedDetailUrls": 2, "indexOutsideWindow": 2,
                                 "eligibleForDetail": 0})
        stage = public_summary(build_report(config, registry, json.dumps(snapshot).encode(),
                direct_source_specs=specs))["embeddedDirectSourceStages"]
        self.assertEqual(stage["historicalOnlySourceCount"], 1)
        self.assertEqual(stage["articleProducingSourceCount"], 0)

    def test_reviewed_document_receipt_never_counts_as_an_index_fetch(self):
        config, registry, _, data, _ = fixtures()
        snapshot = json.loads(data)
        specs = [{"kind": "lingchuanbda", "family": "reviewed-document", "company": "重点企业1"}]
        snapshot["sourceStatus"] = [{
            "id": "prelisting-direct-lingchuanbda", "company": "重点企业1",
            "adapter": "prelisting-direct-v1", "status": "ok",
            "lastAttemptAt": "2026-12-05T05:56:00Z",
            "scanScope": "exact-reviewed-document", "robotsAllowed": True,
            "documentFetch": {"status": "ok", "http": "200", "curlExit": 0,
                              "privateUrl": "must-not-leak"},
            "discovered": 1, "detailAttempted": 1, "detailFetchSucceeded": 1,
            "detailParsedAccepted": 1, "accepted": 1,
        }]
        projected = public_summary(build_report(config, registry, json.dumps(snapshot).encode(),
                                               direct_source_specs=specs))
        stage = projected["embeddedDirectSourceStages"]
        self.assertEqual(stage["sourceCount"], 1)
        self.assertEqual(stage["indexSourceCount"], 0)
        self.assertEqual(stage["indexFetchSuccessCount"], 0)
        self.assertEqual(stage["reviewedDocumentSourceCount"], 1)
        self.assertEqual(stage["reviewedDocumentFetchSuccessCount"], 1)
        self.assertNotIn("must-not-leak", json.dumps(projected))
        snapshot["sourceStatus"][0]["robotsAllowed"] = False
        stage = public_summary(build_report(config, registry, json.dumps(snapshot).encode(),
                              direct_source_specs=specs))["embeddedDirectSourceStages"]
        self.assertEqual(stage["reviewedDocumentFetchSuccessCount"], 0)

    def test_embedded_source_stages_fail_closed_on_stale_missing_or_ambiguous_evidence(self):
        config, registry, _, data, _ = fixtures()
        snapshot = json.loads(data)
        spec = [{"kind": "deep", "family": "changelog", "company": "DeepSeek"}]
        healthy = {"id": "prelisting-direct-deep", "company": "DeepSeek",
                   "adapter": "prelisting-direct-v1", "status": "ok",
                   "lastAttemptAt": "2026-12-05T05:58:00Z",
                   "indexFetch": {"status": "ok", "http": "200", "curlExit": 0},
                   "discovered": 0, "detailAttempted": 0, "detailFetchSucceeded": 0,
                   "detailParsedAccepted": 0, "accepted": 0}
        def inspect(rows):
            snapshot["sourceStatus"] = rows
            result = build_report(config, registry, json.dumps(snapshot).encode(),
                                  direct_source_specs=spec)
            self.assertFalse(result["summary"]["currentRunLedgerBound"])
            return public_summary(result)["embeddedDirectSourceStages"]
        self.assertEqual(inspect([healthy])["indexFetchSuccessCount"], 1)
        self.assertIsNone(inspect([]))
        self.assertIsNone(inspect([healthy, healthy]))
        for override in ({"company": "重点企业1"},
                         {"lastAttemptAt": "2026-12-04T00:00:00Z"},
                         {"accepted": True},
                         {"detailFetchSucceeded": 1},
                         {"status": "unknown"}):
            with self.subTest(override=override):
                self.assertIsNone(inspect([{**healthy, **override}]))

        # In a completed full refresh, the stage source-status clock can
        # legitimately be later than the article JSON generatedAt clock.
        later = {**healthy, "lastAttemptAt": "2026-12-05T06:02:00Z"}
        self.assertIsNone(inspect([later]))
        snapshot["refreshAudit"] = {"pipelineCompleted": True,
                                    "completedAt": "2026-12-05T06:03:00Z"}
        observed = inspect([later])
        self.assertEqual(observed["stageEvidenceClock"], "2026-12-05T06:03:00+00:00")
        self.assertEqual(observed["indexFetchSuccessCount"], 1)
        snapshot["refreshAudit"]["completedAt"] = "2026-12-05T09:30:00Z"
        self.assertIsNone(inspect([later]))

    def test_parser_acceptance_does_not_prove_body_fetch_or_new_article(self):
        ledger = fixtures()[-1]
        ledger["candidates"].append({**ledger["candidates"][0], "origin": "baseline"})
        result = self.report(ledger=ledger)["companies"][0]["currentRun"]
        self.assertEqual(result["parsedAcceptedCount"], 1)
        self.assertEqual(result["crawlAcceptedCount"], 1)
        self.assertEqual(result["retainedCount"], 1)
        self.assertEqual(result["retainedNewIdentityCount"], 0)
        self.assertIsNone(result["fetchSucceededCount"])
        ledger["rawCandidates"][0]["detailFetchSucceeded"] = True
        self.assertEqual(self.report(ledger=ledger)["companies"][0]["currentRun"]["fetchSucceededCount"], 1)

    def test_baseline_only_never_counted_as_current_crawl(self):
        ledger = fixtures()[-1]
        ledger["candidates"][0]["origin"] = "baseline"
        ledger["rawCandidates"] = []
        row = self.report(ledger=ledger)["companies"][0]
        self.assertEqual(row["snapshotRetainedCount"], 1)
        self.assertEqual(row["currentRun"]["retainedCount"], 0)
        self.assertEqual(row["currentRun"]["crawlAcceptedCount"], 0)

    def test_old_raw_format_retains_unknown_discovery(self):
        ledger = fixtures()[-1]
        del ledger["rawCandidates"][0]["companyMatches"]
        row = self.report(ledger=ledger)["companies"][0]
        self.assertIsNone(row["currentRun"]["discoveredCount"])
        self.assertIsNone(row["currentRun"]["parsedAcceptedCount"])
        self.assertEqual(row["currentRun"]["crawlAcceptedCount"], 1)

    def test_title_mentions_do_not_create_retained_entity_coverage(self):
        config, registry, article, _, _ = fixtures()
        article["company"] = "另一家公司"
        article["companySlug"] = "another-company"
        article["companyCandidateSlugs"] = ["deepseek"]
        data = json.dumps({"articles": [article], "articleCount": 1}).encode()
        row = build_report(config, registry, data)["companies"][0]
        self.assertEqual(row["snapshotRetainedCount"], 0)
        self.assertEqual(row["snapshotTitleMentionOnlyCount"], 1)

    def test_display_requires_exact_snapshot_and_a_successful_company_page(self):
        _, _, article, data, _ = fixtures()
        receipt = {"schemaVersion": 1, "kind": "prelisting-company-display",
                   "canonicalSnapshotVerified": True, "stableDeploymentVerified": True,
                   "deployedArticlesSha256": digest(data), "deploymentRunId": "gha:123:1:pages-deploy",
                   "observedAt": "2026-12-05T06:10:00Z", "perCompany": [{
                       "company": "DeepSeek", "companySlug": "deepseek",
                       "pageUrl": "https://vciq.github.io/companies/deepseek/",
                       "companyVisible": True,
                       "fetchedAt": "2026-12-05T06:09:00Z", "status": 200,
                       "pageSha256": "b" * 64, "observedArticleIds": [],
                       "observedArticleUrls": [article["source"]["url"]]}]}
        report = self.report(display_receipt=receipt)
        self.assertEqual(report["companies"][0]["displayedCount"], 1)
        self.assertIsNone(report["companies"][1]["displayedCount"])
        self.assertFalse(report["summary"]["displayCoverageComplete"])
        receipt["perCompany"][0]["pageUrl"] = "https://vciq.github.io/companies/unrelated-company/"
        self.assertIsNone(self.report(display_receipt=receipt)["companies"][0]["displayedCount"])
        receipt["perCompany"][0]["pageUrl"] = "https://vciq.github.io/companies/deepseek/"
        receipt["perCompany"][0]["status"] = 404
        self.assertIsNone(self.report(display_receipt=receipt)["companies"][0]["displayedCount"])
        receipt["perCompany"][0]["status"] = 200
        receipt["deployedArticlesSha256"] = "c" * 64
        self.assertIsNone(self.report(display_receipt=receipt)["companies"][0]["displayedCount"])

    def test_conflicting_registered_slug_cannot_fall_back_to_company_name(self):
        config, registry, article, _, _ = fixtures()
        article["companySlug"] = "another-company"
        data = json.dumps({"articles": [article], "articleCount": 1}).encode()
        self.assertEqual(build_report(config, registry, data)["companies"][0]["snapshotRetainedCount"], 0)

    def test_parser_and_crawler_changed_identities_are_not_double_counted(self):
        ledger = fixtures()[-1]
        ledger["rawCandidates"][0]["acceptedIdentity"]["articleId"] = "parser-id"
        result = self.report(ledger=ledger)["companies"][0]["currentRun"]
        self.assertEqual(result["parsedAcceptedCount"], 1)
        self.assertEqual(result["crawlAcceptedCount"], 1)
        self.assertEqual(result["retainedCount"], 1)

    def test_scope_and_english_word_boundaries(self):
        config, registry, _, _, _ = fixtures()
        companies = companies_for(config, registry)
        self.assertEqual(title_company_mentions("DeepSeekAI 与 OldDeepSeek", companies), [])
        self.assertEqual(title_company_mentions("DeepSeek 发布", companies), ["DeepSeek"])
        config["tracks"][1]["sampleCompanies"][0] = "DeepSeek"
        with self.assertRaises(ValueError):
            companies_for(config, registry)

    def test_raw_attribution_keeps_private_text_hashed(self):
        config, registry, _, _, _ = fixtures()
        ledger = CandidateLedger("2026-12-05T06:00:00Z")
        title = "DeepSeek 私有正文不能被复制"
        with patch("tools.article_candidate_ledger.configured_companies",
                   return_value=tuple(companies_for(config, registry))):
            ledger.raw("s", 1, title, "https://example.com/signed?token=secret", "parser-accepted")
            ledger.raw("direct", 1, "", "https://example.com/x", "detail-fetch-error",
                       company_matches=["DeepSeek"], detail_fetch_succeeded=False)
        self.assertEqual(ledger.raw_candidates[0]["companyMatches"], ["DeepSeek"])
        self.assertNotIn("detailFetchSucceeded", ledger.raw_candidates[0])
        self.assertFalse(ledger.raw_candidates[1]["detailFetchSucceeded"])
        self.assertNotIn(title, json.dumps(ledger.raw_candidates, ensure_ascii=False))
        self.assertNotIn("token=secret", json.dumps(ledger.raw_candidates))


class FinalRetainedProjectionTest(unittest.TestCase):
    def test_both_finalizers_recount_neighbouring_state_without_advancing_history(self):
        for module in (finalize_full_refresh, finalize_frequent_refresh):
            with self.subTest(module=module.__name__), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                article_path = root / "articles.json"
                state_path = root / "source_health.json"
                snapshot = {"generatedAt": "2026-12-05T06:00:00Z", "articleCount": 1,
                            "articles": [{"id": "b", "sourceId": "b", "publishedAt": "2026-12-05"}],
                            "sourceStatus": []}
                state = {"generatedAt": "prior", "sources": {
                    "a": {"publishedCount": 8, "retainedCount": 8, "consecutiveFailures": 2},
                    "b": {"publishedCount": 0, "retainedCount": 0}}}
                article_path.write_text(json.dumps(snapshot))
                state_path.write_text(json.dumps(state))
                with patch.object(module, "ARTICLES_PATH", article_path), \
                     patch.object(module, "BASELINE_PATH", root / "absent-baseline.json"):
                    if module is finalize_full_refresh:
                        with patch.object(module, "load_disclosure_snapshot", return_value={}):
                            module.main()
                    else:
                        module.main()
                result = json.loads(state_path.read_text())
                self.assertEqual(result["sources"]["a"]["retainedCount"], 0)
                self.assertEqual(result["sources"]["b"]["retainedCount"], 1)
                self.assertEqual(result["sources"]["a"]["publishedCount"], 8)
                self.assertEqual(result["sources"]["a"]["consecutiveFailures"], 2)
                self.assertEqual(result["generatedAt"], "prior")

    def test_missing_neighbour_state_does_not_create_or_touch_repository_health(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "articles.json"
            self.assertFalse(reconcile_retained_snapshot(path, {"articles": []}))
            self.assertFalse(path.with_name("source_health.json").exists())


if __name__ == "__main__":
    unittest.main()
