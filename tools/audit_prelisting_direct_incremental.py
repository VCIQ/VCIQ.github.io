#!/usr/bin/env python3
"""Research-only two-site incremental article receipt ledger.

Reads a prior state and a saved bounded scan (or runs the existing fixed pilot).
Writes JSON to stdout only. A verified URL is an article receipt, not an event ID.
Failures, truncated/ambiguous indexes and conflicting dates cannot advance the
last complete bounded scan cursor or delete previously verified receipts.
"""
from __future__ import annotations

import argparse
import json
import re
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path

from . import audit_prelisting_direct_shadow as shadow

SITES = {company: (url, kind) for company, url, kind in shadow.SITES}
FLAGS = {"reviewOnly": True, "notForAutomatedIngestion": True}
RECEIPT_FIELDS = ("url", "company", "publishedAt", "title", "htmlSha256",
                  "bodyLength", "categoryHint")
BODY_FIELDS = ("bodySha256", "bodyFingerprintVersion")
METADATA_FIELDS = ("title", "publishedAt", "categoryHint")
CATEGORIES = {"business_or_technical_news", "capital_progress", "financing_report"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def safe_date(value):
    require(isinstance(value, str), "date must be a string")
    d = date.fromisoformat(value)
    require(d.isoformat() == value, "date must be ISO YYYY-MM-DD")
    return d


def receipt(company, row, as_of, bounded):
    base, kind = SITES[company]
    require(row.get("company") == company, "article company mismatch")
    url = row.get("url")
    require(isinstance(url, str) and shadow.detail_url(kind, base, url) == url,
            "article URL must be canonical and scoped")
    d = safe_date(row.get("publishedAt"))
    require(d <= as_of and (not bounded or (as_of-d).days <= shadow.WINDOW_DAYS),
            "article outside scan window")
    require(isinstance(row.get("title"), str) and bool(row["title"].strip()),
            "empty article title")
    require(type(row.get("bodyLength")) is int and row["bodyLength"] >= 80,
            "invalid body length")
    require(isinstance(row.get("htmlSha256"), str) and
            re.fullmatch(r"[0-9a-f]{64}", row["htmlSha256"]) is not None,
            "invalid receipt hash")
    require(row.get("categoryHint") in CATEGORIES, "unknown category")
    if bounded:
        require(row.get("indexDate") == row["publishedAt"], "detail/index date mismatch")
        require(row.get("reviewOnly") is True and row.get("goldEligible") is False and
                row.get("eventDate") is None and row.get("canonicalEventId") is None and
                row.get("financingFactsAdjudicated") is False,
                "receipt violates research boundary")
    result = {k: row[k] for k in RECEIPT_FIELDS}
    if any(k in row for k in BODY_FIELDS):
        require(type(row.get("bodyFingerprintVersion")) is int and
                row["bodyFingerprintVersion"] == shadow.BODY_FINGERPRINT_VERSION and
                isinstance(row.get("bodySha256"), str) and
                re.fullmatch(r"[0-9a-f]{64}", row["bodySha256"]) is not None,
                "invalid or unsupported body fingerprint")
        result.update({k: row[k] for k in BODY_FIELDS})
    return result


def empty_state():
    return {"schemaVersion": 1, **FLAGS, "sites": {
        company: {"indexUrl": url, "lastAttemptAsOf": None,
                  "lastCompleteBoundedScanAsOf": None, "entries": {}}
        for company, (url, _) in SITES.items()}}


def validate_state(state, as_of):
    require(state.get("schemaVersion") == 1 and all(state.get(k) is v for k, v in FLAGS.items()),
            "invalid research state")
    require(isinstance(state.get("sites"), dict) and set(state["sites"]) == set(SITES),
            "state site scope mismatch")
    for company, s in state["sites"].items():
        require(s.get("indexUrl") == SITES[company][0], "state index scope mismatch")
        require(isinstance(s.get("entries"), dict), "invalid state entries")
        attempted, complete = s.get("lastAttemptAsOf"), s.get("lastCompleteBoundedScanAsOf")
        if attempted is not None:
            require(safe_date(attempted) <= as_of, "out-of-order scan")
        if complete is not None:
            require(attempted is not None and safe_date(complete) <= safe_date(attempted),
                    "invalid complete cursor")
        for url, entry in s["entries"].items():
            require(receipt(company, entry, as_of, False)["url"] == url,
                    "prior receipt key mismatch")
            require(safe_date(entry["firstSeenAsOf"]) <= safe_date(entry["lastVerifiedAsOf"]) <= as_of,
                    "invalid receipt history")
    return state


def index_ok(site):
    if "indexFetch" in site:
        return site["indexFetch"].get("status") == "ok" and str(site["indexFetch"].get("http")) == "200"
    return str(site.get("indexHttp")) == "200"  # frozen earlier research receipt


def index_limited(site):
    f = site.get("indexFetch", {})
    return f.get("status") == "access_limited" or str(f.get("http", site.get("indexHttp"))) in {"403", "429"}


def classify_site(site, rows):
    if not index_ok(site):
        require(not rows, "failed index unexpectedly contains detail receipts")
        return "access_limited" if index_limited(site) else "index_failed"
    names = ("datedDetailUrls", "conflictingIndexDate", "outsideWindow", "withinWindow", "omittedByLimit")
    require(all(type(site.get(k)) is int and site[k] >= 0 for k in names), "missing/invalid scan counts")
    require(site["datedDetailUrls"] == site["conflictingIndexDate"] + site["outsideWindow"] + site["withinWindow"],
            "dated link accounting mismatch")
    require(site["withinWindow"] == len(rows) + site["omittedByLimit"] and len(rows) <= shadow.MAX_DETAILS,
            "detail budget accounting mismatch")
    if site["datedDetailUrls"] == 0:
        return "uncertain_empty_index"
    if site["conflictingIndexDate"] or site["omittedByLimit"] or any(r.get("status") != "review_candidate" for r in rows):
        return "partial"
    return "complete_bounded_scan"


def reconcile_scan(scan, previous=None):
    require(all(scan.get(k) is v for k, v in FLAGS.items()), "scan must be research-only")
    require(scan.get("windowDays") == shadow.WINDOW_DAYS and
            scan.get("maxDetailsPerSite") == shadow.MAX_DETAILS, "scan budget changed")
    as_of = safe_date(scan.get("asOf"))
    raw_sites = scan.get("sites")
    require(isinstance(raw_sites, list) and len(raw_sites) == len(SITES) and
            {s.get("company") for s in raw_sites} == set(SITES), "scan site scope mismatch")
    state = deepcopy(validate_state(previous if previous is not None else empty_state(), as_of))
    results = []
    for site in raw_sites:
        company = site["company"]
        base, kind = SITES[company]
        require(site.get("indexUrl") == base, "scan index URL changed")
        rows = site.get("articles")
        require(isinstance(rows, list), "invalid article rows")
        status = classify_site(site, rows)
        target = state["sites"][company]
        entries = target["entries"]
        counters = {"newUrls": 0, "unchangedUrls": 0, "changedReceiptUrls": 0,
                    "htmlOnlyChangedUrls": 0, "bodyBaselineInitializedUrls": 0,
                    "bodyChangedUrls": 0, "metadataChangedUrls": 0,
                    "legacyUncertainChangedUrls": 0, "heldOrFailedDetails": 0}
        changes, seen = [], set()
        for row in rows:
            url = row.get("url")
            require(isinstance(url, str) and shadow.detail_url(kind, base, url) == url and url not in seen,
                    "duplicate or out-of-scope scan URL")
            seen.add(url)
            if row.get("status") != "review_candidate":
                counters["heldOrFailedDetails"] += 1
                continue
            verified = receipt(company, row, as_of, True)
            old = entries.get(url)
            if old is None:
                counters["newUrls"] += 1
                changes.append({"url": url, "kind": "new_url", "categoryHint": verified["categoryHint"]})
                first = scan["asOf"]
            else:
                first = old["firstSeenAsOf"]
                old_body = old.get("bodySha256")
                new_body = verified.get("bodySha256")
                require(not old_body or new_body, "cannot replace fingerprinted receipt with legacy scan")
                metadata_changed = any(old[k] != verified[k] for k in METADATA_FIELDS)
                html_changed = old["htmlSha256"] != verified["htmlSha256"]
                body_changed = bool(old_body and new_body and old_body != new_body)
                baseline_initialized = bool(new_body and not old_body)
                legacy_uncertain = bool(not old_body and not new_body and
                                        (html_changed or old["bodyLength"] != verified["bodyLength"]))
                if baseline_initialized:
                    counters["bodyBaselineInitializedUrls"] += 1
                if body_changed:
                    counters["bodyChangedUrls"] += 1
                if metadata_changed:
                    counters["metadataChangedUrls"] += 1
                if legacy_uncertain:
                    counters["legacyUncertainChangedUrls"] += 1
                if body_changed or metadata_changed or legacy_uncertain:
                    counters["changedReceiptUrls"] += 1
                    changes.append({"url": url, "kind": "changed_receipt_needs_review",
                                    "previousHtmlSha256": old["htmlSha256"],
                                    "currentHtmlSha256": verified["htmlSha256"],
                                    "previousBodySha256": old_body,
                                    "currentBodySha256": new_body,
                                    "bodyChanged": body_changed if old_body and new_body else None,
                                    "metadataChanged": metadata_changed,
                                    "legacyUncertain": legacy_uncertain})
                elif baseline_initialized:
                    changes.append({"url": url, "kind": "body_baseline_initialized",
                                    "bodyComparison": "unknown_before_baseline",
                                    "previousHtmlSha256": old["htmlSha256"],
                                    "currentHtmlSha256": verified["htmlSha256"],
                                    "currentBodySha256": new_body})
                elif html_changed and old_body and new_body:
                    counters["htmlOnlyChangedUrls"] += 1
                    changes.append({"url": url, "kind": "html_changed_extracted_body_equal",
                                    "previousHtmlSha256": old["htmlSha256"],
                                    "currentHtmlSha256": verified["htmlSha256"],
                                    "bodySha256": new_body})
                else:
                    counters["unchangedUrls"] += 1
            entries[url] = {**verified, "firstSeenAsOf": first, "lastVerifiedAsOf": scan["asOf"]}
        target["lastAttemptAsOf"] = scan["asOf"]
        if status == "complete_bounded_scan":
            target["lastCompleteBoundedScanAsOf"] = scan["asOf"]
        results.append({"company": company, "status": status, **counters,
                        "retainedVerifiedUrls": len(entries), "changes": changes,
                        "lastCompleteBoundedScanAsOf": target["lastCompleteBoundedScanAsOf"]})
    complete = all(r["status"] == "complete_bounded_scan" for r in results)
    return {"schemaVersion": 1, **FLAGS, "asOf": scan["asOf"], "sites": results,
            "allBoundedScansComplete": complete, "nextState": state,
            "productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0,
            "limits": "URL receipt reconciliation only; no event deduplication, recall completeness, or financing adjudication."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--scan", type=Path)
    group.add_argument("--live", action="store_true")
    p.add_argument("--prior-state", type=Path)
    p.add_argument("--as-of", type=safe_date)
    args = p.parse_args()
    previous = json.loads(args.prior_state.read_text(encoding="utf-8")) if args.prior_state else None
    if previous is not None and "nextState" in previous:
        previous = previous["nextState"]
    if args.live:
        day = args.as_of or datetime.now(timezone.utc).date()
        if previous is not None:
            validate_state(previous, day)
        scan = {"schemaVersion": 1, **FLAGS, "asOf": day.isoformat(),
                "windowDays": shadow.WINDOW_DAYS, "maxDetailsPerSite": shadow.MAX_DETAILS,
                "sites": [shadow.run_site(company, base, kind, day) for company, (base, kind) in SITES.items()]}
    else:
        require(args.as_of is None, "--as-of is for live scans only")
        scan = json.loads(args.scan.read_text(encoding="utf-8"))
    result = reconcile_scan(scan, previous)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["allBoundedScansComplete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
