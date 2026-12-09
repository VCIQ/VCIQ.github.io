"""Offline evidence preflight for explicitly reviewed alternate publishers (#764).

This is NOT a crawler, permission checker, rights grant or publishing gate.
It never makes network calls and never promotes an original source.
Caller-supplied approvals require separate human provenance verification.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlsplit


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return result.astimezone(timezone.utc) if result.tzinfo is not None else None


def _https_host(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return None
        if parsed.port not in (None, 443):
            return None
        host = parsed.hostname.lower().rstrip(".")
        # Future network-facing callers must never accept an internal host as
        # a purported public publisher. This helper itself performs no I/O.
        if (host in {"localhost", "localhost.localdomain"} or
                host.endswith((".localhost", ".local", ".internal"))):
            return None
        try:
            address = ip_address(host)
        except ValueError:
            # Public DNS names require an actual dot and normal label syntax;
            # syntactic validity is not DNS/ownership/permission verification.
            labels = host.split(".")
            if (len(labels) < 2 or any(
                not label or len(label) > 63 or label[0] == "-" or
                label[-1] == "-" or
                not all(ch.isascii() and (ch.isalnum() or ch == "-") for ch in label)
                for label in labels
            )):
                return None
            return host
        return host if address.is_global else None
    except ValueError:
        return None


def preflight_alternate_evidence(
    observation: dict[str, Any], review: dict[str, Any], *,
    audit_batch_id: str, now: datetime, max_age_days: int = 30,
) -> dict[str, Any]:
    """Classify evidence completeness; never authorize a use or a publication.

    A route approved by its owner is only an *attestation*. This function
    cannot verify third-party permissions, document authenticity or crawl
    integrity. It prevents incomplete attestations from becoming positive
    candidates, pending separate verification.
    """
    if not isinstance(observation, dict) or not isinstance(review, dict):
        raise TypeError("observation and review must be mappings")
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    if max_age_days <= 0:
        raise ValueError("max_age_days must be positive")
    reason = "incomplete"
    source_host = _https_host(review.get("publisher_url"))
    article_host = _https_host(observation.get("article_url"))
    evidence_host = _https_host(review.get("terms_url"))
    when = _time(observation.get("published_at"))
    observed_at = _time(observation.get("fetched_at"))
    reviewed_at = _time(review.get("reviewed_at"))
    now_utc = now.astimezone(timezone.utc)
    if not (isinstance(audit_batch_id, str) and audit_batch_id.strip()
            and observation.get("crawl_batch_id") == audit_batch_id):
        reason = "batch_unverified"
    elif review.get("robots_allowed") is not True or review.get("usage_allowed") is not True:
        reason = "permission_unverified"
    elif review.get("identity_verified") is not True or review.get("reviewer_approved") is not True:
        reason = "identity_pending"
    elif (source_host is None or evidence_host != source_host or article_host != source_host
          or review.get("publisher_id") == review.get("target_source_id")
          or not isinstance(review.get("publisher_id"), str)
          or not isinstance(review.get("target_source_id"), str)
          or not review.get("publisher_id") or not review.get("target_source_id")):
        reason = "publisher_identity_mismatch"
    elif reviewed_at is None or reviewed_at > now_utc + timedelta(minutes=1):
        reason = "review_time_unverified"
    elif observation.get("waf_challenge") is not False or observation.get("http_status") != 200:
        reason = "access_blocked"
    elif observation.get("body_verified") is not True:
        reason = "body_unverified"
    elif when is None or observation.get("date_evidence") not in ("publisher_feed", "publisher_html"):
        reason = "published_date_unverified"
    elif observed_at is None or observed_at > now_utc + timedelta(minutes=1) or now_utc - observed_at > timedelta(hours=48):
        reason = "crawl_stale"
    elif when > now_utc + timedelta(minutes=1):
        reason = "published_date_future"
    elif reviewed_at > observed_at:
        # Permission and identity must have been reviewed before the fetch.
        reason = "review_after_fetch"
    elif when > observed_at + timedelta(minutes=1):
        # A body fetched before its alleged publication is not valid evidence.
        reason = "article_after_fetch"
    elif when < now_utc - timedelta(days=max_age_days):
        reason = "article_stale"
    else:
        reason = "structurally_complete"
    return {
        "reason": reason,
        "shadow_candidate_only": reason == "structurally_complete",
        "publisher_rights_verified": False,
        "publication_allowed": False,
        "original_source_recovered": False,
    }
