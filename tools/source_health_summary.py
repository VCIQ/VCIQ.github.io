#!/usr/bin/env python3
"""Canonicalize source-health aggregates and optional snapshot count projection.

This module is deliberately pure at the data-model level: it derives root
summary counters/lists from the existing ``sources`` mapping and never
advances failure/recovery streaks. It is safe to run after a git rebase or
merge that may have combined source rows and stale aggregate fields.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATE_PATH = ROOT / "public" / "data" / "source_health.json"


def _annotate_retained_snapshot_counts(
    result: dict[str, Any], article_payload: dict[str, Any]
) -> None:
    """Describe exact sourceId rows in the supplied snapshot, not crawl yield.

    Historical and currently missing sources may still have retained rows.
    Do not feed this descriptive count into failure or recovery accounting.
    A missing article array means unknown, rather than zero.
    """
    articles = article_payload.get("articles")
    counts: dict[str, int] | None = None
    if isinstance(articles, list) and all(isinstance(row, dict) for row in articles):
        counts = {}
        for row in articles:
            source_id = row.get("sourceId")
            if isinstance(source_id, str) and source_id:
                counts[source_id] = counts.get(source_id, 0) + 1

    generated_at = article_payload.get("generatedAt")
    result["retainedSnapshotGeneratedAt"] = (
        generated_at if counts is not None and isinstance(generated_at, str) else None
    )
    # Detect changes to exact-source membership counts even if a later writer
    # preserves the original snapshot timestamp. This is not a full file hash.
    result["retainedSnapshotSourceFingerprint"] = (
        hashlib.sha256(
            json.dumps(sorted(counts.items()), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if counts is not None
        else None
    )
    for source_id, entry in result["sources"].items():
        if isinstance(entry, dict):
            entry["retainedCount"] = counts.get(source_id, 0) if counts is not None else None


def rebuild_source_health_summary(
    payload: dict[str, Any], *,
    article_payload: dict[str, Any] | None = None,
    fallback_observations: list[dict[str, Any]] | None = None,
    fallback_now: Any | None = None,
    reviewed_fallback_routes: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    result = deepcopy(payload)
    # A fallback projection is a per-observation-round snapshot. Never carry
    # stale shadow coverage into a refresh without fresh approved observations.
    result.pop("fallbackCoverage", None)
    sources = result.get("sources") if isinstance(result.get("sources"), dict) else {}

    def ids_for(predicate: Callable[[dict[str, Any]], bool]) -> list[str]:
        return sorted(
            source_id
            for source_id, item in sources.items()
            if isinstance(item, dict) and predicate(item)
        )

    active = ids_for(lambda item: bool(item.get("alertActive")))
    quarantined = ids_for(lambda item: item.get("collectionState") == "quarantined")
    probation = ids_for(lambda item: item.get("collectionState") == "probation")
    low_priority = ids_for(lambda item: item.get("priority") == "low")
    performance_review = ids_for(
        lambda item: isinstance(item.get("performance"), dict)
        and bool(item["performance"].get("reviewRequired"))
    )
    downgrade = ids_for(
        lambda item: isinstance(item.get("performance"), dict)
        and item["performance"].get("reviewState") == "downgrade-candidate"
    )
    retirement = ids_for(
        lambda item: isinstance(item.get("performance"), dict)
        and item["performance"].get("reviewState") == "retire-candidate"
    )
    monitor = ids_for(
        lambda item: isinstance(item.get("performance"), dict)
        and item["performance"].get("reviewState") == "monitor"
    )
    result.update(
        {
            "sourceCount": len(sources),
            "activeAlertCount": len(active),
            "activeAlerts": active,
            "quarantinedSourceCount": len(quarantined),
            "quarantinedSources": quarantined,
            "probationSourceCount": len(probation),
            "probationSources": probation,
            "lowPrioritySourceCount": len(low_priority),
            "lowPrioritySources": low_priority,
            "performanceReviewSourceCount": len(performance_review),
            "performanceReviewSources": performance_review,
            "downgradeCandidateCount": len(downgrade),
            "downgradeCandidates": downgrade,
            "retirementCandidateCount": len(retirement),
            "retirementCandidates": retirement,
            "monitorSourceCount": len(monitor),
            "monitorSources": monitor,
            "sources": dict(sorted(sources.items())),
        }
    )
    if article_payload is not None:
        _annotate_retained_snapshot_counts(result, article_payload)
    # Optional read-only projection. Existing source-health jobs pass no fallback
    # observations, so their output and recovery/failure streaks remain unchanged.
    if reviewed_fallback_routes is not None:
        if fallback_observations is not None:
            raise ValueError("pass fallback observations OR reviewed routes, not both")
        if article_payload is None or not isinstance(article_payload.get("sourceStatus"), list):
            raise ValueError("reviewed routes require an article payload with sourceStatus")
        # Never stamp an old crawl ledger with a fresh fallback observation time.
        # Only a timestamp from the completed crawler audit establishes recency.
        from datetime import datetime, timedelta, timezone
        if not isinstance(fallback_now, datetime) or fallback_now.tzinfo is None:
            raise ValueError("reviewed fallback routes require timezone-aware fallback_now")
        audit = article_payload.get("refreshAudit")
        completed = audit.get("completedAt") if isinstance(audit, dict) else None
        try:
            ledger_time = datetime.fromisoformat(
                completed.replace("Z", "+00:00")
            ) if isinstance(completed, str) else None
        except ValueError:
            ledger_time = None
        if ledger_time is None or ledger_time.tzinfo is None:
            raise ValueError("reviewed fallback routes require verified crawl completion")
        age = fallback_now.astimezone(timezone.utc) - ledger_time.astimezone(timezone.utc)
        if age < -timedelta(minutes=1) or age > timedelta(hours=48):
            raise ValueError("fallback ledger is stale or timestamped in the future")
        try:
            from .source_fallback_ledger_adapter import map_fallback_statuses
        except ImportError:
            from source_fallback_ledger_adapter import map_fallback_statuses
        fallback_observations = map_fallback_statuses(
            article_payload["sourceStatus"], reviewed_fallback_routes,
            expected_batch_id=audit.get("crawlBatchId"),
        )
    if fallback_observations is not None:
        if fallback_now is None:
            raise ValueError("fallback_now is required for reproducible fallback projections")
        try:
            from .source_fallback_status import project_fallback_coverage
        except ImportError:
            from source_fallback_status import project_fallback_coverage
        result["fallbackCoverage"] = project_fallback_coverage(
            fallback_observations, now=fallback_now,
            known_source_ids=set(sources),
        )
    return result


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SystemExit("source-health snapshot must be a JSON object")
    return value


def reconcile_retained_snapshot(article_path: Path, payload: dict[str, Any]) -> bool:
    """Project final counts beside this snapshot without advancing health history.

    Derive the health path from the caller's snapshot, so isolated replays never
    mutate the repository's live health state. A missing state is not invented.
    """
    state_path = article_path.with_name("source_health.json")
    if not state_path.exists():
        return False
    current = _read(state_path)
    normalized = rebuild_source_health_summary(current, article_payload=payload)
    if normalized == current:
        return False
    state_path.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_PATH)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--articles", type=Path, help="Reconcile descriptive counts against this exact article snapshot")
    args = parser.parse_args(argv)

    current = _read(args.state)
    articles = _read(args.articles) if args.articles is not None else None
    normalized = rebuild_source_health_summary(current, article_payload=articles)
    changed = normalized != current
    print(json.dumps({"changed": changed, "sourceCount": normalized.get("sourceCount", 0)}, ensure_ascii=False))
    if args.check:
        if changed:
            raise SystemExit("source-health aggregate summary or requested snapshot counts are not at a fixed point")
        return 0
    if changed:
        args.state.write_text(
            json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
