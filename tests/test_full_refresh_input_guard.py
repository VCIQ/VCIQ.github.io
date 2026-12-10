from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import full_refresh_input_guard as guard


class FullRefreshInputGuardTests(unittest.TestCase):
    def test_live_inputs_cover_runtime_and_configuration_not_public_outputs(self) -> None:
        expected = {
            ".github/workflows/scheduled-sync.yml",
            "tools/crawl_with_wechat_registry.py",
            "tools/crawl_articles.py",
            "tools/crawl_official_companies.py",
            "tools/article_candidate_ledger.py",
            "tools/full_refresh_candidate_audit.py",
            "tools/prelisting_collection_report.py",
            "tools/social_reviewed_publications.py",
            "tools/prelisting_company_scope.py",
            "tools/enrich_tracking_snapshot.py",
            "config/social_reviewed_publications.json",
            "tools/audit_prelisting_direct_observation.py",
            "tools/article_publication_gate.py",
            "tools/core_official_adapters.py",
            "tools/source_portfolio.py",
            "tools/full_refresh_input_guard.py",
            "tools/venture_media_sources.py",
            "tools/venture_media_transport.py",
            "tools/venture_media_runtime.py",
            "config/user_tracking.json",
            "config/official_company_sources.json",
            "config/professional_technology_media_sources.json",
        }
        self.assertTrue(expected.issubset(set(guard.LIVE_REFRESH_INPUTS)))
        self.assertFalse(any(path.startswith("public/data/") for path in guard.LIVE_REFRESH_INPUTS))
        self.assertEqual(len(guard.LIVE_REFRESH_INPUTS), len(set(guard.LIVE_REFRESH_INPUTS)))

    def _git(self, cwd: Path, *args: str) -> str:
        completed = subprocess.run(
            ["git", *args],
            cwd=cwd,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return completed.stdout.strip()

    def _commit(self, cwd: Path, message: str) -> str:
        self._git(cwd, "add", ".")
        self._git(cwd, "commit", "-m", message)
        return self._git(cwd, "rev-parse", "HEAD")

    def test_data_only_change_does_not_make_refresh_stale(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)
            self._git(root, "init")
            self._git(root, "config", "user.email", "tests@example.com")
            self._git(root, "config", "user.name", "VCIQ Tests")
            (root / "config").mkdir()
            (root / "public" / "data").mkdir(parents=True)
            (root / "config" / "user_tracking.json").write_text("{}\n", encoding="utf-8")
            (root / "public" / "data" / "articles.json").write_text("{}\n", encoding="utf-8")
            base = self._commit(root, "base")

            (root / "public" / "data" / "articles.json").write_text('{"changed":true}\n', encoding="utf-8")
            target = self._commit(root, "data only")

            result = guard.evaluate_currentness(base, target, cwd=root)
            self.assertTrue(result["current"])
            self.assertEqual(result["changedPaths"], [])

    def test_runtime_or_tracking_change_makes_refresh_stale(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)
            self._git(root, "init")
            self._git(root, "config", "user.email", "tests@example.com")
            self._git(root, "config", "user.name", "VCIQ Tests")
            (root / "config").mkdir()
            (root / "tools").mkdir()
            (root / "config" / "user_tracking.json").write_text("{}\n", encoding="utf-8")
            (root / "tools" / "source_portfolio.py").write_text("VALUE = 1\n", encoding="utf-8")
            base = self._commit(root, "base")

            (root / "config" / "user_tracking.json").write_text('{"version":2}\n', encoding="utf-8")
            (root / "tools" / "source_portfolio.py").write_text("VALUE = 2\n", encoding="utf-8")
            target = self._commit(root, "live inputs")

            result = guard.evaluate_currentness(base, target, cwd=root)
            self.assertFalse(result["current"])
            self.assertEqual(
                set(result["changedPaths"]),
                {"config/user_tracking.json", "tools/source_portfolio.py"},
            )

    def test_passive_evidence_and_qzb_runtime_changes_invalidate_a_running_full_crawl(self):
        paths = ("tools/full_refresh_candidate_audit.py", "tools/article_candidate_ledger.py",
                 "tools/crawl_articles.py", "tools/crawl_official_companies.py",
                 "tools/prelisting_collection_report.py", "tools/audit_prelisting_direct_observation.py")
        with TemporaryDirectory() as raw:
            root = Path(raw)
            self._git(root, "init")
            self._git(root, "config", "user.email", "tests@example.com")
            self._git(root, "config", "user.name", "VCIQ Tests")
            (root / "tools").mkdir()
            for path in paths:
                (root / path).write_text("VERSION = 1\n")
            base = self._commit(root, "runtime baseline")
            for path in paths:
                (root / path).write_text("VERSION = 2\n")
            target = self._commit(root, "runtime changed during crawl")
            result = guard.evaluate_currentness(base, target, cwd=root)
            self.assertFalse(result["current"])
            self.assertEqual(set(result["changedPaths"]), set(paths))

    def test_each_quality_runtime_change_independently_supersedes_a_running_refresh(self):
        paths = ("tools/source_evidence.py", "tools/tracking_quality.py",
                 "tools/prelisting_quality_reason_counts.py",
                 "tools/venture_media_sources.py", "tools/venture_media_transport.py", "tools/venture_media_runtime.py")
        with TemporaryDirectory() as raw:
            root = Path(raw)
            self._git(root, "init")
            self._git(root, "config", "user.email", "tests@example.com")
            self._git(root, "config", "user.name", "VCIQ Tests")
            (root / "tools").mkdir()
            for path in paths:
                (root / path).write_text("VERSION = 1\n")
            base = self._commit(root, "runtime baseline")
            for path in paths:
                with self.subTest(path=path):
                    (root / path).write_text("VERSION = 2\n")
                    target = self._commit(root, path)
                    result = guard.evaluate_currentness(
                        base, target, cwd=root, snapshot_base=base,
                        protected_paths=["public/data/articles.json"],
                    )
                    self.assertFalse(result["current"])
                    self.assertEqual(result["changedPaths"], [path])
                    self.assertEqual(result["changedSnapshotPaths"], [])
                    base = target

    def test_protected_snapshot_conflict_reproduces_duplicate_ids_without_guard(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)
            self._git(root, "init", "-b", "main")
            self._git(root, "config", "user.email", "tests@example.com")
            self._git(root, "config", "user.name", "VCIQ Tests")
            path = "public/data/articles.json"
            snapshot = root / path
            snapshot.parent.mkdir(parents=True)
            ids = [f"source-{index}" for index in range(8)]

            def write_snapshot(rows: list[str]) -> None:
                snapshot.write_text(
                    json.dumps({"sourceStatus": [{"id": item, "accepted": 1} for item in rows]}, indent=2) + "\n",
                    encoding="utf-8",
                )

            write_snapshot(ids)
            trigger = self._commit(root, "trigger")
            self._git(root, "branch", "full")
            light_ids = ids[:1] + ["source-new"] + ids[1:]
            write_snapshot(light_ids)
            target = self._commit(root, "light refresh")
            self._git(root, "checkout", "full")
            full_ids = ids[:7] + ["source-new"] + ids[7:]
            write_snapshot(full_ids)
            self._commit(root, "full refresh")
            self.assertEqual(len(light_ids), len(set(light_ids)))
            self.assertEqual(len(full_ids), len(set(full_ids)))

            result = guard.evaluate_currentness(
                trigger, target, cwd=root, snapshot_base=trigger, protected_paths=[path]
            )
            self.assertFalse(result["current"])
            self.assertEqual(result["changedPaths"], [])
            self.assertEqual(result["changedSnapshotPaths"], [path])

            # Demonstrate why the guard must run BEFORE the old rebase command.
            self._git(root, "rebase", "-X", "theirs", target)
            merged = json.loads(snapshot.read_text(encoding="utf-8"))
            merged_ids = [row["id"] for row in merged["sourceStatus"]]
            self.assertEqual(len(merged_ids), 10)
            self.assertEqual(len(set(merged_ids)), 9)
            self.assertEqual(merged_ids.count("source-new"), 2)

    def test_queued_data_update_is_allowed_but_later_protected_changes_are_not(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)
            self._git(root, "init")
            self._git(root, "config", "user.email", "tests@example.com")
            self._git(root, "config", "user.name", "VCIQ Tests")
            paths = [
                "public/data/articles.json",
                "public/data/source_health.json",
                "public/data/data_lineage.json",
                "config/tracking_auto_discovery.json",
            ]
            for path in paths:
                file = root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("{}\n", encoding="utf-8")
            trigger = self._commit(root, "trigger")
            (root / paths[0]).write_text('{"new":true}\n', encoding="utf-8")
            locked = self._commit(root, "data update before writer lock")
            (root / "README.md").write_text("unrelated\n", encoding="utf-8")
            unrelated = self._commit(root, "unrelated change")
            result = guard.evaluate_currentness(
                trigger, unrelated, cwd=root, snapshot_base=locked, protected_paths=paths
            )
            self.assertTrue(result["current"])
            self.assertEqual(result["changedSnapshotPaths"], [])

            for path in paths[1:]:
                (root / path).write_text('{"new":true}\n', encoding="utf-8")
            target = self._commit(root, "competing snapshot writes")
            result = guard.evaluate_currentness(
                trigger, target, cwd=root, snapshot_base=locked, protected_paths=paths
            )
            self.assertFalse(result["current"])
            self.assertEqual(set(result["changedSnapshotPaths"]), set(paths[1:]))

    def test_snapshot_guard_rejects_incomplete_arguments(self) -> None:
        with self.assertRaises(ValueError):
            guard.evaluate_currentness("trigger", "target", snapshot_base="locked")
        with self.assertRaises(ValueError):
            guard.evaluate_currentness("trigger", "target", protected_paths=["articles.json"])


if __name__ == "__main__":
    unittest.main()
