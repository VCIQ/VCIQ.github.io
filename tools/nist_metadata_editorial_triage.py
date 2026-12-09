"""Offline, metadata-only editorial triage for audited NIST news (#764).

DO NOT treat federal awards, grants, award amendments or letters of intent as
private VC financing. Do not treat RSS publication time as independently
verified page publication time. Never update articles.json or publish content.

The input must be a #774-shaped reviewed artifact, not arbitrary RSS/XML.
The current source audit is a prerequisite for any editorial consideration.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from tools.nist_shadow_artifact_gate import (
    MAX_ARTIFACT_BYTES, validate_nist_review_artifact,
)

TECHNOLOGY_TERMS = (
    "semiconductor", "silicon", "chips ", "chip ", "mems",
    "photonics", "packaging", "quantum", "qubit", "microdevices",
    "foundry", "fabrication", "gallium nitride",
)
STRICT_NONPUBLICATION = {
    "publication_allowed": False,
    "public_channel_updated": False,
    "production_articles_updated": False,
    "source_recovery_claimed": False,
}


def _utc(raw: str) -> datetime:
    if not isinstance(raw, str):
        raise ValueError("missing timestamp")
    try:
        result = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid timestamp") from exc
    if result.tzinfo is None:
        raise ValueError("timezone required")
    return result.astimezone(timezone.utc)


def _event_kind(title: str) -> str:
    lower = title.casefold()
    if "letters of intent" in lower:
        return "government_award_intent_not_final"
    if "amend" in lower and "award" in lower:
        return "government_award_amendment_not_new_round"
    if "direct funding agreement" in lower:
        return "government_funding_agreement"
    if "finalization" in lower and "award" in lower:
        return "government_research_award_finalized"
    if "calibration" in lower:
        return "technical_metrology_service"
    return "unclassified_official_news"


def triage_nist_metadata(
    audit: dict[str, Any], *, now: datetime,
    existing_article_urls: set[str] | None = None,
) -> dict[str, Any]:
    """Classify metadata *for human review*, not for release or permission.

    A supplied existing_article_urls set may be incomplete: absence of a match
    NEVER proves publication uniqueness. Without one, duplicate status is
    unknown. The artifact is rejected if older than seven days.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone aware")
    if existing_article_urls is not None and (
        not isinstance(existing_article_urls, set)
        or not all(isinstance(x, str) for x in existing_article_urls)
    ):
        raise ValueError("optional URL baseline must be a set of URLs")
    observed = _utc(audit.get("observedAt", ""))
    elapsed = now.astimezone(timezone.utc) - observed
    if elapsed < timedelta(minutes=-1) or elapsed > timedelta(days=7):
        raise ValueError("stale/future audit cannot support current triage")
    # Historical internal structural replay: validate at its own recorded time,
    # never claim the snapshot was fetched again.
    structural = validate_nist_review_artifact(audit, now=observed)
    if audit.get("publicationAllowed") is not False:
        raise ValueError("unapproved publication flag")
    items = []
    for record in audit["observations"]:
        rss_date = _utc(record["publisher_feed_date"])
        age_days = (now.astimezone(timezone.utc).date() - rss_date.date()).days
        if age_days < 0:
            raise ValueError("future RSS publication date")
        if age_days <= 7:
            freshness = "recent_0_7_days"
        elif age_days <= 30:
            freshness = "background_8_30_days"
        else:
            freshness = "archive_31_plus_days"
        title = record["title"]
        kind = _event_kind(title)
        technology_relevant = any(term in title.casefold() for term in TECHNOLOGY_TERMS)
        if kind == "technical_metrology_service":
            priority = "low_investment_relevance"
        elif technology_relevant and freshness == "recent_0_7_days":
            priority = "priority_human_review"
        elif technology_relevant and freshness == "background_8_30_days":
            priority = "background_human_review"
        else:
            priority = "archive_or_manual_only"
        url = record["original_url"]
        if existing_article_urls is None:
            duplicate_status = "site_baseline_not_checked"
        else:
            duplicate_status = (
                "known_site_duplicate" if url in existing_article_urls
                else "not_found_in_supplied_baseline_not_proof"
            )
        items.append({
            "source_id": "nist-official-news",
            "title": title,
            "original_url": url,
            "rss_published_at": rss_date.isoformat(),
            "age_days": age_days,
            "freshness": freshness,
            "event_kind": kind,
            "vc_financing_round": False,
            "relevance_priority": priority,
            "site_duplicate_status": duplicate_status,
            "source_page_date_independently_verified": False,
            "source_page_body_verified": False,
            "item_rights_independently_verified": False,
            "owner_publication_approved": False,
            "publication_allowed": False,
        })
    items.sort(key=lambda row: (-_utc(row["rss_published_at"]).timestamp(), row["original_url"]))
    return {
        "input_batch_id": structural["batch"],
        "observed_at": observed.isoformat(),
        "triaged_at": now.astimezone(timezone.utc).isoformat(),
        "source": "nist-official-news",
        "triage_only": True,
        "site_baseline_supplied": existing_article_urls is not None,
        "counts_by_freshness": dict(Counter(i["freshness"] for i in items)),
        "counts_by_priority": dict(Counter(i["relevance_priority"] for i in items)),
        "required_before_any_publication": [
            "independently_check_individual_official_page_and_date",
            "verify_item_specific_copyright_and_attribution",
            "check_existing_site_duplicate_and_distinct_event",
            "obtain_single_owner_source_and_channel_scope_approval",
        ],
        "items": items,
        **STRICT_NONPUBLICATION,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", help="One approved NIST reviewer artifact JSON")
    args = parser.parse_args(argv)
    path = Path(args.audit)
    if path.stat().st_size > MAX_ARTIFACT_BYTES:
        parser.error("input exceeds bounded review-artifact size")
    audit = json.loads(path.read_text(encoding="utf-8"))
    summary = triage_nist_metadata(audit, now=datetime.now(timezone.utc))
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
