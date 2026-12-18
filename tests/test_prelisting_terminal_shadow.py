"""Offline tests of the runner-private terminal replay, not publication evidence."""
import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from tests.test_prelisting_independent_index import COMPANIES, DAY, row, snapshot
from tools import prelisting_terminal_shadow as shadow
from tools.snapshot_retention import apply_retention


class TerminalShadowTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
