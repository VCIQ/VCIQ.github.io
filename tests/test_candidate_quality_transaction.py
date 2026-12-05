import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_isolate_company_profile_quality import fixture
from tools.candidate_quality_transaction import PATHS, checkpoint, reconcile
from tools.isolate_company_profile_quality import IsolationError


class CandidateTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.receipt = Path(self.temp.name) / "checkpoint.json"
        self.git("init", "-q")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.com")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def write(self, key, value):
        path = self.root / PATHS[key]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def read(self, key):
        return json.loads((self.root / PATHS[key]).read_text(encoding="utf-8"))

    def prepare(self, data):
        self.write("candidates", data["candidates"])
        self.write("decisions", {"decisions": {}})
        self.write("registry", data["base_registry"])
        self.write("sources", data["base_sources"])
        self.write("snapshot", data["base_snapshot"])
        self.write("report", {"publishedCount": 0, "publishedSlugs": [], "failedCount": 0})
        self.git("add", ".")
        self.git("commit", "-qm", "locked baseline")
        self.base = self.git("rev-parse", "HEAD")
        self.write("decisions", data["prepared_decisions"])
        checkpoint(self.root, self.base, self.receipt)
        for key, field in (("decisions", "staged_decisions"), ("registry", "staged_registry"),
                           ("sources", "staged_sources"), ("snapshot", "staged_snapshot"),
                           ("report", "staged_report")):
            self.write(key, data[field])

    def test_mixed_candidate_real_git_commit(self):
        self.prepare(fixture(existing=True))
        result = reconcile(self.root, self.base, self.receipt)
        self.assertEqual(result["publishedSlugs"], ["verizon"])
        self.assertEqual(self.read("decisions")["decisions"]["infineon"]["onboarding"]["status"], "failed")
        self.assertEqual(set(self.read("snapshot")["companies"]), {"existing", "verizon"})
        self.assertEqual({x["slug"] for x in self.read("sources")["companies"]}, {"existing", "verizon"})
        self.git("add", *PATHS.values())
        self.git("commit", "-qm", "isolated publication")
        self.assertFalse(self.git("status", "--porcelain"))
        self.assertEqual(self.read("report")["publishedCount"], 1)
        self.assertEqual(len(self.git("diff", "--name-only", self.base, "HEAD").splitlines()), 5)

    def test_all_held_no_public_delta(self):
        self.prepare(fixture(thin=("infineon", "verizon"), existing=True))
        result = reconcile(self.root, self.base, self.receipt)
        self.assertEqual(result["publishedCount"], 0)
        self.assertEqual(set(self.read("snapshot")["companies"]), {"existing"})
        self.assertFalse(set(self.git("diff", "--name-only").splitlines()) &
                         {PATHS["registry"], PATHS["sources"], PATHS["snapshot"]})

    def test_stale_checkout_rejected_without_rewrite(self):
        self.prepare(fixture())
        self.git("add", ".")
        self.git("commit", "-qm", "unexpected head movement")
        before = self.read("snapshot")
        with self.assertRaisesRegex(IsolationError, "base changed"):
            reconcile(self.root, self.base, self.receipt)
        self.assertEqual(self.read("snapshot"), before)

    def test_changed_candidate_queue_fails_closed(self):
        self.prepare(fixture())
        self.write("candidates", {"candidates": []})
        before = self.read("snapshot")
        with self.assertRaises(IsolationError):
            reconcile(self.root, self.base, self.receipt)
        self.assertEqual(self.read("snapshot"), before)

    def test_global_quality_failure_no_output_rewrite(self):
        self.prepare(fixture())
        snapshot = self.read("snapshot")
        snapshot["qualityGate"]["passed"] = False
        self.write("snapshot", snapshot)
        before = {key: (self.root / path).read_bytes() for key, path in PATHS.items()}
        with self.assertRaisesRegex(IsolationError, "global"):
            reconcile(self.root, self.base, self.receipt)
        self.assertEqual({key: (self.root / path).read_bytes() for key, path in PATHS.items()}, before)

    def test_unexpected_staged_change_rejected(self):
        self.prepare(fixture())
        self.git("add", PATHS["report"])
        with self.assertRaisesRegex(IsolationError, "staged"):
            reconcile(self.root, self.base, self.receipt)

    def test_no_holds_keeps_original_report_and_bytes(self):
        self.prepare(fixture(thin=()))
        before = {key: (self.root / path).read_bytes() for key, path in PATHS.items()}
        report = reconcile(self.root, self.base, self.receipt)
        self.assertEqual(report["publishedCount"], 2)
        self.assertEqual({key: (self.root / path).read_bytes() for key, path in PATHS.items()}, before)

    def test_forged_zero_publication_cannot_bypass_isolation(self):
        self.prepare(fixture())
        report = self.read("report")
        report.update(publishedCount=0, publishedSlugs=[])
        self.write("report", report)
        with self.assertRaisesRegex(IsolationError, "zero-publication registry coverage"):
            reconcile(self.root, self.base, self.receipt)

    def test_checkpoint_rejects_preparation_touching_registry(self):
        self.prepare(fixture())
        with self.assertRaises(IsolationError):
            checkpoint(self.root, self.base, self.receipt.with_name("new.json"))

    def test_zero_publication_rejects_unrequested_existing_company_change(self):
        self.prepare(fixture(order=(), existing=True))
        registry = self.read("registry")
        registry["companies"][0]["summary"] = "An unrelated unreviewed company description."
        self.write("registry", registry)
        before = {key: (self.root / path).read_bytes() for key, path in PATHS.items()}
        with self.assertRaisesRegex(IsolationError, "registry differs"):
            reconcile(self.root, self.base, self.receipt)
        self.assertEqual({key: (self.root / path).read_bytes() for key, path in PATHS.items()}, before)

    def test_zero_publication_preserves_valid_private_metadata_path(self):
        self.prepare(fixture(order=(), existing=True))
        before = {key: (self.root / path).read_bytes() for key, path in PATHS.items()}
        result = reconcile(self.root, self.base, self.receipt)
        self.assertEqual(result["publishedCount"], 0)
        self.assertEqual({key: (self.root / path).read_bytes() for key, path in PATHS.items()}, before)

    def test_zero_publication_rejects_unrequested_profile_change(self):
        self.prepare(fixture(order=(), existing=True))
        snapshot = self.read("snapshot")
        snapshot["companies"]["existing"]["background"] = "An unrelated profile change."
        self.write("snapshot", snapshot)
        before = {key: (self.root / path).read_bytes() for key, path in PATHS.items()}
        with self.assertRaisesRegex(IsolationError, "zero-publication snapshot changed"):
            reconcile(self.root, self.base, self.receipt)
        self.assertEqual({key: (self.root / path).read_bytes() for key, path in PATHS.items()}, before)

    def test_merge_only_batch_preserves_reviewed_alias_update(self):
        from tests.test_isolate_company_profile_quality import NOW, candidate
        from tools import onboard_company_candidates as onboarding
        data = fixture(order=(), existing=True)
        row = candidate("existing-alias")
        data["candidates"] = {"candidates": [row]}
        data["prepared_decisions"] = {"decisions": {row["decisionKey"]: {
            "status": "merged", "mergedSlug": "existing", "reviewedBy": "VCIQ",
        }}}
        replay = onboarding.process_onboarding(
            data["candidates"], data["prepared_decisions"],
            data["base_registry"], data["base_sources"], now=NOW,
        )
        for key, value in zip(("staged_decisions", "staged_registry", "staged_sources", "staged_report"), replay):
            data[key] = value
        self.prepare(data)
        result = reconcile(self.root, self.base, self.receipt)
        self.assertEqual(result["publishedCount"], 0)
        self.assertEqual(result["mergedSlugs"], ["existing"])
        self.assertIn(row["name"], self.read("registry")["companies"][0]["aliases"])

    def test_held_decision_is_not_republished_without_new_request(self):
        from tools import onboard_company_candidates as onboarding
        self.prepare(fixture())
        reconcile(self.root, self.base, self.receipt)
        decisions = self.read("decisions")
        registry = self.read("registry")
        sources = self.read("sources")
        new_decisions, new_registry, new_sources, report = onboarding.process_onboarding(
            self.read("candidates"), decisions, registry, sources)
        self.assertEqual(report["publishedCount"], 0)
        self.assertEqual(report["failedCount"], 0)
        self.assertEqual(new_decisions, decisions)
        self.assertEqual(new_registry, registry)
        self.assertEqual(new_sources, sources)


if __name__ == "__main__":
    unittest.main()
