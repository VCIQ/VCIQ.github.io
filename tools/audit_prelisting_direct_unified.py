#!/usr/bin/env python3
"""Seven-, eleven- or thirteen-site research-only article receipt ledger.

Keeps a verified baseline and a separate queue of substantive observations.
A bounded scan can add receipts but cannot delete absent or failed receipts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from . import audit_prelisting_direct_shadow as shadow
from . import audit_prelisting_direct_incremental as old
from . import audit_prelisting_direct_expanded as expanded
from . import audit_prelisting_direct_cohort3 as cohort3
from . import audit_prelisting_direct_cohort4 as cohort4

FLAGS = {"reviewOnly": True, "notForAutomatedIngestion": True}
ZERO = {"productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0}
SITES = {c: ("legacy", k, u) for c, u, k in shadow.SITES}
SITES.update({v[0]: ("expanded", k, v[1]) for k, v in expanded.SITES.items()})
ELEVEN_SITES = {**SITES, **{v[0]: ("third", k, v[1]) for k, v in cohort3.SITES.items()}}
THIRTEEN_SITES = {**ELEVEN_SITES, **{v[0]: ("fourth", k, v[1]) for k, v in cohort4.SITES.items()}}
META = ("title", "publishedAt", "categoryHint", "sourceRole", "originHint", "originIndependence")
HEX = re.compile(r"[0-9a-f]{64}")
BASE_FIELDS = ("url", "company", "publishedAt", "title", "htmlSha256", "bodyLength", "categoryHint")
OPTIONAL = ("bodySha256", "bodyFingerprintVersion", "sourceRole", "originHint",
            "originIndependence", "dateEvidence", "detailDateSource", "indexTitle", "indexDate")
FILTERS = {"outside_window", "excluded_recruitment"}
BAD_DETAILS = {"held", "access_limited", "fetch_error", "decode_error", "non_html",
               "not_attempted_circuit_stop"}

require = old.require
safe_date = old.safe_date


def boundary(obj):
    require(isinstance(obj, dict) and all(obj.get(k) is v for k, v in FLAGS.items()),
            "research-only flags required")
    require(all(type(obj.get(k, 0)) is int and obj.get(k, 0) == 0 for k in ZERO),
            "unexpected production or Gold action")


def identity(company, url, registry=SITES):
    require(company in registry and isinstance(url, str), "unknown company or URL")
    family, kind, base = registry[company]
    canonical = (shadow.detail_url(kind, base, url) if family == "legacy"
                 else cohort4.scoped_url(kind, url) if family == "fourth"
                 else cohort3.scoped_url(kind, url) if family == "third"
                 else expanded.scoped_url(kind, url))
    require(canonical == url, "URL outside exact registered detail scope")
    # Preserve the actual fetched URL in the receipt; slash variants on the
    # existing Elite adapter must share a receipt key.
    return url.rstrip("/") if kind == "elibot" else url


def verified(company, row, day, bounded=True, registry=SITES):
    family, kind, _ = registry[company]
    require(row.get("company") == company, "company mismatch")
    identity(company, row.get("url"), registry)
    published = safe_date(row.get("publishedAt"))
    require(published <= day and (not bounded or (day-published).days <= 45),
            "publication date outside allowed window")
    require(isinstance(row.get("title"), str) and bool(row["title"].strip()), "missing title")
    require(type(row.get("bodyLength")) is int and row["bodyLength"] >= 80, "invalid body length")
    require(isinstance(row.get("htmlSha256"), str) and HEX.fullmatch(row["htmlSha256"]),
            "invalid HTML hash")
    require(row.get("categoryHint") in old.CATEGORIES, "unknown category")
    if bounded:
        require(row.get("status") == "review_candidate" and row.get("reviewOnly") is True
                and row.get("goldEligible") is False
                and row.get("financingFactsAdjudicated") is False
                and "eventDate" in row and row["eventDate"] is None
                and "canonicalEventId" in row and row["canonicalEventId"] is None,
                "invalid article research boundary")
        if family == "legacy":
            old.receipt(company, row, day, True)
        else:
            require(row.get("notForAutomatedIngestion") is True, "missing article review flag")
            require((row.get("indexDate") == row["publishedAt"] and
                     row.get("dateEvidence") == "index_and_detail") or
                    (row.get("indexDate") is None and row.get("dateEvidence") == "detail_only"),
                    "detail/index date evidence mismatch")
    require(row.get("goldEligible", False) is False
            and row.get("financingFactsAdjudicated", False) is False
            and row.get("canonicalEventId") is None and row.get("eventDate") is None,
            "receipt contains adjudicated facts")
    has_body = "bodySha256" in row or "bodyFingerprintVersion" in row
    require(has_body or family == "legacy", "expanded receipt must have body fingerprint")
    if has_body:
        require(type(row.get("bodyFingerprintVersion")) is int
                and row["bodyFingerprintVersion"] == 1
                and isinstance(row.get("bodySha256"), str)
                and HEX.fullmatch(row["bodySha256"]), "invalid body fingerprint")
    if family != "legacy":
        require(row.get("sourceRole") == "company_news"
                and row.get("originIndependence") == "unverified"
                and (row.get("originHint") is None or isinstance(row["originHint"], str)),
                "invalid source role or independence")
    if family == "fourth":
        allowed = {"embedded_public_json"} if kind == "force" else {"article_time", "article_published_time_metadata"}
        require(row.get("detailDateSource") in allowed and row.get("indexDate") == row["publishedAt"]
                and row.get("dateEvidence") == "index_and_detail"
                and isinstance(row.get("indexTitle"), str)
                and cohort4.title_key(row["indexTitle"]) == cohort4.title_key(row["title"]),
                "fourth-cohort explicit title or publication evidence missing")
    # Keep the earlier receipt schemas compatible.
    fields = BASE_FIELDS + (OPTIONAL if family == "fourth" else OPTIONAL[:-3])
    return {k: row[k] for k in fields if k in row}


def state_version(registry):
    return 4 if registry == THIRTEEN_SITES else 3 if registry == ELEVEN_SITES else 2


def empty_state(registry=SITES):
    return {"schemaVersion": state_version(registry), **FLAGS, "sites": {
        c: {"indexUrl": v[2], "lastAttemptAsOf": None, "lastCompleteBoundedScanAsOf": None,
            "entries": {}, "pending": {}}
        for c, v in registry.items()}}


def signature(observation):
    # The same material revision with changing page chrome is one queue item.
    payload = {k: observation.get(k) for k in
               ("kind", "receiptKey", "title", "publishedAt", "categoryHint", "sourceRole",
                "originHint", "originIndependence", "bodySha256", "bodyFingerprintVersion",
                "bodyLength", "reason")}
    if payload["kind"] == "legacy_unverified_change" and not payload["bodySha256"]:
        payload["htmlSha256"] = observation.get("htmlSha256")
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def validate_state(state, day, registry=SITES):
    boundary(state)
    require(state.get("schemaVersion") == state_version(registry) and isinstance(state.get("sites"), dict)
            and set(state["sites"]) == set(registry), "state site/schema mismatch")
    for c, s in state["sites"].items():
        require(s.get("indexUrl") == registry[c][2], "state index changed")
        require(isinstance(s.get("entries"), dict) and isinstance(s.get("pending"), dict),
                "invalid ledger maps")
        attempted = s.get("lastAttemptAsOf")
        complete = s.get("lastCompleteBoundedScanAsOf")
        if attempted is not None:
            require(safe_date(attempted) <= day, "out-of-order attempt")
        if complete is not None:
            require(attempted is not None and safe_date(complete) <= safe_date(attempted),
                    "invalid complete cursor")
        for key, entry in s["entries"].items():
            require(identity(c, verified(c, entry, day, False, registry)["url"], registry) == key, "receipt key mismatch")
            require(safe_date(entry["publishedAt"]) <= safe_date(entry["firstSeenAsOf"])
                    <= safe_date(entry["lastVerifiedAsOf"]) <= day, "invalid receipt history")
            require(attempted is not None and safe_date(entry["lastVerifiedAsOf"]) <= safe_date(attempted),
                    "receipt newer than scan cursor")
        for key, obs in s["pending"].items():
            require(obs.get("receiptKey") in s["entries"] and obs.get("company") == c
                    and identity(c, obs.get("url"), registry) == obs["receiptKey"]
                    and key == signature(obs) and obs.get("kind") in
                    {"material_change", "legacy_unverified_change", "previous_receipt_filtered"},
                    "invalid pending observation")
            require(safe_date(obs["firstObservedAsOf"]) <= safe_date(obs["lastObservedAsOf"])
                    <= day and attempted is not None
                    and safe_date(obs["lastObservedAsOf"]) <= safe_date(attempted),
                    "invalid pending history")
            require(obs.get("goldEligible") is False and obs.get("canonicalEventId") is None
                    and obs.get("financingFactsAdjudicated") is False, "pending violates boundary")
            if obs["kind"] != "previous_receipt_filtered":
                verified(c, obs, day, False, registry)
            else:
                require(obs.get("reason") in FILTERS, "unknown filtered observation")
                safe_date(obs.get("publishedAt"))
    return state


def migrate(previous, day, registry=SITES):
    if previous is None:
        return empty_state(registry)
    if "nextState" in previous:
        previous = previous["nextState"]
    if previous.get("schemaVersion") == state_version(registry):
        return deepcopy(validate_state(previous, day, registry))
    if previous.get("schemaVersion") == 3 and registry == THIRTEEN_SITES:
        validate_state(previous, day, ELEVEN_SITES)
    elif previous.get("schemaVersion") == 2 and registry in (ELEVEN_SITES, THIRTEEN_SITES):
        validate_state(previous, day, SITES)
    else:
        require(previous.get("schemaVersion") == 1, "state downgrade or unsupported schema")
        old.validate_state(previous, day)
    state = empty_state(registry)
    for c, site in previous["sites"].items():
        state["sites"][c].update(deepcopy(site))
    return validate_state(state, day, registry)


def site_status(company, site, registry=SITES):
    family, _, _ = registry[company]
    rows = site.get("articles")
    require(isinstance(rows, list), "invalid scan rows")
    if family == "legacy":
        status = old.classify_site(site, rows)
        require(all(r.get("status") in BAD_DETAILS | {"review_candidate"} for r in rows),
                "unknown legacy detail status")
        return status
    fetch = site.get("indexFetch", {})
    if fetch.get("status") != "ok" or str(fetch.get("http")) != "200":
        require(not rows, "failed index contains receipts")
        if family in {"third", "fourth"}:
            require(not site.get("historicalRouteChecks"), "failed index contains historical checks")
        return "access_limited" if fetch.get("status") == "access_limited" or str(fetch.get("http")) in {"403", "429"} else "index_failed"
    fields = ("scopedDetailUrls", "indexDateConflict", "indexOutsideWindow",
              "indexDateMissing", "eligibleForDetail", "omittedByLimit")
    require(all(type(site.get(k)) is int and site[k] >= 0 for k in fields), "invalid index counts")
    missing_excluded = site["indexDateMissing"] if family == "fourth" else 0
    require(site["scopedDetailUrls"] == site["indexDateConflict"] + site["indexOutsideWindow"]
            + site["eligibleForDetail"] + missing_excluded, "index count mismatch")
    require(site["eligibleForDetail"] == len(rows) + site["omittedByLimit"]
            and len(rows) <= expanded.MAX_DETAILS
            and (family == "fourth" or site["indexDateMissing"] <= site["eligibleForDetail"]),
            "detail count or budget mismatch")
    require(all(r.get("status") in BAD_DETAILS | FILTERS | {"review_candidate"} for r in rows),
            "unknown expanded detail status")
    if not site["scopedDetailUrls"]:
        return "uncertain_empty_index"
    if site["indexDateConflict"] or missing_excluded or site["omittedByLimit"] or any(r["status"] in BAD_DETAILS for r in rows):
        return "partial"
    return "complete_bounded_scan"


def third_route_status(company, site, day, status, registry):
    """Validate third/fourth-cohort history separately; never add it to the ledger.

    A complete index with no validated detail is not a completed route check.
    """
    history = site.get("historicalRouteChecks")
    require(isinstance(history, list) and len(history) <= 1, "invalid historical route checks")
    if status in {"index_failed", "access_limited", "uncertain_empty_index"}:
        require(not history, "unavailable index contains historical checks")
        return status
    if history:
        require(not site["articles"] and site["eligibleForDetail"] == 0,
                "historical probe exceeds detail budget")
    family, kind, _ = registry[company]
    known_history = (cohort3.HISTORY.get(kind) if family == "third"
                     else cohort4.GEN_HISTORY if kind == "gen" else None)
    route_verified = False
    for row in site["articles"] + history:
        require(isinstance(row, dict), "invalid detail receipt")
        identity(company, row.get("url"), registry)
        if any(row is h for h in history):
            require(row["url"] == known_history, "historical probe URL mismatch")
            require(row.get("status") in BAD_DETAILS | {"outside_window"}, "invalid historical probe status")
        if row.get("status") in {"review_candidate"} | FILTERS:
            require(row.get("reviewOnly") is True and row.get("notForAutomatedIngestion") is True
                    and row.get("goldEligible") is False and row.get("eventDate") is None
                    and row.get("canonicalEventId") is None and row.get("financingFactsAdjudicated") is False,
                    "invalid third-cohort research flags")
            published = safe_date(row.get("publishedAt"))
            require((row.get("indexDate") == row["publishedAt"] and row.get("dateEvidence") == "index_and_detail")
                    or (row.get("indexDate") is None and row.get("dateEvidence") == "detail_only"),
                    "third-cohort publication date evidence mismatch")
            age = (day - published).days
            if row["status"] == "outside_window":
                require(age > 45, "false third-cohort historical date")
            else:
                require(0 <= age <= 45, "invalid third-cohort recent date")
            verified(company, row, day, False, registry)
            route_verified = True
    if not route_verified or any(h.get("status") != "outside_window" for h in history):
        return "partial"
    return status


def queue(target, company, key, observation, kind, day):
    obs = {**observation, "kind": kind, "company": company, "receiptKey": key,
           "goldEligible": False, "canonicalEventId": None, "financingFactsAdjudicated": False}
    sig = signature(obs)
    prior = target["pending"].get(sig)
    target["pending"][sig] = {**obs, "firstObservedAsOf": prior["firstObservedAsOf"] if prior else day,
                               "lastObservedAsOf": day}
    return prior is None


def reconcile(two, five, previous=None, third=None, fourth=None):
    require(fourth is None or third is not None, "fourth cohort requires third cohort")
    registry = THIRTEEN_SITES if fourth is not None else ELEVEN_SITES if third is not None else SITES
    scans = [(two, "legacy", shadow.MAX_DETAILS), (five, "expanded", expanded.MAX_DETAILS)]
    if third is not None:
        scans.append((third, "third", cohort3.MAX_DETAILS))
    if fourth is not None:
        scans.append((fourth, "fourth", cohort4.MAX_DETAILS))
    for scan, family, budget in scans:
        boundary(scan)
        require(scan.get("schemaVersion") == 1 and scan.get("windowDays") == 45
                and scan.get("maxDetailsPerSite") == budget, "scan schema/budget mismatch")
        require(isinstance(scan.get("sites"), list), "missing scan sites")
        expected = {c for c, v in registry.items() if v[0] == family}
        require(len(scan["sites"]) == len(expected) and
                {s.get("company") for s in scan["sites"]} == expected, "scan company scope mismatch")
    require(all(scan.get("asOf") == two.get("asOf") for scan, _, _ in scans), "scan dates disagree")
    day = safe_date(two["asOf"])
    stamp = day.isoformat()
    state = migrate(previous, day, registry)
    results = []
    for site in [s for scan, _, _ in scans for s in scan["sites"]]:
        c = site["company"]
        family, kind, base = registry[c]
        require(site.get("indexUrl") == base, "index URL mismatch")
        if family != "legacy":
            require(site.get("site") == kind, "adapter identity mismatch")
        target = state["sites"][c]
        status = site_status(c, site, registry)
        if family in {"third", "fourth"}:
            status = third_route_status(c, site, day, status, registry)
        counts = {k: 0 for k in ("newUrls", "unchangedUrls", "htmlOnlyChangedUrls",
                                 "bodyBaselineInitializedUrls", "newPendingObservations",
                                 "repeatedPendingObservations", "heldOrFailedDetails", "filteredDetails")}
        seen = set()
        for row in site["articles"]:
            key = identity(c, row.get("url"), registry)
            require(key not in seen, "duplicate receipt identity")
            seen.add(key)
            prior = target["entries"].get(key)
            if row["status"] in FILTERS:
                counts["filteredDetails"] += 1
                require(row.get("company") == c and row.get("reviewOnly") is True
                        and row.get("goldEligible") is False and row.get("eventDate") is None
                        and row.get("canonicalEventId") is None
                        and row.get("financingFactsAdjudicated") is False, "invalid filtered receipt")
                published = safe_date(row.get("publishedAt"))
                if row["status"] == "outside_window":
                    require(not 0 <= (day-published).days <= 45, "false outside-window classification")
                else:
                    require(isinstance(row.get("title"), str) and expanded.RECRUIT.search(row["title"]),
                            "false recruitment classification")
                # A normal aging-out is not a substantive revision.
                if prior and (row["status"] == "excluded_recruitment" or row["publishedAt"] != prior["publishedAt"]):
                    obs = {k: row[k] for k in ("url", "title", "publishedAt", "htmlSha256") if k in row}
                    obs["reason"] = row["status"]
                    fresh = queue(target, c, key, obs, "previous_receipt_filtered", stamp)
                    counts["newPendingObservations" if fresh else "repeatedPendingObservations"] += 1
                continue
            if row["status"] != "review_candidate":
                counts["heldOrFailedDetails"] += 1
                continue
            got = verified(c, row, day, registry=registry)
            if prior is None:
                counts["newUrls"] += 1
                target["entries"][key] = {**got, "firstSeenAsOf": stamp, "lastVerifiedAsOf": stamp}
                continue
            a, b = prior.get("bodySha256"), got.get("bodySha256")
            require(not a or b, "body fingerprint downgrade")
            meta_change = any(prior.get(k) != got.get(k) for k in META)
            body_change = bool(a and b and a != b)
            length_change = prior["bodyLength"] != got["bodyLength"]
            html_change = prior["htmlSha256"] != got["htmlSha256"]
            if a and b and a == b:
                require(not length_change, "equal body fingerprint with different length")
            uncertain = bool(not a and (length_change or (not b and html_change)))
            if meta_change or body_change or uncertain:
                fresh = queue(target, c, key, got,
                              "legacy_unverified_change" if uncertain and not meta_change else "material_change",
                              stamp)
                counts["newPendingObservations" if fresh else "repeatedPendingObservations"] += 1
                # Retain the previously verified baseline, including its original hash.
                continue
            if b and not a:
                counts["bodyBaselineInitializedUrls"] += 1
                got["bodyComparisonBeforeBaseline"] = "unknown"
            elif a and b and html_change:
                counts["htmlOnlyChangedUrls"] += 1
            else:
                counts["unchangedUrls"] += 1
            target["entries"][key] = {**got, "firstSeenAsOf": prior["firstSeenAsOf"], "lastVerifiedAsOf": stamp}
        target["lastAttemptAsOf"] = stamp
        if status == "complete_bounded_scan":
            target["lastCompleteBoundedScanAsOf"] = stamp
        results.append({"company": c, "status": status, **counts,
                        "retainedVerifiedUrls": len(target["entries"]),
                        "pendingObservations": len(target["pending"]),
                        "lastCompleteBoundedScanAsOf": target["lastCompleteBoundedScanAsOf"]})
    validate_state(state, day, registry)
    return {"schemaVersion": state_version(registry), **FLAGS, **ZERO, "asOf": stamp, "sites": results,
            "allBoundedScansComplete": all(s["status"] == "complete_bounded_scan" for s in results),
            "nextState": state, "limits": "URL-level evidence only; no event deduplication or production approval."}


def live_scans(day, include_third=False, include_fourth=False):
    require(not include_fourth or include_third, "fourth cohort requires third cohort")
    registry = THIRTEEN_SITES if include_fourth else ELEVEN_SITES if include_third else SITES
    def task(item):
        c, (family, kind, index) = item
        return family, (shadow.run_site(c, index, kind, day) if family == "legacy"
                        else cohort3.run_site(kind, day) if family == "third"
                        else cohort4.run_site(kind, day) if family == "fourth"
                        else expanded.run_site(kind, day))
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(task, registry.items()))
    families = [("legacy", shadow.MAX_DETAILS), ("expanded", expanded.MAX_DETAILS)]
    if include_third:
        families.append(("third", cohort3.MAX_DETAILS))
    if include_fourth:
        families.append(("fourth", cohort4.MAX_DETAILS))
    return tuple({"schemaVersion": 1, **FLAGS, **ZERO, "asOf": day.isoformat(),
                  "windowDays": 45, "maxDetailsPerSite": budget,
                  "sites": [row for name, row in rows if name == family]}
                 for family, budget in families)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--legacy-scan", type=Path)
    p.add_argument("--expanded-scan", type=Path)
    p.add_argument("--third-scan", type=Path)
    p.add_argument("--eleven", action="store_true", help="include the third cohort in live mode")
    p.add_argument("--live", action="store_true")
    p.add_argument("--prior-state", type=Path)
    p.add_argument("--as-of", type=safe_date)
    args = p.parse_args()
    prior = json.loads(args.prior_state.read_text(encoding="utf-8")) if args.prior_state else None
    if args.live:
        require(args.legacy_scan is None and args.expanded_scan is None and args.third_scan is None, "live and saved scans are exclusive")
        day = args.as_of or datetime.now(timezone.utc).date()
        migrate(prior, day, ELEVEN_SITES if args.eleven else SITES)  # validate before any network call
        scans = live_scans(day, include_third=args.eleven)
        two, five = scans[:2]
        third = scans[2] if args.eleven else None
    else:
        require(args.legacy_scan is not None and args.expanded_scan is not None and args.as_of is None and not args.eleven,
                "provide both saved scans or --live")
        two, five = (json.loads(path.read_text(encoding="utf-8"))
                     for path in (args.legacy_scan, args.expanded_scan))
        third = json.loads(args.third_scan.read_text(encoding="utf-8")) if args.third_scan else None
    result = reconcile(two, five, prior, third=third)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["allBoundedScansComplete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
