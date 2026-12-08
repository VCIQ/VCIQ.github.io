"""Conservative adapter from existing sourceStatus ledger rows to shadow observations.

This is an *opt-in* translator, not a crawler or a source-health recovery update.
Publisher permission and attribution must come from independently reviewed policy.
An 'ok' status or accepted count alone never proves body access or article date.
"""
from __future__ import annotations

from typing import Any


def map_fallback_statuses(
    statuses: list[dict[str, Any]],
    reviewed_routes: dict[str, dict[str, Any]],
    *, expected_batch_id: str | None = None,
) -> list[dict[str, Any]]:
    if not isinstance(statuses, list) or not isinstance(reviewed_routes, dict):
        raise TypeError("status ledger and reviewed routes have invalid types")
    observations = []
    for raw in statuses:
        if not isinstance(raw, dict):
            continue
        runtime_id = raw.get("id") or raw.get("sourceId")
        route = reviewed_routes.get(runtime_id) if isinstance(runtime_id, str) else None
        if not isinstance(route, dict) or route.get("approved") is not True:
            continue
        target = route.get("target_source_id")
        alternate = route.get("alternate_source_id")
        if (not isinstance(target, str) or not target
                or not isinstance(alternate, str) or not alternate
                or alternate == target):
            continue
        status = str(raw.get("status") or "").lower()
        # SourceStatus status='ok' and accepted>0 alone do not prove article access.
        usable = status in {"ok", "partial"} and raw.get("retainedPrevious") is not True
        # A fresh global refreshAudit does not refresh old sourceStatus rows.
        # Only an exact nonempty per-source crawl batch matching the audited
        # refresh can authorize positive body/date evidence.
        same_batch = (isinstance(expected_batch_id, str)
                      and bool(expected_batch_id.strip())
                      and raw.get("crawlBatchId") == expected_batch_id)
        verified_body = usable and same_batch and raw.get("bodyVerified") is True
        publisher_date = (
            raw.get("publishedAt")
            if verified_body and raw.get("publishedAtVerified") is True
            else None
        )
        evidence = raw.get("dateEvidence") if publisher_date is not None else None
        observations.append({
            "target_source_id": target,
            "alternate_source_id": alternate,
            "robots_allowed": route.get("robots_allowed") is True,
            "usage_allowed": route.get("usage_allowed") is True,
            "source_identity_verified": route.get("identity_verified") is True,
            "waf_challenge": raw.get("wafChallenge") is True,
            "body_accessible": verified_body,
            "published_at": publisher_date,
            "date_evidence": evidence,
        })
    return observations
