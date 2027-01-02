from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.entity_resolution import resolve_entity
from tools.reconcile_entity_resolution import reconcile_payloads, stabilize_payloads


DECISIONS = {
    "schemaVersion": 1,
    "decisions": {
        "github": {
            "status": "resolved",
            "requestedType": "company",
            "entityType": "company",
            "canonicalName": "GitHub",
            "targetId": "company:github",
            "confidence": "verified",
            "aliases": [],
            "note": "人工确认。",
        },
        "typescript": {
            "status": "resolved",
            "requestedType": "company",
            "entityType": "topic",
            "canonicalName": "TypeScript",
            "targetId": "topic:typescript",
            "confidence": "verified",
            "aliases": [],
            "note": "编程语言。",
        },
        "matt": {
            "status": "review",
            "requestedType": "company",
            "entityType": "person",
            "canonicalName": "Matt",
            "targetId": "",
            "confidence": "low",
            "aliases": [],
            "note": "需要补齐完整姓名。",
        },
    },
}

SOURCE = {
    "title": "20万星里程碑达成！GitHub 技能包走红",
    "summary": "TypeScript 圈大佬、AI 工程化先锋 Matt Pocock 发布开源项目。",
    "sourceName": "专业媒体",
    "channel": "technology",
    "channelLabel": "新兴科技",
    "eventType": "公司动态",
    "url": "https://example.com/article",
}


class EntityResolutionTests(unittest.TestCase):
    def test_human_decisions_reclassify_and_hold_ambiguous_names(self) -> None:
        topic = resolve_entity(
            "company",
            "TypeScript",
            SOURCE,
            decisions_payload=DECISIONS,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(topic.status, "resolved")
        self.assertEqual(topic.entityType, "topic")
        self.assertTrue(topic.reclassified)

        ambiguous = resolve_entity(
            "company",
            "Matt",
            SOURCE,
            decisions_payload=DECISIONS,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(ambiguous.status, "review")
        self.assertEqual(ambiguous.source, "human-decision")

    def test_formal_people_override_wrong_requested_type(self) -> None:
        resolution = resolve_entity(
            "company",
            "Sam Altman",
            {"title": "OpenAI CEO Sam Altman speaks"},
            decisions_payload={"decisions": {}},
            company_registry_payload={"companies": []},
            people_payload={
                "people": [
                    {
                        "slug": "sam-altman",
                        "name": "Sam Altman",
                        "englishName": "Sam Altman",
                    }
                ]
            },
            tracking_payload={"tracks": []},
        )
        self.assertEqual(resolution.status, "resolved")
        self.assertEqual(resolution.entityType, "person")
        self.assertEqual(resolution.targetId, "person:sam-altman")

    def test_unknown_company_requires_local_company_context(self) -> None:
        resolved = resolve_entity(
            "company",
            "Polymarket",
            {
                "title": "预测市场平台 Polymarket 洽谈融资",
                "summary": "Polymarket 是预测市场创业公司。",
            },
            decisions_payload={"decisions": {}},
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(resolved.status, "resolved")
        self.assertEqual(resolved.entityType, "company")

        review = resolve_entity(
            "company",
            "UnclearName",
            {"title": "UnclearName appears in a list"},
            decisions_payload={"decisions": {}},
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(review.status, "review")

    def test_reconciliation_moves_topics_and_removes_review_items(self) -> None:
        config = {
            "schemaVersion": 1,
            "tracks": [
                {
                    "slug": "ai",
                    "name": "AI / AGI",
                    "enabled": True,
                    "custom": False,
                    "keywords": [],
                    "people": [],
                    "sampleCompanies": ["GitHub", "TypeScript", "Matt"],
                }
            ],
            "listedCompanies": [],
            "sources": [],
        }
        records = []
        for index, name in enumerate(("GitHub", "TypeScript", "Matt"), start=1):
            records.append(
                {
                    "id": f"capture-{index}",
                    "entityType": "company",
                    "canonicalName": name,
                    "rawSelection": name,
                    "aliases": [],
                    "trackSlugs": ["ai"],
                    "trackNames": ["AI / AGI"],
                    "source": SOURCE,
                    "capturedAt": "2026-08-06T00:50:19Z",
                    "capturedBy": "VCIQ",
                    "status": "applied",
                    "appliedTo": ["ai:sampleCompanies"],
                    "reasons": [],
                    "note": "",
                }
            )
        inbox = {"schemaVersion": 1, "generatedAt": "", "records": records}

        next_config, next_inbox, stats = reconcile_payloads(
            config,
            inbox,
            decisions_payload=DECISIONS,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
        )
        track = next_config["tracks"][0]
        self.assertEqual(track["sampleCompanies"], ["GitHub"])
        self.assertEqual(track["keywords"], ["TypeScript"])
        self.assertEqual(track["people"], [])
        self.assertEqual(stats["review"], 1)
        self.assertEqual(stats["reclassified"], 2)

        by_name = {record["rawSelection"]: record for record in next_inbox["records"]}
        self.assertEqual(by_name["GitHub"]["status"], "applied")
        self.assertEqual(by_name["TypeScript"]["entityType"], "topic")
        self.assertEqual(by_name["TypeScript"]["status"], "applied")
        self.assertEqual(by_name["Matt"]["status"], "queued")
        self.assertEqual(by_name["Matt"]["appliedTo"], [])

        fixed_config, fixed_inbox, _ = reconcile_payloads(
            next_config,
            next_inbox,
            decisions_payload=DECISIONS,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
        )
        self.assertEqual(fixed_config, next_config)
        self.assertEqual(fixed_inbox, next_inbox)

    def test_expired_auto_capture_stabilizes_without_replay_and_allows_fresh_evidence(self) -> None:
        name = "Retired Topic"
        config = {
            "schemaVersion": 1,
            "tracks": [{
                "slug": "ai", "name": "AI", "enabled": True, "custom": False,
                "keywords": [], "people": [], "sampleCompanies": [],
            }],
            "listedCompanies": [], "sources": [],
        }
        record = {
            "id": "capture-retired-topic",
            "entityType": "topic",
            "rawSelection": name,
            "canonicalName": name,
            "aliases": [],
            "trackSlugs": ["ai"],
            "trackNames": ["AI"],
            "source": {"title": "Historical automatic topic"},
            "capturedBy": "automatic-discovery",
            "capturedAt": "2026-07-01T00:00:00Z",
            "status": "applied",
            "appliedTo": ["ai:keywords"],
        }
        inbox = {"schemaVersion": 1, "generatedAt": "", "records": [record]}
        decisions = {"decisions": {
            "retired topic": {
                "status": "resolved", "requestedType": "topic",
                "entityType": "topic", "canonicalName": name,
                "targetId": "topic:retired-topic", "confidence": "verified",
                "aliases": [],
            }
        }}
        ledger = {
            "schemaVersion": 1, "added": [], "removed": [],
            "expired": [{
                "track": "ai", "kind": "keywords", "value": name,
                "expiredAt": "2026-10-28T00:00:00+00:00",
            }],
        }

        def run(proposed_inbox, proposed_ledger=ledger):
            return stabilize_payloads(
                config, proposed_inbox, decisions_payload=decisions,
                company_registry_payload={"companies": []},
                people_payload={"people": []},
                auto_discovery_payload=proposed_ledger,
            )

        cleaned, resolved_inbox, _ = run(inbox)
        self.assertEqual(cleaned["tracks"][0]["keywords"], [])
        self.assertEqual(resolved_inbox["records"][0]["appliedTo"], [])
        self.assertEqual(resolved_inbox["records"][0]["status"], "dismissed")
        fixed, fixed_inbox, stats = stabilize_payloads(
            cleaned, resolved_inbox, decisions_payload=decisions,
            company_registry_payload={"companies": []},
            people_payload={"people": []}, auto_discovery_payload=ledger,
        )
        self.assertEqual(stats["rounds"], 0)
        self.assertEqual(fixed, cleaned)
        self.assertEqual(fixed_inbox, resolved_inbox)

        fresh_capture = {"records": [{**record, "capturedAt": "2026-10-29T00:00:00Z"}]}
        fresh, fresh_inbox, _ = run(fresh_capture)
        self.assertEqual(fresh["tracks"][0]["keywords"], [name])
        self.assertEqual(fresh_inbox["records"][0]["status"], "applied")

        owner_capture = {"records": [{**record, "capturedBy": "VCIQ"}]}
        owner, _, _ = run(owner_capture)
        self.assertEqual(owner["tracks"][0]["keywords"], [name])

        readded = {**ledger, "added": [{
            "track": "ai", "kind": "keywords", "value": name,
            "addedAt": "2026-10-29T00:00:00Z",
        }]}
        refreshed, _, _ = run(inbox, readded)
        self.assertEqual(refreshed["tracks"][0]["keywords"], [name])

    def test_reconciliation_does_not_replay_seed_governance_tombstones(self) -> None:
        bad_name = "Massachusetts Governo Chris Ballance"
        decisions = {
            "decisions": {
                "massachusetts governo chris ballance": {
                    "status": "resolved",
                    "requestedType": "person",
                    "entityType": "person",
                    "canonicalName": bad_name,
                    "targetId": "person:stale-invalid-capture",
                    "confidence": "verified",
                    "aliases": [],
                    "note": "Synthetic stale capture for fixed-point regression.",
                }
            }
        }
        config = {
            "schemaVersion": 1,
            "tracks": [
                {
                    "slug": "fusion",
                    "name": "Fusion",
                    "enabled": True,
                    "custom": False,
                    "keywords": [],
                    "people": [],
                    "sampleCompanies": [],
                }
            ],
            "listedCompanies": [],
            "sources": [],
        }
        inbox = {
            "schemaVersion": 1,
            "generatedAt": "",
            "records": [
                {
                    "id": "capture-invalid-person",
                    "entityType": "person",
                    "canonicalName": bad_name,
                    "rawSelection": bad_name,
                    "aliases": [],
                    "trackSlugs": ["fusion"],
                    "trackNames": ["Fusion"],
                    "source": {"title": "Stale automatic discovery"},
                    "capturedAt": "2026-09-12T21:20:00Z",
                    "capturedBy": "automatic-discovery",
                    "status": "applied",
                    "appliedTo": ["fusion:people"],
                    "reasons": [],
                    "note": "",
                }
            ],
        }
        ledger = {
            "schemaVersion": 1,
            "added": [],
            "removed": [
                {
                    "track": "fusion",
                    "kind": "people",
                    "value": bad_name,
                    "removedAt": "2026-09-22T01:58:39+00:00",
                    "reason": "seed-governance-invalid-person",
                }
            ],
        }

        intents = {
            "schemaVersion": 1,
            "entities": [
                {
                    "id": "person:stale-invalid-capture",
                    "kind": "person",
                    "name": bad_name,
                    "aliases": [],
                    "state": "active",
                }
            ],
            "memberships": [
                {
                    "id": "membership-stale-invalid-person",
                    "entityId": "person:stale-invalid-capture",
                    "trackId": "track:fusion",
                    "role": "follow",
                    "state": "active",
                    "pinned": True,
                    "origins": [
                        {
                            "origin": "manual",
                            "actor": "VCIQ",
                            "at": "2026-09-12T21:20:00+00:00",
                        }
                    ],
                    "manualDecision": {
                        "version": 1,
                        "id": "follow-stale-invalid-person",
                        "status": "approved",
                        "actor": "VCIQ",
                        "at": "2026-09-12T21:20:00+00:00",
                        "trackId": "track:fusion",
                        "entityId": "person:stale-invalid-capture",
                        "requestedName": bad_name,
                        "kind": "person",
                    },
                }
            ],
        }
        admins = {"actors": ["VCIQ"]}

        stable_config, stable_inbox, _ = stabilize_payloads(
            config,
            inbox,
            decisions_payload=decisions,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            auto_discovery_payload=ledger,
            intents_payload=intents,
            admins_payload=admins,
        )
        self.assertEqual(stable_config["tracks"][0]["people"], [])
        self.assertEqual(stable_inbox["records"][0]["appliedTo"], [])
        self.assertEqual(stable_inbox["records"][0]["status"], "dismissed")
        self.assertEqual(intents["memberships"][0]["manualDecision"]["status"], "approved")

        fixed_config, fixed_inbox, fixed_stats = stabilize_payloads(
            stable_config,
            stable_inbox,
            decisions_payload=decisions,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            auto_discovery_payload=ledger,
            intents_payload=intents,
            admins_payload=admins,
        )
        self.assertEqual(fixed_stats["rounds"], 0)
        self.assertEqual(fixed_config, stable_config)
        self.assertEqual(fixed_inbox, stable_inbox)

    def test_stabilizer_converges_after_a_later_capture_introduces_a_topic(self) -> None:
        config = {
            "schemaVersion": 1,
            "tracks": [
                {
                    "slug": "ai",
                    "name": "AI / AGI",
                    "enabled": True,
                    "custom": False,
                    "keywords": [],
                    "people": [],
                    "sampleCompanies": ["NewTopic"],
                }
            ],
            "listedCompanies": [],
            "sources": [],
        }
        records = [
            {
                "id": "capture-company-first",
                "entityType": "company",
                "canonicalName": "NewTopic",
                "rawSelection": "NewTopic",
                "aliases": [],
                "trackSlugs": ["ai"],
                "trackNames": ["AI / AGI"],
                "source": {"title": "NewTopic appears in a list"},
                "capturedAt": "2026-08-06T00:00:00Z",
                "capturedBy": "VCIQ",
                "status": "applied",
                "appliedTo": ["ai:sampleCompanies"],
                "reasons": [],
                "note": "",
            },
            {
                "id": "capture-topic-later",
                "entityType": "topic",
                "canonicalName": "NewTopic",
                "rawSelection": "NewTopic",
                "aliases": [],
                "trackSlugs": ["ai"],
                "trackNames": ["AI / AGI"],
                "source": {"title": "NewTopic technology"},
                "capturedAt": "2026-08-06T00:00:00Z",
                "capturedBy": "VCIQ",
                "status": "applied",
                "appliedTo": ["ai:keywords"],
                "reasons": [],
                "note": "",
            },
        ]
        inbox = {"schemaVersion": 1, "generatedAt": "", "records": records}
        empty_decisions = {"decisions": {}}

        one_config, one_inbox, one_stats = reconcile_payloads(
            config,
            inbox,
            decisions_payload=empty_decisions,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
        )
        self.assertEqual(one_stats["review"], 0)

        stable_config, stable_inbox, stable_stats = stabilize_payloads(
            config,
            inbox,
            decisions_payload=empty_decisions,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
        )
        self.assertGreaterEqual(stable_stats["rounds"], 1)
        self.assertEqual(stable_stats["review"], 0)
        self.assertEqual(stable_config["tracks"][0]["sampleCompanies"], [])
        self.assertEqual(stable_config["tracks"][0]["keywords"], ["NewTopic"])
        self.assertTrue(all(row["entityType"] == "topic" for row in stable_inbox["records"]))

        final_config, final_inbox, final_stats = stabilize_payloads(
            stable_config,
            stable_inbox,
            decisions_payload=empty_decisions,
            company_registry_payload={"companies": []},
            people_payload={"people": []},
        )
        self.assertEqual(final_stats["rounds"], 0)
        self.assertEqual(final_config, stable_config)
        self.assertEqual(final_inbox, stable_inbox)


if __name__ == "__main__":
    unittest.main()


class VentureTaxonomyEntityResolutionTests(unittest.TestCase):
    def test_taxonomy_type_is_preserved_separately_from_runtime_company_type(self):
        result = resolve_entity(
            "company",
            "测试投资机构",
            {"title": "测试投资机构成立新基金", "taxonomyType": "investment-institution"},
            decisions_payload={"decisions": {}},
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(result.entityType, "company")
        self.assertEqual(result.taxonomyType, "investment-institution")

    def test_taxonomy_runtime_adapter_conflict_is_held_for_review(self):
        result = resolve_entity(
            "company",
            "某创始人",
            {"title": "某创始人", "taxonomyType": "founder"},
            decisions_payload={"decisions": {}},
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(result.status, "review")
        self.assertEqual(result.source, "venture-taxonomy")
        self.assertEqual(result.taxonomyType, "")

    def test_unknown_taxonomy_type_does_not_silently_fall_back_to_company(self):
        result = resolve_entity(
            "company",
            "测试项目",
            {"title": "测试项目融资", "taxonomyType": "unknown-object-type"},
            decisions_payload={"decisions": {}},
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(result.status, "review")
        self.assertEqual(result.source, "venture-taxonomy")


if __name__ == "__main__":
    unittest.main()
