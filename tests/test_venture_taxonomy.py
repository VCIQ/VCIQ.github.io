from __future__ import annotations

import unittest

from tools.venture_taxonomy import (
    load_taxonomy,
    resolve_object_type,
    taxonomy_for_track,
    validate_taxonomy,
    validate_taxonomy_type,
)
from tools.entity_resolution import resolve_entity
from tools.tracking_taxonomy import identity_terms


class VentureTaxonomyTests(unittest.TestCase):
    def test_runtime_projection_has_distinct_object_types_and_valid_relations(self):
        payload = load_taxonomy()
        validate_taxonomy(payload)
        self.assertEqual(len(payload["sectors"]), 27)
        self.assertEqual(len(payload["objectTypes"]), 7)
        self.assertGreater(len(payload["relations"]), 0)
        self.assertNotEqual(
            resolve_object_type("投资机构", payload)["slug"],
            resolve_object_type("投资项目", payload)["slug"],
        )

    def test_track_projection_returns_sector_terms_and_object_types(self):
        payload = load_taxonomy()
        venture = taxonomy_for_track("innovation-capital", payload)
        self.assertIn("人工智能", venture["sectorTerms"])
        self.assertIn("集成电路", venture["sectorTerms"])
        self.assertIn("投资机构", venture["objectTypeTerms"])
        self.assertIn("投资项目", venture["objectTypeTerms"])
        self.assertEqual(
            validate_taxonomy_type("investment-project", "company", payload),
            ("investment-project", "company"),
        )

    def test_existing_tracking_discovery_uses_sector_taxonomy_terms(self):
        terms = identity_terms({
            "slug": "innovation-capital",
            "name": "科创资本",
            "keywords": ["IPO辅导"],
        })
        self.assertIn("人工智能", terms)
        self.assertIn("集成电路", terms)
        self.assertIn("低空经济", terms)

    def test_new_sector_alias_can_attach_to_an_existing_track_without_code_changes(self):
        payload = load_taxonomy()
        payload["sectors"].append({
            "slug": "new-edge-computing",
            "name": "边缘计算",
            "aliases": ["Edge AI"],
            "keywords": ["边缘推理"],
            "enabled": True,
            "description": "",
        })
        payload["relations"].append({
            "sectorSlug": "new-edge-computing",
            "objectTypeSlug": "investment-project",
            "enabled": True,
        })
        mapped = taxonomy_for_track(
            "new-track",
            payload,
            {"slug": "new-track", "name": "边缘计算", "keywords": ["边缘推理"]},
        )
        self.assertIn("边缘计算", mapped["sectorTerms"])
        self.assertIn("Edge AI", mapped["sectorTerms"])
        self.assertIn("投资项目", mapped["objectTypeTerms"])

    def test_wrong_runtime_adapter_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "requires runtimeKind person"):
            validate_taxonomy_type("founder", "company")
        with self.assertRaisesRegex(ValueError, "requires runtimeKind company"):
            validate_taxonomy_type("investment-institution", "person")

    def test_entity_resolution_preserves_taxonomy_type_without_changing_runtime_type(self):
        resolved = resolve_entity(
            "company",
            "测试投资机构",
            {"title": "测试投资机构成立新基金", "taxonomyType": "investment-institution"},
            decisions_payload={"decisions": {}},
            company_registry_payload={"companies": []},
            people_payload={"people": []},
            tracking_payload={"tracks": []},
        )
        self.assertEqual(resolved.entityType, "company")
        self.assertEqual(resolved.taxonomyType, "investment-institution")

    def test_entity_resolution_holds_type_adapter_conflicts(self):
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


if __name__ == "__main__":
    unittest.main()
