#!/usr/bin/env python3
"""Shadow-only dated section receipts for the official DeepSeek API changelog.

The page is not a collection of article detail URLs. Keep actual section
anchors and dates distinct, and explicitly report collisions in the existing
article URL normalizers. Never mint query parameters or publish articles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import date, datetime, UTC
from html.parser import HTMLParser
from urllib.request import Request, build_opener

try:
    from . import crawl_articles as crawler, snapshot_retention
    from .audit_prelisting_direct_evidence import SameDocumentRedirect
    from .adaptive_public_sources import decode_public_bytes
except ImportError:
    import crawl_articles as crawler
    import snapshot_retention
    from audit_prelisting_direct_evidence import SameDocumentRedirect
    from adaptive_public_sources import decode_public_bytes

URL = "https://api-docs.deepseek.com/updates/"
MAX_BYTES = 2_000_000


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def clean(parts):
    return " ".join(" ".join(parts).replace("\u200b", "").split())


class ChangelogParser(HTMLParser):
    def __init__(self, as_of):
        super().__init__(convert_charrefs=True)
        self.as_of = as_of
        self.article_count = 0
        self.inside = False
        self.excluded = None
        self.heading = None
        self.day = None
        self.current = None
        self.sections = []

    def finish_section(self):
        if self.current is not None:
            row = self.current
            detail = clean(row.pop("parts"))
            row["bodySha256"] = digest(detail)
            row["bodyCharacters"] = len(detail)
            if not detail:
                row["status"] = "empty-section"
            self.sections.append(row)
            self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.article_count += 1
            self.inside = True
        if not self.inside or self.excluded:
            return
        if tag in {"script", "style", "nav"}:
            self.excluded = tag
            return
        if tag in {"h2", "h3"}:
            self.finish_section()
            if tag == "h2":
                self.day = None
            self.heading = {"tag": tag, "id": attrs.get("id") or "",
                            "selfLink": False, "parts": []}
        elif tag == "a" and self.heading:
            self.heading["selfLink"] |= attrs.get("href") == "#" + self.heading["id"]

    def handle_data(self, data):
        if not self.inside or self.excluded:
            return
        if self.heading:
            self.heading["parts"].append(data)
        elif self.current:
            self.current["parts"].append(data)

    def handle_endtag(self, tag):
        if self.excluded:
            if tag == self.excluded:
                self.excluded = None
            return
        if not self.inside:
            return
        if self.heading and tag == self.heading["tag"]:
            heading = self.heading
            self.heading = None
            title = clean(heading["parts"])
            anchor = heading["id"]
            if tag == "h2":
                match = re.fullmatch(r"Date:\s*(\d{4}-\d{2}-\d{2})", title)
                if match and anchor == "date-" + match[1] and heading["selfLink"]:
                    try:
                        parsed = date.fromisoformat(match[1])
                        if parsed <= self.as_of:
                            self.day = parsed.isoformat()
                    except ValueError:
                        pass
            else:
                valid_anchor = bool(re.fullmatch(r"[a-z0-9][a-z0-9-]*", anchor)
                                    and heading["selfLink"])
                self.current = {
                    "sectionAnchor": anchor,
                    "sectionUrl": URL + "#" + anchor if valid_anchor else None,
                    "sectionDate": self.day, "dateKind": "official-changelog-date",
                    "titleSha256": digest(title), "parts": [],
                    "status": ("source-section-observed" if self.day and title and valid_anchor
                               else "section-identity-or-date-unverified"),
                }
        if tag == "article":
            self.finish_section()
            self.inside = False
            self.day = None


def inspect_changelog(body, *, as_of):
    parser = ChangelogParser(as_of)
    parser.feed(body)
    parser.close()
    if parser.article_count != 1 or parser.inside or parser.heading:
        raise ValueError("expected one complete changelog article")
    sections = parser.sections
    counts = Counter(row["sectionAnchor"] for row in sections if row["sectionAnchor"])
    for row in sections:
        if counts[row["sectionAnchor"]] > 1:
            row["status"] = "duplicate-section-anchor"
    observed = [row for row in sections if row["status"] == "source-section-observed"]
    legacy_keys = {crawler.normalize_url(row["sectionUrl"]) for row in observed}
    retention_keys = {snapshot_retention.canonical_article_url(
        {"source": {"url": row["sectionUrl"]}}) for row in observed}
    return {
        "kind": "official-changelog-section-shadow",
        "pageUrl": URL, "pageBodySha256": digest(body),
        "sectionCount": len(sections), "observedSections": len(observed),
        "heldSections": len(sections) - len(observed),
        "distinctObservedSectionUrls": len({r["sectionUrl"] for r in observed}),
        "legacyNormalizedUrls": len(legacy_keys),
        "retentionNormalizedUrls": len(retention_keys),
        "articleIdentityCollision": len(observed) > min(len(legacy_keys), len(retention_keys)),
        "latestSectionDate": max((r["sectionDate"] for r in observed), default=None),
        "articleExported": False, "snapshotPublished": False,
        "passed": bool(observed) and len(observed) == len(sections),
        "sections": sections,
        "note": "Dated official update receipts only. Section anchors are not interchangeable with ordinary article URLs.",
    }


def fetch_changelog():
    opener = build_opener(SameDocumentRedirect(URL))
    request = Request(URL, headers={"User-Agent": crawler.DEFAULT_USER_AGENT})
    with opener.open(request, timeout=8) as response:
        payload = response.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError("changelog response exceeds byte budget")
        return decode_public_bytes(payload, URL, response.headers.get_content_charset())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stdout-only", required=True, action="store_true")
    parser.parse_args()
    report = inspect_changelog(fetch_changelog(), as_of=datetime.now(crawler.PUBLICATION_TIMEZONE).date())
    report.update(observedAt=datetime.now(UTC).isoformat(), reportPersisted=False)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
