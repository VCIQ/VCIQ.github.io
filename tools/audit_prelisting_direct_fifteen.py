#!/usr/bin/env python3
"""Fifteen-company shadow ledger: old mixed ledger plus alias-aware company blog.

The Gongji adapter has a separate state strategy because URL variants can
share a terminal ID. Only corroborated company updates count as candidates;
technical background and related-source evidence are not candidate entries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from . import audit_prelisting_direct_fourteen as base
from . import audit_prelisting_direct_cohort5 as fifth

FLAGS = base.FLAGS
ZERO = base.ZERO
require = base.require
safe_date = base.safe_date
STATE_VERSION = 6
COMPANY = "共绩科技"
FIELDS = ("url", "company", "title", "publishedAt", "indexTitle", "indexDate", "pathDepth",
          "bodyLength", "bodySha256", "bodyFingerprintVersion", "htmlSha256",
          "sourceRole", "originHint", "originIndependence", "dateEvidence",
          "categoryHint", "contentScope", "reviewOnly", "notForAutomatedIngestion",
          "goldEligible", "eventDate", "canonicalEventId", "financingFactsAdjudicated", "status")
FACTS = ("title", "publishedAt", "bodySha256", "bodyFingerprintVersion", "bodyLength",
         "contentScope", "sourceRole", "originHint", "originIndependence")
GOOD = {"review_candidate", "context_only"}


def key_for(url):
    require(isinstance(url, str) and fifth.gong_url(url) == url, "out-of-scope Gongji URL")
    return COMPANY + ":" + urlsplit(url).path.rstrip("/").split("/")[-1]


def scope_for(title):
    return "company_operating_update" if re.search(r"共绩科技|共绩算力", title) else "technical_context_only"


def receipt(row, day, bounded=True, alias=False):
    base.articles.boundary(row)
    key = key_for(row.get("url"))
    require(row.get("company") == COMPANY and row.get("sourceRole") == "company_news"
            and row.get("categoryHint") == "business_or_technical_news"
            and row.get("originIndependence") == "unverified" and row.get("originHint") is None
            and row.get("dateEvidence") == "index_and_detail", "Gongji evidence role mismatch")
    require(row.get("goldEligible") is False and row.get("financingFactsAdjudicated") is False
            and "eventDate" in row and row["eventDate"] is None
            and "canonicalEventId" in row and row["canonicalEventId"] is None,
            "receipt violates research boundary")
    title = row.get("title")
    require(isinstance(title, str) and title.strip() and title == row.get("indexTitle"),
            "title evidence mismatch")
    scope = scope_for(title)
    require(row.get("contentScope") == scope, "unexpected content scope")
    status = "review_candidate" if scope == "company_operating_update" else "context_only"
    require(row.get("status") == ("duplicate_body_alias" if alias else status), "receipt status mismatch")
    published = safe_date(row.get("publishedAt"))
    age = (day - published).days
    require(row.get("indexDate") == published.isoformat() and age >= 0 and
            (not bounded or age <= fifth.WINDOW), "publication evidence mismatch")
    depth = len(urlsplit(row["url"]).path.strip("/").split("/")) - 2
    require(type(row.get("pathDepth")) is int and row["pathDepth"] == depth, "path depth mismatch")
    require(type(row.get("bodyLength")) is int and row["bodyLength"] >= 80
            and type(row.get("bodyFingerprintVersion")) is int and row["bodyFingerprintVersion"] == 1
            and all(isinstance(row.get(k), str) and base.articles.HEX.fullmatch(row[k])
                    for k in ("bodySha256", "htmlSha256")), "invalid receipt fingerprint")
    return key, {k: row[k] for k in FIELDS}


def fact_tuple(row):
    return tuple(row[k] for k in FACTS)


def signature(row, key):
    data = {"key": key, **{k: row[k] for k in FACTS}}
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def empty_gong():
    return {"company": COMPANY, "indexUrl": fifth.GONG, **FLAGS,
            "lastAttemptAsOf": None, "lastCompleteBoundedScanAsOf": None,
            "entries": {}, "contextEntries": {}, "pending": {}}


def observed_urls(row, key):
    urls = row.get("observedUrls")
    require(isinstance(urls, list) and len(urls) > 0 and all(isinstance(u, str) for u in urls)
            and urls == sorted(set(urls)) and row["url"] in urls
            and all(key_for(u) == key for u in urls), "invalid observed aliases")
    return urls


def validate_gong(state, day):
    base.articles.boundary(state)
    require(state.get("company") == COMPANY and state.get("indexUrl") == fifth.GONG, "Gongji state scope mismatch")
    require(all(isinstance(state.get(k), dict) for k in ("entries", "contextEntries", "pending")), "invalid state maps")
    require(not set(state["entries"]) & set(state["contextEntries"]), "candidate/context identity overlap")
    attempted, complete = state.get("lastAttemptAsOf"), state.get("lastCompleteBoundedScanAsOf")
    if attempted is not None:
        require(safe_date(attempted) <= day, "out-of-order Gongji attempt")
    if complete is not None:
        require(attempted is not None and safe_date(complete) <= safe_date(attempted), "invalid complete cursor")
    for group, expected in (("entries", "review_candidate"), ("contextEntries", "context_only")):
        for key, row in state[group].items():
            actual, _ = receipt(row, day, False)
            require(actual == key and row["status"] == expected, "state identity or scope mismatch")
            observed_urls(row, key)
            require(attempted is not None and safe_date(row["publishedAt"]) <= safe_date(row["firstSeenAsOf"])
                    <= safe_date(row["lastVerifiedAsOf"]) <= safe_date(attempted), "invalid receipt history")
    known = set(state["entries"]) | set(state["contextEntries"])
    for sig, row in state["pending"].items():
        key, _ = receipt(row, day, False)
        require(key in known and row.get("receiptKey") == key
                and row.get("kind") == "material_article_change" and sig == signature(row, key),
                "pending identity mismatch")
        observed_urls(row, key)
        require(attempted is not None and safe_date(row["publishedAt"]) <= safe_date(row["firstObservedAsOf"])
                <= safe_date(row["lastObservedAsOf"]) <= safe_date(attempted), "invalid pending history")
    return state


def validated_scan(scan, day):
    require(isinstance(scan, dict) and scan.get("company") == COMPANY and scan.get("indexUrl") == fifth.GONG,
            "Gongji scan scope mismatch")
    rows, aliases, held = (scan.get(k) for k in ("articles", "aliasReceipts", "heldDetails"))
    require(all(isinstance(v, list) for v in (rows, aliases, held)), "missing scan receipts")
    fetch = scan.get("indexFetch", {})
    if fetch.get("status") != "ok" or str(fetch.get("http")) != "200":
        require(not rows and not aliases and not held and scan.get("detailRouteVerified") is False,
                "failed index contains receipts")
        status = "access_limited" if fetch.get("status") == "access_limited" or str(fetch.get("http")) in {"403", "429"} else "index_failed"
        return status, []
    counts = [scan.get(k) for k in ("scopedDetailUrls", "indexOutsideWindow", "eligibleForDetail", "omittedByLimit")]
    require(all(type(n) is int and n >= 0 for n in counts), "invalid scan counts")
    scoped, outside, eligible, omitted = counts
    conflicts = scan.get("indexConflicts")
    require(isinstance(conflicts, list) and scoped == outside + eligible + len(conflicts)
            and eligible == len(rows) + len(aliases) + len(held) + omitted
            and len(rows) + len(aliases) + len(held) <= fifth.BUDGET, "scan count contradiction")
    seen = set()
    primary = {}
    by_key = {}
    for row in rows:
        key, got = receipt(row, day)
        require(key not in by_key and got["url"] not in seen, "duplicate primary receipt")
        seen.add(got["url"])
        primary[got["url"]] = got
        by_key[key] = {**got, "observedUrls": [got["url"]]}
    for row in aliases:
        key, got = receipt(row, day, alias=True)
        target = primary.get(row.get("retainedUrl"))
        require(target is not None and key in by_key and key_for(target["url"]) == key
                and got["url"] not in seen and fact_tuple(got) == fact_tuple(target),
                "unverified alias relationship")
        require((target["pathDepth"], target["url"]) < (got["pathDepth"], got["url"]),
                "primary is not preferred observed URL")
        seen.add(got["url"])
        by_key[key]["observedUrls"].append(got["url"])
    for row in held:
        require(isinstance(row, dict) and row.get("status") == "held", "invalid held row")
        url = row.get("url")
        require(key_for(url) not in by_key and url not in seen, "held receipt overlaps verified group")
        seen.add(url)
    for row in conflicts:
        require(isinstance(row, dict) and isinstance(row.get("reason"), str)
                and row.get("url") not in seen and key_for(row.get("url")) not in by_key,
                "index conflict overlaps verified group")
        seen.add(row["url"])
    for row in by_key.values():
        row["observedUrls"].sort()
    status = "complete_bounded_scan" if by_key and not held and not conflicts and not omitted else "partial"
    return status, list(by_key.items())


def reconcile_gong(scan, prior, day):
    status, verified = validated_scan(scan, day)
    state = deepcopy(validate_gong(prior, day))
    counts = {k: 0 for k in ("newUrls", "unchangedUrls", "htmlOnlyChangedUrls", "newContextReceipts",
                              "unchangedContextReceipts", "htmlOnlyChangedContextReceipts",
                              "newAliasUrls", "newPendingObservations", "repeatedPendingObservations")}
    stamp = day.isoformat()
    for key, got in verified:
        target_group = "entries" if got["status"] == "review_candidate" else "contextEntries"
        old_group = "entries" if key in state["entries"] else "contextEntries"
        old = state[old_group].get(key)
        if old is not None:
            if old["bodySha256"] == got["bodySha256"]:
                require(old["bodyLength"] == got["bodyLength"], "same hash different body length")
            if fact_tuple(old) != fact_tuple(got):
                sig = signature(got, key)
                pending = state["pending"].get(sig)
                counts["repeatedPendingObservations" if pending else "newPendingObservations"] += 1
                urls = sorted(set(got["observedUrls"]) | set(pending["observedUrls"] if pending else []))
                state["pending"][sig] = {**got, "observedUrls": urls, "kind": "material_article_change",
                    "receiptKey": key, "firstObservedAsOf": pending["firstObservedAsOf"] if pending else stamp,
                    "lastObservedAsOf": stamp}
                continue
            require(old_group == target_group, "scope transition must be reviewed")
            fresh_aliases = set(got["observedUrls"]) - set(old["observedUrls"])
            counts["newAliasUrls"] += len(fresh_aliases)
            changed = old["htmlSha256"] != got["htmlSha256"] or old["url"] != got["url"]
            counter = ("htmlOnlyChangedUrls" if changed else "unchangedUrls") if target_group == "entries" else (
                "htmlOnlyChangedContextReceipts" if changed else "unchangedContextReceipts")
            counts[counter] += 1
            urls = sorted(set(got["observedUrls"]) | set(old["observedUrls"]))
            state[target_group][key] = {**got, "observedUrls": urls, "firstSeenAsOf": old["firstSeenAsOf"],
                                        "lastVerifiedAsOf": stamp}
        else:
            counts["newUrls" if target_group == "entries" else "newContextReceipts"] += 1
            counts["newAliasUrls"] += len(got["observedUrls"]) - 1
            state[target_group][key] = {**got, "firstSeenAsOf": stamp, "lastVerifiedAsOf": stamp}
    state["lastAttemptAsOf"] = stamp
    if status == "complete_bounded_scan":
        state["lastCompleteBoundedScanAsOf"] = stamp
    validate_gong(state, day)
    return {"company": COMPANY, "status": status, **counts,
            "retainedVerifiedUrls": len(state["entries"]), "retainedContextReceipts": len(state["contextEntries"]),
            "pendingObservations": len(state["pending"]),
            "lastCompleteBoundedScanAsOf": state["lastCompleteBoundedScanAsOf"]}, state


def migrate(previous, day):
    if previous is not None and "nextState" in previous:
        previous = previous["nextState"]
    if previous is not None and previous.get("schemaVersion") == STATE_VERSION:
        base.articles.boundary(previous)
        require(previous.get("ledgerType") == "mixed_direct_receipt_with_alias_ledger", "invalid mixed ledger type")
        require(previous.get("baseState", {}).get("schemaVersion") == base.STATE_VERSION, "invalid nested base state")
        base.migrate(previous["baseState"], day)
        validate_gong(previous["gongState"], day)
        return deepcopy(previous)
    return {"schemaVersion": STATE_VERSION, "ledgerType": "mixed_direct_receipt_with_alias_ledger",
            **FLAGS, "baseState": base.migrate(previous, day), "gongState": empty_gong()}


def reconcile(two, five, third, fourth, fifth_scan, previous=None):
    base.articles.boundary(fifth_scan)
    day = safe_date(fifth_scan.get("asOf"))
    require(fifth_scan.get("schemaVersion") == 1 and fifth_scan.get("windowDays") == fifth.WINDOW
            and all(s.get("asOf") == day.isoformat() for s in (two, five, third, fourth)), "scan schema/date mismatch")
    state = migrate(previous, day)
    first = base.reconcile(two, five, third, fourth, state["baseState"])
    gong, gong_state = reconcile_gong(fifth_scan.get("firstParty"), state["gongState"], day)
    state["baseState"] = first["nextState"]
    state["gongState"] = gong_state
    migrate(state, day)
    sites = first["articleSites"] + [gong]
    return {"schemaVersion": STATE_VERSION, **FLAGS, **ZERO, "asOf": day.isoformat(),
            "articleSites": sites, "officialChangelog": first["officialChangelog"],
            "articleCompanyCount": len(sites), "changelogCompanyCount": 1,
            "retainedArticleReceipts": sum(s["retainedVerifiedUrls"] for s in sites),
            "retainedChangelogSections": first["retainedChangelogSections"],
            "retainedTechnicalContextReceipts": gong["retainedContextReceipts"],
            "allBoundedScansComplete": first["allBoundedScansComplete"] and gong["status"] == "complete_bounded_scan",
            "nextState": state, "limits": "Research-only; supplementary routes are not ingested. No financing or production adjudication."}


def live_scans(day):
    scans = base.live_scans(day)
    return (*scans, {"schemaVersion": 1, **FLAGS, **ZERO, "asOf": day.isoformat(),
                     "windowDays": fifth.WINDOW, "firstParty": fifth.run_gong(day)})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("legacy", "expanded", "third", "fourth", "fifth"):
        p.add_argument("--" + name + "-scan", type=Path)
    p.add_argument("--prior-state", type=Path)
    p.add_argument("--as-of", type=safe_date)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    prior = json.loads(args.prior_state.read_text(encoding="utf-8")) if args.prior_state else None
    paths = [getattr(args, name + "_scan") for name in ("legacy", "expanded", "third", "fourth", "fifth")]
    if args.live:
        require(not any(paths), "live and saved scans are exclusive")
        day = args.as_of or datetime.now(timezone.utc).date()
        migrate(prior, day)
        scans = live_scans(day)
    else:
        require(all(paths) and args.as_of is None, "provide all five saved scans or --live")
        scans = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    result = reconcile(*scans, previous=prior)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["allBoundedScansComplete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
