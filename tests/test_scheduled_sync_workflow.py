from __future__ import annotations

import re
import unittest

from tools import full_refresh_input_guard as guard
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "scheduled-sync.yml"


class ScheduledSyncWorkflowTest(unittest.TestCase):
    def test_market_reuse_is_local_to_one_validated_crawl_and_preserves_gates(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        initial, retry = text.split('git rebase "$target_ref"', 1)
        crawl = "python tools/refresh_market_profiles_enriched.py"
        check = "python tools/validate_market_profiles.py"
        self.assertLess(initial.index(crawl + "\n"), initial.index(crawl + " --snapshot-fingerprint"))
        self.assertLess(initial.index(crawl + " --snapshot-fingerprint"), initial.index(check))
        self.assertIn("MARKET_FINGERPRINT: ${{ steps.market-crawl.outputs.fingerprint }}", initial)
        self.assertLess(retry.index("python tools/tracking_source_governance.py\n"),
                        retry.index(crawl + " --snapshot-fingerprint"))
        self.assertIn('[[ -n "$MARKET_FINGERPRINT" ]]', retry)
        self.assertIn('[[ "$MARKET_FINGERPRINT" == "$(' + crawl + ' --snapshot-fingerprint)" ]]', retry)
        self.assertRegex(retry, r"else\s+" + re.escape(crawl) + r"\s+fi")
        self.assertLess(retry.index(crawl + "\n"), retry.index(check))
        for block in (initial, retry):
            self.assertIn("python tools/finalize_full_refresh.py", block)
            self.assertIn("python tools/validate_full_refresh.py", block)
            self.assertIn("python -m unittest discover", block)

    def test_complete_refresh_coalesces_equivalent_requests_but_serializes_crawl_writer(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        top = text.split("\njobs:\n", 1)[0]
        preflight = text.split("  preflight:\n", 1)[1].split("\n  crawl:\n", 1)[0]
        crawl = text.split("  crawl:\n", 1)[1]

        self.assertIn("group: vciq-public-refresh-${{ github.ref }}", top)
        self.assertIn("queue: single", top)
        self.assertNotIn("group: vciq-repository-writer-", top)
        self.assertNotIn("group: vciq-repository-writer-", preflight)
        self.assertIn("group: vciq-repository-writer-${{ github.ref }}", crawl)
        self.assertIn("queue: max", crawl.split("steps:", 1)[0])
        self.assertNotIn("cancel-in-progress:", text)

    def test_full_refresh_runs_once_daily_after_the_us_close(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('cron: "30 6 * * *"', text)
        self.assertIn('timezone: "Asia/Taipei"', text)
        self.assertNotIn("4-22/2", text)

    def test_manual_tracking_config_changes_do_not_start_immediate_full_refresh(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        trigger = text.split("  schedule:", 1)[0]
        self.assertNotIn("      - config/user_tracking.json", trigger)
        self.assertIn("            config/user_tracking.json", text)

    def test_source_portfolio_runtime_changes_start_one_full_refresh(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        for path in (
            "tools/article_publication_gate.py",
            "tools/core_official_adapters.py",
            "tools/source_portfolio.py",
            "tools/full_refresh_input_guard.py",
        ):
            with self.subTest(path=path):
                self.assertIn(f"      - {path}", text)
                self.assertIn(f"            {path}", text)

        for test_module in (
            "tests.test_article_publication_gate",
            "tests.test_core_official_adapters",
            "tests.test_source_portfolio",
            "tests.test_full_refresh_input_guard",
        ):
            with self.subTest(test_module=test_module):
                self.assertIn(test_module, text)

    def test_every_explicit_full_refresh_push_input_is_guarded(self) -> None:
        trigger = WORKFLOW.read_text(encoding="utf-8").split("  schedule:", 1)[0]
        paths_block = trigger.split("    paths:\n", 1)[1]
        paths = re.findall(r"^      - (\S+)$", paths_block, re.MULTILINE)
        self.assertGreater(len(paths), 50)
        self.assertEqual(len(paths), len(set(paths)))
        self.assertFalse(any("*" in path or path.startswith("public/data/") for path in paths))
        self.assertIn("tools/prelisting_collection_report.py", paths)
        self.assertIn("tools/prelisting_quality_reason_counts.py", paths)
        self.assertEqual(set(paths) - set(guard.LIVE_REFRESH_INPUTS), set())

    def test_test_only_changes_do_not_start_a_production_full_refresh(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("      - tests/**/*.py", text)
        self.assertNotIn("      - tests/**", text)

    def test_stale_queued_refresh_skips_network_crawl(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("  preflight:\n", text)
        self.assertIn("outputs:\n      current: ${{ steps.input-currentness.outputs.current }}", text)
        self.assertIn("id: input-currentness", text)
        self.assertIn("python tools/full_refresh_input_guard.py", text)
        self.assertIn('--target origin/main', text)
        self.assertIn('--github-output "$GITHUB_OUTPUT"', text)
        self.assertIn("  crawl:\n    needs: preflight", text)
        self.assertIn("if: needs.preflight.outputs.current == 'true'", text)

        preflight_block = text.split("  preflight:\n", 1)[1].split("\n  crawl:\n", 1)[0]
        self.assertNotIn("crawl_with_wechat_registry.py --source all", preflight_block)
        self.assertNotIn("gh workflow run scheduled-sync.yml", preflight_block)
        self.assertNotIn("vciq-repository-writer-", preflight_block)

    def test_full_refresh_covers_required_source_families(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        required_commands = (
            "python tools/crawl_with_wechat_registry.py --source all --preserve-source-history",
            "python tools/validate_professional_media_snapshot.py --require-articles",
            "python tools/crawl_listed_company_disclosures.py",
            "python tools/cninfo_structured_disclosures.py --require-events",
            "python -m tools.publish_us_ir_baselines",
            "python -m tools.us_ir_baseline_disclosures",
            "python -m tools.us_ir_baseline_disclosures --check --require-events",
            "python tools/eastmoney_transport.py",
            "python tools/validate_full_refresh.py",
        )
        for command in required_commands:
            with self.subTest(command=command):
                self.assertIn(command, text)

    def test_successful_publication_gate_explicitly_dispatches_entity_reconciliation(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("Continue through entity reconciliation before publication", text)
        self.assertIn("steps.data-update.outcome == 'success'", text)
        self.assertIn("steps.data-update.outputs.superseded != 'true'", text)
        self.assertIn("gh workflow run company-candidate-discovery.yml --ref main", text)
        self.assertIn("-f publish_after_reconciliation=true", text)
        self.assertIn("actions: write", text)

    def test_newer_refresh_inputs_supersede_the_unpublished_snapshot(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("REFRESH_INPUT_PATHS=(", text)
        self.assertIn("supersede_if_refresh_inputs_changed()", text)
        self.assertIn("python tools/full_refresh_input_guard.py", text)
        self.assertIn('--base "$GITHUB_SHA"', text)
        self.assertIn('--target "$target_ref"', text)
        self.assertIn("git fetch origin main", text)
        self.assertIn('supersede_if_refresh_inputs_changed "$target_ref"', text)
        self.assertNotIn("supersede_if_refresh_inputs_changed HEAD", text)
        self.assertIn("superseded=true", text)
        self.assertIn("Restart superseded refresh from current main", text)
        self.assertIn("steps.data-update.outputs.superseded == 'true'", text)
        self.assertIn("gh workflow run scheduled-sync.yml --ref main", text)
        self.assertIn("Full refresh superseded", text)

        retry_block = text.split("for attempt in 1 2 3; do", 1)[1]
        supersede = retry_block.index('supersede_if_refresh_inputs_changed "$target_ref"')
        rebase = retry_block.index('git rebase "$target_ref"')
        governance = retry_block.index("python tools/tracking_source_governance.py\n")
        validate = retry_block.index("python tools/validate_full_refresh.py")
        self.assertLess(supersede, rebase)
        self.assertLess(rebase, governance)
        self.assertLess(governance, validate)

    def test_superseded_refresh_does_not_publish_source_health_or_reconcile(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            "steps.data-update.outputs.superseded != 'true'",
            text.split("- name: Sync persistent source health issue", 1)[1].split("env:", 1)[0],
        )
        self.assertIn(
            "steps.data-update.outputs.superseded != 'true'",
            text.split("- name: Continue through entity reconciliation before publication", 1)[1].split("env:", 1)[0],
        )

    def test_full_crawl_persists_audit_without_semantic_article_changes(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("No semantic public-data changes; publishing the completed full-crawl audit.", text)
        self.assertNotIn("No semantic public data changes; skipping Git commit and Pages build.", text)

    def test_full_refresh_validates_shared_source_health_summary(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("tools/source_health_summary.py", text)
        self.assertIn("tests.test_source_health_summary", text)
        self.assertIn("Require canonical source health summary", text)
        self.assertIn("python tools/source_health_summary.py --check", text)

    def test_rebase_recanonicalizes_source_health_without_double_counting_streaks(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        rebase_block = text.split('git rebase "$target_ref"', 1)[1]
        normalize = rebase_block.index("python tools/source_health_summary.py\n")
        governance_apply = rebase_block.index("python tools/tracking_source_governance.py\n")
        governance_check = rebase_block.index("python tools/tracking_source_governance.py --check")
        validate = rebase_block.index("python tools/validate_full_refresh.py")
        self.assertLess(normalize, governance_apply)
        self.assertLess(governance_apply, governance_check)
        self.assertLess(governance_check, validate)
        self.assertNotIn("python tools/update_source_health.py", rebase_block)

    def test_health_driven_governance_is_persisted_and_tracking_is_rebuilt(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        rebase_block = text.split('git rebase "$target_ref"', 1)[1]
        governance = rebase_block.index("python tools/tracking_source_governance.py\n")
        enrich = rebase_block.index("python tools/enrich_tracking_snapshot.py")
        validate = rebase_block.index("python tools/validate_full_refresh.py")
        self.assertLess(governance, enrich)
        self.assertLess(enrich, validate)
        self.assertIn("GOVERNANCE_PATHS=(", text)
        self.assertIn("config/user_tracking.json", text)
        self.assertIn("config/tracking_auto_discovery.json", text)
        self.assertIn('git add "${DATA_PATHS[@]}" "${CONTROL_PATHS[@]}" "${GOVERNANCE_PATHS[@]}"', text)

    def test_rebase_rebuilds_quality_gate_before_full_refresh_validation(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        rebase_block = text.split('git rebase "$target_ref"', 1)[1]
        retention = rebase_block.index("python tools/snapshot_retention.py")
        rebuild = rebase_block.index("python tools/refresh_article_quality_gate.py")
        finalize = rebase_block.index("python tools/finalize_full_refresh.py")
        validate = rebase_block.index("python tools/validate_full_refresh.py")
        self.assertLess(retention, rebuild)
        self.assertLess(rebuild, finalize)
        self.assertLess(finalize, validate)
        self.assertIn("tools/refresh_article_quality_gate.py", text)
        self.assertIn("tests.test_refresh_article_quality_gate", text)

    def test_person_research_plan_and_outcome_memory_are_staged_before_rebase(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        commit_block = text.split(
            "- name: Commit semantically changed public data", 1
        )[1].split("- name: Sync persistent source health issue", 1)[0]
        data_paths = commit_block.split("DATA_PATHS=(", 1)[1].split(")", 1)[0]

        for path in (
            "public/data/person_research_agenda.json",
            "public/data/person_research_queue.json",
            "public/data/person_research_outcomes.json",
        ):
            with self.subTest(path=path):
                self.assertIn(path, data_paths)
        self.assertIn("publish the next research agenda and queue", text)
        final_inputs = text.index("Rebuild the person research plan from final retained inputs")
        retention = text.index("python tools/snapshot_retention.py", final_inputs - 200)
        agenda = text.index("python tools/person_research_agent.py", final_inputs)
        queue = text.index("python tools/person_research_scheduler.py", final_inputs)
        self.assertLess(retention, agenda)
        self.assertLess(agenda, queue)
        self.assertIn(
            'git add "${DATA_PATHS[@]}" "${CONTROL_PATHS[@]}"',
            commit_block,
        )
        self.assertIn("UNCOMMITTED=$(git status --short)", commit_block)
        self.assertLess(
            commit_block.index("UNCOMMITTED=$(git status --short)"),
            commit_block.index('git rebase "$target_ref"'),
        )

    def test_full_refresh_uses_latest_main_under_lock_and_skips_stale_crawl(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        crawl = text.split("  crawl:\n", 1)[1]
        self.assertIn("ref: main", crawl)
        self.assertIn("id: locked-base", crawl)
        self.assertIn('FULL_REFRESH_BASE=$(git rev-parse HEAD)', crawl)
        self.assertIn('--target "$FULL_REFRESH_BASE"', crawl)
        self.assertIn('>> "$GITHUB_ENV"', crawl)
        self.assertLess(crawl.index("ref: main"), crawl.index("id: locked-base"))
        self.assertLess(crawl.index("id: locked-base"), crawl.index("python tools/prepare_full_refresh.py"))
        for step in crawl.split("      - name: ")[2:]:
            if step.startswith("Sync persistent"):
                break
            self.assertIn("if: steps.locked-base.outputs.current == 'true'", step.split("        run:", 1)[0])
        restart = crawl.split("      - name: Restart superseded refresh", 1)[1]
        self.assertIn("steps.locked-base.outputs.current == 'false'", restart)

    def test_publication_guards_protected_paths_before_every_rebase(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('--snapshot-base "$FULL_REFRESH_BASE"', text)
        self.assertIn('--protected-paths "${DATA_PATHS[@]}" "${CONTROL_PATHS[@]}" "${GOVERNANCE_PATHS[@]}"', text)
        self.assertNotIn("git pull --rebase -X theirs", text)
        retry = text.split("for attempt in 1 2 3; do", 1)[1]
        self.assertLess(retry.index("git fetch origin main"), retry.index("target_ref=$(git rev-parse origin/main)"))
        self.assertLess(retry.index("target_ref=$(git rev-parse origin/main)"), retry.index('supersede_if_refresh_inputs_changed "$target_ref"'))
        self.assertLess(retry.index('supersede_if_refresh_inputs_changed "$target_ref"'), retry.index('git rebase "$target_ref"'))
        self.assertLess(retry.index('git rebase "$target_ref"'), retry.index("python tools/validate_full_refresh.py"))
        self.assertIn("git push origin HEAD:main", retry)
        self.assertNotIn("git push --force", retry)


if __name__ == "__main__":
    unittest.main()
