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
