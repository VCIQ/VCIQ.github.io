#!/usr/bin/env python3
"""Reproduce 42 company rows from exact snapshots and optional bound evidence.

This command never crawls, publishes, changes configuration, or substitutes a
historical audit for a current run. Detailed output is private; stdout contains
only the summary unless --print-rows is explicitly selected.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .article_candidate_ledger import identity, private_ledger_path, reconcile_snapshot, write_private_ledger
from .finalize_candidate_ledger import _validate_and_reconcile
from .prelisting_company_scope import ROOT, classified_company, companies_for, title_company_mentions

HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")
MATCH_METHODS = {"exact-alias-title-mention-v1", "adapter-declared-canonical-company-v1"}
RUNTIME_STAGE = "runtime-final-snapshot"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except ValueError:
        return None


def ledger_key(value):
    if not isinstance(value, dict):
        return None
    article_id, source_id, url_hash = (value.get(k) for k in ("articleId", "sourceId", "urlSha256"))
    if (not isinstance(article_id, str) or not article_id
            or not isinstance(source_id, str) or not isinstance(url_hash, str)
            or HEX64.fullmatch(url_hash) is None):
        return None
    return article_id, source_id, url_hash


def _runtime_ledger(raw, snapshot, snapshot_bytes):
    """Reconcile an explicitly supplied current-run ledger without publishing it.

    The rolling writer has a 60-minute timeout. This bounded two-hour envelope
    rejects old raw runs while allowing its final validation and push retries.
    Original raw bytes and the committed/archive finalization chain stay intact.
    """
    observed = timestamp(raw.get("observedAt")) if isinstance(raw, dict) else None
    audit = snapshot.get("refreshAudit")
    completed = timestamp(audit.get("completedAt")) if isinstance(audit, dict) and audit.get("pipelineCompleted") is True else None
    # A targeted crawl preserves the previous full/frequent audit marker. Use
    # the later real snapshot clock; an older marker cannot date a new snapshot.
    generated = max((value for value in (completed, timestamp(snapshot.get("generatedAt")))
                     if value is not None), default=None)
    if (not isinstance(raw, dict) or raw.get("publicationBinding") is not None
            or raw.get("snapshotStatus") != "crawler-snapshot-written"
            or observed is None or generated is None
            or not timedelta(0) <= generated - observed <= timedelta(hours=2)):
        raise ValueError("raw-ledger-is-not-a-current-successful-crawl")
    # Reuse the pure identity validator used by the private finalizer. It copies
    # inputs and fails closed on final rows absent from both baseline and crawl.
    bound, _ = _validate_and_reconcile(raw, snapshot)
    reconcile_snapshot(bound, snapshot, stage=RUNTIME_STAGE)
    bound["publicationBinding"] = {
        "schemaVersion": 1, "state": "runtime", "stage": RUNTIME_STAGE,
        "snapshotPath": "public/data/articles.json",
        "snapshotBytesSha256": digest(snapshot_bytes), "commitSha": None,
        "publicationVerified": False, "deploymentVerified": False,
    }
    return bound


def _bound_ledger(ledger, snapshot_hash, *, allow_runtime=False):
    if ledger is None:
        return None, "current-run-ledger-not-supplied"
    binding = ledger.get("publicationBinding") if isinstance(ledger, dict) else None
    if (not isinstance(binding, dict) or ledger.get("schemaVersion") != 2
            or not isinstance(ledger.get("candidates"), list)
            or not isinstance(ledger.get("rawCandidates"), list)
            or binding.get("snapshotBytesSha256") != snapshot_hash
            or not timestamp(ledger.get("observedAt"))):
        return None, "current-run-ledger-not-bound-to-snapshot"
    if binding.get("stage") == RUNTIME_STAGE:
        valid = (allow_runtime and binding.get("state") == "runtime"
                 and binding.get("commitSha") is None
                 and binding.get("publicationVerified") is False
                 and binding.get("deploymentVerified") is False)
    else:
        commit = binding.get("commitSha")
        valid = isinstance(commit, str) and HEX40.fullmatch(commit) is not None
    return (ledger, None) if valid else (None, "current-run-ledger-not-bound-to-snapshot")


def _display_rows(receipt, snapshot_hash):
    if receipt is None:
        return {}, "company-page-receipt-not-supplied"
    if (not isinstance(receipt, dict) or receipt.get("schemaVersion") != 1
            or receipt.get("kind") != "prelisting-company-display"
            or receipt.get("deployedArticlesSha256") != snapshot_hash
            or receipt.get("canonicalSnapshotVerified") is not True
            or receipt.get("stableDeploymentVerified") is not True
            or not isinstance(receipt.get("deploymentRunId"), str)
            or not receipt["deploymentRunId"].strip()
            or not timestamp(receipt.get("observedAt"))
            or not isinstance(receipt.get("perCompany"), list)):
        return {}, "company-page-receipt-not-bound-to-snapshot"
    rows = defaultdict(list)
    for row in receipt["perCompany"]:
        if isinstance(row, dict) and isinstance(row.get("company"), str):
            rows[row["company"]].append(row)
    return rows, None


def _display_count(company, rows, retained):
    if len(rows) != 1:
        return None, "missing-or-duplicate-company-page", None
    page = rows[0]
    try:
        parsed = urlsplit(page.get("pageUrl", ""))
        valid_url = (parsed.scheme == "https" and parsed.hostname == "vciq.github.io"
                     and parsed.username is None and parsed.password is None
                     and parsed.port in (None, 443))
    except (ValueError, TypeError):
        valid_url = False
    expected_path = ("/companies/" + company["companySlug"]
                     if company["companySlug"] else "/technology/" + company["trackSlug"])
    valid_route = valid_url and parsed.path.rstrip("/") == expected_path
    if not company["companySlug"]:
        valid_route = valid_route and page.get("pageKind") == "watchlist-track"
    ids, urls = page.get("observedArticleIds"), page.get("observedArticleUrls")
    if (type(page.get("status")) is not int or page["status"] != 200
            or not valid_route or parsed.query or parsed.fragment
            or page.get("companyVisible") is not True
            or not timestamp(page.get("fetchedAt"))
            or not isinstance(page.get("pageSha256"), str)
            or not HEX64.fullmatch(page["pageSha256"])
            or (company["companySlug"] and page.get("companySlug") != company["companySlug"])
            or not isinstance(ids, list) or any(not isinstance(i, str) for i in ids)
            or not isinstance(urls, list) or any(not isinstance(u, str) for u in urls)):
        return None, "invalid-company-page-receipt", None
    url_hashes = {digest(url.encode()) for url in urls}
    observed = sorted(r[0] for r in retained if r[0] in ids or r[2] in url_hashes)
    evidence = {k: page[k] for k in ("pageUrl", "fetchedAt", "status", "pageSha256")}
    evidence["matchedArticleIds"] = observed
    return len(observed), None, evidence


def _source_stage_counters(snapshot, ledger, companies):
    """Keep fresh, single-company source counters separate from URL identities."""
    result = defaultdict(lambda: {"sources": [], "nonArticleSources": [], "excludedSourceIds": []})
    start = timestamp(ledger.get("observedAt"))
    audit = snapshot.get("refreshAudit") or {}
    ends = [timestamp(snapshot.get("generatedAt")), timestamp(audit.get("completedAt"))]
    end = max((value for value in ends if value is not None), default=None)
    fields = ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted")
    statuses = snapshot.get("sourceStatus")
    for row in statuses if isinstance(statuses, list) else []:
        if not isinstance(row, dict):
            continue
        company = classified_company(row, companies)
        source_id = row.get("id")
        if company is None or not isinstance(source_id, str) or not source_id:
            continue
        completed = timestamp(row.get("lastAttemptAt"))
        target = result[company]
        if (start is None or end is None or completed is None or not start <= completed <= end
                or any(type(row.get(field)) is not int or row[field] < 0 for field in fields)):
            target["excludedSourceIds"].append(source_id)
            continue
        observed = {"sourceId": source_id, "lastAttemptAt": row["lastAttemptAt"],
                    **{field: row[field] for field in fields}}
        status = row.get("status")
        observed["status"] = status if status in {"ok", "empty", "partial", "error", "skipped"} else "unknown"
        index = row.get("indexFetch")
        index_status = index.get("status") if isinstance(index, dict) else None
        observed["indexFetchSucceeded"] = (True if index_status == "ok" else False
            if index_status in {"access_limited", "fetch_error", "decode_error"} else None)
        observed["discoveryComplete"] = row.get("discoveryComplete") if type(row.get("discoveryComplete")) is bool else None
        if row.get("scanScope") == "first-index-page-bounded":
            observed["scanScope"] = "first-index-page-bounded"
        for field in ("scopedDetailUrls", "outsideWindow", "datedSectionCount"):
            if type(row.get(field)) is int and row[field] >= 0:
                observed[field] = row[field]
        if row.get("articleEligible") is False:
            observed["articleEligible"] = False
            target["nonArticleSources"].append(observed)
        elif not (row["detailParsedAccepted"] <= row["detailFetchSucceeded"] <= row["detailAttempted"]):
            target["excludedSourceIds"].append(source_id)
        else:
            target["sources"].append(observed)
    for value in result.values():
        source_ids = [row["sourceId"] for row in value["sources"]]
        if len(set(source_ids)) != len(source_ids):
            value["excludedSourceIds"].extend(source_ids)
            value["sources"] = []
        value["totals"] = ({field: sum(row[field] for row in value["sources"]) for field in fields}
                           if value["sources"] else None)
        value["scope"] = "source-attempt-counts-not-deduplicated-url-or-event-counts"
    return result


def build_report(config: dict, registry: dict, snapshot_bytes: bytes, *, ledger=None,
                 raw_ledger=None,
                 display_receipt=None, config_sha256=None, registry_sha256=None,
                 ledger_sha256=None, display_receipt_sha256=None) -> dict:
    companies = companies_for(config, registry)
    snapshot = json.loads(snapshot_bytes)
    articles = snapshot.get("articles") if isinstance(snapshot, dict) else None
    if (not isinstance(articles, list) or any(not isinstance(row, dict) for row in articles)
            or type(snapshot.get("articleCount")) is not int
            or snapshot["articleCount"] != len(articles)):
        raise ValueError("invalid-article-snapshot")
    keys = [identity(row) for row in articles]
    if (any(not k[0] for k in keys) or len({k[0] for k in keys}) != len(keys)
            or len(set(keys)) != len(keys)):
        raise ValueError("duplicate-or-invalid-article-identity")
    snapshot_hash = digest(snapshot_bytes)
    if raw_ledger is not None and ledger is not None:
        raise ValueError("choose-a-bound-ledger-or-an-explicit-raw-ledger")
    if raw_ledger is not None:
        ledger = _runtime_ledger(raw_ledger, snapshot, snapshot_bytes)
    bound, ledger_error = _bound_ledger(ledger, snapshot_hash, allow_runtime=raw_ledger is not None)
    evidence_kind = (RUNTIME_STAGE if raw_ledger is not None else "committed-snapshot") if bound else "unavailable"
    display, display_error = _display_rows(display_receipt, snapshot_hash)
    names = {c["company"] for c in companies}
    retained = defaultdict(dict)
    mentions = defaultdict(set)
    for article, key in zip(articles, keys):
        company = classified_company(article, companies)
        if company:
            retained[company][key] = article
        for name in title_company_mentions(article.get("title", ""), companies):
            if name != company:
                mentions[name].add(key)
    accepted = defaultdict(set)
    parser_accepted = defaultdict(set)
    crawl_keys = set()
    baseline_keys = set()
    raw_by_company = defaultdict(list)
    unassigned_raw = 0
    unattributed_accepted = 0
    raw_attribution_complete = True
    stage_counters = _source_stage_counters(snapshot, bound, companies) if bound is not None else {}
    if bound is not None:
        for row in bound["candidates"]:
            if not isinstance(row, dict):
                continue
            key = ledger_key(row)
            if row.get("origin") == "baseline" and key:
                baseline_keys.add(key)
            if row.get("origin") != "crawl-accepted":
                continue
            if key:
                crawl_keys.add(key)
            classification = row.get("initialClassification")
            company = classified_company(classification, companies) if isinstance(classification, dict) else None
            if key and company:
                accepted[company].add(key)
            elif key:
                unattributed_accepted += 1
        for raw in bound["rawCandidates"]:
            if not isinstance(raw, dict):
                raw_attribution_complete = False
                unassigned_raw += 1
                continue
            matched = raw.get("companyMatches")
            if (raw.get("companyMatchMethod") not in MATCH_METHODS
                    or not isinstance(matched, list)
                    or any(not isinstance(n, str) or n not in names for n in matched)):
                raw_attribution_complete = False
                unassigned_raw += 1
                continue
            if not matched:
                unassigned_raw += 1
            for company in set(matched):
                raw_by_company[company].append(raw)
                key = ledger_key(raw.get("acceptedIdentity"))
                if key:
                    parser_accepted[company].add(key)
                    if key in crawl_keys:
                        accepted[company].add(key)
    rows = []
    for company in companies:
        name = company["company"]
        kept = retained[name]
        raw = raw_by_company[name]
        observed_urls = {r.get("urlSha256") for r in raw if isinstance(r.get("urlSha256"), str)}
        fetched = {r.get("urlSha256") for r in raw if r.get("detailFetchSucceeded") is True}
        fetch_complete = bool(raw) and all(type(r.get("detailFetchSucceeded")) is bool for r in raw)
        display_count, page_error, page_evidence = _display_count(company, display.get(name, []), kept)
        if display_error:
            display_count, page_error, page_evidence = None, display_error, None
        source_counts = Counter(str(a.get("sourceId") or "") for a in kept.values())
        platform_counts = Counter(str((a.get("source") or {}).get("platform") or "unknown")
                                  for a in kept.values())
        current = None if bound is None else {
            "discoveredCount": len(observed_urls) if raw_attribution_complete else None,
            "observedDiscoveryCountLowerBound": len(observed_urls),
            "discoveryScope": "observed-raw-candidate-urls-with-company-mention-or-declared-scope",
            "discoveryComplete": False,
            "fetchSucceededCount": len(fetched) if fetch_complete else None,
            "observedSuccessfulFetchCountLowerBound": len(fetched),
            "fetchScope": "explicit-detail-fetch-results-only",
            "parsedAcceptedCount": len(parser_accepted[name]) if raw_attribution_complete else None,
            "observedParsedAcceptedCountLowerBound": len(parser_accepted[name]),
            "parsedAcceptedScope": "attributed-identities-not-confirmed-company-relevance",
            "crawlAcceptedCount": len(accepted[name]),
            "retainedCount": len(accepted[name] & set(kept)),
            "retainedNewIdentityCount": len((accepted[name] & set(kept)) - baseline_keys),
            "retainedArticleIds": sorted(k[0] for k in accepted[name] & set(kept)),
            "sourceStageCounters": stage_counters.get(name),
        }
        rows.append({
            **{k: company[k] for k in ("company", "companySlug", "trackSlug", "trackName")},
            "currentRun": current,
            "snapshotRetainedCount": len(kept),
            "snapshotTitleMentionOnlyCount": len(mentions[name]),
            "displayedCount": display_count,
            "sourceCounts": dict(sorted(source_counts.items())),
            "platformCounts": dict(sorted(platform_counts.items())),
            "retainedEvidence": [{"articleId": k[0], "sourceId": k[1], "urlSha256": k[2],
                                  "publishedAt": a.get("publishedAt")}
                                 for k, a in sorted(kept.items())],
            "pageEvidence": page_evidence,
            "incompleteReasons": [e for e in (ledger_error, page_error,
                "raw-company-attribution-incomplete" if bound is not None and not raw_attribution_complete else None,
                "detail-fetch-evidence-incomplete" if bound is not None and not fetch_complete else None) if e],
        })
    return {
        "schemaVersion": 1, "kind": "prelisting-company-collection-report",
        "provenance": {
            "articlesSha256": snapshot_hash, "articlesGeneratedAt": snapshot.get("generatedAt"),
            "configSha256": config_sha256, "registrySha256": registry_sha256,
            "ledgerSha256": ledger_sha256, "displayReceiptSha256": display_receipt_sha256,
            "ledgerObservedAt": bound.get("observedAt") if bound else None,
            "ledgerCommitSha": bound["publicationBinding"].get("commitSha") if bound else None,
            "currentRunEvidenceKind": evidence_kind,
            # A bound ledger alone is not a successful-push or deployment receipt.
            "ledgerPublicationVerified": False, "ledgerDeploymentVerified": False,
            "deploymentRunId": display_receipt.get("deploymentRunId") if not display_error else None,
            "displayObservedAt": display_receipt.get("observedAt") if not display_error else None,
        },
        "summary": {
            "companyCount": len(rows), "snapshotArticleCount": len(articles),
            "companiesWithRetainedArticles": sum(r["snapshotRetainedCount"] > 0 for r in rows),
            "companiesWithCurrentRunRetention": sum(bool(r["currentRun"] and r["currentRun"]["retainedCount"]) for r in rows)
                if bound is not None else None,
            "companiesWithVerifiedDisplayedArticles": sum(bool(r["displayedCount"]) for r in rows)
                if not display_error else None,
            "companyPagesVerified": sum(r["displayedCount"] is not None for r in rows),
            "displayCoverageComplete": all(r["displayedCount"] is not None for r in rows),
            "currentRunLedgerBound": bound is not None,
            "rawCandidatesWithoutCompanyAttribution": unassigned_raw if bound is not None else None,
            "crawlAcceptedWithoutStructuredCompany": unattributed_accepted if bound is not None else None,
        },
        "limitations": ["Snapshot totals include retained history; they are not the current crawl yield.",
            "Discovery mentions are not company identity or financing verification.",
            "The ledger records observed candidates only; discovery is not exhaustive.",
            "Displayed counts rely on supplied per-company page receipts bound to exact snapshot bytes.",
            "Runtime final-snapshot counts do not verify a committed, pushed, or deployed publication."],
        "companies": rows,
    }


def public_summary(report: dict) -> dict:
    """Allowlist aggregate fields only; never publish private ledger evidence."""
    counters = ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted")
    current_fields = ("discoveredCount", "observedDiscoveryCountLowerBound", "discoveryComplete",
                      "fetchSucceededCount", "observedSuccessfulFetchCountLowerBound",
                      "parsedAcceptedCount", "observedParsedAcceptedCountLowerBound",
                      "crawlAcceptedCount", "retainedCount", "retainedNewIdentityCount")

    def stage_projection(value):
        if not isinstance(value, dict):
            return None
        fields = ("sourceId", "lastAttemptAt", *counters, "scopedDetailUrls", "outsideWindow",
                  "datedSectionCount", "articleEligible", "status", "indexFetchSucceeded",
                  "discoveryComplete", "scanScope")
        totals = value.get("totals")
        return {"scope": "source-attempt-counts-not-deduplicated-url-or-event-counts",
                "totals": {key: totals.get(key) for key in counters} if isinstance(totals, dict) else None,
                "sources": [{key: row[key] for key in fields if key in row} for row in value.get("sources", [])],
                "nonArticleSources": [{key: row[key] for key in fields if key in row}
                                      for row in value.get("nonArticleSources", [])],
                "excludedSourceCount": len(value.get("excludedSourceIds", []))}

    rows = []
    for row in report["companies"]:
        current = row.get("currentRun")
        projected = {key: current.get(key) for key in current_fields} if isinstance(current, dict) else None
        if projected is not None:
            projected["sourceStageCounters"] = stage_projection(current.get("sourceStageCounters"))
        rows.append({**{key: row.get(key) for key in ("company", "companySlug", "trackSlug", "trackName")},
                     "currentRun": projected,
                     "snapshotRetainedCount": row["snapshotRetainedCount"],
                     "snapshotTitleMentionOnlyCount": row["snapshotTitleMentionOnlyCount"],
                     "displayedCount": row["displayedCount"],
                     "verification": {"currentRunBound": current is not None,
                                      "companyPageObserved": row["displayedCount"] is not None}})
    provenance = report["provenance"]
    return {"schemaVersion": 1, "kind": "prelisting-company-collection-summary",
            "snapshotGeneratedAt": provenance.get("articlesGeneratedAt"),
            "snapshotArticlesSha256": provenance.get("articlesSha256"),
            "batchObservedAt": provenance.get("ledgerObservedAt"),
            "displayObservedAt": provenance.get("displayObservedAt"),
            "evidence": {"scope": "current-run-ledger",
                         "currentRunKind": provenance.get("currentRunEvidenceKind", "unavailable"),
                         "publicationVerified": False, "deploymentVerified": False},
            "summary": {key: report["summary"].get(key) for key in (
                "companyCount", "snapshotArticleCount", "companiesWithRetainedArticles",
                "companiesWithCurrentRunRetention", "companiesWithVerifiedDisplayedArticles",
                "companyPagesVerified", "displayCoverageComplete", "currentRunLedgerBound")},
            "companies": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracking", type=Path, default=ROOT / "config/user_tracking.json")
    parser.add_argument("--registry", type=Path, default=ROOT / "config/company_registry.json")
    parser.add_argument("--articles", type=Path, default=ROOT / "public/data/articles.json")
    ledger_input = parser.add_mutually_exclusive_group()
    ledger_input.add_argument("--ledger", type=Path, help="An already committed, exact-snapshot bound ledger")
    ledger_input.add_argument("--raw-ledger", type=Path,
                              help="Current successful crawler ledger; reconcile in memory without publication claims")
    parser.add_argument("--display-receipt", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--public-output", type=Path,
                        help="Write only public aggregates to public/data/prelisting_collection_summary.json")
    parser.add_argument("--print-rows", action="store_true")
    args = parser.parse_args(argv)
    output = private_ledger_path(args.output) if args.output else None
    if args.public_output is not None and (
            args.public_output.is_symlink()
            or args.public_output.resolve() != ROOT / "public/data/prelisting_collection_summary.json"):
        raise ValueError("public-summary-output-path-out-of-scope")
    config_bytes, registry_bytes, snapshot_bytes = (
        p.read_bytes() for p in (args.tracking, args.registry, args.articles))
    ledger_bytes = args.ledger.read_bytes() if args.ledger else None
    raw_bytes = private_ledger_path(args.raw_ledger).read_bytes() if args.raw_ledger else None
    display_bytes = args.display_receipt.read_bytes() if args.display_receipt else None
    report = build_report(json.loads(config_bytes), json.loads(registry_bytes), snapshot_bytes,
        ledger=json.loads(ledger_bytes) if ledger_bytes is not None else None,
        raw_ledger=json.loads(raw_bytes) if raw_bytes is not None else None,
        display_receipt=json.loads(display_bytes) if display_bytes else None,
        config_sha256=digest(config_bytes), registry_sha256=digest(registry_bytes),
        ledger_sha256=digest(ledger_bytes or raw_bytes) if ledger_bytes or raw_bytes else None,
        display_receipt_sha256=digest(display_bytes) if display_bytes else None)
    if output:
        write_private_ledger(output, report)
    if args.public_output is not None:
        args.public_output.write_text(json.dumps(public_summary(report), ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    print(json.dumps(report if args.print_rows else {
        "kind": report["kind"], "provenance": report["provenance"], "summary": report["summary"],
        "reportWritten": output is not None, "publicSummaryWritten": args.public_output is not None},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
