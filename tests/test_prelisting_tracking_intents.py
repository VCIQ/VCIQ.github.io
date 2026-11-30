from __future__ import annotations

import copy
import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from tools import backfill_prelisting_tracking_intents as repair
from tools import entity_resolution
from tools import institution_identity
from tools import manual_tracking as manual

ROOT = Path(__file__).resolve().parents[1]
NOW = "2026-11-30T14:10:49+00:00"


class PrelistingTrackingIntentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = json.loads((ROOT / "tests/fixtures/prelisting_tracking_intents_backfill_input.json")
                             .read_text(encoding="utf-8"))
        cls.config = fixture["config"]
        cls.legacy = fixture["intents"]
        # Freeze every identity/authorization input, while retaining the actual
        # actor check, resolver, strict batch writer and reconciliation logic.
        # New production registry identities must not change this test's counts.
        with tempfile.TemporaryDirectory() as directory, ExitStack() as patches:
            root = Path(directory)
            files = {
                "config/user_tracking.json": fixture["config"],
                "config/tracking_capture_inbox.json": fixture["inbox"],
                "config/tracking_intents.json": fixture["intents"],
                "config/tracking_admins.json": fixture["admins"],
                "config/company_registry.json": fixture["companyRegistry"],
                "public/data/people.json": fixture["people"],
                "config/entity_resolution_decisions.json": fixture["decisions"],
                "config/tracking_auto_discovery.json": fixture["autoDiscovery"],
                "config/institution_rankings.json": fixture["institutionRankings"],
                "config/institution_entity_aliases.json": fixture["institutionAliases"],
                "config/institution_identity_overrides.json": fixture["institutionOverrides"],
            }
            for path, payload in files.items():
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            catalog = root / "lib/catalog-data.ts"
            catalog.parent.mkdir(parents=True, exist_ok=True)
            catalog.write_text(fixture["institutionCatalog"], encoding="utf-8")
            for module, paths in (
                (manual, {"TRACKING_PATH": "config/user_tracking.json",
                          "INBOX_PATH": "config/tracking_capture_inbox.json",
                          "INTENTS_PATH": "config/tracking_intents.json",
                          "ADMINS_PATH": "config/tracking_admins.json",
                          "COMPANY_REGISTRY_PATH": "config/company_registry.json",
                          "PEOPLE_PATH": "public/data/people.json"}),
                (entity_resolution, {"TRACKING_PATH": "config/user_tracking.json",
                                     "DECISIONS_PATH": "config/entity_resolution_decisions.json",
                                     "COMPANY_REGISTRY_PATH": "config/company_registry.json",
                                     "PEOPLE_PATH": "public/data/people.json"}),
                (institution_identity, {"RANKINGS_PATH": "config/institution_rankings.json",
                                        "ALIASES_PATH": "config/institution_entity_aliases.json",
                                        "CATALOG_PATH": "lib/catalog-data.ts",
                                        "OVERRIDES_PATH": "config/institution_identity_overrides.json"}),
            ):
                for attribute, path in paths.items():
                    patches.enter_context(patch.object(module, attribute, root / path))
            patches.enter_context(patch.object(repair, "ROOT", root))
            # Recommendations are UI suggestions, outside the writer and guards.
            patches.enter_context(patch.object(manual, "recommendations", return_value=[]))
            cls.prepared = repair.prepare(
                cls.config, fixture["inbox"], cls.legacy,
                "VCIQ", NOW, verify_reconciliation=True)

    def test_follow_only_backfill_preserves_old_approvals_and_rejection(self):
        after = self.prepared["intents"]
        self.assertEqual(after["entities"][:len(self.legacy["entities"])], self.legacy["entities"])
        self.assertEqual(after["memberships"][:len(self.legacy["memberships"])], self.legacy["memberships"])
        rejected = next(m for m in after["memberships"] if m["id"] == "membership-dc1bb703a71f734a6ec9")
        self.assertEqual(rejected["state"], "rejected")
        self.assertEqual(self.prepared["report"]["addedCounts"], {"entities": 50, "memberships": 51})
        self.assertEqual(self.prepared["report"]["companyIdentityStates"], {"complete": 1, "needs_enrichment": 41})
        self.assertFalse(self.prepared["report"]["runtimeConfigurationChanged"])
        self.assertFalse(self.prepared["report"]["captureInboxChanged"])
        self.assertEqual(self.prepared["report"]["financingAdjudicationsWritten"], 0)
        self.assertEqual(self.prepared["report"]["baseIntentsBlob"],
                         repair.git_blob_sha(repair.encode(self.legacy)))

    def test_later_retry_and_real_reconciliation_preserve_all_42_scopes(self):
        self.assertTrue(self.prepared["report"]["idempotent"])
        result = self.prepared["report"]["reconciliation"]
        self.assertTrue(result["performed"])
        self.assertTrue(result["stable"])
        self.assertTrue(result["all42FollowsPreserved"])
        self.assertTrue(result["priorVetoesPreserved"])
        self.assertEqual(result["secondRounds"], 0)

    def test_runtime_name_replacement_cannot_expand_the_confirmed_scope(self):
        config = copy.deepcopy(self.config)
        track = next(t for t in config["tracks"] if t["slug"] == "track-jq5v2n")
        track["sampleCompanies"][1] = "未被确认的另一对象"
        with self.assertRaisesRegex(ValueError, "confirmed company list changed"):
            repair.requests_for(config)

    def test_source_identity_or_exact_query_change_is_rejected(self):
        config = copy.deepcopy(self.config)
        source = next(s for s in config["sources"] if s["id"] == repair.SOURCE_IDS[0])
        source["url"] = source["url"].replace("%22DeepSeek%22", "DeepSeek")
        with self.assertRaisesRegex(ValueError, "exact confirmed company terms"):
            repair.requests_for(config)

    def test_unrelated_approval_rejection_or_row_order_change_is_rejected(self):
        for mutation in ("approval", "rejection", "order"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(self.legacy)
                if mutation == "approval":
                    member = next(m for m in changed["memberships"] if "manualDecision" in m)
                    member["manualDecision"]["at"] = NOW
                elif mutation == "rejection":
                    member = next(m for m in changed["memberships"] if m["state"] == "rejected")
                    member["state"] = "active"
                else:
                    changed["memberships"].reverse()
                with self.assertRaisesRegex(ValueError, "altered or reordered"):
                    repair.append_only_delta(self.legacy, changed)


if __name__ == "__main__":
    unittest.main()
