"""Audit parsed article candidates through the refresh, outside public data.

URL hashes avoid copying signed links into the audit artifact. Repeated exact
identities are recorded as individual occurrences; their stage counts are
group-level evidence, not a claim that an indistinguishable row was selected.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from contextvars import ContextVar
from pathlib import Path
from threading import Lock
from typing import Any


def identity(article: dict[str, Any]) -> tuple[str, str, str]:
    source = article.get("source") or {}
    url = str(source.get("url") or "")
    return (
        str(article.get("id") or ""),
        str(article.get("sourceId") or ""),
        hashlib.sha256(url.encode("utf-8")).hexdigest(),
    )


def classification(article: dict[str, Any]) -> dict[str, Any]:
    return {field: article.get(field) for field in
            ("type", "sector", "company", "companySlug", "region")}


class CandidateLedger:
    def __init__(self, observed_at: str):
        self.observed_at = observed_at
        self.rows: list[dict[str, Any]] = []
        self.stages: list[dict[str, Any]] = []
        self.representatives: dict[tuple[str, str, str], tuple[str, str, str]] = {}
        self.raw_candidates: list[dict[str, Any]] = []
        self._raw_lock = Lock()

    def raw(self, source_id: str, ordinal: int, title: str, url: str,
            reason: str, article: dict[str, Any] | None = None,
            *, parser: str = "rss-atom") -> None:
        # Do not persist raw titles, summaries, signed URLs or query strings.
        entry = {
            "sourceId": source_id, "ordinal": ordinal,
            "titleSha256": hashlib.sha256(title.encode("utf-8")).hexdigest(),
            "urlSha256": hashlib.sha256(url.encode("utf-8")).hexdigest(),
            "parser": parser, "parserDecision": reason,
        }
        if article is not None:
            key = identity(article)
            entry["acceptedIdentity"] = {
                "articleId": key[0], "sourceId": key[1], "urlSha256": key[2],
            }
        with self._raw_lock:
            self.raw_candidates.append(entry)

    def add(self, articles: list[dict[str, Any]], origin: str) -> None:
        for article in articles:
            key = identity(article)
            self.rows.append({
                "candidate": len(self.rows) + 1,
                "origin": origin,
                "articleId": key[0],
                "sourceId": key[1],
                "urlSha256": key[2],
                "titleSha256": hashlib.sha256(
                    str(article.get("title") or "").encode("utf-8")
                ).hexdigest(),
                "publishedAt": article.get("publishedAt"),
                "initialClassification": classification(article),
                "stages": [],
            })

    def stage(self, name: str, before: list[dict[str, Any]],
              after: list[dict[str, Any]]) -> None:
        before_counts = Counter(identity(row) for row in before)
        after_counts = Counter(identity(row) for row in after)
        current = {identity(row): row for row in after}
        self.stages.append({"stage": name, "input": len(before),
                            "output": len(after)})
        for row in self.rows:
            key = (row["articleId"], row["sourceId"], row["urlSha256"])
            if not before_counts[key] and not after_counts[key]:
                continue
            entry = {"stage": name, "inputOccurrences": before_counts[key],
                     "outputOccurrences": after_counts[key]}
            if after_counts[key]:
                entry["classification"] = classification(current[key])
            row["stages"].append(entry)

    def duplicate(self, article: dict[str, Any], representative: dict[str, Any]) -> None:
        key, target = identity(article), identity(representative)
        if key != target:
            self.representatives[key] = target

    def representative(self, key: tuple[str, str, str]) -> tuple[str, str, str]:
        visited = set()
        while key in self.representatives and key not in visited:
            visited.add(key)
            key = self.representatives[key]
        return key

    def finish(self, articles: list[dict[str, Any]], status: str) -> None:
        counts = Counter(identity(row) for row in articles)
        final = {identity(row): row for row in articles}
        inputs = Counter((row["articleId"], row["sourceId"], row["urlSha256"])
                         for row in self.rows)
        for row in self.rows:
            key = (row["articleId"], row["sourceId"], row["urlSha256"])
            row["retainedOccurrences"] = counts[key]
            if counts[key]:
                row["finalStatus"] = (
                    "retained" if inputs[key] == counts[key] == 1
                    else "shared-identity-retained"
                )
                row["finalClassification"] = classification(final[key])
            elif key in self.representatives:
                representative = self.representative(key)
                row["representative"] = {
                    "articleId": representative[0], "sourceId": representative[1],
                    "urlSha256": representative[2],
                }
                row["finalStatus"] = (
                    "deduplicated" if counts[representative]
                    else "deduplicated-representative-not-retained"
                )
            else:
                row["finalStatus"] = "not-retained"
            if not counts[key]:
                row["removedAt"] = next((
                    entry["stage"] for entry in row["stages"]
                    if entry["inputOccurrences"] and not entry["outputOccurrences"]
                ), "not-observed-at-output")
        raw_rows = sorted(self.raw_candidates, key=lambda row: (
            row["sourceId"], row["ordinal"], row["urlSha256"], row["parserDecision"]
        ))
        outcomes: dict[tuple[str, str, str], set[str]] = {}
        for row in self.rows:
            if row["origin"] == "crawl-accepted":
                key = (row["articleId"], row["sourceId"], row["urlSha256"])
                outcomes.setdefault(key, set()).add(row["finalStatus"])
        for raw in raw_rows:
            accepted = raw.get("acceptedIdentity")
            if accepted:
                key = (accepted["articleId"], accepted["sourceId"], accepted["urlSha256"])
                raw["crawlerOutcomes"] = sorted(
                    outcomes.get(key, {"not-returned-under-parser-identity"})
                )
        path = os.environ.get("VCIQ_CANDIDATE_LEDGER")
        if path:
            target = Path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps({
                "schemaVersion": 2,
                "observedAt": self.observed_at,
                "snapshotStatus": status,
                "scope": "parsed-accepted-and-baseline-articles-plus-rss-atom-and-supported-json-parser-decisions",
                "stages": self.stages,
                "candidates": self.rows,
                "rawCandidates": raw_rows,
                "rawParserDecisionCounts": dict(Counter(
                    row["parserDecision"] for row in raw_rows
                )),
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


ACTIVE: ContextVar[CandidateLedger | None] = ContextVar(
    "article_candidate_ledger", default=None)
RAW_ACTIVE: ContextVar[CandidateLedger | None] = ContextVar(
    "raw_article_candidate_ledger", default=None)


def record_raw(source_id: str, ordinal: int, title: str, url: str,
               reason: str, article: dict[str, Any] | None = None,
               *, parser: str = "rss-atom") -> None:
    ledger = RAW_ACTIVE.get()
    if ledger is not None:
        ledger.raw(source_id, ordinal, title, url, reason, article, parser=parser)


def record_stage(name: str, before: list[dict[str, Any]],
                 after: list[dict[str, Any]]) -> None:
    ledger = ACTIVE.get()
    if ledger is not None:
        ledger.stage(name, before, after)


def record_duplicate(article: dict[str, Any], representative: dict[str, Any]) -> None:
    ledger = ACTIVE.get()
    if ledger is not None:
        ledger.duplicate(article, representative)


def reconcile_snapshot(
    payload: dict[str, Any], snapshot: dict[str, Any], *, stage: str,
) -> dict[str, Any]:
    """Reconcile the crawler ledger against an actual later snapshot.

    Exact identities only: a changed ID/source/URL is reported as unmatched,
    never silently credited to a different candidate. The original crawler
    outcomes remain intact even if a downstream migration removes a row.
    """
    if payload.get("schemaVersion") != 2:
        raise ValueError("candidate ledger schemaVersion must be 2")
    rows = snapshot["articles"]
    if snapshot.get("articleCount") != len(rows):
        raise ValueError("snapshot article count mismatch")
    final = {identity(row): row for row in rows}
    if len(final) != len(rows):
        raise ValueError("duplicate identities in final snapshot")
    matched = set()
    for row in payload["candidates"]:
        key = (row["articleId"], row["sourceId"], row["urlSha256"])
        representative = row.get("representative") or {}
        representative_key = (
            representative.get("articleId", ""), representative.get("sourceId", ""),
            representative.get("urlSha256", ""),
        )
        if key in final:
            matched.add(key)
            row["snapshotOutcome"] = "retained"
            row["snapshotClassification"] = classification(final[key])
        elif representative_key in final:
            matched.add(representative_key)
            row["snapshotOutcome"] = "deduplicated"
            row.pop("snapshotClassification", None)
        else:
            row["snapshotOutcome"] = (
                "removed-downstream-or-identity-changed"
                if row["finalStatus"] in {"retained", "shared-identity-retained", "deduplicated"}
                else "not-retained-by-crawler"
            )
            row.pop("snapshotClassification", None)
    # A source adapter may create a new identity during merging. Do not
    # infer that a final row is a verified raw candidate just from its URL.
    unmatched = sorted(set(final) - matched)
    payload["snapshotReconciliation"] = {
        "stage": stage,
        "articleCount": len(rows),
        "matchedArticleCount": len(matched),
        "unmatchedArticleCount": len(unmatched),
        "unmatchedIdentities": [
            {"articleId": key[0], "sourceId": key[1], "urlSha256": key[2]}
            for key in unmatched
        ],
        "candidateOutcomes": dict(Counter(
            row["snapshotOutcome"] for row in payload["candidates"]
        )),
    }
    return payload
