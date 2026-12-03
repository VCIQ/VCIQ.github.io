#!/usr/bin/env python3
"""Capture public feed candidates once and compare both retention algorithms.

The current checked-out snapshot and configuration are the shared baseline.
No tracked data is written. Candidate contents remain in memory; only hashed
ledger identities and aggregate comparison results are stored locally.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
import time
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

try:
    from . import crawl_articles as crawler
    from . import crawl_with_innovation_listing_watchlist as entry
    from . import article_candidate_ledger, migrate_article_entities
    from . import enrich_tracking_snapshot, snapshot_retention
except ImportError:
    import crawl_articles as crawler
    import crawl_with_innovation_listing_watchlist as entry
    import article_candidate_ledger
    import migrate_article_entities
    import enrich_tracking_snapshot
    import snapshot_retention


def baseline_loss_diagnostics(existing, final_articles, ledger):
    """Account for missing baseline URLs using exact ledger identities.

    A missing URL is not necessarily lost information: a deduplication
    representative may have survived. Do not infer that relationship
    when the ledger lacks an exact surviving representative.
    """
    canonical = snapshot_retention.canonical_article_url
    final_urls = {canonical(row) for row in final_articles}
    final_identities = {article_candidate_ledger.identity(row) for row in final_articles}
    by_identity = {}
    for row in ledger.rows:
        if row.get("origin") == "baseline":
            key = (row["articleId"], row["sourceId"], row["urlSha256"])
            by_identity.setdefault(key, []).append(row)
    missing = {}
    for article in existing:
        url = canonical(article)
        if url in final_urls:
            continue
        key = article_candidate_ledger.identity(article)
        evidence = missing.setdefault(url, [])
        for row in by_identity.get(key, []):
            rep = row.get("representative") or {}
            target = (rep.get("articleId"), rep.get("sourceId"), rep.get("urlSha256"))
            evidence.append(("representative-retained" if target in final_identities
                             else row.get("removedAt", "unresolved")))
        if not by_identity.get(key):
            evidence.append("no-baseline-ledger-identity")
    counts = Counter()
    for reasons in missing.values():
        distinct = set(reasons)
        counts[next(iter(distinct)) if len(distinct) == 1 else "mixed-evidence"] += 1
    return {"missingBaselineUrls": len(missing), "reasonCounts": dict(counts)}


def compare_batch(payload, incoming, statuses, observed_at, ledger):
    """Both paths receive identical deep copies of the frozen accepted batch."""
    existing = crawler.prepare_existing_articles(
        payload["articles"], payload.get("generatedAt")
    )
    observed = crawler.apply_incoming_observations(existing, incoming, observed_at)
    def batch_digest():
        return hashlib.sha256(json.dumps(
            [existing, observed, statuses], sort_keys=True, ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
    frozen_digest = batch_digest()
    timings = {}

    def measured(stage, operation):
        started = time.perf_counter()
        value = operation()
        timings[stage] = round(time.perf_counter() - started, 3)
        print(f"shadow-stage={stage} seconds={timings[stage]:.3f}",
              file=sys.stderr, flush=True)
        return value

    tracking = json.loads(migrate_article_entities.TRACKING_PATH.read_text())
    route_slugs = migrate_article_entities.load_company_route_slugs()
    quality_settings = crawler.load_config().get("qualityGate", {})

    def run_path(rolling):
        mode = "rolling" if rolling else "legacy"
        old, new, status = copy.deepcopy((existing, observed, statuses))
        if rolling:
            rows, _ = measured(mode + ".process", lambda: crawler.process_refresh_candidates(
                old, new, status, observed_at, ledger=ledger))
        else:
            rows = measured(mode + ".replace", lambda: crawler.replace_source_batches(old, new, status))
            rows = measured(mode + ".classification", lambda: crawler.repair_media_company_attribution(rows))
        source_status = crawler.merge_source_status(payload["sourceStatus"], status)
        candidate = {
            **copy.deepcopy(payload), "articles": rows, "articleCount": len(rows),
            "sourceStatus": source_status,
        }
        crawler_quality = measured(mode + ".crawler-quality",
                                   lambda: crawler.evaluate_quality(rows, source_status, quality_settings))
        migrated, migration = measured(mode + ".migration", lambda: migrate_article_entities.migrate(
            candidate, tracking, company_route_slugs=route_slugs, remove_invalid_dates=True))
        enriched = measured(mode + ".track-enrichment",
                            lambda: enrich_tracking_snapshot.enrich(migrated, tracking))
        final, _ = measured(mode + ".retention", lambda: snapshot_retention.apply_retention(enriched))
        quality = measured(mode + ".final-quality", lambda: crawler.evaluate_quality(
            final["articles"], final["sourceStatus"], quality_settings))
        summary = {
            "crawlerRows": len(rows),
            "crawlerQualityPassed": crawler_quality["passed"],
            "crawlerFailedChecks": [key for key, check in crawler_quality["checks"].items()
                                    if not check["passed"]],
            "finalRows": len(final["articles"]),
            "finalQualityPassed": quality["passed"],
            "finalFailedChecks": [key for key, check in quality["checks"].items()
                                  if not check["passed"]],
            "retentionErrors": snapshot_retention.validate_retention(final),
            "uniqueArticleIds": len({row["id"] for row in final["articles"]}) == len(final["articles"]),
            "migration": migration,
        }
        return rows, final, summary

    legacy_rows, legacy_final, legacy_summary = run_path(False)
    rolling_rows, rolling_final, rolling_summary = run_path(True)
    if batch_digest() != frozen_digest:
        raise RuntimeError("shared comparison input changed")
    key = snapshot_retention.canonical_article_url
    baseline_urls = {key(row) for row in existing}
    observed_urls = {key(row) for row in observed}
    legacy_urls = {key(row) for row in legacy_final["articles"]}
    rolling_urls = {key(row) for row in rolling_final["articles"]}
    for summary, urls in [(legacy_summary, legacy_urls), (rolling_summary, rolling_urls)]:
        summary.update({
            "baselineUrlsRetained": len(baseline_urls & urls),
            "baselineUrlsMissing": len(baseline_urls - urls),
            "newObservedUrlsRetained": len((observed_urls - baseline_urls) & urls),
            "observedUrlsRepresented": len(observed_urls & urls),
        })
    measured("ledger-finish", lambda: ledger.finish(rolling_rows, "live-shadow-not-published"))
    rolling_summary["baselineLossDiagnostics"] = baseline_loss_diagnostics(
        existing, rolling_final["articles"], ledger
    )
    return {
        "inputSha256": frozen_digest,
        "comparisonStageSeconds": timings,
        "baselineRows": len(existing), "acceptedOccurrences": len(observed),
        "acceptedUniqueUrls": len(observed_urls),
        "newObservedUniqueUrls": len(observed_urls - baseline_urls),
        "legacy": legacy_summary, "rolling": rolling_summary,
        "rollingOnlyUrls": len(rolling_urls - legacy_urls),
        "legacyOnlyUrls": len(legacy_urls - rolling_urls),
        "rollingOnlyBaselineUrls": len((rolling_urls - legacy_urls) & baseline_urls),
        "legacyOnlyBaselineUrls": len((legacy_urls - rolling_urls) & baseline_urls),
    }, rolling_final


def plan_feed_sources(config, source_ids=(), *, shard_size=None, shard_index=None,
                      position_range=None):
    """Freeze a deterministic inventory, reject ambiguous identities before fetching."""
    grouped = {}
    group_counts = {}
    for group in ("feeds", "publicDiscovery"):
        enabled = [s for s in config.get(group, []) if s.get("enabled", True)]
        group_counts[group] = len(enabled)
        for spec in enabled:
            source_id = spec.get("id")
            if not isinstance(source_id, str) or not source_id:
                raise ValueError("enabled source lacks a stable ID")
            if source_id in grouped and grouped[source_id] != spec:
                raise ValueError("conflicting enabled source ID: " + source_id)
            grouped.setdefault(source_id, spec)
    wanted = set(source_ids)
    if wanted - grouped.keys():
        raise ValueError("requested source is missing or disabled")
    ordered = [grouped[k] for k in sorted(grouped) if not wanted or k in wanted]
    if (shard_size is None) != (shard_index is None):
        raise ValueError("shard size and index must be supplied together")
    if shard_size is not None and (source_ids or shard_size < 1 or shard_index < 0):
        raise ValueError("invalid shard selection")
    if position_range is not None:
        if source_ids or shard_size is not None:
            raise ValueError("position range cannot be combined with source IDs or shards")
        start, stop = position_range
        if (type(start) is not int or type(stop) is not int
                or not 0 <= start < stop <= len(ordered)):
            raise ValueError("invalid position range")
    if not ordered:
        raise ValueError("no enabled feed sources")
    # Include complete source specs in the fingerprint but never print their
    # URLs, keywords or any other raw configuration values.
    digest = hashlib.sha256(json.dumps(ordered, sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":")).encode()).hexdigest()
    shard_count = (len(ordered) + shard_size - 1) // shard_size if shard_size else 1
    if shard_index is not None and shard_index >= shard_count:
        raise ValueError("shard index out of range")
    selected = ordered if shard_size is None else ordered[shard_index*shard_size:(shard_index+1)*shard_size]
    if position_range is not None:
        selected = ordered[start:stop]
    summary = {
        "planSha256": digest, "configuredFeedEntries": sum(group_counts.values()),
        "groupCounts": group_counts, "uniqueEnabledFeedSources": len(grouped),
        "identicalDuplicateEntries": sum(group_counts.values()) - len(grouped),
        "plannedSources": len(ordered), "selectedSources": len(selected),
        "shardCount": shard_count, "shardIndex": shard_index,
        "shardSize": shard_size,
        "positionRange": list(position_range) if position_range is not None else None,
        "selectedSourceIds": [s["id"] for s in selected],
        "selectedAdapters": dict(Counter(s.get("adapter") or s.get("type") or "default" for s in selected)),
        "excludedFromFeedPlan": {"xProfiles": sum(s.get("enabled", True) for s in config.get("xProfiles", [])),
                                 "papers": sum(s.get("enabled", True) for s in config.get("papers", [])),
                                 "companyAndSEC": "separate groups, not included"},
    }
    return selected, summary


def source_status_coverage(specs, statuses):
    selected = {s["id"] for s in specs}
    observed = Counter(s.get("id") for s in statuses)
    return {
        "missingStatusIds": sorted(selected - observed.keys()),
        "unexpectedStatusIds": sorted(str(k) for k in observed.keys() - selected),
        "duplicateStatusIds": sorted(str(k) for k, n in observed.items() if n != 1),
        "allSelectedStatusRowsPresent": set(observed) == selected and all(n == 1 for n in observed.values()),
    }


def cross_source_host_rejections(specs, statuses, ledger):
    """Identify identical fully rejected Bing result sets without exposing URLs."""
    from collections import defaultdict
    by_source = defaultdict(list)
    for row in ledger.raw_candidates:
        by_source[row["sourceId"]].append(row)
    status_rows = {row["id"]: row for row in statuses}
    groups = defaultdict(list)
    for spec in specs:
        sid = spec["id"]
        url = urlsplit(spec.get("url", ""))
        allowed = tuple(sorted(set(spec.get("allowedHosts") or [])))
        rows = by_source[sid]
        status = status_rows.get(sid, {})
        if (url.hostname != "www.bing.com" or url.path != "/search"
                or not allowed or status.get("status") != "empty"
                or len(rows) < 3 or status.get("rssRawEntries") != len(rows)
                or any(row.get("parser") != "rss-atom"
                       or row.get("parserDecision") != "host-not-allowed"
                       for row in rows)):
            continue
        # Exact multiset, including duplicate URL occurrences. Matching
        # domain counts or title similarity alone is not sufficient.
        key = tuple(sorted(row["urlSha256"] for row in rows))
        groups[key].append((sid, allowed))
    result = []
    for key, members in groups.items():
        if len({allowed for _, allowed in members}) < 2:
            continue
        result.append({
            "rawUrlMultisetSha256": hashlib.sha256(
                json.dumps(key, separators=(",", ":")).encode()).hexdigest(),
            "rawOccurrencesPerSource": len(key),
            "sourceIds": sorted(sid for sid, _ in members),
            "distinctAllowlistCount": len({allowed for _, allowed in members}),
        })
    return sorted(result, key=lambda row: row["sourceIds"])


def source_diagnostics(specs, statuses, ledger, audit=None):
    """Distinguish transport/empty/parser/retention outcomes per source.

    An absent raw receipt is unknown, not proof of an empty feed. Counts
    describe this capture only, never the total publisher-side inventory.
    """
    raw_by_source = {}
    for row in ledger.raw_candidates:
        raw_by_source.setdefault(row["sourceId"], Counter())[row["parserDecision"]] += 1
    adapters_by_source = {}
    for row in ledger.adapter_decisions:
        adapters_by_source.setdefault(row["sourceId"], {}).setdefault(
            row["stage"], Counter())[row["decision"]] += 1
    status_by_source = {}
    for row in statuses:
        status_by_source.setdefault(row["id"], []).append(row)
    outcomes = {}
    removed = {}
    for row in (audit or {}).get("candidates", []):
        if row.get("origin") != "crawl-accepted":
            continue
        sid = row["sourceId"]
        outcomes.setdefault(sid, Counter())[row.get("snapshotOutcome", "unknown")] += 1
        if row.get("removedAt"):
            removed.setdefault(sid, Counter())[row["removedAt"]] += 1
    result = []
    for spec in specs:
        sid = spec["id"]
        entries = status_by_source.get(sid, [])
        decisions = dict(raw_by_source.get(sid, {}))
        adapter_decisions = {stage: dict(counts) for stage, counts in
                             adapters_by_source.get(sid, {}).items()}
        status = entries[0] if len(entries) == 1 else {}
        accepted = status.get("accepted")
        raw = status.get("rssRawEntries")
        if len(entries) != 1:
            diagnosis = "missing-or-duplicate-status"
        elif status.get("status") == "error":
            diagnosis = "source-error"
        elif status.get("status") not in {"ok", "empty", "partial"}:
            diagnosis = "source-status-not-healthy"
        elif accepted:
            diagnosis = "accepted-candidates"
        elif decisions:
            diagnosis = "raw-candidates-no-accepted-output"
        elif raw == 0:
            diagnosis = "reported-zero-rss-entries"
        elif raw is not None and raw > 0:
            diagnosis = "positive-rss-count-no-parser-receipts"
        else:
            diagnosis = "empty-output-raw-volume-unknown"
        result.append({
            "id": sid, "status": status.get("status"), "diagnosis": diagnosis,
            "accepted": accepted, "reportedRssEntries": raw,
            "rawReceiptCount": sum(decisions.values()),
            "rawDecisions": decisions,
            "adapterDecisionCounts": adapter_decisions,
            "adapter": status.get("adapter"),
            "reportedTransportRequests": status.get("transportRequests"),
            "reportedCandidateArticles": status.get("candidateArticles"),
            "reportedRejectedOutsideRegistry": status.get("rejectedOutsideRegistry"),
            "reportedFailed": status.get("failed"),
            "strategies": list(status.get("strategies") or []),
            "shadowIsolationFailure": status.get("shadowIsolationFailure"),
            "shadowSourceDeadlineSeconds": status.get("shadowSourceDeadlineSeconds"),
            "shadowSourceElapsedSeconds": status.get("shadowSourceElapsedSeconds"),
            "snapshotOutcomes": dict(outcomes[sid]) if sid in outcomes else None,
            "removedAtCounts": dict(removed[sid]) if sid in removed else None,
        })
    return result


def plan_capture_sources(config, source_ids=(), *, group="feeds", shard_size=None,
                         shard_index=None, position_range=None):
    if group == "feeds":
        specs, plan = plan_feed_sources(config, source_ids, shard_size=shard_size,
                                        shard_index=shard_index, position_range=position_range)
        plan["captureGroup"] = group
        return specs, plan
    if position_range is not None:
        raise ValueError("position ranges are only supported for feeds")
    if group == "company":
        # The standard crawler's built-in newsroom group, not the separate
        # registry-driven official-company crawler.
        rows = [asdict(source) for source in crawler.NEWS_SOURCES]
    elif group == "x":
        rows = config.get("xProfiles", [])
    else:
        raise ValueError("unsupported shadow capture group")
    specs, plan = plan_feed_sources({"feeds": rows}, source_ids,
                                    shard_size=shard_size, shard_index=shard_index)
    summary = {
        "captureGroup": group, "planSha256": plan["planSha256"],
        "configuredEntries": plan["configuredFeedEntries"],
        "uniqueEnabledSources": plan["uniqueEnabledFeedSources"],
        "identicalDuplicateEntries": plan["identicalDuplicateEntries"],
        **{key: plan[key] for key in (
            "plannedSources", "selectedSources", "shardCount", "shardIndex",
            "shardSize", "selectedSourceIds",
        )},
        "scopeLimit": ("built-in NEWS_SOURCES, not separate official company registry"
                       if group == "company" else "configured public X profiles only"),
    }
    if group == "x":
        # Same handle can carry distinct tracking semantics. Report reuse
        # without removing or merging different source IDs.
        handles = Counter(str(row.get("handle") or "").casefold()
                          for row in rows if row.get("enabled", True) and row.get("handle"))
        summary["sharedHandleGroups"] = sum(n > 1 for n in handles.values())
        summary["uniqueHandles"] = len(handles)
    return specs, summary


def collect_group(group, specs, user_agent):
    if group == "feeds":
        original = crawler._crawl_config_source

        def observed_source(spec, agent):
            source_id = spec["id"]
            started = time.monotonic()
            print("shadow-source-start " + json.dumps({
                "id": source_id, "adapter": spec.get("adapter", "default"),
            }), file=sys.stderr, flush=True)
            try:
                rows, status = original(spec, agent)
            except Exception as exc:
                print("shadow-source-finish " + json.dumps({
                    "id": source_id, "status": "exception",
                    "exceptionType": type(exc).__name__,
                    "seconds": round(time.monotonic() - started, 3),
                }), file=sys.stderr, flush=True)
                raise
            print("shadow-source-finish " + json.dumps({
                "id": source_id, "status": status.get("status"),
                "accepted": len(rows), "failed": status.get("failed"),
                "seconds": round(time.monotonic() - started, 3),
            }), file=sys.stderr, flush=True)
            return rows, status

        # Observe the installed adapter; do not change its collection rules.
        # Progress logs are not completed comparison receipts.
        with patch.object(crawler, "_crawl_config_source", new=observed_source):
            return crawler._crawl_config_group(specs, user_agent)
    if group == "x":
        return crawler.crawl_x(specs, user_agent)
    if group == "company":
        wanted = {spec["id"] for spec in specs}
        sources = tuple(s for s in crawler.NEWS_SOURCES if s.id in wanted)
        if len(sources) != len(specs):
            raise ValueError("company source plan does not match runtime sources")
        # Do not call the production main/write path.
        with patch.object(crawler, "NEWS_SOURCES", sources):
            return crawler.crawl_company_news(user_agent)
    raise ValueError("unsupported shadow capture group")


def capture_exit_code(result):
    # 'passed' is the same-input retention comparison, not complete
    # collection. An interrupted isolated capture must exit nonzero.
    complete = result.get("sourceIsolation", {}).get("complete", True)
    return int(not result.get("passed") or not complete)


def inspect_plan(source_ids, *, group="feeds", shard_size=None, shard_index=None,
                 position_range=None):
    result = {}
    def run():
        _, plan = plan_capture_sources(crawler.load_config(), source_ids, group=group,
                                       shard_size=shard_size, shard_index=shard_index,
                                       position_range=position_range)
        result.update(plan)
        return 0
    with patch.object(crawler, "main", side_effect=run):
        entry.main()
    return result


def capture_and_compare(source_ids: list[str], ledger_path: Path, *,
                        group="feeds", shard_size=None, shard_index=None,
                        expected_plan_sha256=None, position_range=None,
                        source_deadline_seconds=None) -> dict:
    ledger_path = article_candidate_ledger.private_ledger_path(ledger_path)
    result = {}
    if source_deadline_seconds is not None:
        from .audit_retention_isolated_sources import validate_deadline
        validate_deadline(source_deadline_seconds)
        if (group != "feeds" or not expected_plan_sha256
                or not (source_ids or shard_size is not None or position_range is not None)):
            raise ValueError("isolated collection requires bounded feeds and an expected plan fingerprint")

    def run() -> int:
        config = crawler.load_config()
        payload = crawler.load_existing_payload()
        specs, plan = plan_capture_sources(config, source_ids, group=group,
                                          shard_size=shard_size, shard_index=shard_index,
                                          position_range=position_range)
        if expected_plan_sha256 and plan["planSha256"] != expected_plan_sha256:
            raise ValueError("source plan changed; capture cancelled")
        observed_at = datetime.now(UTC).replace(microsecond=0).isoformat()
        ledger = article_candidate_ledger.CandidateLedger(observed_at)
        token = article_candidate_ledger.RAW_ACTIVE.set(ledger)
        try:
            user_agent = os.environ.get("SEC_USER_AGENT") or crawler.DEFAULT_USER_AGENT
            if source_deadline_seconds is None:
                incoming, statuses, errors = collect_group(group, specs, user_agent)
            else:
                from .audit_retention_isolated_sources import collect_isolated
                incoming, statuses, errors = collect_isolated(
                    specs, user_agent, ledger, source_deadline_seconds)
        finally:
            article_candidate_ledger.RAW_ACTIVE.reset(token)
        result.update({
            "mode": "same-input-live-feed-shadow" if group == "feeds" else "same-input-live-group-shadow",
            "scope": ("bounded-feed-shard" if shard_size is not None or position_range is not None else
                      "configured-feed-and-discovery-sources" if not source_ids else "explicit-source-subset")
                      if group == "feeds" else "configured-" + group + "-subset",
            "captureGroup": group,
            "feedPlan": plan,
            "statusCoverage": source_status_coverage(specs, statuses),
            "observedAt": observed_at, "selectedSources": len(specs),
            "sourceStatusCounts": dict(Counter(row["status"] for row in statuses)),
            "sourceStatusErrorCount": sum(row["status"] == "error" for row in statuses),
            "sourceStatusPartialCount": sum(row["status"] == "partial" for row in statuses),
            "collectionExceptionCount": len(errors),
            # Legacy field is the exception list length, not status errors.
            "errorCount": len(errors),
            "sources": [{"id": row["id"], "status": row["status"],
                         "accepted": row.get("accepted", 0)} for row in statuses],
            "rawParserCounts": dict(Counter(row["parser"] for row in ledger.raw_candidates)),
            "rawDecisionCounts": dict(Counter(row["parserDecision"] for row in ledger.raw_candidates)),
            "sourceDiagnostics": source_diagnostics(specs, statuses, ledger),
            "crossSourceHostRejectionGroups": cross_source_host_rejections(specs, statuses, ledger)
            if group == "feeds" else [],
        })
        result["allSelectedSourcesHealthy"] = bool(
            result["statusCoverage"]["allSelectedStatusRowsPresent"]
            and not errors and all(s["status"] in {"ok", "empty"} and not s.get("failed", 0)
                                   for s in statuses)
        )
        if source_deadline_seconds is not None:
            failures = [{"id": row["id"], "reason": row["shadowIsolationFailure"]}
                        for row in statuses if row.get("shadowIsolationFailure")]
            result["sourceIsolation"] = {
                "deadlineSeconds": source_deadline_seconds,
                "workerFailures": failures, "complete": not failures
                and result["statusCoverage"]["allSelectedStatusRowsPresent"],
                "completedWorkers": len(statuses) - len(failures),
            }
        if not incoming:
            ledger.finish([], "live-shadow-no-accepted-candidates")
            audit = json.loads(ledger_path.read_text())
            result["adapterDecisionCounts"] = audit["adapterDecisionCounts"]
            result["rawParserIdentityCoverage"] = audit["rawParserIdentityCoverage"]
            result["rawParserCoverageComplete"] = False
            result["passed"] = False
            result["blocker"] = "no accepted candidates; comparison not performed"
            return 1
        comparison, rolling_final = compare_batch(payload, incoming, statuses, observed_at, ledger)
        result.update(comparison)
        audit = json.loads(ledger_path.read_text())
        article_candidate_ledger.reconcile_snapshot(audit, rolling_final, stage="live-shadow-postprocessing")
        article_candidate_ledger.write_private_ledger(ledger_path, audit)
        result["reconciliation"] = audit["snapshotReconciliation"]
        result["rawParserIdentityCoverage"] = audit["rawParserIdentityCoverage"]
        raw = result["rawParserIdentityCoverage"]
        result["rawParserCoverageComplete"] = bool(
            raw["uniqueCrawlAcceptedIdentities"] > 0 and raw["unmatchedRawParserIdentities"] == 0
        )
        result["adapterDecisionCounts"] = audit["adapterDecisionCounts"]
        result["sourceDiagnostics"] = source_diagnostics(specs, statuses, ledger, audit)
        roll = result["rolling"]
        result["passed"] = bool(
            roll["crawlerQualityPassed"] and roll["finalQualityPassed"]
            and roll["uniqueArticleIds"] and not roll["retentionErrors"]
            and result["reconciliation"]["unmatchedArticleCount"] == 0
            and result["statusCoverage"]["allSelectedStatusRowsPresent"]
        )
        # A valid comparison is not proof that every source was healthy or
        # that every accepted crawler identity has a raw parser receipt.
        return capture_exit_code(result)

    with patch.dict(os.environ, {"VCIQ_CANDIDATE_LEDGER": str(ledger_path.resolve())}), \
         patch.object(crawler, "main", side_effect=run):
        entry.main()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-id", action="append", default=[])
    parser.add_argument("--all-feeds", action="store_true",
                        help="Explicitly authorize all configured feed/discovery sources")
    parser.add_argument("--group", choices=("feeds", "company", "x"), default="feeds")
    parser.add_argument("--all-group", action="store_true", help="Explicitly select all sources in the chosen group")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--plan-only", action="store_true", help="Inventory only; no network collection")
    parser.add_argument("--shard-size", type=int)
    parser.add_argument("--shard-index", type=int)
    parser.add_argument("--position-range", nargs=2, type=int, metavar=("START", "STOP"),
                        help="Select a half-open position range from the full sorted feed plan")
    parser.add_argument("--expected-plan-sha256")
    parser.add_argument("--source-deadline-seconds", type=int,
                        help="Opt-in shadow-only process deadline per feed source")
    args = parser.parse_args()
    if sum(bool(v) for v in (args.source_id, args.all_feeds, args.all_group)) != 1:
        parser.error("choose one of --source-id, --all-feeds or --all-group")
    if args.all_feeds and args.group != "feeds":
        parser.error("--all-feeds is only valid for the feeds group")
    if not args.plan_only and args.ledger is None:
        parser.error("live capture requires a private ledger path")
    if args.plan_only:
        result = inspect_plan(args.source_id, group=args.group, shard_size=args.shard_size,
                              shard_index=args.shard_index, position_range=args.position_range)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    try:
        args.ledger = article_candidate_ledger.private_ledger_path(args.ledger)
    except ValueError as exc:
        parser.error(str(exc))
    result = capture_and_compare(args.source_id, args.ledger, group=args.group, shard_size=args.shard_size,
                                 shard_index=args.shard_index, expected_plan_sha256=args.expected_plan_sha256,
                                 position_range=args.position_range,
                                 source_deadline_seconds=args.source_deadline_seconds)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return capture_exit_code(result)


if __name__ == "__main__":
    raise SystemExit(main())
