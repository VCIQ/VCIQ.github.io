#!/usr/bin/env python3
"""Fourteen-company research ledger: 13 article routes and one changelog.

The two evidence types have distinct identity, validation and date semantics.
All results are research-only JSON on stdout; no publisher or production writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from . import audit_prelisting_direct_unified as articles
from . import audit_prelisting_direct_cohort4 as cohort4

FLAGS = articles.FLAGS
ZERO = articles.ZERO
RECEIPT_TYPE = "official_dated_changelog_section"
DATE_EVIDENCE = "explicit_official_update_heading"
STATE_VERSION = 5
FIELDS = ("company", "url", "updateDate", "title", "bodyLength", "bodySha256",
          "bodyFingerprintVersion", "htmlSha256", "sourceRole", "receiptType",
          "dateEvidence", "reviewOnly", "notForAutomatedIngestion", "goldEligible",
          "canonicalEventId", "financingFactsAdjudicated", "status")
require = articles.require
safe_date = articles.safe_date


def section_key(row, day, bounded=True):
    require(isinstance(row, dict), "invalid section receipt")
    articles.boundary(row)
    require(row.get("company") == "DeepSeek" and row.get("sourceRole") == "company_news"
            and row.get("receiptType") == RECEIPT_TYPE and row.get("dateEvidence") == DATE_EVIDENCE
            and row.get("status") == "review_candidate", "section type or source mismatch")
    require("publishedAt" not in row and "eventDate" not in row
            and "categoryHint" not in row, "article/event fields not allowed in section")
    require(row.get("goldEligible") is False and "canonicalEventId" in row
            and row["canonicalEventId"] is None and row.get("financingFactsAdjudicated") is False,
            "section violates research boundary")
    update = safe_date(row.get("updateDate"))
    age = (day - update).days
    require(age >= 0 and (not bounded or age <= cohort4.WINDOW), "section date outside allowed window")
    url = row.get("url")
    require(isinstance(url, str) and url in (
        cohort4.DEEP + "#时间-" + update.isoformat(), cohort4.DEEP + "#时间" + update.isoformat()),
        "section anchor/date mismatch")
    require(isinstance(row.get("title"), str) and row["title"].strip(), "missing section title")
    require(type(row.get("bodyLength")) is int and row["bodyLength"] >= 80, "invalid section body length")
    require(type(row.get("bodyFingerprintVersion")) is int and row["bodyFingerprintVersion"] == 1
            and all(isinstance(row.get(k), str) and articles.HEX.fullmatch(row[k])
                    for k in ("bodySha256", "htmlSha256")), "invalid section hashes")
    # The date is stable across an observed optional hyphen in the official anchor.
    return "DeepSeek:official_update:" + update.isoformat()


def section_receipt(row, day, bounded=True):
    key = section_key(row, day, bounded)
    return key, {k: row[k] for k in FIELDS}


def section_signature(row, key):
    fields = {"receiptKey": key, **{k: row[k] for k in ("title", "updateDate", "bodySha256",
                                                       "bodyFingerprintVersion", "bodyLength")}}
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def empty_changelog():
    return {"company": "DeepSeek", "indexUrl": cohort4.DEEP,
            "priorRegisteredUrl": cohort4.OLD_DEEP, "routeType": "official_dated_changelog",
            **FLAGS, "lastAttemptAsOf": None, "lastCompleteBoundedScanAsOf": None,
            "entries": {}, "pending": {}}


def validate_changelog(state, day):
    articles.boundary(state)
    require(all(state.get(k) == v for k, v in
                (("company", "DeepSeek"), ("indexUrl", cohort4.DEEP),
                 ("priorRegisteredUrl", cohort4.OLD_DEEP), ("routeType", "official_dated_changelog"))),
            "changelog state scope changed")
    require(isinstance(state.get("entries"), dict) and isinstance(state.get("pending"), dict),
            "invalid section ledger maps")
    attempted, complete = state.get("lastAttemptAsOf"), state.get("lastCompleteBoundedScanAsOf")
    if attempted is not None:
        require(safe_date(attempted) <= day, "out-of-order section attempt")
    if complete is not None:
        require(attempted is not None and safe_date(complete) <= safe_date(attempted), "invalid section cursor")
    for key, entry in state["entries"].items():
        require(section_key(entry, day, False) == key, "section receipt key mismatch")
        require(attempted is not None and safe_date(entry["updateDate"]) <= safe_date(entry["firstSeenAsOf"])
                <= safe_date(entry["lastVerifiedAsOf"]) <= safe_date(attempted), "invalid section receipt history")
    for sig, obs in state["pending"].items():
        key = section_key(obs, day, False)
        require(obs.get("kind") == "material_section_change" and obs.get("receiptKey") == key
                and key in state["entries"] and sig == section_signature(obs, key),
                "invalid section pending identity")
        require(attempted is not None and safe_date(obs["updateDate"]) <= safe_date(obs["firstObservedAsOf"])
                <= safe_date(obs["lastObservedAsOf"]) <= safe_date(attempted), "invalid section pending history")
    return state


def migrate(previous, day):
    if previous is not None and "nextState" in previous:
        previous = previous["nextState"]
    if previous is not None and previous.get("schemaVersion") == STATE_VERSION:
        articles.boundary(previous)
        require(previous.get("ledgerType") == "mixed_direct_receipt_ledger"
                and isinstance(previous.get("articleState"), dict)
                and isinstance(previous.get("changelogState"), dict), "invalid mixed ledger state")
        articles.validate_state(previous["articleState"], day, articles.THIRTEEN_SITES)
        validate_changelog(previous["changelogState"], day)
        return deepcopy(previous)
    article_state = articles.migrate(previous, day, articles.THIRTEEN_SITES)
    return {"schemaVersion": STATE_VERSION, "ledgerType": "mixed_direct_receipt_ledger", **FLAGS,
            "articleState": article_state, "changelogState": empty_changelog()}


def reconcile_changelog(scan, prior, day):
    """Strictly reconcile a dated-section route without invoking article logic."""
    require(isinstance(scan, dict), "missing changelog scan")
    for k, v in (("company", "DeepSeek"), ("indexUrl", cohort4.DEEP),
                 ("priorRegisteredUrl", cohort4.OLD_DEEP), ("routeType", "official_dated_changelog")):
        require(scan.get(k) == v, "changelog scan scope mismatch")
    sections = scan.get("sections")
    require(isinstance(sections, list) and len(sections) <= cohort4.MAX_DETAILS, "invalid section scan count")
    target = deepcopy(validate_changelog(prior, day))
    fetch = scan.get("indexFetch", {})
    status = scan.get("status")
    if fetch.get("status") != "ok" or str(fetch.get("http")) != "200":
        require(not sections and scan.get("sectionRouteVerified") is False, "failed changelog has sections")
        status = "access_limited" if fetch.get("status") == "access_limited" or str(fetch.get("http")) in {"403", "429"} else "index_failed"
    elif status == "held":
        require(not sections and scan.get("sectionRouteVerified") is False, "held changelog has sections")
        status = "partial"
    else:
        require(status in {"complete_bounded_scan", "partial"}, "unknown changelog status")
        n, omitted = scan.get("datedSections"), scan.get("omittedByLimit")
        require(type(n) is int and n >= len(sections) and type(omitted) is int
                and 0 <= omitted <= n - len(sections), "invalid changelog counts")
        require(not omitted or status == "partial", "truncated changelog declared complete")
        if not sections:
            status = "no_recent_sections" if n and not omitted and status == "complete_bounded_scan" else "partial"
        elif not scan.get("sectionRouteVerified") or omitted:
            status = "partial"
    counters = {k: 0 for k in ("newSections", "unchangedSections", "htmlOnlyChangedSections",
                               "newPendingObservations", "repeatedPendingObservations")}
    stamp = day.isoformat()
    seen = set()
    for row in sections:
        key, got = section_receipt(row, day)
        require(key not in seen, "duplicate dated section")
        seen.add(key)
        previous = target["entries"].get(key)
        if previous is None:
            counters["newSections"] += 1
            target["entries"][key] = {**got, "firstSeenAsOf": stamp, "lastVerifiedAsOf": stamp}
            continue
        same_body = previous["bodySha256"] == got["bodySha256"]
        if same_body:
            require(previous["bodyLength"] == got["bodyLength"], "same section body hash, different length")
        changed = not same_body or previous["title"] != got["title"]
        if changed:
            sig = section_signature(got, key)
            pending = target["pending"].get(sig)
            counters["repeatedPendingObservations" if pending else "newPendingObservations"] += 1
            target["pending"][sig] = {**got, "kind": "material_section_change", "receiptKey": key,
                                      "firstObservedAsOf": pending["firstObservedAsOf"] if pending else stamp,
                                      "lastObservedAsOf": stamp}
            continue
        # An anchor spelling or surrounding page HTML change is not a new section.
        counters["htmlOnlyChangedSections" if previous["htmlSha256"] != got["htmlSha256"]
                 or previous["url"] != got["url"] else "unchangedSections"] += 1
        target["entries"][key] = {**got, "firstSeenAsOf": previous["firstSeenAsOf"], "lastVerifiedAsOf": stamp}
    target["lastAttemptAsOf"] = stamp
    if status == "complete_bounded_scan":
        target["lastCompleteBoundedScanAsOf"] = stamp
    validate_changelog(target, day)
    result = {"company": "DeepSeek", "receiptType": RECEIPT_TYPE, "status": status, **counters,
              "retainedSections": len(target["entries"]), "pendingObservations": len(target["pending"]),
              "lastCompleteBoundedScanAsOf": target["lastCompleteBoundedScanAsOf"]}
    return result, target


def reconcile(two, five, third, fourth, previous=None):
    articles.boundary(fourth)
    day = safe_date(fourth.get("asOf"))
    require(all(s.get("asOf") == day.isoformat() for s in (two, five, third)), "scan dates disagree")
    state = migrate(previous, day)
    article_result = articles.reconcile(two, five, state["articleState"], third=third, fourth=fourth)
    deep, changelog = reconcile_changelog(fourth.get("officialChangelog"), state["changelogState"], day)
    state["articleState"] = article_result["nextState"]
    state["changelogState"] = changelog
    migrate(state, day)
    return {"schemaVersion": STATE_VERSION, **FLAGS, **ZERO, "asOf": day.isoformat(),
            "articleSites": article_result["sites"], "officialChangelog": deep,
            "articleCompanyCount": len(article_result["sites"]), "changelogCompanyCount": 1,
            "retainedArticleReceipts": sum(s["retainedVerifiedUrls"] for s in article_result["sites"]),
            "retainedChangelogSections": deep["retainedSections"],
            "allBoundedScansComplete": article_result["allBoundedScansComplete"]
                                       and deep["status"] == "complete_bounded_scan",
            "nextState": state, "limits": "Research receipt ledger; section updateDate is not publishedAt or eventDate; no production or event adjudication."}


def live_scans(day):
    two, five, third, fourth = articles.live_scans(day, include_third=True, include_fourth=True)
    fourth["officialChangelog"] = cohort4.run_deep(day)
    return two, five, third, fourth


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--legacy-scan", type=Path)
    p.add_argument("--expanded-scan", type=Path)
    p.add_argument("--third-scan", type=Path)
    p.add_argument("--fourth-scan", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--prior-state", type=Path)
    p.add_argument("--as-of", type=safe_date)
    args = p.parse_args()
    prior = json.loads(args.prior_state.read_text(encoding="utf-8")) if args.prior_state else None
    paths = (args.legacy_scan, args.expanded_scan, args.third_scan, args.fourth_scan)
    if args.live:
        require(not any(paths), "live and saved scans are exclusive")
        day = args.as_of or datetime.now(timezone.utc).date()
        migrate(prior, day)
        scans = live_scans(day)
    else:
        require(all(paths) and args.as_of is None, "provide all four saved scans or --live")
        scans = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    result = reconcile(*scans, previous=prior)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["allBoundedScansComplete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
