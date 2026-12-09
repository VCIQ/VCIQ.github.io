"""Strict metadata-only review gate for the NIST one-off audit artifact.

This is not a publisher or a rights verifier. It validates only a bounded
schema and internal consistency before a reviewer can download an artifact.
It never contacts external hosts or writes public data.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from tools.nist_official_rss_shadow import FEEDS, MAX_BYTES, _official_news_url
from tools.nist_live_readonly_audit import ROBOTS_URL

MAX_ARTIFACT_BYTES = 128_000
HEX_SHA = re.compile(r"^[0-9a-f]{64}$")
BATCH = re.compile(r"^nist-shadow-[a-f0-9]{32}$")
TOP_KEYS = {
    "schema_version", "mode", "crawlBatchId", "observedAt",
    "publisher_source_id", "robots", "feedEvidence", "observations",
    "conflictingArticleUrls", "bodyVerified", "publisherRightsVerified",
    "publicationAllowed", "originalSourceRecovered",
    "productionSourceStatusUpdated",
}
ROBOTS_KEYS = {"url", "status", "sha256", "allowedEndpoints", "checkedAt"}
FEED_KEYS = {
    "source_id", "collection_endpoint", "feed_url", "crawlBatchId",
    "fetchedAt", "httpStatus", "contentType", "bytes", "sha256",
    "classificationCounts", "candidateCount", "articleBodyVerified",
    "publicationAllowed",
}
ITEM_KEYS = {
    "publisher_source_id", "original_url", "title",
    "publisher_feed_date", "collection_endpoints",
    "article_body_verified", "publication_allowed",
    "original_source_recovered", "crawlBatchId", "fetchedAt",
    "publishedAtVerified", "bodyVerified", "publisherRightsVerified",
    "publicationAllowed", "originalSourceRecovered",
}
CLASSIFICATIONS = {
    "shadow_metadata_only", "event_not_news", "stale", "duplicate",
    "future_feed_date", "missing_feed_date", "missing_title",
    "untrusted_article_url", "no_link",
}


def _require_keys(value: Any, keys: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(label + " contains missing or unexpected fields")
    return value


def _false(mapping: dict[str, Any], *fields: str) -> None:
    if any(mapping.get(field) is not False for field in fields):
        raise ValueError("audit asserts unverified rights/body/publication")


def _timestamp(raw: Any) -> datetime:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("missing timestamp")
    try:
        result = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid audit timestamp") from exc
    if result.tzinfo is None:
        raise ValueError("timezone-free timestamp rejected")
    return result.astimezone(timezone.utc)


def _sha(value: Any) -> bool:
    return isinstance(value, str) and HEX_SHA.fullmatch(value) is not None


def validate_nist_review_artifact(report: Any, *, now: datetime) -> dict[str, Any]:
    """Validate a bounded, metadata-only snapshot; always no-publication."""
    if now.tzinfo is None:
        raise ValueError("current time must have a timezone")
    data = _require_keys(report, TOP_KEYS, "audit")
    _false(
        data, "bodyVerified", "publisherRightsVerified",
        "publicationAllowed", "originalSourceRecovered",
        "productionSourceStatusUpdated",
    )
    if (type(data["schema_version"]) is not int or data["schema_version"] != 1
            or data["mode"] != "manual-readonly-shadow"
            or data["publisher_source_id"] != "nist-official-news"
            or not isinstance(data["crawlBatchId"], str)
            or BATCH.fullmatch(data["crawlBatchId"]) is None):
        raise ValueError("unknown audit identity or batch")
    observed = _timestamp(data["observedAt"])
    delta = now.astimezone(timezone.utc) - observed
    if delta < timedelta(minutes=-1) or delta > timedelta(hours=1):
        raise ValueError("audit is stale or from the future")

    robots = _require_keys(data["robots"], ROBOTS_KEYS, "robots")
    if (robots["url"] != ROBOTS_URL or type(robots["status"]) is not int
            or robots["status"] != 200 or not _sha(robots["sha256"])
            or robots["checkedAt"] != data["observedAt"]
            or robots["allowedEndpoints"] != list(FEEDS)):
        raise ValueError("robots provenance incomplete or mismatched")
    feeds = data["feedEvidence"]
    if not isinstance(feeds, list) or len(feeds) != len(FEEDS):
        raise ValueError("both official RSS endpoint attestations are required")
    total_candidates = 0
    expected_feed_evidence = set(FEEDS.values())
    seen_feeds: set[str] = set()
    for record in feeds:
        entry = _require_keys(record, FEED_KEYS, "feed")
        _false(entry, "articleBodyVerified", "publicationAllowed")
        url = entry["feed_url"]
        if (url not in FEEDS or entry["collection_endpoint"] != FEEDS[url]
                or entry["collection_endpoint"] in seen_feeds
                or entry["source_id"] != "nist-official-news"
                or entry["crawlBatchId"] != data["crawlBatchId"]
                or entry["fetchedAt"] != data["observedAt"]
                or type(entry["httpStatus"]) is not int or entry["httpStatus"] != 200
                or entry["contentType"] not in ("application/rss+xml", "application/xml", "text/xml")
                or type(entry["bytes"]) is not int
                or not 0 < entry["bytes"] <= MAX_BYTES
                or not _sha(entry["sha256"])
                or type(entry["candidateCount"]) is not int):
            raise ValueError("feed identity or per-batch evidence invalid")
        counts = entry["classificationCounts"]
        if (not isinstance(counts, dict) or not set(counts) <= CLASSIFICATIONS
                or not all(type(v) is int and v >= 0 for v in counts.values())
                or sum(counts.values()) > 200
                or entry["candidateCount"] != counts.get("shadow_metadata_only", 0)):
            raise ValueError("feed classification counts invalid")
        seen_feeds.add(entry["collection_endpoint"])
        total_candidates += entry["candidateCount"]
    if seen_feeds != expected_feed_evidence:
        raise ValueError("missing official feed")

    items = data["observations"]
    if not isinstance(items, list) or len(items) > total_candidates:
        raise ValueError("unexpected candidate count")
    seen_urls: set[str] = set()
    for value in items:
        item = _require_keys(value, ITEM_KEYS, "observation")
        _false(
            item, "article_body_verified", "publication_allowed",
            "original_source_recovered", "publishedAtVerified",
            "bodyVerified", "publisherRightsVerified",
            "publicationAllowed", "originalSourceRecovered",
        )
        url = item["original_url"]
        if (_official_news_url(url) != url or url in seen_urls):
            raise ValueError("duplicate or untrusted article link")
        seen_urls.add(url)
        endpoints = item["collection_endpoints"]
        if (not isinstance(endpoints, list) or not endpoints
                or sorted(set(endpoints)) != endpoints
                or not set(endpoints) <= expected_feed_evidence
                or item["publisher_source_id"] != "nist-official-news"
                or item["crawlBatchId"] != data["crawlBatchId"]
                or item["fetchedAt"] != data["observedAt"]
                or not isinstance(item["title"], str)
                or not 0 < len(item["title"].strip()) <= 500):
            raise ValueError("untrusted or inconsistent article metadata")
        published = _timestamp(item["publisher_feed_date"])
        if published > observed + timedelta(minutes=1) or observed - published > timedelta(days=60):
            raise ValueError("future or old article feed date")
    conflicts = data["conflictingArticleUrls"]
    if (not isinstance(conflicts, list) or len(conflicts) != len(set(conflicts))
            or any(_official_news_url(url) != url or url in seen_urls for url in conflicts)):
        raise ValueError("invalid conflicting article URLs")
    return {
        "batch": data["crawlBatchId"],
        "official_feeds": len(feeds),
        "raw_feed_items": sum(sum(f["classificationCounts"].values()) for f in feeds),
        "eligible_metadata_only": len(items),
        "conflicting_urls": len(conflicts),
        "publication_allowed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", help="Local JSON file emitted by the one-shot CLI")
    args = parser.parse_args(argv)
    path = Path(args.artifact)
    if path.stat().st_size > MAX_ARTIFACT_BYTES:
        parser.error("audit report exceeds metadata-only size bound")
    report = json.loads(path.read_text(encoding="utf-8"))
    summary = validate_nist_review_artifact(report, now=datetime.now(timezone.utc))
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
