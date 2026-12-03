#!/usr/bin/env python3
"""Validate sanitized comparison receipts against the current feed plan.

This is a progress index, not a candidate archive, proof of publisher recall,
or a combined full-source snapshot. Historical summary ranges are explicitly
distinguished from receipts containing per-source status counts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

try:
    from .audit_article_retention_live import inspect_plan
except ImportError:
    from audit_article_retention_live import inspect_plan


def sha256_json(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def is_count(value):
    return type(value) is int and value >= 0


def is_digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def comparison_receipt(report, *, tested_tree):
    """Extract only source identities/statuses and aggregate audit results."""
    plan = report["feedPlan"]
    selected_range = plan.get("positionRange")
    require(selected_range is not None or
            (plan.get("shardSize") is not None and plan.get("shardIndex") is not None),
            "only indexed feed ranges or shards can contribute a receipt")
    require(report.get("passed") is True, "comparison did not pass")
    if "sourceIsolation" in report:
        require(report["sourceIsolation"].get("complete") is True,
                "incomplete isolated worker capture")
    require(report.get("statusCoverage", {}).get("allSelectedStatusRowsPresent") is True,
            "incomplete source statuses")
    source_rows = report.get("sourceRows", report.get("sources", []))
    by_id = {row["id"]: row for row in source_rows}
    selected_ids = plan["selectedSourceIds"]
    require(len(by_id) == len(source_rows) == len(selected_ids)
            and set(by_id) == set(selected_ids), "source status identity mismatch")
    if selected_range is not None:
        require(isinstance(selected_range, list) and len(selected_range) == 2
                and all(is_count(value) for value in selected_range)
                and selected_range[1] - selected_range[0] == len(selected_ids)
                and plan.get("shardSize") is None and plan.get("shardIndex") is None,
                "invalid indexed range")
        start = selected_range[0]
    else:
        start = plan["shardSize"] * plan["shardIndex"]
    final = report["reconciliation"]
    raw = report["rawParserIdentityCoverage"]
    return {
        "kind": "validated-shard-comparison",
        "planSha256": plan["planSha256"],
        "start": start, "stop": start + len(selected_ids),
        "selectedIdsSha256": sha256_json(selected_ids),
        "observedAt": report["observedAt"], "testedTree": tested_tree,
        "inputSha256": report["inputSha256"],
        "sourceStatuses": [{"id": sid, "status": by_id[sid]["status"],
                            "accepted": by_id[sid]["accepted"]} for sid in selected_ids],
        "sourceStatusCounts": dict(Counter(row["status"] for row in source_rows)),
        "comparisonPassed": True,
        "allSelectedSourcesHealthy": report["allSelectedSourcesHealthy"],
        "rawParserIdentityCoverage": {
            key: raw[key] for key in ("uniqueCrawlAcceptedIdentities",
                                     "matchedRawParserIdentities",
                                     "unmatchedRawParserIdentities")},
        "finalReconciliation": {
            key: final[key] for key in ("articleCount", "matchedArticleCount",
                                       "unmatchedArticleCount")},
    }


def verify_index(index, plan):
    require(index.get("schemaVersion") == 1 and
            index.get("kind") == "feed-shadow-coverage-index", "invalid index schema")
    ids = plan["selectedSourceIds"]
    require(plan.get("plannedSources") == len(ids) == len(set(ids))
            and plan.get("shardIndex") is None and plan.get("positionRange") is None,
            "full plan required")
    require(index.get("planSha256") == plan["planSha256"]
            and index.get("plannedSources") == len(ids), "feed plan changed")
    historical = set()
    detailed = set()
    detailed_statuses = Counter()
    for row in index.get("historicalSummaryRanges", []):
        start, stop = row.get("start"), row.get("stop")
        require(is_count(start) and is_count(stop) and start < stop <= len(ids),
                "invalid historical range")
        require(isinstance(row.get("reviewRef"), str) and bool(row["reviewRef"]),
                "historical range lacks review reference")
        positions = set(range(start, stop))
        require(not positions & historical, "overlapping historical ranges")
        historical.update(positions)
    for row in index.get("comparisonReceipts", []):
        start, stop = row.get("start"), row.get("stop")
        require(row.get("kind") == "validated-shard-comparison"
                and row.get("planSha256") == plan["planSha256"]
                and row.get("comparisonPassed") is True, "invalid comparison receipt")
        require(is_count(start) and is_count(stop) and start < stop <= len(ids),
                "invalid comparison range")
        positions = set(range(start, stop))
        require(not positions & (historical | detailed), "overlapping comparison ranges")
        require(row.get("selectedIdsSha256") == sha256_json(ids[start:stop]),
                "selected source fingerprint differs")
        require(is_digest(row.get("inputSha256")), "missing frozen input fingerprint")
        require(isinstance(row.get("testedTree"), str)
                and re.fullmatch(r"[0-9a-f]{40}", row["testedTree"]) is not None,
                "missing tested tree")
        statuses = row.get("sourceStatuses", [])
        require([item.get("id") for item in statuses] == ids[start:stop],
                "source status rows differ from plan")
        require(all(item.get("status") in {"ok", "empty", "error", "partial", "disabled"}
                    and is_count(item.get("accepted")) for item in statuses),
                "invalid source status counts")
        counts = Counter(item["status"] for item in statuses)
        require(dict(counts) == row.get("sourceStatusCounts"), "source status totals differ")
        require(type(row.get("allSelectedSourcesHealthy")) is bool
                and not (row["allSelectedSourcesHealthy"]
                         and any(counts[s] for s in ("error", "partial", "disabled"))),
                "inconsistent health claim")
        rec = row.get("finalReconciliation", {})
        require(all(is_count(rec.get(k)) for k in ("articleCount", "matchedArticleCount",
                                                   "unmatchedArticleCount"))
                and rec["articleCount"] == rec["matchedArticleCount"]
                and rec["unmatchedArticleCount"] == 0, "incomplete final reconciliation")
        raw = row.get("rawParserIdentityCoverage", {})
        require(all(is_count(raw.get(k)) for k in ("uniqueCrawlAcceptedIdentities",
                                                  "matchedRawParserIdentities",
                                                  "unmatchedRawParserIdentities"))
                and raw["matchedRawParserIdentities"] + raw["unmatchedRawParserIdentities"]
                == raw["uniqueCrawlAcceptedIdentities"], "invalid raw identity accounting")
        detailed.update(positions)
        detailed_statuses.update(counts)
    covered = historical | detailed
    return {
        "plannedSources": len(ids),
        "historicalSummaryComparedSources": len(historical),
        "detailedReceiptComparedSources": len(detailed),
        "distinctComparedSources": len(covered),
        "remainingSources": len(ids) - len(covered),
        "detailedReceiptSourceStatuses": dict(detailed_statuses),
        "allSourcesCompared": len(covered) == len(ids),
        "simultaneousFullSourceSnapshotVerified": False,
        "durablePrivateArchiveVerified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    args = parser.parse_args()
    result = verify_index(json.loads(args.index.read_text()), inspect_plan([]))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
