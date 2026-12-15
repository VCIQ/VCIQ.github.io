from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "research-agent-v1.yml"
PAGES_WORKFLOW = ROOT / ".github" / "workflows" / "pages.yml"


class ResearchAgentWorkflowTest(unittest.TestCase):
    def test_personal_jobs_never_receive_model_secrets(self) -> None:
        for name in ("research-agent-v1", "research-agent-api-smoke",
                     "native-event-research", "company-candidate-onboarding"):
            with self.subTest(workflow=name):
                workflow = (WORKFLOW.parent / f"{name}.yml").read_text(encoding="utf-8")
                self.assertNotIn("SILICONFLOW_", workflow)
                self.assertNotIn("api.siliconflow", workflow)

    def test_model_recovery_requires_actual_inference_and_healthy_output(self) -> None:
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('model.get("used") is True', workflow)
        block = workflow.split("Sync persistent Research Agent degradation issue", 1)[1]
        self.assertIn("RUN_STATUS: ${{ steps.research-status.outputs.run_status }}", block)
        self.assertIn("MODEL_USED: ${{ steps.research-status.outputs.model_used }}", block)
        self.assertIn(
            'elif [ "$HEALTH_STATUS" = "success" ] && [ "$RUN_STATUS" = "model" ] '
            '&& [ "$MODEL_USED" = "true" ] && [ -n "$ISSUE_NUMBER" ]; then',
            block,
        )

    def test_research_runs_share_the_repository_writer_lock(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("group: vciq-repository-writer-${{ github.ref }}", text)
        self.assertIn("queue: max", text)
        self.assertNotIn("queue: single", text)
        self.assertNotIn("cancel-in-progress:", text)

    def test_research_has_daily_reusable_manual_and_implementation_entrypoints(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("  workflow_call:", text)
        self.assertIn('cron: "30 21 * * *"', text)
        self.assertIn('timezone: "Asia/Taipei"', text)
        self.assertIn("  workflow_dispatch:", text)
        self.assertIn("  push:\n", text)
        for path in (
            "tools/research_agent.py",
            "tools/research_agent_evidence_policy.py",
            "tools/research_agent_evidence_contract_v2.py",
            "tools/research_agent_article_events.py",
            "tools/research_agent_research_objects.py",
            "tools/research_agent_thesis_memory.py",
            "tools/research_agent_enhanced_runtime.py",
            "scripts/build-research-agent-object-snapshot.ts",
            "scripts/build-innovation-capital-thesis-memory.ts",
            "lib/innovation-capital-research.ts",
            "lib/innovation-capital-thesis-memory.ts",
        ):
            self.assertIn(f"      - {path}", text)
        self.assertNotIn("workflow_run:", text)
        self.assertNotIn('workflows: ["Refresh public intelligence"]', text)

    def test_canonical_object_snapshot_is_built_before_research_generation(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("actions/setup-node@v4", text)
        self.assertIn("node-version: 22", text)
        self.assertIn("Install locked frontend dependencies", text)
        self.assertIn("run: npm ci", text)
        self.assertIn("Build canonical Research Agent object snapshot", text)
        self.assertIn(
            "node --import tsx scripts/build-research-agent-object-snapshot.ts",
            text,
        )
        self.assertLess(
            text.index("Build canonical Research Agent object snapshot"),
            text.index("Update persistent Innovation Capital thesis memory"),
        )
        self.assertLess(
            text.index("Update persistent Innovation Capital thesis memory"),
            text.index("Generate evidence-linked daily research"),
        )
        self.assertIn(
            "node --import tsx scripts/build-innovation-capital-thesis-memory.ts",
            text,
        )
        # The bridge is transient input; only durable Research Agent outputs are committed.
        self.assertNotIn('public/data/research_agent_objects.json\n          )', text)

    def test_api_fallback_is_published_as_degraded_and_can_raise_a_persistent_alert(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('health_status = "degraded" if status.endswith("-fallback") else "success"', text)
        self.assertIn('--status "$RESEARCH_HEALTH_STATUS"', text)
        self.assertIn("fallback_streak", text)
        self.assertIn('if [ "${FALLBACK_STREAK:-0}" -ge 3 ]', text)
        self.assertIn("Research Agent 连续规则降级", text)
        self.assertIn("issues: write", text)

    def test_daily_anomalies_warn_and_sync_a_separate_persistent_issue(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")

        self.assertIn('rejection_reasons.get("entity_mismatch")', text)
        self.assertIn('change_summary.get("possibleConflicts")', text)
        self.assertIn('report.get("duplicatesSuppressed")', text)
        self.assertIn('report.get("sourceClassificationWarnings")', text)
        self.assertIn("::warning title=Research Agent data anomaly::", text)
        self.assertIn("[自动告警] Research Agent 数据异常", text)
        self.assertIn('if [ "${ANOMALY_COUNT:-0}" -gt 0 ]', text)
        self.assertIn('elif [ "$ISSUE_STATE" = "OPEN" ]', text)
        self.assertIn('gh issue close "$ISSUE_NUMBER" --reason completed', text)
        self.assertIn("[自动告警] Research Agent 连续规则降级", text)
        self.assertLess(
            text.index("Detect Research Agent data anomalies"),
            text.index("Validate published research contract"),
        )

    def test_publication_race_reschedules_fresh_run_instead_of_rebasing_stale_report(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")

        self.assertIn("if ! git push origin HEAD:main; then", text)
        self.assertIn("Refusing to rebase and publish stale research", text)
        self.assertIn("GH_TOKEN: ${{ github.token }}", text)
        self.assertIn("gh run list", text)
        self.assertIn("--workflow research-agent-v1.yml", text)
        self.assertIn('grep -vx "$GITHUB_RUN_ID"', text)
        self.assertIn("gh workflow run research-agent-v1.yml --ref main", text)
        self.assertIn("already queued/running", text)
        self.assertNotIn("git pull --rebase", text)
        self.assertNotIn("for attempt in 1 2 3", text)

    def test_terminal_pages_deployment_dispatches_research(self) -> None:
        pages = PAGES_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("run_research_after_deploy:", pages)
        self.assertIn("Continue to Research Agent after terminal publication", pages)
        self.assertIn("inputs.run_research_after_deploy == true", pages)
        self.assertIn("gh workflow run research-agent-v1.yml --ref main", pages)
        self.assertIn("actions: write", pages)

    def test_research_still_validates_runtime_and_control_plane_before_generation(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            "python -m unittest tests.test_research_agent tests.test_research_agent_workflow",
            text,
        )
        for module in (
            "tools/research_agent_article_events.py",
            "tools/research_agent_research_objects.py",
            "tools/research_agent_thesis_memory.py",
        ):
            self.assertIn(module, text)
        for suite in (
            "tests.test_research_agent_runtime",
            "tests.test_research_agent_evidence_policy",
            "tests.test_research_agent_evidence_contract_v2",
            "tests.test_research_agent_article_events",
            "tests.test_research_agent_research_objects",
            "tests.test_research_agent_thesis_memory",
            "tests.test_research_agent_event_history",
            "tests.test_research_agent_publication_handoff",
        ):
            self.assertIn(f"python -m unittest {suite}", text)
        self.assertIn(
            "node --import tsx --test tests/innovation-capital-thesis-memory.test.ts",
            text,
        )
        self.assertIn("public/data/innovation_capital_thesis_memory.json", text)
        self.assertIn("python tools/run_pipeline.py check", text)


if __name__ == "__main__":
    unittest.main()
