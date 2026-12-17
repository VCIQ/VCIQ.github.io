"""Offline tests of the runner-private terminal replay, not publication evidence."""
import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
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

    def test_production_terminal_cannot_stage_validation_index(self):
        with patch.dict(shadow.os.environ, {"GITHUB_WORKFLOW": "Scheduled sync",
                                           "GITHUB_EVENT_NAME": "schedule"}):
            with self.assertRaisesRegex(ValueError, "isolated read-only"):
                shadow.terminal_cli("b"*40, "initial", stage_index=True)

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
        final["sourceStatus"] = [{"id": "disabled", "status": "disabled"}]
        final_bytes = json.dumps(final).encode()
        core = snapshot([])
        now = "2026-12-17T00:00:00Z"
        rows = [row("approved", sourceId="prelisting-direct-approved", lastVerifiedAt=now),
                row("disabled", sourceId="disabled", lastVerifiedAt=now),
                row("quarantine", sourceId="quarantine", lastVerifiedAt=now),
                row("history", lastVerifiedAt="2026-12-16T00:00:00Z")]
        cap = {"observedAt": now, "coreSnapshotSha256": hashlib.sha256(core).hexdigest(),
               "rows": rows}
        envelope = shadow.make_handoff(cap, core, "a"*64, "b"*40)
        # Synthetic direct-route verification isolates the final selection rule;
        # this does not establish that any real source passed current review.
        with patch.object(shadow.handoff, "prepare_capacity_rows", return_value={"rows": rows}), \
             patch.object(shadow.prelisting_direct_sources, "verified_company_attribution", return_value=True), \
             patch.object(shadow.migrate_article_entities, "migrate", side_effect=lambda p,*a,**k:(p, {})), \
             patch.object(shadow.enrich_tracking_snapshot, "enrich", side_effect=lambda p,*a:p), \
             patch.object(shadow.source_evidence, "enrich_article_sources", side_effect=lambda r:r), \
             patch.object(shadow.article_publication_gate, "filter_publishable_articles", side_effect=lambda r:(r, {})):
            result = shadow.build_shadow(envelope, final_bytes, baseline="b"*40,
                policy="a"*64, final_policy="c"*64, day=DAY, tracking={},
                companies=COMPANIES, company_route_slugs=set(), quarantined={"quarantine"})
        self.assertEqual([r["article"]["id"] for r in result["rows"]], ["article-approved"])
        self.assertEqual(result["rows"][0]["origin"], "capacity")


if __name__ == "__main__":
    unittest.main()
