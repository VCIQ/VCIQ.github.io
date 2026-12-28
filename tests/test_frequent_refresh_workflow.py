from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "frequent-intelligence-refresh.yml"


class FrequentRefreshWorkflowTests(unittest.TestCase):
    def test_lightweight_schedule_reserves_the_full_refresh_window(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('cron: "17 0,2,4,8,10,12,14,16,18,20,22 * * *"', text)
        self.assertIn('timezone: "Asia/Taipei"', text)
        self.assertIn("runtime due check also protects the full-refresh window", text)
        self.assertIn("Explain lightweight refresh skip", text)

    def test_lightweight_refresh_uses_the_repository_writer_queue(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("group: vciq-repository-writer-", text)
        self.assertIn("queue: max", text)
        self.assertNotIn("cancel-in-progress:", text)

    def test_rolling_retention_requires_main_and_the_protected_opt_in_job(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        legacy, rolling = text.split("  crawl-with-retention:\n", 1)
        self.assertIn("if: vars.VCIQ_ROLLING_RETENTION_ENABLED != 'true'", legacy)
        self.assertNotIn("    environment:", legacy)
        self.assertIn("steps: &refresh_steps", legacy)
        self.assertIn(
            "if: vars.VCIQ_ROLLING_RETENTION_ENABLED == 'true' && github.ref == 'refs/heads/main'",
            rolling,
        )
        self.assertIn("name: candidate-ledger-production", rolling)
        self.assertIn("deployment: false", rolling)
        self.assertIn("steps: *refresh_steps", rolling)
        for line in text.splitlines():
            if "secrets.VCIQ_CANDIDATE_ARCHIVE_" in line:
                self.assertIn("env.VCIQ_ROLLING_RETENTION_ENABLED == 'true' &&", line)
        self.assertNotIn("upload-artifact", text)
        self.assertNotIn("GITHUB_STEP_SUMMARY", text)

    def test_private_archive_preflight_precedes_the_enabled_crawl(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        setup = text.index("name: Prepare the private rolling-retention archive")
        preflight = text.index("--check-connection", setup)
        crawl = text.index("--source news --rolling-retention", preflight)
        self.assertLess(setup, preflight)
        self.assertLess(preflight, crawl)
        self.assertIn("tests.test_frequent_refresh_retention_workflow", text)

    def test_due_check_uses_the_real_news_crawl_clock(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("python tools/frequent_refresh_due.py", text)
        self.assertIn("tests.test_frequent_refresh_due", text)
        self.assertNotIn('audit.get("completedAt") or payload.get("generatedAt")', text)
        self.assertIn("ref: main", text)

    def test_dispatch_requires_explicit_force_to_bypass_freshness(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("force_crawl:", text)
        self.assertIn("type: boolean", text)
        self.assertIn("default: false", text)
        self.assertIn("FORCE_CRAWL: ${{ inputs.force_crawl || 'false' }}", text)

    def test_tracking_recovery_rechecks_after_current_main_checkout_and_keeps_handoff(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("recheck_tracking_snapshot:", text)
        self.assertLess(text.index("ref: main"), text.index("RECHECK_TRACKING_SNAPSHOT:"))
        self.assertIn("inputs.require_candidate_ledger != true", text)
        skip = text.split("name: Continue publication when tracking recovery is already current", 1)[1].split("      - name:", 1)[0]
        self.assertIn("steps.due.outputs.reason == 'tracking-snapshot-already-current'", skip)
        self.assertIn("gh workflow run company-candidate-discovery.yml --ref main", skip)
        self.assertIn("-f publish_after_reconciliation=true", skip)
        self.assertNotIn("finalize_frequent_refresh", skip)
        self.assertNotIn("git push", skip)

    def test_lightweight_refresh_has_room_to_finish_a_real_crawl(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("timeout-minutes: 60", text)
        self.assertNotIn("timeout-minutes: 45", text)

    def test_lightweight_refresh_only_crawls_news_families(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            "python tools/crawl_with_innovation_listing_watchlist.py --source news --preserve-source-history",
            text,
        )
        self.assertIn("tools/crawl_with_innovation_listing_watchlist.py", text)
        self.assertIn("tools/crawl_with_star_vc_watchlist.py", text)
        self.assertIn("tests.test_innovation_listing_watchlist_bridge", text)
        self.assertIn("tests.test_star_vc_watchlist_bridge", text)
        self.assertIn("python tools/finalize_frequent_refresh.py", text)
        self.assertNotIn("python -m tools.us_ir_baseline_disclosures", text)
        self.assertNotIn("python tools/refresh_market_profiles_enriched.py", text)

    def test_successful_crawl_persists_audit_even_without_new_articles(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            "No semantic article changes; publishing the completed source-crawl audit and fresh source health.",
            text,
        )
        self.assertNotIn("git restore \"${ARTICLE_PATHS[@]}\"", text)

    def test_real_crawl_refreshes_and_commits_source_health(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("tools/update_source_health.py", text)
        health_paths = text.split("HEALTH_PATHS=(", 1)[1].split(")", 1)[0]
        self.assertIn("public/data/source_health.json", health_paths)
        self.assertIn("public/data/prelisting_collection_summary.json", health_paths)
        self.assertIn(
            'git add "${ARTICLE_PATHS[@]}" "${HEALTH_PATHS[@]}" "${CONTROL_PATHS[@]}"',
            text,
        )
        self.assertGreaterEqual(text.count("python tools/update_source_health.py"), 2)

    def test_push_retry_rebuilds_health_from_latest_remote_baseline(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        reset = "git show origin/main:public/data/source_health.json > public/data/source_health.json"
        self.assertIn(reset, text)
        retry = text.index("for attempt in 1 2 3; do")
        reset_at = text.index(reset, retry)
        recompute_at = text.index("python tools/update_source_health.py", reset_at)
        push_at = text.index("git push origin HEAD:main", recompute_at)
        self.assertLess(reset_at, recompute_at)
        self.assertLess(recompute_at, push_at)

    def test_bot_authored_refresh_reconciles_then_requests_terminal_publication(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Reconcile derived entity state before publication", text)
        self.assertIn("steps.data-update.outputs.changed == 'true'", text)
        self.assertIn("gh workflow run company-candidate-discovery.yml --ref main", text)
        self.assertIn("-f publish_after_reconciliation=true", text)
        self.assertNotIn("gh workflow run pages.yml --ref main", text)
        self.assertIn("actions: write", text)

    @unittest.skipUnless(all(shutil.which(command) for command in ("bash", "git", "jq")), "requires bash, git and jq")
    def test_star_watchlist_dispatch_compares_only_published_crawl_inputs(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "star-market-investor-refresh.yml").read_text(encoding="utf-8")
        retry = workflow.index("for attempt in 1 2 3; do")
        amend = workflow.index("git commit --amend --no-edit", retry)
        compare = workflow.index("            PREVIOUS_WATCHLIST=", amend)
        push = workflow.index("            if git push origin HEAD:main; then", compare)
        self.assertNotIn("git status --porcelain -- config/star_vc_watchlist.json", workflow)
        self.assertIn("if: steps.data-update.outputs.watchlist_changed == 'true'", workflow)
        shell = (
            "set -euo pipefail\n"
            "WATCHLIST_PATH=config/star_vc_watchlist.json\n"
            + textwrap.dedent(workflow[compare:push])
            + 'printf "%s\\n" "$WATCHLIST_CHANGED"\n'
        )

        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            watchlist = repo / "config" / "star_vc_watchlist.json"
            watchlist.parent.mkdir()

            def git(*args: str) -> None:
                subprocess.run(
                    ["git", "-c", "user.name=Workflow Test", "-c", "user.email=test@example.com", *args],
                    cwd=repo, check=True, capture_output=True,
                )

            def commit(payload: dict) -> None:
                watchlist.write_text(json.dumps(payload), encoding="utf-8")
                git("add", "config/star_vc_watchlist.json")
                git("commit", "--no-gpg-sign", "-qm", "watchlist")

            def refresh_decision() -> str:
                result = subprocess.run(["bash", "-c", shell], cwd=repo, check=True, capture_output=True, text=True)
                return result.stdout.strip()

            git("init", "-q")
            commit({"generatedAt": "before", "companies": [{"slug": "example", "aliases": ["例子"]}]})
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            commit({"companies": [{"aliases": ["例子"], "slug": "example"}], "generatedAt": "after"})
            self.assertEqual(refresh_decision(), "false")

            commit({"generatedAt": "after", "companies": [{"slug": "example", "aliases": ["新别名"]}]})
            self.assertEqual(refresh_decision(), "true")

            git("update-ref", "refs/remotes/origin/main", "HEAD")
            self.assertEqual(refresh_decision(), "false")


if __name__ == "__main__":
    unittest.main()
