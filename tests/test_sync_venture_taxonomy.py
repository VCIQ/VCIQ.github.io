from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from tools.venture_taxonomy import load_taxonomy
from tools.sync_venture_taxonomy import sync_projection


class SyncVentureTaxonomyTests(unittest.TestCase):
    def test_projection_sync_preserves_local_track_mappings(self):
        current = load_taxonomy()
        current["localPolicyMetadata"] = {"owner": "public-repository"}
        incoming = {
            "schemaVersion": 1,
            "revision": "db-revision-2",
            "sectors": current["sectors"],
            "objectTypes": current["objectTypes"],
            "relations": current["relations"],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "venture_taxonomy.json"
            path.write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
            report = sync_projection(json.dumps(incoming, ensure_ascii=False), apply=True, path=path)
            updated = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(report["changed"])
        self.assertEqual(updated["revision"], "db-revision-2")
        self.assertEqual(updated["trackMappings"], current["trackMappings"])
        self.assertEqual(updated["localPolicyMetadata"], current["localPolicyMetadata"])

    def test_invalid_relation_is_rejected_without_mutating_existing_projection(self):
        current = load_taxonomy()
        incoming = {
            "schemaVersion": 1,
            "revision": "invalid",
            "sectors": current["sectors"],
            "objectTypes": current["objectTypes"],
            "relations": [{"sectorSlug": "missing", "objectTypeSlug": "fund", "enabled": True}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "venture_taxonomy.json"
            original = json.dumps(current, ensure_ascii=False)
            path.write_text(original, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid or duplicate taxonomy relation"):
                sync_projection(json.dumps(incoming, ensure_ascii=False), apply=True, path=path)
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_removed_sector_cannot_orphan_existing_track_mapping(self):
        current = load_taxonomy()
        incoming = {
            "schemaVersion": 1,
            "revision": "missing-sector",
            "sectors": [row for row in current["sectors"] if row["slug"] != "artificial-intelligence"],
            "objectTypes": current["objectTypes"],
            "relations": [row for row in current["relations"] if row["sectorSlug"] != "artificial-intelligence"],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "venture_taxonomy.json"
            path.write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "track mapping"):
                sync_projection(json.dumps(incoming, ensure_ascii=False), apply=True, path=path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), current)


    def test_stale_revision_is_rejected(self):
        current = load_taxonomy()
        current["revision"] = "2027-01-02T10:00:00+00:00"
        incoming = {
            "schemaVersion": 1,
            "revision": "2027-01-02T09:59:00+00:00",
            "sectors": current["sectors"],
            "objectTypes": current["objectTypes"],
            "relations": current["relations"],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "venture_taxonomy.json"
            path.write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "older than the active"):
                sync_projection(json.dumps(incoming, ensure_ascii=False), apply=True, path=path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), current)


if __name__ == "__main__":
    unittest.main()
