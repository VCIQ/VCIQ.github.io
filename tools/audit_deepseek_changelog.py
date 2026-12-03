#!/usr/bin/env python3
"""Shadow-only dated section receipts for the official DeepSeek API changelog.

The page is not a collection of article detail URLs. Keep actual section
anchors and dates distinct, and explicitly report collisions in the existing
article URL normalizers. Never mint query parameters or publish articles.
"""
from __future__ import annotations

import argparse
import copy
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


def section_identity(row):
    """Stable publisher-section identity; date and content are evidence, not keys."""
    anchor = row.get("sectionAnchor")
    if (not isinstance(anchor, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", anchor)
            or row.get("sectionUrl") != URL + "#" + anchor):
        raise ValueError("invalid section identity")
    return "deepseek-section-" + digest(URL + "#" + anchor)


def section_evidence(row):
    if row.get("status") != "source-section-observed":
        raise ValueError("section not observed")
    day = row.get("sectionDate")
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
        raise ValueError("invalid section date")
    hashes = (row.get("titleSha256"), row.get("bodySha256"))
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in hashes):
        raise ValueError("invalid section fingerprints")
    if type(row.get("bodyCharacters")) is not int or row["bodyCharacters"] <= 0:
        raise ValueError("invalid section body size")
    return day, *hashes


def observation_stamp(value):
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.utcoffset() is None:
            raise ValueError
        return stamp
    except (TypeError, ValueError):
        raise ValueError("expected timezone-aware observation timestamp") from None


def merge_section_receipts(previous, report, *, observed_at):
    """In-memory incremental shadow history. Never promote changed evidence.

    Only a complete parser pass is eligible to add new receipts. Missing
    sections remain retained; changed date/title/body or alias-like duplicate
    evidence is held, not overwritten. This is not the article snapshot.
    """
    stamp = observation_stamp(observed_at)
    if previous is None:
        previous = {"schemaVersion": 1, "kind": "deepseek-section-receipt-history",
                    "pageUrl": URL, "receipts": []}
    if (not isinstance(previous, dict) or previous.get("schemaVersion") != 1
            or previous.get("kind") != "deepseek-section-receipt-history"
            or previous.get("pageUrl") != URL or not isinstance(previous.get("receipts"), list)):
        raise ValueError("invalid prior section history")
    if (not isinstance(report, dict) or report.get("kind") != "official-changelog-section-shadow"
            or report.get("pageUrl") != URL or not isinstance(report.get("sections"), list)):
        raise ValueError("invalid section report")
    receipts = {}
    for old in previous["receipts"]:
        key = section_identity(old)
        section_evidence(old)
        if old.get("sectionId") != key or key in receipts:
            raise ValueError("duplicate or inconsistent prior receipt")
        first = observation_stamp(old.get("firstObservedAt"))
        last = observation_stamp(old.get("lastObservedAt"))
        if first > last or last > stamp:
            raise ValueError("prior receipt timestamp inconsistent with capture")
        receipts[key] = copy.deepcopy(old)
    prior_keys = set(receipts)
    observed = set()
    decisions = []
    pending = []
    pending_history = {}
    prior_pending = previous.get("pendingReceipts", [])
    if not isinstance(prior_pending, list):
        raise ValueError("invalid pending receipt history")
    for old in prior_pending:
        key = (section_identity(old), section_evidence(old))
        if (old.get("sectionId") != key[0] or key in pending_history
                or old.get("decision") not in {"changed-section-needs-review",
                                               "possible-anchor-alias-needs-review",
                                               "pending-section-needs-review"}):
            raise ValueError("invalid pending receipt")
        if observation_stamp(old.get("firstObservedAt")) > observation_stamp(old.get("lastObservedAt")) or observation_stamp(old.get("lastObservedAt")) > stamp:
            raise ValueError("pending receipt timestamp inconsistent with capture")
        pending_history[key] = copy.deepcopy(old)
    pending_anchors = {key[0] for key in pending_history}
    complete = (report.get("passed") is True
                and report.get("sectionCount") == len(report["sections"])
                and report.get("observedSections") == len(report["sections"])
                and bool(report["sections"]))
    if complete:
        candidates = {}
        for row in report["sections"]:
            key = section_identity(row)
            section_evidence(row)
            if date.fromisoformat(row["sectionDate"]) > stamp.astimezone(crawler.PUBLICATION_TIMEZONE).date():
                raise ValueError("observed section date is in the future")
            if key in candidates:
                raise ValueError("duplicate observed section ID")
            candidates[key] = row
        by_evidence = {}
        for key, row in [*receipts.items(), *candidates.items()]:
            by_evidence.setdefault(section_evidence(row), set()).add(key)
        for key, row in candidates.items():
            observed.add(key)
            old = receipts.get(key)
            if old and section_evidence(old) != section_evidence(row):
                decision = "changed-section-needs-review"
            elif len(by_evidence[section_evidence(row)]) > 1:
                decision = "possible-anchor-alias-needs-review"
            elif old is None and key in pending_anchors:
                decision = "pending-section-needs-review"
            elif old:
                decision = "unchanged"
                if datetime.fromisoformat(old["lastObservedAt"]) < stamp:
                    old["lastObservedAt"] = observed_at
            else:
                decision = "new-section"
                receipts[key] = {**copy.deepcopy(row), "sectionId": key,
                                 "firstObservedAt": observed_at, "lastObservedAt": observed_at}
            decisions.append({"sectionId": key, "decision": decision})
            if decision.endswith("needs-review"):
                item = {**copy.deepcopy(row), "sectionId": key, "decision": decision}
                pending.append(item)
                pending_key = (key, section_evidence(row))
                if pending_key in pending_history:
                    pending_history[pending_key]["lastObservedAt"] = observed_at
                else:
                    pending_history[pending_key] = {**item, "firstObservedAt": observed_at,
                                                    "lastObservedAt": observed_at}
    return {
        "schemaVersion": 1, "kind": "deepseek-section-receipt-history",
        "pageUrl": URL, "receipts": [receipts[key] for key in sorted(receipts)],
        "pendingReceipts": [pending_history[key] for key in sorted(pending_history)],
        "lastRun": {"observedAt": observed_at, "completeScan": complete,
                    "decisions": decisions, "pendingObservations": pending,
                    "decisionCounts": dict(Counter(row["decision"] for row in decisions)),
                    "retainedReceipts": len(receipts),
                    "retainedPendingReceipts": len(pending_history),
                    "previousReceiptsNotObserved": len(prior_keys - observed) if complete else None,
                    "snapshotPublished": False},
    }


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
    parser.add_argument("--rehearse-history", action="store_true",
                        help="Replay this same capture through a fresh in-memory section history")
    parser.parse_args()
    report = inspect_changelog(fetch_changelog(), as_of=datetime.now(crawler.PUBLICATION_TIMEZONE).date())
    report.update(observedAt=datetime.now(UTC).isoformat(), reportPersisted=False)
    if args.rehearse_history and report["passed"]:
        initial = merge_section_receipts(None, report, observed_at=report["observedAt"])
        replay = merge_section_receipts(initial, report, observed_at=report["observedAt"])
        report["historyRehearsal"] = {
            "initialDecisions": initial["lastRun"]["decisionCounts"],
            "replayDecisions": replay["lastRun"]["decisionCounts"],
            "retainedReceipts": len(replay["receipts"]),
            "retainedPendingReceipts": len(replay["pendingReceipts"]),
            "sameReceiptHistory": initial["receipts"] == replay["receipts"],
            "scope": "same-capture in-memory replay, not persistent history",
        }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
