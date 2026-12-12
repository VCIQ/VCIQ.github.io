"""Audit parsed article candidates through the refresh, outside public data.

URL hashes avoid copying signed links into the audit artifact. Repeated exact
identities are recorded as individual occurrences; their stage counts are
group-level evidence, not a claim that an indistinguishable row was selected.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter
from contextvars import ContextVar
from pathlib import Path
from threading import Lock
from typing import Any

try:
    from .prelisting_company_scope import configured_companies, title_company_mentions
except ImportError:
    from prelisting_company_scope import configured_companies, title_company_mentions


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def private_ledger_path(path: str | Path) -> Path:
    """Never write a detailed audit into the source checkout or a symlink."""
    requested = Path(path).expanduser()
    if requested.is_symlink():
        raise ValueError("candidate ledger must not be a symbolic link")
    target = requested.resolve()
    if target.is_relative_to(REPOSITORY_ROOT):
        raise ValueError("candidate ledger must be outside the repository checkout")
    if target.exists() and not target.is_file():
        raise ValueError("candidate ledger must be a regular file")
    return target


def write_private_ledger(path: str | Path, payload: dict[str, Any]) -> None:
    """Owner-only, atomic replacement; preserve the last complete ledger on failure."""
    target = private_ledger_path(path)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent,
            prefix=".candidate-ledger-", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            os.fchmod(handle.fileno(), 0o600)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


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
        self.adapter_decisions: list[dict[str, Any]] = []
        self.tracking_quality: dict[tuple[str, str, str], Counter[tuple[Any, ...]]] = {}
        self._raw_lock = Lock()

    def raw(self, source_id: str, ordinal: int, title: str, url: str,
            reason: str, article: dict[str, Any] | None = None,
            *, parser: str = "rss-atom", detail_fetch_succeeded: bool | None = None,
            detail_fetch_attempted: bool | None = None,
            company_matches: list[str] | None = None) -> None:
        if detail_fetch_attempted is False and type(detail_fetch_succeeded) is bool:
            raise ValueError("detail-fetch-result-without-attempt")
        # Do not persist raw titles, summaries, signed URLs or query strings.
        entry = {
            "sourceId": source_id, "ordinal": ordinal,
            "titleSha256": hashlib.sha256(title.encode("utf-8")).hexdigest(),
            "urlSha256": hashlib.sha256(url.encode("utf-8")).hexdigest(),
            "parser": parser, "parserDecision": reason,
        }
        try:
            scope = configured_companies()
            if company_matches is None:
                entry["companyMatches"] = title_company_mentions(title, scope)
                entry["companyMatchMethod"] = "exact-alias-title-mention-v1"
            else:
                names = {row["company"] for row in scope}
                if not isinstance(company_matches, list) or any(
                    not isinstance(name, str) or name not in names for name in company_matches
                ):
                    raise ValueError("invalid-company-attribution")
                entry["companyMatches"] = sorted(set(company_matches))
                entry["companyMatchMethod"] = "adapter-declared-canonical-company-v1"
        except (OSError, ValueError, TypeError):
            entry["companyMatchMethod"] = "scope-unavailable"
        if type(detail_fetch_attempted) is bool:
            entry["detailFetchAttempted"] = detail_fetch_attempted
        if type(detail_fetch_succeeded) is bool:
            # An explicit request result also proves an attempt for older callers.
            entry["detailFetchAttempted"] = True
            entry["detailFetchSucceeded"] = detail_fetch_succeeded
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

    def adapter(self, stage: str, source_id: str, ordinal: int,
                article: dict[str, Any], decision: str,
                representative: dict[str, Any] | None = None, *,
                destination_url: str | None = None) -> None:
        def encoded(row: dict[str, Any]) -> dict[str, str]:
            article_id, article_source, url_hash = identity(row)
            return {"articleId": article_id, "sourceId": article_source,
                    "urlSha256": url_hash}
        entry = {"stage": stage, "sourceId": source_id, "ordinal": ordinal,
                 "inputIdentity": encoded(article), "decision": decision}
        if representative is not None:
            entry["representativeIdentity"] = encoded(representative)
        if destination_url is not None:
            entry["destinationUrlSha256"] = hashlib.sha256(
                destination_url.encode("utf-8")
            ).hexdigest()
        with self._raw_lock:
            self.adapter_decisions.append(entry)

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

    def quality(self, article: dict[str, Any], *, score: int, minimum_score: int,
                relevant: bool, gate_applicable: bool, rejected: bool) -> None:
        reasons = []
        if rejected and not relevant:
            reasons.append("irrelevant-to-track")
        if rejected and score < minimum_score:
            reasons.append("below-minimum-score")
        decision = "rejected" if rejected else "accepted" if gate_applicable else "policy-exempt"
        key = (score, minimum_score, relevant, gate_applicable, decision, tuple(reasons))
        self.tracking_quality.setdefault(identity(article), Counter())[key] += 1

    def quality_evaluations(self, key: tuple[str, str, str]) -> list[dict[str, Any]]:
        return [
            {"score": score, "minimumScore": minimum, "relevant": relevant,
             "gateApplicable": applicable, "decision": decision,
             "reasonCodes": list(reasons), "occurrences": count}
            for (score, minimum, relevant, applicable, decision, reasons), count
            in sorted(self.tracking_quality.get(key, {}).items())
        ]

    def representative(self, key: tuple[str, str, str]) -> tuple[str, str, str]:
        visited = set()
        while key in self.representatives and key not in visited:
            visited.add(key)
            key = self.representatives[key]
        return key

    def finish(self, articles: list[dict[str, Any]], status: str, *,
               output_path: str | Path | None = None,
               passive_audit: dict[str, Any] | None = None) -> None:
        counts = Counter(identity(row) for row in articles)
        final = {identity(row): row for row in articles}
        inputs = Counter((row["articleId"], row["sourceId"], row["urlSha256"])
                         for row in self.rows)
        for row in self.rows:
            key = (row["articleId"], row["sourceId"], row["urlSha256"])
            evaluations = self.quality_evaluations(key)
            if evaluations:
                row["trackingQualityEvaluations"] = evaluations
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
        raw_accepted_keys = set()
        for raw in raw_rows:
            accepted = raw.get("acceptedIdentity")
            if accepted:
                key = (accepted["articleId"], accepted["sourceId"], accepted["urlSha256"])
                raw_accepted_keys.add(key)
                raw["crawlerOutcomes"] = sorted(
                    outcomes.get(key, {"not-returned-under-parser-identity"})
                )
        adapter_rows = sorted(self.adapter_decisions, key=lambda row: (
            row["sourceId"], row["stage"], row["ordinal"],
            row["inputIdentity"]["urlSha256"], row["decision"],
        ))
        adapter_counts: dict[str, Counter[str]] = {}
        for entry in adapter_rows:
            adapter_counts.setdefault(entry["stage"], Counter())[entry["decision"]] += 1
            representative = entry.get("representativeIdentity")
            if representative:
                key = (representative["articleId"], representative["sourceId"],
                       representative["urlSha256"])
                entry["representativeCrawlerOutcomes"] = sorted(
                    outcomes.get(key, {"not-returned-under-adapter-identity"})
                )
        path = output_path or os.environ.get("VCIQ_CANDIDATE_LEDGER")
        if path:
            decisions: Counter[str] = Counter()
            reasons: Counter[str] = Counter()
            for evaluations in self.tracking_quality.values():
                for (_, _, _, _, decision, codes), count in evaluations.items():
                    decisions[decision] += count
                    for code in codes:
                        reasons[code] += count
            write_private_ledger(path, {
                "schemaVersion": 2,
                "observedAt": self.observed_at,
                "snapshotStatus": status,
                "scope": "parsed-accepted-and-baseline-plus-observed-parser-and-adapter-audit",
                "stages": self.stages,
                "candidates": self.rows,
                "rawCandidates": raw_rows,
                "rawParserIdentityCoverage": {
                    "uniqueCrawlAcceptedIdentities": len(outcomes),
                    "matchedRawParserIdentities": len(set(outcomes) & raw_accepted_keys),
                    "unmatchedRawParserIdentities": len(set(outcomes) - raw_accepted_keys),
                },
                "adapterDecisions": adapter_rows,
                "adapterDecisionCounts": {stage: dict(counts) for stage, counts in adapter_counts.items()},
                "rawParserDecisionCounts": dict(Counter(
                    row["parserDecision"] for row in raw_rows
                )),
                "trackingQualityDecisionCounts": dict(decisions),
                "trackingQualityRejectionReasonCounts": dict(reasons),
                **({"passiveAudit": passive_audit} if passive_audit is not None else {}),
            })


ACTIVE: ContextVar[CandidateLedger | None] = ContextVar(
    "article_candidate_ledger", default=None)
# Selection policy is independent from private-ledger ownership.  Production
# refreshes can preserve source history without creating an ACTIVE ledger,
# while rolling/replay callers keep their existing ACTIVE semantics.
SOURCE_WINDOW_PRESERVATION_ACTIVE: ContextVar[bool] = ContextVar(
    "source_window_preservation_active", default=False)
RAW_ACTIVE: ContextVar[CandidateLedger | None] = ContextVar(
    "raw_article_candidate_ledger", default=None)
# Observation only: unlike ACTIVE and RAW_ACTIVE this must never select a
# retention policy, expand parser limits, or cause another network request.
PASSIVE_ACTIVE: ContextVar[CandidateLedger | None] = ContextVar(
    "passive_article_candidate_ledger", default=None)
DISCOVERY_ACTIVE: ContextVar[tuple[str, str] | None] = ContextVar(
    "article_candidate_discovery_context", default=None)


def source_window_preservation_active() -> bool:
    """Return whether the staged preservation policy, not storage, is active."""
    return SOURCE_WINDOW_PRESERVATION_ACTIVE.get() or ACTIVE.get() is not None


def record_discovery(ordinal: int, url: str, decision: str) -> None:
    context = DISCOVERY_ACTIVE.get()
    if (RAW_ACTIVE.get() or PASSIVE_ACTIVE.get()) is not None and context is not None:
        source_id, stage = context
        record_adapter(stage, source_id, ordinal,
                       {"sourceId": source_id, "source": {"url": url}}, decision)


def record_html_attempt(source_id: str, ordinal: int, url: str, decision: str,
                        article: dict[str, Any] | None = None, *, parser: str) -> None:
    # Detail fetch attempts and raw parsing are separate stages, not two
    # distinct raw article candidates.
    record_adapter(parser, source_id, ordinal,
                   {"sourceId": source_id, "source": {"url": url}}, decision, article)


def record_url_selection(stage: str, source_id: str, inputs: list[dict[str, Any]],
                         outputs: list[dict[str, Any]], crawler: Any) -> None:
    """Observe a completed first-URL-wins selection without changing its result."""
    if (RAW_ACTIVE.get() or PASSIVE_ACTIVE.get()) is None:
        return
    representatives = {}
    for row in outputs:
        url = crawler.normalize_url(str((row.get("source") or {}).get("url") or ""))
        if url:
            representatives[url] = row
    selected = set()
    for ordinal, row in enumerate(inputs, 1):
        url = crawler.normalize_url(str((row.get("source") or {}).get("url") or ""))
        representative = representatives.get(url)
        if not url:
            decision = "missing-url"
        elif representative is None:
            decision = "adapter-cap-not-selected"
        elif url in selected:
            decision = "duplicate-url"
        else:
            selected.add(url)
            decision = "selected"
        record_adapter(stage, source_id, ordinal, row, decision, representative)


def record_raw(source_id: str, ordinal: int, title: str, url: str,
               reason: str, article: dict[str, Any] | None = None,
               *, parser: str = "rss-atom", detail_fetch_succeeded: bool | None = None,
               detail_fetch_attempted: bool | None = None,
               company_matches: list[str] | None = None) -> None:
    ledger = RAW_ACTIVE.get() or PASSIVE_ACTIVE.get()
    if ledger is not None:
        ledger.raw(source_id, ordinal, title, url, reason, article, parser=parser,
                   detail_fetch_succeeded=detail_fetch_succeeded,
                   detail_fetch_attempted=detail_fetch_attempted,
                   company_matches=company_matches)


def record_stage(name: str, before: list[dict[str, Any]],
                 after: list[dict[str, Any]]) -> None:
    ledger = ACTIVE.get() or PASSIVE_ACTIVE.get()
    if ledger is not None:
        ledger.stage(name, before, after)


def record_adapter(stage: str, source_id: str, ordinal: int,
                   article: dict[str, Any], decision: str,
                   representative: dict[str, Any] | None = None, *,
                   destination_url: str | None = None) -> None:
    ledger = RAW_ACTIVE.get() or PASSIVE_ACTIVE.get()
    if ledger is not None:
        ledger.adapter(stage, source_id, ordinal, article, decision, representative,
                       destination_url=destination_url)


def record_duplicate(article: dict[str, Any], representative: dict[str, Any]) -> None:
    ledger = ACTIVE.get() or PASSIVE_ACTIVE.get()
    if ledger is not None:
        ledger.duplicate(article, representative)


def record_tracking_quality(article: dict[str, Any], *, score: int, minimum_score: int,
                            relevant: bool, gate_applicable: bool, rejected: bool) -> None:
    ledger = ACTIVE.get() or PASSIVE_ACTIVE.get()
    if ledger is not None:
        ledger.quality(article, score=score, minimum_score=minimum_score,
                       relevant=relevant, gate_applicable=gate_applicable, rejected=rejected)


def observe_crawl_accepted(articles: list[dict[str, Any]]) -> None:
    """Capture a real producer return before replacement, without changing it."""
    ledger = PASSIVE_ACTIVE.get()
    if ledger is not None:
        ledger.add(articles, "crawl-accepted")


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
