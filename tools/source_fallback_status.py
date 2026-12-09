"""Pure, fail-closed state gate for alternate public source discovery.

This module does not fetch URLs or publish. Feed and webpage observations must
first be independently grounded in an explicitly permitted source identity.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

FALLBACK_STATES = (
    "blocked", "waf_challenge", "identity_pending", "date_unverified",
    "stale", "listing_only", "shadow_eligible",
)


def _published(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def classify_fallback(
    observation: dict[str, Any], *, now: datetime, max_age_days: int = 30
) -> dict[str, Any]:
    """Return a review-only decision; never grant publication or Core status.

    Network status 200, URL path dates and scraping timestamps never establish
    a valid article or its publication date.
    """
    if now.tzinfo is None:
        raise ValueError("now must include a timezone")
    if not isinstance(observation, dict):
        raise TypeError("observation must be a mapping")
    if observation.get("robots_allowed") is not True or observation.get("usage_allowed") is not True:
        state = "blocked"
    elif observation.get("waf_challenge") is True:
        state = "waf_challenge"
    elif observation.get("source_identity_verified") is not True:
        state = "identity_pending"
    elif observation.get("body_accessible") is not True:
        state = "listing_only"
    else:
        published = _published(observation.get("published_at"))
        if published is None or observation.get("date_evidence") not in {"publisher_html", "publisher_feed"}:
            state = "date_unverified"
        elif published > now.astimezone(timezone.utc) + timedelta(days=1):
            state = "date_unverified"
        elif published < now.astimezone(timezone.utc) - timedelta(days=max_age_days):
            state = "stale"
        else:
            state = "shadow_eligible"
    # Preserve original source health: a third-party article never repairs it.
    return {
        "state": state,
        "publish_allowed": False,
        "core_promotable": False,
        "original_source_recovered": False,
        "shadow_eligible": state == "shadow_eligible",
        "requires_event_dedup": state == "shadow_eligible",
    }


def project_fallback_coverage(
    observations: list[dict[str, Any]], *, now: datetime,
    known_source_ids: set[str],
) -> dict[str, Any]:
    """Build a non-publishing, aggregate-only projection for source health.

    This intentionally omits raw URLs, titles, extracts and user information.
    It cannot advance the original publisher's successful collection timestamp,
    recovery streak, performance counters, Core state or publication.
    """
    if now.tzinfo is None:
        raise ValueError("now must include a timezone")
    if not isinstance(observations, list):
        raise TypeError("observations must be a list")
    if not isinstance(known_source_ids, set):
        raise TypeError("known_source_ids must be a set")
    by_target: dict[str, dict[str, Any]] = {}
    state_counts = {state: 0 for state in FALLBACK_STATES}
    ignored = 0
    for observation in observations:
        if not isinstance(observation, dict):
            ignored += 1
            continue
        target = observation.get("target_source_id")
        alternate = observation.get("alternate_source_id")
        # Fail closed: a target must exist in the source-health directory.
        # Fallback attribution must remain distinct from the original source.
        if (not isinstance(target, str) or target not in known_source_ids
                or not isinstance(alternate, str) or not alternate
                or alternate == target):
            ignored += 1
            continue
        outcome = classify_fallback(observation, now=now)
        state_counts[outcome["state"]] += 1
        row = by_target.setdefault(target, {"targetSourceId": target,
                                             "alternateSourceIds": set(),
                                             "shadowEligible": 0,
                                             "observed": 0})
        row["alternateSourceIds"].add(alternate)
        row["observed"] += 1
        row["shadowEligible"] += int(outcome["shadow_eligible"])
    targets = [
        {**row, "alternateSourceIds": sorted(row["alternateSourceIds"])}
        for _, row in sorted(by_target.items())
    ]
    return {
        "schemaVersion": 1,
        "kind": "alternate-source-shadow-coverage",
        "observedAt": now.astimezone(timezone.utc).isoformat(),
        "observed": sum(state_counts.values()),
        "ignored": ignored,
        "shadowEligible": state_counts["shadow_eligible"],
        "states": state_counts,
        "targets": targets,
        "originalSourceRecoveryUpdated": False,
        "publicationEnabled": False,
    }
