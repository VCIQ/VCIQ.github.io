from __future__ import annotations

import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "company-candidate-onboarding.yml"


class CompanyCandidateOnboardingPublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.publish = cls.workflow.split(
            "      - name: Commit published profiles and continue the requested handoff",
            1,
        )[1].split("\n          public_changed=false", 1)[0]
        cls.guard = textwrap.dedent(
            cls.publish.split("          fetch_safe_target() {\n", 1)[1]
            .split("\n          }", 1)[0]
        )
        cls.clean_guard = textwrap.dedent(
            cls.publish.split("          require_clean_unstaged() {\n", 1)[1]
            .split("\n          }", 1)[0]
        )
        cls.restore = next(
            line.strip() for line in cls.workflow.splitlines()
            if line.strip().startswith("git restore -- public/data/articles.json")
        )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.repo = root / "writer"
        self.repo.mkdir()
        self.remote = root / "remote.git"
        self.peer = root / "peer"
        self.env = dict(os.environ, GIT_AUTHOR_NAME="Test",
                        GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="Test",
                        GIT_COMMITTER_EMAIL="test@example.invalid")
        self.run_cmd("git", "init", "-b", "main")
        for path in ("public/data/articles.json",
                     "public/data/innovation-capital-feed.json",
                     "config/company_registry.json",
                     "config/other.json",
                     "diagnostics/pages-latest-status.json"):
            self.write(path, "baseline\n")
        self.run_cmd("git", "add", ".")
        self.run_cmd("git", "commit", "-m", "baseline")
        self.base = self.run_cmd("git", "rev-parse", "HEAD").stdout.strip()
        self.run_cmd("git", "init", "--bare", str(self.remote))
        self.run_cmd("git", "remote", "add", "origin", str(self.remote))
        self.run_cmd("git", "push", "origin", "HEAD:main")
        self.run_cmd("git", "clone", "-b", "main", str(self.remote), str(self.peer))
        self.env["ONBOARDING_BASE_SHA"] = self.base
        self.env["POST_ONBOARDING_HANDOFF"] = "publish-with-research"

    def run_cmd(self, *args, cwd=None, check=True):
        return subprocess.run(
            args, cwd=cwd or self.repo, env=self.env, check=check,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def write(self, path, content, cwd=None):
        file = (cwd or self.repo) / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")

    def advance_remote(self, path, value):
        self.write(path, value, cwd=self.peer)
        self.run_cmd("git", "add", path, cwd=self.peer)
        self.run_cmd("git", "commit", "-m", "concurrent update", cwd=self.peer)
        self.run_cmd("git", "push", "origin", "HEAD:main", cwd=self.peer)

    def run_clean_guard(self):
        return self.run_cmd(
            "bash", "-euc", "require_clean_unstaged() {\n" + self.clean_guard
            + "\n}\nrequire_clean_unstaged", check=False,
        )

    def run_target_guard(self, after=""):
        # Stub only the dispatch; all fetch/diff/ancestry/rebase operations use
        # real local Git repositories. Never contact a real workflow endpoint.
        script = (
            'gh() { printf "dispatch %s\\n" "$*"; }\n'
            + "fetch_safe_target() {\n" + self.guard + "\n}\n"
            + "fetch_safe_target\n" + after
        )
        return self.run_cmd("bash", "-euc", script, check=False)

    def test_approved_build_cleanup_preserves_business_output(self):
        for name in ("articles", "innovation-capital-feed"):
            self.write("public/data/" + name + ".json", "build projection\n")
        self.write("config/company_registry.json", "approved business change\n")
        self.run_cmd("git", "restore", "--", "public/data/articles.json")
        self.run_cmd("git", "add", "config/company_registry.json")
        before = self.run_clean_guard()
        self.assertNotEqual(before.returncode, 0)
        self.assertIn("public/data/innovation-capital-feed.json", before.stdout)

        self.run_cmd("bash", "-euc", self.restore)
        self.assertEqual(self.run_clean_guard().returncode, 0)
        self.assertEqual(
            self.run_cmd("git", "diff", "--cached", "--name-only").stdout.strip(),
            "config/company_registry.json",
        )
        self.assertEqual(
            (self.repo / "config/company_registry.json").read_text(),
            "approved business change\n",
        )

    def test_unknown_tracked_change_is_not_discarded(self):
        self.write("config/other.json", "unexpected\n")
        result = self.run_clean_guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("config/other.json", result.stdout)
        self.assertEqual((self.repo / "config/other.json").read_text(), "unexpected\n")

    def test_observer_only_advancement_allows_safe_rebase(self):
        self.write("config/company_registry.json", "approved\n")
        self.run_cmd("git", "add", "config/company_registry.json")
        self.run_cmd("git", "commit", "-m", "onboarding")
        self.advance_remote("diagnostics/pages-latest-status.json", "new observer\n")
        result = self.run_target_guard('git rebase --no-autostash "$target"\n'
                                       'git push origin HEAD:main')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.repo / "config/company_registry.json").read_text(), "approved\n")
        self.assertEqual((self.repo / "diagnostics/pages-latest-status.json").read_text(),
                         "new observer\n")
        self.assertNotIn("dispatch ", result.stdout)

    def test_protected_input_advancement_refuses_stale_push_and_preserves_handoff(self):
        self.write("config/company_registry.json", "local approved\n")
        self.run_cmd("git", "add", "config/company_registry.json")
        self.run_cmd("git", "commit", "-m", "local onboarding")
        self.advance_remote("config/company_registry.json", "other accepted changes\n")
        result = self.run_target_guard('git rebase --no-autostash "$target"\n'
                                       'git push origin HEAD:main')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("config/company_registry.json", result.stdout)
        self.assertIn("post_onboarding_handoff=publish-with-research", result.stdout)
        self.assertEqual(
            self.run_cmd("git", "show", "origin/main:config/company_registry.json").stdout,
            "other accepted changes\n",
        )
        self.assertEqual((self.repo / "config/company_registry.json").read_text(), "local approved\n")

    def test_no_change_publication_still_checks_currentness(self):
        self.advance_remote("config/other.json", "changed input\n")
        result = self.run_target_guard("echo SHOULD_NOT_HANDOFF")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("SHOULD_NOT_HANDOFF", result.stdout)
        self.assertIn("config/other.json", result.stdout)

    def test_workflow_retains_validation_and_safe_publication_order(self):
        self.assertIn("ONBOARDING_BASE_SHA=$(git rev-parse HEAD)", self.workflow)
        self.assertIn("tests.test_company_candidate_onboarding_publication", self.workflow)
        self.assertNotIn("git pull --rebase -X", self.publish)
        self.assertNotIn("git push --force", self.publish)
        self.assertIn("git rebase --no-autostash", self.publish)
        no_change = self.publish.split("if git diff --cached --quiet; then", 1)[1].split("else", 1)[0]
        self.assertIn("fetch_safe_target", no_change)
        loop = self.publish.split("for attempt in 1 2 3; do", 1)[1]
        order = [loop.index(token) for token in (
            "fetch_safe_target", "git rebase --no-autostash",
            "python tools/company_registry.py --check", "npx tsc --noEmit",
            "require_clean_unstaged", "git diff --cached --quiet", "git push origin HEAD:main",
        )]
        self.assertEqual(order, sorted(order))

    def test_quality_checkpoint_reconciliation_and_final_counts(self):
        order = [self.workflow.index(token) for token in (
            "python -m tools.candidate_quality_transaction checkpoint",
            "python tools/onboard_company_candidates.py \\",
            "- name: Crawl and validate newly published company profiles",
            "python -m tools.candidate_quality_transaction reconcile",
            "- name: Rebuild private candidate status snapshot",
            "- name: Validate application and static routes",
            "- name: Commit published profiles and continue the requested handoff",
        )]
        self.assertEqual(order, sorted(order))
        self.assertIn("PUBLISHED_COUNT: ${{ steps.quality.outputs.published_count }}", self.publish)
        self.assertIn("MERGED_COUNT: ${{ steps.quality.outputs.merged_count }}", self.publish)
        self.assertNotIn("PUBLISHED_COUNT: ${{ steps.onboarding.outputs.published_count }}", self.publish)
        self.assertIn("tests.test_candidate_quality_transaction", self.workflow)
        self.assertIn("tests.test_isolate_company_profile_quality", self.workflow)


if __name__ == "__main__":
    unittest.main()
