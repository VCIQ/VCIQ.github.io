"""Review-only candidate quality isolation, without file writes or dispatches.

This pure reconciliation layer replays the original onboarding transaction and
then replays it with explicitly classified first-profile quality holds. The
transaction wrapper proves freshness before the workflow rebuilds derived
outputs and atomically publishes the validated repository state.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any

from . import onboard_company_candidates as onboarding
from .company_registry import normalize_registry
from .crawl_venture_profiles import evaluate_quality
from .ensure_venture_profile_coverage import validate_onboarded_company_profile


class IsolationError(ValueError):
    """Unknown, inconsistent or global errors must abort the transaction."""


LOCAL_PARTIAL_ERRORS = frozenset({
    "partial crawl has fewer than two pages",
    "partial crawl has fewer than four sections",
    "partial crawl evidence score below 70",
    "partial crawl has fewer than two official sources",
    "partial crawl contains warnings",
    "partial crawl lacks core company sections",
})


def require(condition: bool, message: str) -> None:
    if not condition:
        raise IsolationError(message)


def slug_rows(payload: dict[str, Any]) -> dict[str, dict]:
    rows = payload.get("companies")
    require(isinstance(rows, list), "invalid companies list")
    result = {}
    for row in rows:
        require(isinstance(row, dict), "invalid company row")
        slug = row.get("slug")
        require(isinstance(slug, str) and bool(slug) and slug not in result,
                "missing or duplicate company slug")
        result[slug] = row
    return result


def registry_content(payload: dict[str, Any]) -> dict:
    return {k: v for k, v in normalize_registry(payload).items() if k != "generatedAt"}


def validate_staged_onboarding(
    candidates: dict, prepared_decisions: dict, base_registry: dict, base_sources: dict,
    staged_decisions: dict, staged_registry: dict, staged_sources: dict, staged_report: dict,
) -> tuple:
    """Validate the same prepared transaction, including merge-only batches."""
    require(staged_report.get("failedCount") == 0, "original onboarding failed")
    now = datetime.fromisoformat(staged_report["generatedAt"])
    require(now.tzinfo is not None, "missing timezone on staged report")
    prepared = onboarding.normalize_decisions(prepared_decisions)
    replay_decisions, replay_registry, replay_sources, replay_report = onboarding.process_onboarding(
        candidates, prepared, base_registry, base_sources, now=now
    )
    require(replay_report["failedCount"] == 0, "original onboarding replay failed")
    require(all(staged_report.get(k) == v for k, v in replay_report.items()),
            "staged report differs from original replay")
    require(onboarding.normalize_decisions(staged_decisions) == replay_decisions,
            "staged decisions differ from original replay")
    require(registry_content(staged_registry) == registry_content(replay_registry),
            "staged registry differs from original replay")
    require(staged_sources == replay_sources, "staged sources differ from original replay")
    return now, prepared, replay_decisions, replay_report


def status_index(snapshot: dict, company_slugs: set, institution_slugs: set) -> dict:
    expected = {("company", s) for s in company_slugs} | {
        ("institution", s) for s in institution_slugs
    }
    rows = snapshot.get("sourceStatus")
    require(isinstance(rows, list), "missing sourceStatus list")
    result = {}
    for row in rows:
        require(isinstance(row, dict), "invalid sourceStatus row")
        key = (row.get("kind"), row.get("slug"))
        require(key in expected and key not in result, "unexpected/duplicate sourceStatus")
        result[key] = row
    require(set(result) == expected, "incomplete sourceStatus")
    return result


def snapshot_indexes(snapshot: dict, expected_companies: set) -> tuple[dict, dict, dict]:
    companies, institutions = snapshot.get("companies"), snapshot.get("institutions")
    require(isinstance(companies, dict) and isinstance(institutions, dict),
            "invalid profile snapshot maps")
    require(set(companies) == expected_companies, "profile coverage differs from registry")
    statuses = status_index(snapshot, expected_companies, set(institutions))
    require(snapshot.get("qualityGate", {}).get("passed") is True,
            "global snapshot gate failed")
    quality = evaluate_quality(companies, institutions, len(companies),
                               len(institutions), list(statuses.values()))
    require(quality["passed"], "recomputed global snapshot gate failed")
    return companies, institutions, statuses


def isolate_first_profile_quality(
    *,
    candidates: dict,
    prepared_decisions: dict,
    base_registry: dict,
    base_sources: dict,
    base_snapshot: dict,
    staged_decisions: dict,
    staged_registry: dict,
    staged_sources: dict,
    staged_report: dict,
    staged_snapshot: dict,
) -> dict[str, Any]:
    """Return an isolated replay plan; never mutate inputs.

    Only newly created slugs with recognized local partial-quality failures can
    be held. Identity, stale evidence, global gate, collision, unexpected
    snapshot mutation, or failed replay errors remain fail-closed. The original
    acceptance and evidence fingerprint survive a hold; no published status or
    public profile survives for that candidate.
    """
    now, prepared, replay_decisions, replay_report = validate_staged_onboarding(
        candidates, prepared_decisions, base_registry, base_sources,
        staged_decisions, staged_registry, staged_sources, staged_report,
    )
    old_rows, new_rows = slug_rows(base_registry), slug_rows(staged_registry)
    old_slugs, new_slugs = set(old_rows), set(new_rows)
    published = replay_report["publishedSlugs"]
    require(len(published) == len(set(published)) and
            new_slugs == old_slugs | set(published) and not old_slugs.intersection(published),
            "not an isolated new-slug transaction")
    require(set(slug_rows(base_sources)) == old_slugs and
            set(slug_rows(staged_sources)) == new_slugs, "official-source coverage mismatch")
    old_profiles, old_institutions, old_status = snapshot_indexes(base_snapshot, old_slugs)
    profiles, institutions, statuses = snapshot_indexes(staged_snapshot, new_slugs)
    require(old_institutions == institutions, "unrelated institution profile changed")
    require(all(profiles[s] == old_profiles[s] for s in old_slugs),
            "unrelated existing company profile changed")
    require(all(statuses[k] == v for k, v in old_status.items()),
            "unrelated existing source status changed")
    meta = {"companies", "institutions", "sourceStatus", "qualityGate", "generatedAt"}
    base_meta = {k: v for k, v in base_snapshot.items() if k not in meta}
    staged_meta = {k: v for k, v in staged_snapshot.items() if k not in meta}
    # The current per-slug crawler emits the raw schema-1 projection, even
    # when the prior enriched snapshot is schema 2 / research model 3.
    # Accept only that documented transition, not arbitrary metadata loss.
    known_raw_projection = (base_meta == {"schemaVersion": 2, "researchModelVersion": 3}
                            and staged_meta == {"schemaVersion": 1})
    require(base_meta == staged_meta or known_raw_projection,
            "unrelated snapshot metadata changed")

    filtered = deepcopy(prepared)
    holds = {}
    for slug in published:
        issues = validate_onboarded_company_profile(new_rows[slug], profiles[slug], staged_snapshot)
        if not issues:
            continue
        prefix = slug + ": "
        require(profiles[slug].get("status") == "partial" and all(
            issue.startswith(prefix) and issue[len(prefix):] in LOCAL_PARTIAL_ERRORS
            for issue in issues
        ), f"non-local profile validation failure: {slug}: {issues}")
        key = new_rows[slug].get("onboarding", {}).get("candidateKey")
        before = filtered["decisions"].get(key)
        require(isinstance(before, dict) and before.get("status") == "accepted",
                "hold missing original accepted decision")
        state = before.get("onboarding", {})
        require(state.get("status") == "requested" and state.get("profile", {}).get("slug") == slug
                and not state.get("publishedSlug") and not before.get("mergedSlug"),
                "hold does not match original unpublished request")
        before["onboarding"] = {
            **state,
            "status": "failed",
            "error": "; ".join(issues),
            "attemptedAt": staged_report["generatedAt"],
            "publishedAt": "",
            "publishedSlug": "",
        }
        holds[slug] = {"candidateKey": key, "issues": issues}

    decisions, registry, sources, report = onboarding.process_onboarding(
        candidates, filtered, base_registry, base_sources, now=now
    )
    require(report["failedCount"] == 0, "filtered onboarding replay failed")
    kept = set(published) - set(holds)
    require(set(report["publishedSlugs"]) == kept and
            report["mergedSlugs"] == replay_report["mergedSlugs"], "publication/merge replay mismatch")
    expected = old_slugs | kept
    require(set(slug_rows(registry)) == expected == set(slug_rows(sources)),
            "replayed coverage mismatch")
    require(slug_rows(registry) == {s: new_rows[s] for s in expected} and
            slug_rows(sources) == {s: slug_rows(staged_sources)[s] for s in expected},
            "replay changed non-held registry/source rows")
    held_keys = {v["candidateKey"] for v in holds.values()}
    require(set(decisions["decisions"]) == set(replay_decisions["decisions"]) and all(
        v == replay_decisions["decisions"][k] for k, v in decisions["decisions"].items()
        if k not in held_keys
    ), "replay changed non-held decisions")

    result_snapshot = deepcopy(staged_snapshot)
    result_snapshot["companies"] = {s: deepcopy(profiles[s]) for s in sorted(expected)}
    result_snapshot["sourceStatus"] = [
        deepcopy(row) for row in staged_snapshot["sourceStatus"]
        if not (row.get("kind") == "company" and row.get("slug") in holds)
    ]
    result_snapshot["qualityGate"] = evaluate_quality(
        result_snapshot["companies"], result_snapshot["institutions"], len(expected),
        len(institutions), result_snapshot["sourceStatus"]
    )
    snapshot_indexes(result_snapshot, expected)
    for slug in kept:
        require(not validate_onboarded_company_profile(
            slug_rows(registry)[slug], result_snapshot["companies"][slug], result_snapshot
        ), f"retained candidate failed final gate: {slug}")
    return {"decisions": decisions, "registry": registry, "officialSources": sources,
            "snapshot": result_snapshot, "report": {**report, "profileQualityHolds": holds}}
