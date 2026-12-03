#!/usr/bin/env python3
"""Bounded, read-only comparison of two verified VC newsroom templates.

Uses the existing source specs for keyword/quality semantics, but does not
replace the configured team-page routes or publish any articles.
"""
from __future__ import annotations

import argparse
import copy
import os
import hashlib
import json
import re
import socket
import ssl
import time
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.error import HTTPError, URLError
from unittest.mock import patch

try:
    from . import adaptive_public_sources as transport
    from . import crawl_articles as crawler
    from . import crawl_with_innovation_listing_watchlist as entry
    from . import generic_web_sources as generic
    from . import article_candidate_ledger as audit
    from . import source_evidence
    from .audit_article_retention_live import compare_batch
except ImportError:
    import adaptive_public_sources as transport
    import crawl_articles as crawler
    import crawl_with_innovation_listing_watchlist as entry
    import generic_web_sources as generic
    import article_candidate_ledger as audit
    import source_evidence
    from audit_article_retention_live import compare_batch


SOURCES = {
    "qiming": (
        "user-source-source-auto-institution-team-131095855545",
        "https://www.qimingvc.com/cn/newsroom",
    ),
    "matrix": (
        "user-source-source-auto-institution-team-01c16fcd4581",
        "https://www.matrixpartners.com.cn/news",
    ),
}


def detail_url(source: str, url: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password or parts.query or parts.fragment:
        return False
    if source == "qiming":
        return parts.netloc == "www.qimingvc.com" and bool(
            re.fullmatch(r"/(?:cn|en)/(?:news/[^/]+|node/\d+)", parts.path)
        )
    if source == "matrix":
        return parts.netloc == "www.matrixpartners.com.cn" and bool(
            re.fullmatch(r"/\d+\.html", parts.path)
        )
    return False


class NewsIndex(HTMLParser):
    def __init__(self, source: str, index: str):
        super().__init__(convert_charrefs=True)
        self.source, self.index = source, index
        self.links: list[str] = []
        self.seen: set[str] = set()
        self.div_depth = 0
        self.list_depth: int | None = None
        self.saw_news_list = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            self.div_depth += 1
            marker = "news-list" if self.source == "qiming" else "newslist"
            if self.list_depth is None and marker in (attrs.get("class") or "").split():
                self.list_depth = self.div_depth
                self.saw_news_list = True
        if self.list_depth is None:
            return
        if tag != "a":
            return
        href = attrs.get("href")
        if not href:
            return
        # Qiming uses data-node-id on its actual news-list links; its
        # featured content/navigation must not consume the detail budget.
        if self.source == "qiming" and not re.fullmatch(
            r"\d+", attrs.get("data-node-id") or ""
        ):
            return
        url = urljoin(self.index, href)
        if detail_url(self.source, url) and url not in self.seen:
            self.seen.add(url)
            self.links.append(url)

    def handle_endtag(self, tag):
        if tag == "div":
            if self.list_depth == self.div_depth:
                self.list_depth = None
            self.div_depth = max(0, self.div_depth - 1)


def newsroom_index(source: str, body: str) -> NewsIndex:
    parser = NewsIndex(source, SOURCES[source][1])
    parser.feed(body)
    return parser


def newsroom_links(source: str, body: str) -> list[str]:
    return newsroom_index(source, body).links


class QimingDateParser(crawler.ArticleHTMLParser):
    DATE_CONTAINER_NAMES = {"news-source"}

    def __init__(self):
        super().__init__()
        self.explicit_dates: list[str] = []
        self.container_dates: list[str] = []
        self.current_container_spans: list[str] = []
        self.date_span_depth = 0
        self.date_span_text: list[str] = []

    def handle_starttag(self, tag, attrs):
        before = self._date_capture_tag
        super().handle_starttag(tag, attrs)
        if before is None and self._date_capture_tag:
            self.current_container_spans = []
        if tag == "span":
            if self.date_span_depth:
                self.date_span_depth += 1
            elif self._date_capture_tag and "date-display-single" in (dict(attrs).get("class") or "").split():
                self.date_span_depth = 1
                self.date_span_text = []

    def handle_data(self, data):
        super().handle_data(data)
        if self.date_span_depth:
            self.date_span_text.append(data)

    def handle_endtag(self, tag):
        if tag == "span" and self.date_span_depth:
            self.date_span_depth -= 1
            if self.date_span_depth == 0:
                self.current_container_spans.append(" ".join(self.date_span_text).strip())
        count = len(self.date_values)
        super().handle_endtag(tag)
        if len(self.date_values) > count:
            self.explicit_dates.extend(self.current_container_spans)
            self.container_dates.extend(self.current_container_spans or self.date_values[count:])


def qiming_date(url: str, body: str) -> str | None:
    """Read only the publisher's detail-date container, never recommendations."""
    if not detail_url("qiming", url):
        return None
    parser = QimingDateParser()
    parser.feed(body)
    # Detail templates have both an article heading and news-main body.
    if not parser.text("h2") or not re.search(r'class=["\'][^"\']*\bnews-main\b', body):
        return None
    dates = set()
    chinese = urlsplit(url).path.startswith("/cn/")
    # Prefer the explicit span nested in the publisher date container.
    # The parent may also contain a credit, e.g. "2026/11/25 | 36氪".
    # Preserve the strict plain-container compatibility, and never extract
    # an arbitrary date from the surrounding prose.
    for raw in parser.container_dates:
        pattern = r"(\d{4})/(\d{2})/(\d{2})" if chinese else r"(\d{2})/(\d{2})/(\d{4})"
        match = re.fullmatch(pattern, raw.strip())
        if not match:
            return None
        first, month, last = map(int, match.groups())
        year, day = (first, last) if chinese else (last, first)
        try:
            normalized = date(year, month, day).isoformat()
        except ValueError:
            return None
        if crawler.normalize_date(normalized) != normalized:
            return None
        dates.add(normalized)
    return next(iter(dates)) if len(dates) == 1 else None


class PublisherDateProxy:
    """Only the pilot's current detail page may use the explicit date."""
    def __init__(self, source, url):
        self.source, self.url = source, url

    def __getattr__(self, name):
        return getattr(crawler, name)

    def _published_value(self, parser, body):
        if self.source == "qiming":
            # For the identified template, conflicting/missing dates fail
            # closed instead of falling back to dates in unrelated page text.
            return qiming_date(self.url, body)
        return crawler._published_value(parser, body)


def failure_receipt(exc):
    """Stable diagnostics without exposing exception URLs or proxy credentials."""
    reason = exc.reason if isinstance(exc, URLError) else exc
    code = exc.code if isinstance(exc, HTTPError) else None
    if code is not None:
        category = "http-status"
    elif isinstance(reason, socket.gaierror):
        category = "dns-resolution"
    elif isinstance(reason, ssl.SSLError):
        category = "tls-error"
    elif isinstance(reason, TimeoutError):
        category = "timeout"
    elif isinstance(reason, ConnectionError):
        category = "connection-error"
    elif isinstance(exc, URLError):
        category = "url-error-unspecified"
    else:
        category = "other-error"
    return {"errorType": type(exc).__name__, "failureCategory": category,
            "httpStatus": code}


def run_source(source, spec, limit, fetch, *, accepted_rows=None):
    _, index = SOURCES[source]
    report = {"source": source, "index": index, "detailBudget": limit, "results": []}
    try:
        parsed_index = newsroom_index(source, fetch(index))
    except Exception as exc:
        report.update(status="index-error", captureComplete=False,
                      attempted=0, fetched=0, proposedAccepted=0,
                      **failure_receipt(exc))
        return report
    if not parsed_index.saw_news_list:
        report.update(status="index-unrecognized", captureComplete=False,
                      failureCategory="index-template-missing", attempted=0,
                      fetched=0, proposedAccepted=0)
        return report
    links = parsed_index.links
    report["discoveredDetailLinks"] = len(links)
    keywords = generic.localize_keywords(spec.get("keywords", []), "zh-Hans")
    runtime = {**spec, "sourceUrl": index}
    if audit.RAW_ACTIVE.get() is not None:
        for ordinal, url in enumerate(links, 1):
            audit.record_adapter("institution-newsroom-link-selection", runtime["id"], ordinal,
                                 {"sourceId": runtime["id"], "source": {"url": url}},
                                 "selected" if ordinal <= limit else "link-budget-not-selected")
    for ordinal, url in enumerate(links[:limit], 1):
        row = {"urlSha256": hashlib.sha256(url.encode()).hexdigest()}
        try:
            body = fetch(url)
        except Exception as exc:
            row.update(status="detail-error", **failure_receipt(exc))
            audit.record_html_attempt(runtime["id"], ordinal, url, "detail-fetch-error",
                                      parser="institution-newsroom-detail")
        else:
            row["bodySha256"] = hashlib.sha256(body.encode()).hexdigest()
            token = audit.RAW_ACTIVE.set(None)
            try:
                old = generic.parse_article(runtime, url, body, crawler, keywords)
            finally:
                audit.RAW_ACTIVE.reset(token)
            new = generic.parse_article(runtime, url, body, PublisherDateProxy(source, url), keywords)
            if new is not None and accepted_rows is not None:
                accepted_rows.append(new)
            audit.record_html_attempt(runtime["id"], ordinal, url,
                                      "detail-accepted" if new else "detail-parse-rejected",
                                      new, parser="institution-newsroom-detail")
            row.update(status="parsed", legacyAccepted=bool(old), proposedAccepted=bool(new),
                       publisherDate=qiming_date(url, body) if source == "qiming" else None,
                       legacyDate=old.get("publishedAt") if old else None,
                       proposedDate=new.get("publishedAt") if new else None)
        report["results"].append(row)
    rows = report["results"]
    fetched = sum(r["status"] == "parsed" for r in rows)
    complete = fetched == len(rows)
    report.update(status="checked" if complete else "partial" if fetched else "detail-error",
                  captureComplete=complete, attempted=len(rows), fetched=fetched,
                  legacyAccepted=sum(bool(r.get("legacyAccepted")) for r in rows),
                  proposedAccepted=sum(bool(r.get("proposedAccepted")) for r in rows))
    return report


def shadow_newsroom_spec(source, team_spec):
    """Conservative separate newsroom identity, never alter the team route."""
    return {
        **team_spec,
        "id": "user-source-shadow-institution-newsroom-" + source,
        "name": ("启明创投" if source == "qiming" else "经纬创投") + " · 新闻中心",
        "sourceCategory": "institution",
        "url": SOURCES[source][1],
        "sourceUrl": SOURCES[source][1],
        "adapter": "institution-newsroom-shadow",
        "sourceLevel": "媒体报道",
    }


def shadow_status(spec, report, articles):
    attempted = report.get("attempted", 0)
    fetched = report.get("fetched", 0)
    failed = attempted - fetched
    if report.get("status") in {"index-error", "index-unrecognized"}:
        failed = 1
    state = "partial" if articles and failed else "ok" if articles else "error" if failed else "empty"
    status = crawler._status(spec["id"], spec["name"], state, fetched, len(articles),
                             failed=failed, platform=spec["name"])
    status.update(adapter="institution-newsroom-shadow", attempted=True,
                  discoveredDetailLinks=report.get("discoveredDetailLinks", 0))
    return status


class BoundedNewsroomTransport:
    """Shadow-only transient retry; never retry permanent access errors."""

    def __init__(self, fetch, *, retry_transient=False, request_budget=12,
                 elapsed_budget=45, sleep=time.sleep, clock=time.monotonic):
        self.fetch = fetch
        self.retry_transient = retry_transient
        self.request_budget = request_budget
        self.elapsed_budget = elapsed_budget
        self.sleep = sleep
        self.clock = clock
        self.started = clock()
        self.attempts = []

    @staticmethod
    def transient(exc):
        if isinstance(exc, HTTPError):
            return exc.code in {502, 503, 504}
        return isinstance(exc, TimeoutError) or (
            isinstance(exc, URLError) and isinstance(exc.reason, TimeoutError)
        )

    def __call__(self, url):
        for ordinal in range(2 if self.retry_transient else 1):
            if (len(self.attempts) >= self.request_budget or
                    self.clock() - self.started >= self.elapsed_budget):
                raise TimeoutError("shadow transport budget exhausted")
            started = self.clock()
            record = {"urlSha256": hashlib.sha256(url.encode()).hexdigest(),
                      "attempt": ordinal + 1}
            try:
                result = self.fetch(url)
            except Exception as exc:
                record.update(status="error", **failure_receipt(exc))
                if isinstance(exc, HTTPError):
                    exc.close()
                if not self.transient(exc) or not self.retry_transient or ordinal:
                    raise
            else:
                record["status"] = "ok"
                return result
            finally:
                record["elapsedSeconds"] = round(self.clock() - started, 3)
                self.attempts.append(record)
            self.sleep(0.5)


def strict_policy_rows(incoming):
    """Counterfactual only: change evidence tier, never content or identity."""
    rows = copy.deepcopy(incoming)
    for row in rows:
        row["source"]["level"] = "待交叉验证"
        row["sourceRole"] = "discovery"
        row["source"]["sourceRole"] = "discovery"
    return source_evidence.enrich_article_sources(rows)


def strict_policy_comparison(payload, incoming, statuses, observed_at, captured_ledger, target):
    """Replay the same accepted rows without a second network capture.

    Only evidence level/role changes; the strict score incorporates that
    lower authority. This tests policy sensitivity, not content correctness.
    """
    rows = strict_policy_rows(incoming)
    ledger = audit.CandidateLedger(observed_at)
    ledger.raw_candidates = copy.deepcopy(captured_ledger.raw_candidates)
    ledger.adapter_decisions = copy.deepcopy(captured_ledger.adapter_decisions)
    with patch.dict(os.environ, {"VCIQ_CANDIDATE_LEDGER": str(target)}):
        comparison, final = compare_batch(payload, rows, statuses, observed_at, ledger)
        stored = json.loads(target.read_text())
        audit.reconcile_snapshot(stored, final, stage="institution-strict-policy-shadow")
        audit.write_private_ledger(target, stored)
    roll = comparison["rolling"]
    reconciliation = stored["snapshotReconciliation"]
    return {
        "scope": "same-capture-evidence-level-counterfactual",
        "publicationAuthorized": False,
        "manualReviewRequired": True,
        "acceptedInputCount": len(incoming),
        "comparison": comparison,
        "rawParserIdentityCoverage": stored["rawParserIdentityCoverage"],
        "reconciliation": reconciliation,
        "comparisonPassed": bool(roll["crawlerQualityPassed"] and roll["finalQualityPassed"]
                                  and roll["uniqueArticleIds"] and not roll["retentionErrors"]
                                  and reconciliation["unmatchedArticleCount"] == 0),
        "candidateOutcomes": [
            {key: row.get(key) for key in (
                "urlSha256", "publishedAt", "snapshotOutcome", "removedAt",
                "trackingQualityEvaluations",
            )}
            for row in stored["candidates"] if row["origin"] == "crawl-accepted"
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=tuple(SOURCES), required=True)
    parser.add_argument("--limit", type=int, default=5, choices=range(1, 11))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--ledger", type=Path,
                        help="Also compare the captured proposed batch through the full retention pipeline")
    parser.add_argument("--strict-ledger", type=Path,
                        help="Replay the same capture at discovery evidence level in a separate private ledger")
    parser.add_argument("--exact-documents", action="store_true",
                        help="Require exact HTTPS response URL and bounded document size")
    parser.add_argument("--retry-transient", action="store_true",
                        help="Shadow only: at most one retry for 502/503/504 or timeout")
    args = parser.parse_args()
    if args.strict_ledger and not args.ledger:
        parser.error("--strict-ledger requires --ledger")
    paths = [p.resolve() for p in (args.report, args.ledger, args.strict_ledger) if p]
    if len(paths) != len(set(paths)):
        parser.error("report and candidate ledgers must have separate paths")
    # Validate all output destinations before issuing any requests.
    args.report = audit.private_ledger_path(args.report)
    if args.ledger:
        args.ledger = audit.private_ledger_path(args.ledger)
    if args.strict_ledger:
        args.strict_ledger = audit.private_ledger_path(args.strict_ledger)
    result = {"publicationAuthorized": False, "manualReviewRequired": True}
    if args.exact_documents:
        try:
            from .audit_site_bounded_recall import fetch_exact
        except ImportError:
            from tools.audit_site_bounded_recall import fetch_exact
        fetch_document = fetch_exact
    else:
        fetch_document = lambda url: transport.fetch_public_text(
            url, crawler.DEFAULT_USER_AGENT, timeout=8, attempts=1)
    def capture():
        config = crawler.load_config()
        specs = {s["id"]: s for group in ("feeds", "publicDiscovery") for s in config.get(group, [])}
        source_id, _ = SOURCES[args.source]
        spec = specs["user-source-shadow-institution-newsroom-" + args.source] if args.ledger else specs[source_id]
        incoming = []
        observed_at = datetime.now(UTC).isoformat()
        ledger = audit.CandidateLedger(observed_at)
        fetch = BoundedNewsroomTransport(
            fetch_document,
            retry_transient=args.retry_transient,
        )
        token = audit.RAW_ACTIVE.set(ledger if args.ledger else None)
        try:
            result.update(run_source(
                args.source, spec, args.limit,
                fetch,
                accepted_rows=incoming,
            ))
        finally:
            audit.RAW_ACTIVE.reset(token)
        result["transportAttempts"] = fetch.attempts
        if args.ledger:
            target = audit.private_ledger_path(args.ledger)
            with patch.dict(os.environ, {"VCIQ_CANDIDATE_LEDGER": str(target)}):
                if not incoming:
                    ledger.finish([], "institution-newsroom-shadow-no-accepted-candidates")
                    result["retentionPassed"] = False
                    result["retentionBlocker"] = (
                        "capture incomplete" if not result.get("captureComplete")
                        else "no accepted candidate")
                    return 0
                payload = crawler.load_existing_payload()
                comparison, final = compare_batch(
                    payload, incoming, [shadow_status(spec, result, incoming)], observed_at, ledger,
                )
                stored = json.loads(target.read_text())
                audit.reconcile_snapshot(stored, final, stage="institution-newsroom-shadow-postprocessing")
                audit.write_private_ledger(target, stored)
                roll = comparison["rolling"]
                result.update(retentionComparison=comparison,
                              rawParserIdentityCoverage=stored["rawParserIdentityCoverage"],
                              reconciliation=stored["snapshotReconciliation"],
                              retentionPassed=bool(roll["crawlerQualityPassed"] and roll["finalQualityPassed"]
                                  and roll["uniqueArticleIds"] and not roll["retentionErrors"]
                                  and stored["snapshotReconciliation"]["unmatchedArticleCount"] == 0))
                if args.strict_ledger:
                    result["strictPolicySensitivity"] = strict_policy_comparison(
                        payload, incoming, [shadow_status(spec, result, incoming)],
                        observed_at, ledger, args.strict_ledger)
        return 0
    original_install = entry.tracking._install_runtime_overrides

    def install_shadow(merged, sec_specs, active_ids):
        if args.ledger:
            source_id, _ = SOURCES[args.source]
            specs = {s["id"]: s for group in ("feeds", "publicDiscovery") for s in merged.get(group, [])}
            spec = shadow_newsroom_spec(args.source, specs[source_id])
            merged.setdefault("feeds", []).append(spec)
            active_ids.add(spec["id"])
        return original_install(merged, sec_specs, active_ids)

    # Register the proposed separate source in memory before the runtime
    # closures capture their config. No config file is modified.
    with patch.object(entry.tracking, "_install_runtime_overrides", new=install_shadow), \
         patch.object(crawler, "main", side_effect=capture):
        entry.main()
    audit.write_private_ledger(args.report, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(not result.get("captureComplete") or not result.get("proposedAccepted")
                    or (args.ledger and not result.get("retentionPassed"))
                    or (args.strict_ledger and not result.get("strictPolicySensitivity", {}).get("comparisonPassed"))))


if __name__ == "__main__":
    raise SystemExit(main())
