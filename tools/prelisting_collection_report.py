#!/usr/bin/env python3
"""Reproduce 42 company rows from exact snapshots and optional bound evidence.

This command never crawls, publishes, changes configuration, or substitutes a
historical audit for a current run. Detailed output is private; stdout contains
only the summary unless --print-rows is explicitly selected.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .article_candidate_ledger import identity, private_ledger_path, reconcile_snapshot, write_private_ledger
from .finalize_candidate_ledger import _validate_and_reconcile
from .prelisting_quality_reason_counts import public_projection as project_quality_reasons, summarize_quality_reasons
from .prelisting_company_scope import ROOT, classified_company, companies_for, title_company_mentions

HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")
MATCH_METHODS = {"exact-alias-title-mention-v1", "adapter-declared-canonical-company-v1"}
RUNTIME_STAGE = "runtime-final-snapshot"
CANDIDATE_OUTCOMES = frozenset({
    "retained", "deduplicated", "not-retained-by-crawler",
    "removed-downstream-or-identity-changed",
})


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


DISPOSITION_SCOPE = "observed-crawl-accepted-identity-fates-not-quality-or-financing-adjudication"
DISPOSITION_COUNT_FIELDS = (
    "acceptedIdentityCount", "retainedIdentityCount", "retainedAsOriginalCompanyCount",
    "retainedElsewhereOrUnattributedCount", "deduplicatedIdentityCount",
    "deduplicatedToOriginalCompanyCount", "deduplicatedElsewhereOrUnattributedCount",
    "notRetainedByCrawlerCount", "removedDownstreamOrIdentityChangedCount",
)


def _candidate_disposition_counts(bound, companies, final_companies, accepted):
    """Use the exact same attributed identities as crawlAcceptedCount.

    This includes raw-discovery attribution, not just initial structured
    classification. Raw attribution does not establish final company coverage.
    Missing or contradictory observations remain unknown for that company.
    """
    if bound is None:
        return {}
    by_identity = defaultdict(list)
    for row in bound["candidates"]:
        if isinstance(row, dict) and row.get("origin") == "crawl-accepted":
            key = ledger_key(row)
            if key is not None:
                by_identity[key].append(row)
    result = {}
    for company in companies:
        name = company["company"]
        observations = []
        complete = True
        for key in accepted[name]:
            fates = set()
            for row in by_identity.get(key, ()):
                status = row.get("snapshotOutcome")
                representative = ledger_key(row.get("representative"))
                if (not isinstance(status, str) or status not in CANDIDATE_OUTCOMES
                        or ((key in final_companies) != (status == "retained"))
                        or (row.get("representative") is not None and representative is None)
                        or representative == key
                        or (status == "deduplicated" and representative not in final_companies)
                        or (status not in ("retained", "deduplicated")
                            and representative in final_companies)):
                    complete = False
                    break
                final_company = (final_companies[key] if status == "retained"
                                 else final_companies[representative] if status == "deduplicated"
                                 else None)
                # Keep representative identity in the private comparison so
                # contradictory duplicate rows cannot collapse to one fate.
                fates.add((status, final_company == name, representative))
            if not complete or len(fates) != 1:
                complete = False
                break
            status, same_company, _ = next(iter(fates))
            observations.append((status, same_company))
        if not complete:
            result[name] = None
            continue
        counts = Counter(observations)
        result[name] = {
            "scope": DISPOSITION_SCOPE,
            "acceptedIdentityCount": len(observations),
            "retainedIdentityCount": counts[("retained", True)] + counts[("retained", False)],
            "retainedAsOriginalCompanyCount": counts[("retained", True)],
            "retainedElsewhereOrUnattributedCount": counts[("retained", False)],
            "deduplicatedIdentityCount": counts[("deduplicated", True)] + counts[("deduplicated", False)],
            "deduplicatedToOriginalCompanyCount": counts[("deduplicated", True)],
            "deduplicatedElsewhereOrUnattributedCount": counts[("deduplicated", False)],
            "notRetainedByCrawlerCount": counts[("not-retained-by-crawler", False)],
            "removedDownstreamOrIdentityChangedCount": counts[("removed-downstream-or-identity-changed", False)],
        }
    return result


def _public_candidate_disposition(current):
    """Project only fixed, nonnegative integer counts with conserved totals."""
    value = current.get("candidateDisposition")
    if (not isinstance(value, dict)
            or set(value) != {"scope", *DISPOSITION_COUNT_FIELDS}
            or value.get("scope") != DISPOSITION_SCOPE
            or any(type(value[k]) is not int or value[k] < 0 for k in DISPOSITION_COUNT_FIELDS)
            or type(current.get("crawlAcceptedCount")) is not int
            or type(current.get("retainedCount")) is not int):
        return None
    if (value["acceptedIdentityCount"] != current["crawlAcceptedCount"]
            or value["retainedAsOriginalCompanyCount"] != current["retainedCount"]
            or value["retainedIdentityCount"] != (
                value["retainedAsOriginalCompanyCount"] + value["retainedElsewhereOrUnattributedCount"])
            or value["deduplicatedIdentityCount"] != (
                value["deduplicatedToOriginalCompanyCount"] + value["deduplicatedElsewhereOrUnattributedCount"])
            or value["acceptedIdentityCount"] != (
                value["retainedIdentityCount"] + value["deduplicatedIdentityCount"]
                + value["notRetainedByCrawlerCount"] + value["removedDownstreamOrIdentityChangedCount"])):
        return None
    return {"scope": DISPOSITION_SCOPE, **{k: value[k] for k in DISPOSITION_COUNT_FIELDS}}


REMOVAL_STAGE_SCOPE = "first-observed-crawler-stage-loss-not-rejection-cause"
REMOVAL_STAGES = (
    "source-quarantine", "wechat-link-policy", "source-window-preservation",
    "source-policy", "classification-repair", "classification-and-publication",
    "tracking-quality", "article-publication-gate", "canonical-url-dedup",
    "snapshot-url-dedup", "title-dedup", "event-dedup",
    "adaptive-source-retention", "capacity-retention", "unknown",
)


def _observed_removal_stage(row):
    """Require a recorded positive-input/zero-output transition.

    A stage is an observation, not an inferred reason. Nested stage logs can
    record the same removal again. An identity that subsequently reappeared
    cannot establish a terminal stage from this first-loss receipt.
    """
    if (row.get("finalStatus") not in ("not-retained", "deduplicated-representative-not-retained")
            or row.get("snapshotOutcome") != "not-retained-by-crawler"
            or not isinstance(row.get("stages"), list)):
        return "unknown"
    first = None
    for stage in row["stages"]:
        if not isinstance(stage, dict):
            return "unknown"
        before, after = stage.get("inputOccurrences"), stage.get("outputOccurrences")
        name = stage.get("stage")
        if (type(before) is not int or before < 0 or type(after) is not int or after < 0
                or not isinstance(name, str)):
            return "unknown"
        if first is not None and after > 0:
            return "unknown"
        if first is None and before > 0 and after == 0:
            first = name
    if first not in REMOVAL_STAGES[:-1] or first != row.get("removedAt"):
        return "unknown"
    return first


def _innovation_route_counts(snapshot, bound):
    """Log only counts from this run's reconciled ledger and four search receipts.

    Source metrics use URL/title fingerprints, not exact ledger identities.
    Only an entirely dropped batch identifies the dropped subset unambiguously.
    Never assign a mixed batch's losses from its aggregate counts alone.
    """
    from .prelisting_quality_reason_counts import FIELDS, _reason_bucket
    from .tracking_taxonomy import expected_source_ids

    ids = expected_source_ids("innovation-capital")
    statuses = [s for s in snapshot.get("sourceStatus") or []
                if isinstance(s, dict) and s.get("id") in ids]
    start = timestamp(bound.get("observedAt"))
    audit = snapshot.get("refreshAudit") or {}
    end = max(filter(None, (timestamp(snapshot.get("generatedAt")),
                            timestamp(audit.get("completedAt")))), default=None)
    attempts = {timestamp(s.get("lastAttemptAt")) for s in statuses}
    # Frequent refresh may omit per-source clocks. The runtime-bound ledger
    # remains usable independently; never date a source from the global clock.
    receipts = {}
    if (len(statuses) == len(ids) and {s["id"] for s in statuses} == set(ids)
            and len(attempts) == 1 and None not in attempts and start and end
            and start <= next(iter(attempts)) <= end):
        fields = ("candidateCount", "publishedCount", "duplicateCount", "withheldCount", "droppedCount")
        for status in statuses:
            if (all(type(status.get(k)) is int and status[k] >= 0 for k in fields)
                    and status["candidateCount"] == sum(status[k] for k in fields[1:])
                    and status.get("candidateMetricEstimated", False) is False):
                receipts[status["id"]] = {k: status[k] for k in fields}

    incoming, occurrences, accepted = defaultdict(dict), Counter(), Counter()
    for row in bound["candidates"]:
        route = row.get("sourceId")
        if route in ids:
            key = ledger_key(row)
            occurrences[key] += 1  # Includes baseline collisions.
            if row["origin"] == "crawl-accepted":
                incoming[route][key] = row
                accepted[route] += 1

    if not receipts and not incoming:
        return None
    result = {}
    for route in ids:
        receipt = receipts.get(route)
        rows = incoming[route]
        if not rows and receipt is None:
            result[route] = None
            continue
        outcomes = Counter(unknown=0)
        quality = dict.fromkeys(FIELDS, 0)
        for key, row in rows.items():
            fate = "unknown"
            if key and occurrences[key] == 1:
                if row.get("snapshotOutcome") in (
                        "retained", "deduplicated", "removed-downstream-or-identity-changed"):
                    fate = row["snapshotOutcome"]
                else:
                    fate = _observed_removal_stage(row)
            outcomes[fate] += 1
            if fate == "tracking-quality":
                quality[_reason_bucket(row)] += 1

        unmatched = None
        if receipt is not None:
            unmatched = receipt["droppedCount"]
            if unmatched == receipt["candidateCount"] == len(rows) == accepted[route]:
                unmatched = outcomes["unknown"] + outcomes["retained"]
        result[route] = {
            "sourceReceipt": receipt,
            "unmatchedDroppedCount": unmatched,
            "ledgerAcceptedCount": accepted[route],
            "ledgerIdentityCount": len(rows),
            "identityFirstLossOrOutcome": dict(outcomes),
            "trackingQualityReasons": quality,
        }
    return result


def _crawler_removal_stage_counts(bound, accepted, dispositions):
    if bound is None:
        return {}
    by_identity = defaultdict(list)
    for row in bound["candidates"]:
        if isinstance(row, dict) and row.get("origin") == "crawl-accepted":
            key = ledger_key(row)
            if key is not None:
                by_identity[key].append(row)
    result = {}
    for name, disposition in dispositions.items():
        if disposition is None:
            result[name] = None
            continue
        counts = dict.fromkeys(REMOVAL_STAGES, 0)
        for key in accepted[name]:
            rows = by_identity[key]
            if not rows or not all(row.get("snapshotOutcome") == "not-retained-by-crawler" for row in rows):
                continue
            observed = {_observed_removal_stage(row) for row in rows}
            stage = next(iter(observed)) if len(observed) == 1 else "unknown"
            counts[stage] += 1
        result[name] = ({"scope": REMOVAL_STAGE_SCOPE, "counts": counts}
                        if sum(counts.values()) == disposition["notRetainedByCrawlerCount"] else None)
    return result


def _public_crawler_removal_stages(current, disposition):
    value = current.get("crawlerRemovalStages")
    if (disposition is None or not isinstance(value, dict)
            or set(value) != {"scope", "counts"} or value.get("scope") != REMOVAL_STAGE_SCOPE):
        return None
    counts = value["counts"]
    if (not isinstance(counts, dict) or set(counts) != set(REMOVAL_STAGES)
            or any(type(counts[k]) is not int or counts[k] < 0 for k in REMOVAL_STAGES)
            or sum(counts.values()) != disposition["notRetainedByCrawlerCount"]):
        return None
    return {"scope": REMOVAL_STAGE_SCOPE, "counts": {k: counts[k] for k in REMOVAL_STAGES}}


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
        if row.get("scanScope") in {"first-index-page-bounded", "exact-reviewed-document"}:
            observed["scanScope"] = row["scanScope"]
        if row.get("scanScope") == "exact-reviewed-document":
            document = row.get("documentFetch")
            observed["documentFetchSucceeded"] = (document.get("status") == "ok"
                if isinstance(document, dict) else None)
        for field in ("scopedDetailUrls", "outsideWindow", "datedSectionCount",
                      "indexDateMissing", "detailDateRecoveredFromUndatedIndex",
                      "detailOutsideWindowCount"):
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


def _embedded_direct_source_stages(snapshot, companies, specs):
    """Public, snapshot-local source attempts; never a substitute for a bound ledger.

    Require all approved direct sources and their exact identities, counters and
    recent timestamps. An incomplete or stale snapshot reports unknown, not a
    fabricated zero or a historical success.
    """
    if not isinstance(specs, list) or not 1 <= len(specs) <= 42:
        return None
    generated = timestamp(snapshot.get("generatedAt"))
    source_rows = snapshot.get("sourceStatus")
    if generated is None or not isinstance(source_rows, list):
        return None
    # A successful full refresh can finalize sourceStatus after the article
    # payload clock. Use only a verified completed refresh clock from these
    # same snapshot bytes, never the wall clock or a prior audit's stale date.
    audit = snapshot.get("refreshAudit")
    completed = (timestamp(audit.get("completedAt"))
                 if isinstance(audit, dict) and audit.get("pipelineCompleted") is True
                 else None)
    if completed is not None and completed - generated > timedelta(hours=2):
        return None
    stage_clock = max((t for t in (generated, completed) if t is not None))
    names = {company["company"] for company in companies}
    expected = {}
    for spec in specs:
        if not isinstance(spec, dict):
            return None
        kind, company, family = (spec.get(k) for k in ("kind", "company", "family"))
        if (not isinstance(kind, str) or not re.fullmatch(r"[a-z][a-z0-9]*", kind)
                or not isinstance(company, str) or company not in names
                or family not in {"legacy", "expanded", "cohort3", "cohort4",
                                  "cohort5", "observation", "changelog", "reviewed-document"}):
            return None
        source_id = "prelisting-direct-" + kind
        if source_id in expected:
            return None
        expected[source_id] = (company, family)
    matched = {}
    for status in source_rows:
        if not isinstance(status, dict) or status.get("id") not in expected:
            continue
        source_id = status["id"]
        company, family = expected[source_id]
        observed = timestamp(status.get("lastAttemptAt"))
        counts = ("discovered", "detailAttempted", "detailFetchSucceeded",
                  "detailParsedAccepted", "accepted")
        if (source_id in matched or status.get("company") != company
                or status.get("adapter") != "prelisting-direct-v1"
                or observed is None
                or not timedelta(0) <= stage_clock - observed <= timedelta(hours=1)
                or status.get("status") not in {"ok", "empty", "partial", "error", "skipped"}
                or any(type(status.get(key)) is not int or status[key] < 0 for key in counts)
                or not status["detailParsedAccepted"] <= status["detailFetchSucceeded"]
                   <= status["detailAttempted"]
                or status["accepted"] > status["detailParsedAccepted"]):
            return None
        fetch = status.get("indexFetch")
        index_ok = (isinstance(fetch, dict) and fetch.get("status") == "ok"
                    and fetch.get("http") == "200" and fetch.get("curlExit") == 0)
        document = status.get("documentFetch")
        document_ok = (family == "reviewed-document" and isinstance(document, dict)
                       and document.get("status") == "ok" and document.get("http") == "200"
                       and document.get("curlExit") == 0 and status.get("robotsAllowed") is True)
        index = status.get("indexSummary")
        rejected = status.get("rejectedByReason")
        outside_by_index = (isinstance(index, dict)
            and type(index.get("scopedDetailUrls")) is int
            and index["scopedDetailUrls"] > 0
            and index.get("indexOutsideWindow") == index["scopedDetailUrls"]
            and index.get("eligibleForDetail") == 0 and status["detailAttempted"] == 0)
        outside_by_detail = (isinstance(rejected, dict)
            and status["detailAttempted"] > 0
            and status["detailFetchSucceeded"] == status["detailAttempted"]
            and rejected.get("detail_date_outside_window") == status["detailAttempted"]
            and sum(v for v in rejected.values() if type(v) is int and v >= 0)
                == status["detailAttempted"])
        historical_only = bool(index_ok and status["status"] == "empty"
                               and status["accepted"] == 0
                               and (outside_by_index or outside_by_detail))
        matched[source_id] = {
            "company": company, "sourceId": source_id, "lastAttemptAt": status["lastAttemptAt"],
            "status": status["status"], "indexFetchSucceeded": index_ok and family != "reviewed-document",
            "articleEligible": family != "changelog",
            **({"scanScope": "exact-reviewed-document", "documentFetchSucceeded": document_ok}
               if family == "reviewed-document" else {}),
            "detailAttempted": status["detailAttempted"],
            "detailFetchSucceeded": status["detailFetchSucceeded"],
            "detailParsedAccepted": status["detailParsedAccepted"],
            "accepted": status["accepted"], "historicalOnlyEvidence": historical_only,
        }
    if set(matched) != set(expected):
        return None
    rows = [matched[key] for key in sorted(expected)]
    return {
        "scope": "snapshot-embedded-source-attempts-not-current-run-ledger-or-financing-events",
        "snapshotGeneratedAt": snapshot["generatedAt"],
        "stageEvidenceClock": stage_clock.isoformat(),
        "sourceCount": len(rows),
        "indexFetchSuccessCount": sum(row["indexFetchSucceeded"] for row in rows),
        "indexSourceCount": sum(row.get("scanScope") != "exact-reviewed-document" for row in rows),
        "reviewedDocumentSourceCount": sum(row.get("scanScope") == "exact-reviewed-document" for row in rows),
        "reviewedDocumentFetchSuccessCount": sum(row.get("documentFetchSucceeded") is True for row in rows),
        "articleProducingSourceCount": sum(row["articleEligible"] and row["accepted"] > 0
                                           for row in rows),
        "historicalOnlySourceCount": sum(row["historicalOnlyEvidence"] for row in rows),
        "detailAttemptedCount": sum(row["detailAttempted"] for row in rows),
        "detailFetchSucceededCount": sum(row["detailFetchSucceeded"] for row in rows),
        "detailParsedAcceptedCount": sum(row["detailParsedAccepted"] for row in rows),
        "sources": rows,
    }


def read_direct_source_specs(root=None):
    """Load reviewed route identities for both frequent and full refreshes.

    An unavailable or invalid registry leaves the public stage projection
    unknown; it never authorizes a wider source set.
    """
    path = (Path(root) if root is not None else ROOT) / "config/prelisting_direct_sources.json"
    if not path.is_file() or path.is_symlink():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return (data.get("sources") if isinstance(data, dict)
            and data.get("schemaVersion") == 1
            and data.get("scope") == "owner-requested-42-company-tracking"
            else None)


def build_report(config: dict, registry: dict, snapshot_bytes: bytes, *, ledger=None,
                 raw_ledger=None,
                 display_receipt=None, config_sha256=None, registry_sha256=None,
                 ledger_sha256=None, display_receipt_sha256=None,
                 direct_source_specs=None) -> dict:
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
    if raw_ledger is not None and bound is not None:
        # Keep the diagnostic out of both report schemas and the release gate.
        try:
            routes = _innovation_route_counts(snapshot, bound)
        except Exception:
            routes = None
        print(json.dumps({"innovationRouteAudit": routes}), file=sys.stderr)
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
    embedded_stages = _embedded_direct_source_stages(snapshot, companies, direct_source_specs)
    final_companies = {key: classified_company(article, companies)
                       for article, key in zip(articles, keys)}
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
    candidate_fates = _candidate_disposition_counts(bound, companies, final_companies, accepted)
    removal_stages = _crawler_removal_stage_counts(bound, accepted, candidate_fates)
    quality_reasons = summarize_quality_reasons(
        bound, accepted, candidate_fates, removal_stages,
        ledger_key=ledger_key, first_removal_stage=_observed_removal_stage)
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
            "candidateDisposition": (candidate_fates.get(name)
                if (len(accepted[name]) ==
                    (candidate_fates.get(name) or {}).get("acceptedIdentityCount")
                    and len(accepted[name] & set(kept)) ==
                    (candidate_fates.get(name) or {}).get("retainedAsOriginalCompanyCount"))
                else None),
            "crawlerRemovalStages": removal_stages.get(name),
            "trackingQualityReasonCounts": quality_reasons.get(name),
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
        "embeddedDirectSourceStages": embedded_stages,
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
                  "discoveryComplete", "scanScope", "documentFetchSucceeded")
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
            projected["candidateDisposition"] = _public_candidate_disposition(current)
            projected["crawlerRemovalStages"] = _public_crawler_removal_stages(
                current, projected["candidateDisposition"])
            projected["trackingQualityReasonCounts"] = project_quality_reasons(
                current.get("trackingQualityReasonCounts"),
                projected["candidateDisposition"], projected["crawlerRemovalStages"])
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
            "embeddedDirectSourceStages": report.get("embeddedDirectSourceStages"),
            "summary": {key: report["summary"].get(key) for key in (
                "companyCount", "snapshotArticleCount", "companiesWithRetainedArticles",
                "companiesWithCurrentRunRetention", "companiesWithVerifiedDisplayedArticles",
                "companyPagesVerified", "displayCoverageComplete", "currentRunLedgerBound")},
            "companies": rows}


def merge_display_summary(existing: dict, report: dict, receipt: dict, *, expected_commit: str):
    """Apply a fresh page observation without reconstructing current-run evidence.

    Only the observer uses this mode. Normal refreshes still reset evidence
    they cannot reproduce; a different snapshot can never inherit these counts.
    Receipt clocks and deployment IDs are bindings, not reasons to republish.
    """
    fresh = public_summary(report)
    provenance = report["provenance"]
    observed = timestamp(receipt.get("observedAt")) if isinstance(receipt, dict) else None
    generated = timestamp(fresh.get("snapshotGeneratedAt"))
    before = receipt.get("deploymentBefore") if isinstance(receipt, dict) else None
    after = receipt.get("deploymentAfter") if isinstance(receipt, dict) else None
    if (not isinstance(expected_commit, str) or HEX40.fullmatch(expected_commit) is None
            or not isinstance(receipt, dict)
            or receipt.get("expectedSourceSha") != expected_commit
            or receipt.get("expectedArticlesSha256") != fresh["snapshotArticlesSha256"]
            or _display_rows(receipt, fresh["snapshotArticlesSha256"])[1] is not None
            or receipt.get("errors") != []
            or any(not isinstance(provenance.get(key), str)
                   or HEX64.fullmatch(provenance[key]) is None
                   or receipt.get(key) != provenance[key]
                   for key in ("configSha256", "registrySha256"))
            or observed is None or generated is None or observed < generated
            or observed > datetime.now(UTC) + timedelta(minutes=5)
            or not isinstance(before, dict) or before != after
            or before.get("sourceSha") != expected_commit
            or before.get("runId") != receipt.get("deploymentRunId")
            or not isinstance(before.get("runId"), str)
            or re.fullmatch(r"gha:[1-9][0-9]*:[1-9][0-9]*:pages-deploy", before["runId"]) is None
            or not isinstance(before.get("sha256"), str) or HEX64.fullmatch(before["sha256"]) is None
            or timestamp(before.get("generatedAt")) is None
            or timestamp(before["generatedAt"]) > observed):
        raise ValueError("display-update-receipt-not-bound-to-current-inputs")

    identity_fields = ("company", "companySlug", "trackSlug")
    scope_fields = (*identity_fields, "trackName", "snapshotRetainedCount", "snapshotTitleMentionOnlyCount")
    receipt_rows = receipt["perCompany"]
    # The verifier emits exactly one row per configured company, in scope order.
    # Its aggregate success flag cannot authorize a different company's route.
    if (len(receipt_rows) != len(fresh["companies"])
            or any(not isinstance(page, dict)
                   or any(page.get(key) != row[key] for key in identity_fields)
                   or page.get("pageKind") != ("company-profile" if row["companySlug"] else "watchlist-track")
                   or page.get("pageUrl") != "https://vciq.github.io/" + (
                       "companies/" + row["companySlug"] if row["companySlug"]
                       else "technology/" + row["trackSlug"]) + "/"
                   or page.get("linkEvidenceScope") != "static-anchors-excluding-explicitly-hidden-content"
                   or timestamp(page.get("fetchedAt")) is None
                   or not timestamp(before["generatedAt"]) <= timestamp(page["fetchedAt"]) <= observed
                   for page, row in zip(receipt_rows, fresh["companies"]))):
        raise ValueError("display-update-receipt-company-scope-mismatch")
    if (not isinstance(existing, dict)
            or any(existing.get(key) != fresh[key] for key in (
                "schemaVersion", "kind", "snapshotGeneratedAt", "snapshotArticlesSha256"))
            or not isinstance(existing.get("summary"), dict)
            or any(existing["summary"].get(key) != fresh["summary"][key] for key in (
                "companyCount", "snapshotArticleCount", "companiesWithRetainedArticles"))
            or not isinstance(existing.get("companies"), list)
            or len(existing["companies"]) != len(fresh["companies"])
            or any(not isinstance(old, dict) or not isinstance(old.get("verification"), dict)
                   or any(old.get(key) != new[key] for key in scope_fields)
                   for old, new in zip(existing["companies"], fresh["companies"]))):
        raise ValueError("display-update-existing-summary-is-not-current")
    if (receipt.get("passed") is not True
            or receipt.get("companyPagesObserved") != len(fresh["companies"])
            or fresh["summary"]["displayCoverageComplete"] is not True):
        # Do not publish transient timeout/recovery oscillations. A partial
        # private report remains useful, but the public observation stays at
        # its previous exact-snapshot counts and original observation clock.
        raise ValueError("display-update-company-page-coverage-incomplete")

    updated = copy.deepcopy(existing)
    for old, new in zip(updated["companies"], fresh["companies"]):
        old["displayedCount"] = new["displayedCount"]
        old["verification"]["companyPageObserved"] = new["verification"]["companyPageObserved"]
    for key in ("companiesWithVerifiedDisplayedArticles", "companyPagesVerified", "displayCoverageComplete"):
        updated["summary"][key] = fresh["summary"][key]
    if updated == existing:
        return existing, False
    previous_observed = timestamp(existing.get("displayObservedAt"))
    if previous_observed is not None and observed <= previous_observed:
        raise ValueError("display-update-observation-is-not-newer")
    updated["displayObservedAt"] = receipt["observedAt"]
    return updated, True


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
    parser.add_argument("--update-display-only", action="store_true",
                        help="Merge verified display fields into the same-snapshot public summary")
    parser.add_argument("--expected-commit", help="Pages run headSha required for --update-display-only")
    parser.add_argument("--print-rows", action="store_true")
    args = parser.parse_args(argv)
    if args.update_display_only and (not args.public_output or not args.display_receipt
            or not args.expected_commit or args.ledger or args.raw_ledger):
        parser.error("--update-display-only requires --public-output, --display-receipt and --expected-commit, without a ledger")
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
        display_receipt_sha256=digest(display_bytes) if display_bytes else None,
        direct_source_specs=read_direct_source_specs())
    if output:
        write_private_ledger(output, report)
    public_written = False
    if args.public_output is not None:
        public, public_written = public_summary(report), True
        if args.update_display_only:
            public, public_written = merge_display_summary(
                json.loads(args.public_output.read_bytes()), report, json.loads(display_bytes),
                expected_commit=args.expected_commit)
        if public_written:
            args.public_output.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(report if args.print_rows else {
        "kind": report["kind"], "provenance": report["provenance"], "summary": report["summary"],
        "reportWritten": output is not None, "publicSummaryWritten": public_written},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
