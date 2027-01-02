#!/usr/bin/env python3
"""Detect whether a full-refresh run still matches current live inputs.

A full public-intelligence refresh is expensive and may wait in the shared
repository-writer queue.  This module centralizes the paths that define crawler
execution semantics so both the cheap preflight and the final publication guard
can determine whether a queued/running refresh is stale.

Only *live refresh inputs* belong here.  Generated public snapshots are
intentionally excluded: a data-only commit must not invalidate a crawl that was
started from the same source/runtime configuration.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]

LIVE_REFRESH_INPUTS: tuple[str, ...] = (
    ".github/workflows/scheduled-sync.yml",
    ".github/workflows/manual-tracking.yml",
    ".github/workflows/manual-tracking-batch.yml",
    "tools/crawl_with_wechat_registry.py",
    "tools/crawl_articles.py",
    "tools/crawl_official_companies.py",
    "tools/article_candidate_ledger.py",
    "tools/full_refresh_candidate_audit.py",
    "tools/prelisting_collection_report.py",
    "tools/prelisting_direct_sources.py",
    "tools/social_reviewed_publications.py",
    "tools/prelisting_company_scope.py",
    "tools/enrich_tracking_snapshot.py",
    "config/social_reviewed_publications.json",
    "tools/audit_prelisting_direct_shadow.py",
    "tools/audit_prelisting_direct_expanded.py",
    "tools/audit_prelisting_direct_cohort3.py",
    "tools/audit_prelisting_direct_cohort4.py",
    "tools/audit_prelisting_direct_cohort5.py",
    "tools/audit_prelisting_direct_observation.py",
    "tools/audit_prelisting_direct_evidence.py",
    "tools/audit_institution_news_live.py",
    "config/prelisting_direct_sources.json",
    "tools/article_publication_gate.py",
    "tools/core_official_adapters.py",
    "tools/source_portfolio.py",
    "tools/full_refresh_input_guard.py",
    "tools/person_research_agent.py",
    "tools/person_research_scheduler.py",
    "tools/person_identity_contract.py",
    "lib/person-identity-policy.json",
    "lib/person-identity-validation.ts",
    "lib/person-name-normalization.ts",
    "tools/manual_tracking_keyword_support.py",
    "tools/manual_tracking_entrypoint.py",
    "tools/manual_tracking_batch_entrypoint.py",
    "config/automation_jobs.json",
    "config/company_registry.json",
    "config/listed_innovation_companies.json",
    "config/intelligence_sources.json",
    "config/user_tracking.json",
    "config/listed_company_disclosure_sources.json",
    "config/professional_technology_media_sources.json",
    "config/wechat_sources.json",
    "config/wechat_public_indexes.json",
    "config/official_company_sources.json",
    "config/person_profile_overrides.json",
    "config/source_health_policy.json",
    "config/source_quality_reviews.json",
    # Every explicit scheduled-sync push input must also invalidate a stale crawl.
    "tools/crawl_listed_company_disclosures.py",
    "tools/cninfo_structured_disclosures.py",
    "tools/sec_structured_disclosures.py",
    "tools/sec_configured_disclosures.py",
    "tools/us_ir_sec_disclosures.py",
    "tools/us_ir_search_disclosures.py",
    "tools/us_ir_baseline_disclosures.py",
    "tools/publish_us_ir_baselines.py",
    "tools/snapshot_retention.py",
    "tools/refresh_article_quality_gate.py",
    "tools/crawl_with_tracking.py",
    "tools/crawl_tracked_articles.py",
    "tools/crawl_with_source_categories.py",
    "tools/venture_media_sources.py",
    "tools/venture_media_transport.py",
    "tools/venture_media_runtime.py",
    "tools/prelisting_quality_reason_counts.py",
    "tools/http_request_policy.py",
    "tools/http_policy_bridge.py",
    "tools/semantic_data_diff.py",
    "tools/update_source_health.py",
    "tools/source_health_summary.py",
    "tools/tracking_source_governance.py",
    "tools/source_evidence.py",
    "tools/source_health_runtime.py",
    "tools/source_performance.py",
    "tools/source_quality_reviews.py",
    "tools/source_performance_review.py",
    "tools/professional_media_progress.py",
    "tools/professional_media_sources.py",
    "tools/validate_professional_media_snapshot.py",
    "tools/adaptive_public_sources.py",
    "tools/generic_web_sources.py",
    "tools/wechat_public_sources.py",
    "tools/wechat_registry_bridge.py",
    "tools/wechat_index_context_guard.py",
    "tools/wechat_index_record_fallback.py",
    "tools/wechat_source_registry.py",
    "tools/wechat_sogou_index.py",
    "tools/wechat_sogou_bridge.py",
    "tools/robust_web_fallback.py",
    "tools/prepare_full_refresh.py",
    "tools/finalize_full_refresh.py",
    "tools/validate_full_refresh.py",
    "tools/validate_user_source_coverage.py",
    "tools/tracking_taxonomy.py",
    "tools/venture_taxonomy.py",
    "config/venture_taxonomy.json",
    "tools/tracking_quality.py",
    "tools/crawl_market_profiles.py",
    "tools/refresh_market_profiles.py",
    "tools/refresh_market_profiles_enriched.py",
    "tools/market_profile_enrichment.py",
    "tools/market_quote_news_sources.py",
    "tools/validate_market_profiles.py",
    "tools/refresh_people_profiles.py",
    "tools/refresh_people_profiles_with_video.py",
    "tools/person_research_outcome_memory.py",
    "tools/person_research_strategy_memory.py",
    "tools/person_research_cost_model.py",
    "tools/person_video_discovery.py",
    "tools/bytedance_official_sources.py",
    "tools/validate_bytedance_official_live.py",
    "tools/crawl_official_with_tracking.py",
    "tools/crawl_official_with_source_categories.py",
    "tools/eastmoney_transport.py",
    "tools/eastmoney_entities.py",
    "tools/refine_eastmoney_snapshot.py",
    "tools/validate_eastmoney_snapshot.py",
    "tools/migrate_article_entities.py",
    "tools/run_pipeline.py",
    "tools/enforce_venture_entity_semantics.py",
    "tools/build_pipeline_health.py",
    "lib/listed-company-disclosure-data.ts",
    "lib/venture-profile-data-with-disclosures.ts",
    "tsconfig.json",
    ".github/workflows/source-performance-review.yml",
)


def changed_live_inputs(
    base: str,
    target: str,
    *,
    cwd: Path | str = ROOT,
    inputs: Sequence[str] = LIVE_REFRESH_INPUTS,
) -> list[str]:
    """Return live input paths changed between two git refs."""

    completed = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            base,
            target,
            "--",
            *inputs,
        ],
        cwd=str(cwd),
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return [line.strip() for line in completed.stdout.splitlines() if line.strip()]


def evaluate_currentness(
    base: str,
    target: str,
    *,
    cwd: Path | str = ROOT,
    snapshot_base: str | None = None,
    protected_paths: Sequence[str] = (),
) -> dict[str, object]:
    """Compare live inputs with the trigger and generated outputs with the locked baseline."""
    if bool(snapshot_base) != bool(protected_paths):
        raise ValueError("snapshot_base and protected_paths must be provided together")
    changed = changed_live_inputs(base, target, cwd=cwd)
    result: dict[str, object] = {
        "current": not changed,
        "base": base,
        "target": target,
        "changedPaths": changed,
        "inputCount": len(LIVE_REFRESH_INPUTS),
    }
    if snapshot_base is not None:
        snapshot_changes = changed_live_inputs(
            snapshot_base, target, cwd=cwd, inputs=protected_paths
        )
        result.update({
            "snapshotBase": snapshot_base,
            "changedSnapshotPaths": snapshot_changes,
            "current": not changed and not snapshot_changes,
        })
    return result


def _append_github_output(path: str, current: bool) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"current={'true' if current else 'false'}\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument(
        "--github-output",
        default="",
        help="Append current=true/false to this GitHub Actions output file.",
    )
    parser.add_argument("--snapshot-base", help="Actual main commit checked out under the writer lock")
    parser.add_argument("--protected-paths", nargs="+", default=[], help="Generated paths that must not change during the crawl")
    args = parser.parse_args()
    if bool(args.snapshot_base) != bool(args.protected_paths):
        parser.error("--snapshot-base and --protected-paths must be provided together")

    result = evaluate_currentness(
        args.base, args.target,
        snapshot_base=args.snapshot_base, protected_paths=args.protected_paths,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    output_path = args.github_output or os.environ.get("GITHUB_OUTPUT", "")
    if output_path:
        _append_github_output(output_path, bool(result["current"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
