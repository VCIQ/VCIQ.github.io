from pathlib import Path
import json
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "pages.yml"
CONTROL_PLANE_PATH = ROOT / "tools" / "run_pipeline.py"
REFRESH_WORKFLOW_PATH = ROOT / ".github" / "workflows" / "scheduled-sync.yml"
LIGHT_REFRESH_WORKFLOW_PATH = ROOT / ".github" / "workflows" / "frequent-intelligence-refresh.yml"
TRACKING_VALIDATOR_PATH = ROOT / "scripts" / "validate-tracking-snapshot.mjs"


class PagesWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
        cls.refresh_workflow = REFRESH_WORKFLOW_PATH.read_text(encoding="utf-8")
        cls.light_refresh_workflow = LIGHT_REFRESH_WORKFLOW_PATH.read_text(encoding="utf-8")
        cls.tracking_validator = TRACKING_VALIDATOR_PATH.read_text(encoding="utf-8")
        cls.control_plane = CONTROL_PLANE_PATH.read_text(encoding="utf-8")
        cls.lines = [line.strip() for line in cls.workflow.splitlines()]
        cls.runtime_workflow = cls.workflow.split("permissions:", 1)[1]

    def test_pages_build_only_observes_and_validates_public_build_inputs(self):
        python_commands = [
            line for line in self.lines if line.startswith("python tools/")
        ]
        self.assertEqual(
            python_commands,
            [
                "python tools/run_pipeline.py check",
                "python tools/reconcile_entity_resolution.py --check",
                "python tools/company_profile_refresh_queue.py --check",
                "python tools/crawl_articles.py --validate-only",
                "python tools/validate_eastmoney_snapshot.py",
                "python tools/reviewed_rss_projection.py --check",
                "python tools/automatic_rss_projection.py --check",
                "python tools/run_pipeline.py refresh \\",
                "python tools/run_pipeline.py build-provenance \\",
            ],
        )
        self.assertNotIn("company_candidate_review_queue.json", self.runtime_workflow)
        self.assertNotIn("company_candidate_onboarding_state.json", self.runtime_workflow)
        self.assertNotIn("apply_manual_company_trust.py", self.runtime_workflow)
        self.assertNotIn("build_resolved_company_candidates.py", self.runtime_workflow)
        self.assertNotIn("public/data/company_candidates.json", self.runtime_workflow)
        self.assertNotIn("Reconcile derived public data", self.runtime_workflow)
        self.assertNotIn("tools/run_pipeline.py finalize", self.runtime_workflow)

    def test_new_snapshots_do_not_cancel_active_publication(self):
        concurrency = self.workflow.split("\nconcurrency:\n", 1)[1].split("\njobs:\n", 1)[0]
        self.assertRegex(concurrency, r"(?m)^  group: pages$")
        self.assertRegex(concurrency, r"(?m)^  cancel-in-progress: false$")
        self.assertRegex(concurrency, r"(?m)^  queue: single$")

    def test_control_plane_only_pushes_do_not_start_pages(self):
        ignored = (
            "config/user_tracking.json",
            "config/company_candidate_review_queue.json",
            "config/company_candidate_onboarding_state.json",
            "config/company_candidate_decisions.json",
            "config/tracking_capture_inbox.json",
            "config/entity_resolution_decisions.json",
        )
        self.assertIn("paths-ignore:", self.workflow)
        for path in ignored:
            with self.subTest(path=path):
                self.assertIn(f"      - {path}", self.workflow)

    def test_transient_fixed_point_states_defer_pages_without_weakening_validation(self):
        self.assertIn("name: Assess publication readiness", self.workflow)
        self.assertIn("id: publication_readiness", self.workflow)
        self.assertIn("ready: ${{ steps.publication_readiness.outputs.ready }}", self.workflow)
        self.assertIn(
            "entity resolution reconciliation is not at a fixed point",
            self.workflow,
        )
        self.assertIn(
            "tracking configuration is newer than the article snapshot",
            self.workflow,
        )
        self.assertIn("missing crawler coverage record", self.workflow)
        self.assertIn("ready=false", self.workflow)
        self.assertIn("::notice title=Pages deferred::", self.workflow)
        self.assertIn(
            "::error title=Pages readiness check failed::",
            self.workflow,
        )
        self.assertIn("if: needs.build.outputs.ready == 'true'", self.workflow)
        self.assertGreaterEqual(
            self.workflow.count("if: steps.publication_readiness.outputs.ready == 'true'"),
            9,
        )

    def test_deferred_pages_explicitly_starts_the_required_recovery_chain(self):
        self.assertIn("name: Recover deferred publication inputs", self.workflow)
        self.assertIn(
            "entity_reconciliation_required=$entity_reconciliation_required",
            self.workflow,
        )
        self.assertIn("tracking_refresh_required=$tracking_refresh_required", self.workflow)
        self.assertIn(
            "gh workflow run company-candidate-discovery.yml --ref main",
            self.workflow,
        )
        self.assertIn("-f publish_after_reconciliation=true", self.workflow)
        self.assertIn(
            "gh workflow run frequent-intelligence-refresh.yml --ref main",
            self.workflow,
        )
        self.assertIn("-f force_crawl=true", self.workflow)
        recovery = self.workflow.split("- name: Recover deferred publication inputs", 1)[1]
        self.assertIn("NEEDS_ENTITY_RECONCILIATION", recovery)
        self.assertIn("NEEDS_TRACKING_REFRESH", recovery)
        self.assertIn("recrawl_args=(-f recheck_tracking_snapshot=true)", recovery)
        self.assertIn("recrawl_args=(-f require_candidate_ledger=true)", recovery)
        self.assertLess(
            recovery.index("company-candidate-discovery.yml"),
            recovery.index("frequent-intelligence-refresh.yml"),
        )

    def test_tracking_config_waits_for_light_refresh_instead_of_starting_full_refresh(self):
        refresh_trigger = self.refresh_workflow.split("  schedule:", 1)[0]
        self.assertNotIn("      - config/user_tracking.json", refresh_trigger)
        self.assertIn("      - config/user_tracking.json", self.workflow)
        self.assertIn(
            "Pages must wait for that workflow to commit the matching public snapshot",
            self.workflow,
        )
        self.assertIn("workflow_dispatch:", self.light_refresh_workflow)
        self.assertIn("python tools/enrich_tracking_snapshot.py", self.light_refresh_workflow)
        self.assertIn("-f publish_after_reconciliation=true", self.light_refresh_workflow)
        self.assertIn("-f publish_after_reconciliation=true", self.refresh_workflow)
        self.assertIn("run: npm run build:pages", self.workflow)
        self.assertNotIn("ALLOW_INCOMPLETE_TRACKING_COVERAGE", self.workflow)

    def test_terminal_deploy_can_handoff_to_research_without_creating_a_refresh_race(self):
        self.assertIn("run_research_after_deploy:", self.workflow)
        self.assertIn("type: boolean", self.workflow)
        self.assertIn("default: false", self.workflow)
        self.assertIn("actions: write", self.workflow)
        deploy = self.workflow.split("  deploy:", 1)[1]
        deployment = deploy.index("uses: actions/deploy-pages@v4")
        research_command = (
            'gh workflow run research-agent-v1.yml --ref main --repo "$GITHUB_REPOSITORY"'
        )
        research = deploy.index(research_command)
        self.assertLess(deployment, research)
        self.assertIn("inputs.run_research_after_deploy == true", deploy)
        self.assertIn(research_command, deploy)

        # Audited acceptance reads verifier code from the archived exact commit.
        # It must not resolve a moving branch or rerun a data-producing pipeline
        # after the artifact has already been deployed.
        steps = re.split(r"(?m)^      - ", deploy)[1:]
        checkouts = [step for step in steps if "uses: actions/checkout@" in step]
        self.assertEqual(len(checkouts), 1)
        checkout = checkouts[0]
        audit_condition = "needs.build.outputs.candidate_ledger_sha256 != ''"
        self.assertEqual(re.findall(r"(?m)^\s+if:\s*(.+)$", checkout),
                         [audit_condition + " || (github.ref == 'refs/heads/main' && needs.build.outputs.company_index_sha256 != '')"])
        self.assertEqual(
            re.findall(r"(?m)^\s+ref:\s*(.+)$", checkout),
            ["${{ needs.archive-candidate-ledger.outputs.source_sha || github.sha }}"],
        )
        acceptance = next(step for step in steps
                          if "id: publication_acceptance" in step)
        self.assertEqual(re.findall(r"(?m)^\s+if:\s*(.+)$", acceptance), [audit_condition])
        self.assertIn(
            "EXPECTED_COMMIT: ${{ needs.archive-candidate-ledger.outputs.source_sha }}",
            acceptance,
        )
        self.assertLess(deployment, deploy.index(checkout))
        self.assertLess(deploy.index(checkout), deploy.index(acceptance))
        self.assertLess(deploy.index(acceptance), research)
        research_step = next(step for step in steps if research_command in step)
        self.assertEqual(
            re.findall(r"(?m)^\s+if:\s*(.+)$", research_step),
            ["github.event_name == 'workflow_dispatch' && inputs.run_research_after_deploy == true "
             "&& (needs.build.outputs.candidate_ledger_sha256 == '' || "
             "steps.publication_acceptance.outputs.verified == 'true')"],
        )

        self.assertEqual(
            [line.strip() for line in deploy.splitlines() if "gh workflow run " in line],
            ["run: " + research_command,
             "if ! gh workflow run observe-pages-deployment.yml \\"],
        )
        self.assertEqual(
            re.findall(r"(?m)^\s*(?:if\s+)?python(?:3)?\s+([^\n]+)", deploy),
            ["-m tools.verify_article_publication \\", "-m tools.verify_prelisting_company_display \\"],
        )
        for forbidden in (
            "tools/crawl", "tools/enrich_tracking_snapshot.py",
            "tools/migrate_article_entities.py", "tools/snapshot_retention.py",
            "tools/run_pipeline.py finalize", "tools/run_pipeline.py refresh",
            "git fetch", "git pull", "git checkout", "git reset", "git restore",
            "git add", "git commit", "git push", "out/data/",
            "company-candidate-discovery.yml", "company-candidate-onboarding.yml",
            "frequent-intelligence-refresh.yml", "scheduled-sync.yml",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, deploy)

    def test_company_index_acceptance_is_bound_to_actual_export_and_exact_commit(self):
        self.assertIn("company_index_sha256: ${{ steps.company_index_artifact.outputs.company_index_sha256 }}", self.workflow)
        build = self.workflow.split("      - name: Bind the exported independent company index\n", 1)[1].split("\n      - name:", 1)[0]
        deploy = self.workflow.split("      - name: Verify the deployed independent company index\n", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn("if: github.ref == 'refs/heads/main' && needs.build.outputs.company_index_sha256 != ''", deploy)
        self.assertNotIn("continue-on-error: true", deploy)
        self.assertIn("for attempt in 1 2 3; do", deploy)
        self.assertIn("exit 1", deploy)
        self.assertIn("vars.VCIQ_PRELISTING_INDEX_PUBLISH != 'false'", build)
        self.assertIn('test "$(git rev-parse HEAD)" = "$GITHUB_SHA"', deploy)
        self.assertIn('--expected-commit "$GITHUB_SHA" --expected-index "$index"', deploy)
        self.assertIn('EXPECTED_INDEX_SHA256: ${{ needs.build.outputs.company_index_sha256 }}', deploy)
        self.assertNotIn("gh workflow run", deploy)
        self.assertNotIn("git push", deploy)
        self.assertEqual(re.findall(r"public/data/[^\s\"\']+", deploy), ["public/data/prelisting_independent_index.json"])
        shell = textwrap.dedent(build.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exported = root / "out/data/prelisting_independent_index.json"
            tracked = root / "public/data/prelisting_independent_index.json"
            exported.parent.mkdir(parents=True)
            tracked.parent.mkdir(parents=True)
            tracked.write_bytes(b"checked-index")
            output = root / "outputs"
            env = dict(os.environ, GITHUB_OUTPUT=str(output))
            def run(required):
                output.unlink(missing_ok=True)
                return subprocess.run(["bash", "-c", shell], cwd=root,
                                      env=dict(env, VCIQ_PRELISTING_INDEX_REQUIRED=required),
                                      capture_output=True, text=True, timeout=15)
            # A missing (guard-omitted) required index may not publish.
            missing = run("true")
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("Required independent company index is absent", missing.stdout)
            self.assertFalse(output.exists())
            # Preserve the explicit rollback/non-main path.
            self.assertEqual(run("false").returncode, 0)
            self.assertEqual(output.read_text(), "company_index_sha256=\n")
            exported.write_bytes(tracked.read_bytes())
            self.assertEqual(run("true").returncode, 0)
            self.assertEqual(output.read_text(),
                "company_index_sha256=" + hashlib.sha256(tracked.read_bytes()).hexdigest() + "\n")
            exported.write_bytes(b"other-index")
            self.assertNotEqual(run("true").returncode, 0)
            self.assertFalse(output.exists())
            exported.unlink()
            exported.symlink_to(tracked)
            self.assertNotEqual(run("true").returncode, 0)
            self.assertFalse(output.exists())

    def test_tracking_hash_mismatch_exposes_only_safe_short_hashes(self):
        self.assertIn("expected=${expectedHash.slice(0, 12)}", self.tracking_validator)
        self.assertIn("actual=${actualHash.slice(0, 12)}", self.tracking_validator)
        self.assertNotIn("JSON.stringify(config)", self.tracking_validator)

    def test_observation_callback_is_last_and_requires_verified_main_deployment(self):
        deploy = self.workflow.split("  deploy:\n", 1)[1]
        step = deploy.split("      - name: Request observation after successful deployment\n", 1)[1]
        self.assertNotIn("\n      - name:", step)
        self.assertIn("!cancelled() && github.ref == 'refs/heads/main'", step)
        self.assertIn("steps.deployment.outcome == 'success'", step)
        self.assertIn("needs.build.outputs.candidate_ledger_sha256 == ''", step)
        self.assertIn("steps.publication_acceptance.outputs.verified == 'true'", step)
        self.assertIn("-f observation_only=true", step)
        self.assertIn('-f pages_run_id="$GITHUB_RUN_ID"', step)

    def test_observation_callback_sends_exact_run_and_contains_dispatch_failure(self):
        step = self.workflow.split("      - name: Request observation after successful deployment\n", 1)[1]
        shell = textwrap.dedent(step.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            calls = root / "calls.jsonl"
            fake = root / "gh"
            fake.write_text(textwrap.dedent(f'''\
                #!{shutil.which("python3")}
                import json, os, sys
                with open(os.environ["FAKE_CALLS"], "a") as stream:
                    print(json.dumps(sys.argv[1:]), file=stream)
                sys.exit(int(os.environ["FAKE_EXIT"]))
                '''))
            fake.chmod(0o755)
            for code in (0, 1):
                with self.subTest(code=code):
                    calls.unlink(missing_ok=True)
                    env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}",
                               GITHUB_REPOSITORY="VCIQ/VCIQ.github.io", GITHUB_RUN_ID="3141",
                               FAKE_CALLS=str(calls), FAKE_EXIT=str(code))
                    result = subprocess.run(["bash", "-c", shell], cwd=root, env=env,
                                            capture_output=True, text=True, timeout=15)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual([json.loads(line) for line in calls.read_text().splitlines()], [[
                        "workflow", "run", "observe-pages-deployment.yml", "--ref", "main",
                        "--repo", "VCIQ/VCIQ.github.io", "-f", "observation_only=true",
                        "-f", "pages_run_id=3141"]])
                    self.assertEqual("::warning::" in result.stdout, code != 0)

    def test_pages_build_is_pinned_to_the_event_commit(self):
        self.assertIn("ref: ${{ github.sha }}", self.workflow)
        self.assertIn("fetch-depth: 0", self.workflow)
        self.assertIn('test "$(git rev-parse HEAD)" = "${GITHUB_SHA}"', self.workflow)
        self.assertEqual(
            self.workflow.count("git diff --exit-code -- config public/data"),
            2,
        )
        self.assertIn(
            "git restore -- public/data/innovation-capital-feed.json",
            self.workflow,
        )
        read_only = self.workflow.split(
            "- name: Verify the build stayed read-only", 1
        )[1]
        self.assertIn(
            "git restore -- public/data/innovation-capital-feed.json",
            read_only,
        )
        self.assertLess(
            read_only.index("git restore -- public/data/innovation-capital-feed.json"),
            read_only.index("git diff --exit-code -- config public/data"),
        )

    def test_tracking_coverage_cannot_be_bypassed(self):
        self.assertNotIn("ALLOW_INCOMPLETE_TRACKING_COVERAGE", self.workflow)
        self.assertIn("run: npm run build:pages", self.workflow)
        self.assertIn("node scripts/validate-tracking-snapshot.mjs", self.workflow)

    def test_deployed_artifact_records_source_sha_and_control_plane_hashes(self):
        self.assertIn('"sourceSha": git_head(root)', self.control_plane)
        self.assertIn("--output out/build-provenance.json", self.workflow)
        self.assertIn("--lineage out/data/data_lineage.json", self.workflow)
        self.assertIn("--health out/data/pipeline_health.json", self.workflow)
        self.assertIn("uses: actions/upload-pages-artifact@v3", self.workflow)


if __name__ == "__main__":
    unittest.main()
