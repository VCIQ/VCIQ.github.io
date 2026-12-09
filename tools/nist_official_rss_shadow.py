"""Offline metadata-only shadow projection for two official NIST RSS endpoints.

No HTTP requests, publishing, source recovery, full text or image copying.
Source URLs were reviewed under VCIQ #764. An RSS pubDate does not prove
body availability or rights to republish individual third-party materials.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

FEEDS = {
    "https://www.nist.gov/news-events/electronics/rss.xml": "nist-electronics",
    "https://www.nist.gov/news-events/energy/rss.xml": "nist-energy",
}
MAX_BYTES = 256_000
MAX_ITEMS = 200


def _official_news_url(value: str | None) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        url = urlsplit(value.strip())
        if (url.scheme != "https" or url.hostname != "www.nist.gov"
                or url.username or url.password or url.port not in (None, 443)
                or url.query or url.fragment
                or not url.path.startswith("/news-events/news/")
                or url.path.endswith("/")):
            return None
    except ValueError:
        return None
    return url.geturl()


def _feed_date(value: str | None) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (ValueError, TypeError, IndexError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def project_nist_rss_shadow(
    xml_payload: bytes, feed_url: str, *,
    now: datetime, http_status: int, waf_challenge: bool,
    max_age_days: int = 60,
) -> dict[str, Any]:
    """Classify NIST RSS *feed metadata*, never approve article publication.

    A real network collector must separately check robots, permission scope,
    HTTP redirects, certificates, response content type and source identity.
    Its word alone never authorizes media copying or original-source recovery.
    """
    if feed_url not in FEEDS:
        raise ValueError("NIST feed is not an explicitly reviewed endpoint")
    if now.tzinfo is None or max_age_days <= 0:
        raise ValueError("invalid time context")
    if http_status != 200 or waf_challenge is not False:
        raise ValueError("blocked or unverified NIST feed response")
    if not isinstance(xml_payload, bytes) or not 0 < len(xml_payload) <= MAX_BYTES:
        raise ValueError("invalid or oversized feed payload")
    if b"<!DOCTYPE" in xml_payload.upper() or b"<!ENTITY" in xml_payload.upper():
        raise ValueError("external/internal DTD entities are not permitted")
    try:
        root = ET.fromstring(xml_payload)
    except ET.ParseError as error:
        raise ValueError("invalid RSS document") from error
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("not an RSS channel")

    cutoff = now.astimezone(timezone.utc)
    reasons: dict[str, int] = {}
    observations: list[dict[str, Any]] = []
    seen: set[str] = set()
    items = root.findall("./channel/item")
    if len(items) > MAX_ITEMS:
        raise ValueError("too many feed items")
    for item in items:
        url_raw = item.findtext("link")
        if not isinstance(url_raw, str) or not url_raw.strip():
            reason = "no_link"
        elif "/news-events/events/" in url_raw:
            reason = "event_not_news"
        else:
            url = _official_news_url(url_raw)
            when = _feed_date(item.findtext("pubDate"))
            title = item.findtext("title")
            if url is None:
                reason = "untrusted_article_url"
            elif url in seen:
                reason = "duplicate"
            elif not isinstance(title, str) or not title.strip():
                reason = "missing_title"
            elif when is None:
                reason = "missing_feed_date"
            elif when > cutoff + timedelta(minutes=1):
                reason = "future_feed_date"
            elif when < cutoff - timedelta(days=max_age_days):
                reason = "stale"
            else:
                reason = "shadow_metadata_only"
                seen.add(url)
                observations.append({
                    "publisher_source_id": "nist-official-news",
                    "collection_endpoint": FEEDS[feed_url],
                    "title": title.strip(),
                    "original_url": url,
                    "publisher_feed_date": when.isoformat(),
                    "date_evidence": "publisher_feed",
                    "article_body_verified": False,
                    "publisher_rights_verified": False,
                    "publication_allowed": False,
                    "original_source_recovered": False,
                })
        reasons[reason] = reasons.get(reason, 0) + 1
    return {
        "publisher_source_id": "nist-official-news",
        "feed_url": feed_url,
        "collection_endpoint": FEEDS[feed_url],
        "observations": observations,
        "classification_counts": reasons,
        "article_body_verified": False,
        "publication_allowed": False,
        "original_source_recovered": False,
    }


def merge_nist_shadow_reports(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Deduplicate two topic feeds; quarantine conflicting publisher dates."""
    candidates: dict[str, dict[str, Any]] = {}
    conflicts: set[str] = set()
    for report in reports:
        if not isinstance(report, dict) or report.get("feed_url") not in FEEDS:
            raise ValueError("unreviewed report")
        for item in report.get("observations", []):
            if not isinstance(item, dict) or item.get("publisher_source_id") != "nist-official-news":
                raise ValueError("unknown publisher record")
            url = item.get("original_url")
            endpoint = item.get("collection_endpoint")
            if (_official_news_url(url) != url
                    or endpoint != FEEDS[report["feed_url"]]):
                raise ValueError("wrong publisher or endpoint identity")
            if url in conflicts:
                continue
            if url in candidates:
                if (candidates[url]["publisher_feed_date"] != item.get("publisher_feed_date")
                        or candidates[url]["title"] != item.get("title")):
                    del candidates[url]
                    conflicts.add(url)
                else:
                    candidates[url]["collection_endpoints"].add(endpoint)
                continue
            candidates[url] = {
                "publisher_source_id": "nist-official-news",
                "original_url": url,
                "title": item.get("title"),
                "publisher_feed_date": item.get("publisher_feed_date"),
                "collection_endpoints": {endpoint},
                "article_body_verified": False,
                "publication_allowed": False,
                "original_source_recovered": False,
            }
    return {
        "observations": [
            {**item, "collection_endpoints": sorted(item["collection_endpoints"])}
            for item in candidates.values()
        ],
        "conflicting_article_urls": sorted(conflicts),
        "publication_allowed": False,
        "original_source_recovered": False,
    }
