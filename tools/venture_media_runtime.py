"""Supplement two existing media RSS routes with bounded original-page evidence.

The original source identity, evidence level and downstream publication gates
remain authoritative. Search response dates and snippets never become articles.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any, Callable
from xml.etree.ElementTree import ParseError

try:
    from . import venture_media_sources as strict
    from .venture_media_transport import PublicTransport, search_chinaventure
except ImportError:
    import venture_media_sources as strict
    from venture_media_transport import PublicTransport, search_chinaventure


ROUTES = {
    "user-source-source-track-rcvvao-2": (
        "pedaily", "https://news.pedaily.cn/", "投资界"
    ),
    "user-source-source-track-c6s6ma": (
        "chinaventure", "https://www.chinaventure.com.cn/rank/210/list.html", "投中网"
    ),
}
MAX_QUERIES = 42
MAX_DETAILS = 16
MAX_SECONDS = 180

# Diagnostic output contains only fixed error labels, counters and numeric
# HTTP/curl results. Never emit raw exception messages, URLs or article text.
DIAGNOSTIC_ERROR_CODES = frozenset({
    "url_not_allowed", "request_budget_exhausted", "invalid_request_payload",
    "transport_timeout", "transport_error", "response_too_large",
    "invalid_transport_receipt", "unexpected_effective_url", "invalid_utf8",
    "robots_unavailable", "robots_disallowed", "method_not_allowed",
    "http_status", "unexpected_content_type", "invalid_search_query",
    "invalid_search_json", "search_business_error", "invalid_search_response",
    "discovery-deadline", "invalid-watchlist", "invalid_watchlist",
    "missing-tracking-config", "invalid-company-registry",
    "invalid-prelisting-track", "invalid-prelisting-company-count",
    "duplicate-or-invalid-prelisting-company",
})


def _discovery_diagnostic(spec: dict, receipt: dict, transport: Any,
                          rss_status: str, rss_count: int, accepted: int) -> dict:
    """A bounded, non-publishing receipt suitable for production job logs."""
    kinds = set()
    for error in receipt.get("errors", []):
        code = str(error).split(":", 1)[0]
        kinds.add(code if code in DIAGNOSTIC_ERROR_CODES else "other-error")
    raw = getattr(transport, "receipts", None)
    requests = raw if isinstance(raw, list) else None
    robots, pages, curl = Counter(), Counter(), Counter()
    for row in requests or []:
        status = row.get("httpStatus")
        if type(status) is int and 100 <= status <= 599:
            target = robots if str(row.get("url", "")).endswith("/robots.txt") else pages
            target[str(status)] += 1
        exit_code = row.get("curlExit")
        if type(exit_code) is int and 0 <= exit_code <= 255:
            curl[str(exit_code)] += 1
    return {
        "sourceId": spec["id"], "publisher": publisher_for_spec(spec),
        "rssStatus": rss_status if rss_status in {"ok", "partial", "empty", "error"} else "other",
        "rssAccepted": rss_count, "adapterAccepted": accepted,
        "queryCount": receipt.get("queryCount"),
        "sectorIndexPages": receipt.get("sectorIndexPages"),
        "discovered": receipt.get("discovered"),
        "detailAttempts": receipt.get("detailAttempts"),
        "verified": receipt.get("verified"),
        "candidateDecisions": receipt.get("candidateDecisions", {}),
        "errorKinds": sorted(kinds),
        "requestCount": None if requests is None else len(requests),
        "robotsHttpStatuses": dict(robots), "pageHttpStatuses": dict(pages),
        "curlExitCounts": dict(curl),
        "discoveryComplete": False,
    }


def publisher_for_spec(spec: dict) -> str:
    route = ROUTES.get(spec.get("id"))
    if (not route or spec.get("adapter") != "rss"
            or spec.get("sourceCategory") != "media"
            or spec.get("sourceLevel") != "待交叉验证"
            or spec.get("sourceUrl") != route[1]):
        return ""
    return route[0]


def _mentions(title: str, company: dict) -> bool:
    value = unicodedata.normalize("NFKC", title).casefold()
    for raw in [company.get("company", ""), *company.get("aliases", [])]:
        term = unicodedata.normalize("NFKC", str(raw)).strip().casefold()
        if len(term) < 3:
            continue
        if term.isascii():
            if len(term) >= 4 and re.search(
                r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", value
            ):
                return True
        elif term == "速显微":
            if strict._contains_term(value, term):
                return True
        elif term in value:
            return True
    return False


def _audit(source_id: str, ordinal: int, title: str, url: str,
           reason: str, article: dict | None = None, **kwargs: Any) -> None:
    try:
        from .article_candidate_ledger import record_raw
    except ImportError:
        from article_candidate_ledger import record_raw
    record_raw(source_id, ordinal, title, url, reason, article,
               parser="venture-media-detail-v1", **kwargs)


def _record_final_selection(source_id: str, inputs: list[dict],
                            outputs: list[dict], crawler: Any) -> None:
    try:
        from .article_candidate_ledger import record_url_selection
    except ImportError:
        from article_candidate_ledger import record_url_selection
    record_url_selection("venture-media-final-selection", source_id,
                         inputs, outputs, crawler)


def configured_companies() -> list[dict]:
    try:
        from .prelisting_company_scope import configured_companies as load
    except ImportError:
        from prelisting_company_scope import configured_companies as load
    return list(load())


def collect_verified_documents(
    spec: dict, crawler: Any, companies: list[dict], transport: Any, day: date,
    *, audit: Callable = _audit, clock: Callable = time.monotonic,
) -> tuple[list[dict], dict]:
    publisher = publisher_for_spec(spec)
    if not publisher:
        raise ValueError("unregistered-media-route")
    started = clock()
    receipt: dict[str, Any] = {
        "adapter": "venture-media-detail-v1", "publisher": publisher,
        "discoveryComplete": False, "queryCount": 0, "discovered": 0,
        "detailAttempts": 0, "verified": 0, "errors": [],
        "requestBudget": 60, "detailBudget": MAX_DETAILS,
        "deadlineSeconds": MAX_SECONDS, "windowDays": 45,
    }
    decisions: Counter = Counter()

    def record(*args: Any, **kwargs: Any) -> None:
        decisions[args[4]] += 1
        audit(*args, **kwargs)

    candidates: list[dict] = []
    if publisher == "pedaily":
        # One existing publisher route, four independently reviewed discovery
        # categories, no new source identity or retry of denied surfaces.
        index = "https://news.pedaily.cn/"
        receipt["sectorIndexPages"] = 0
        receipt["sectorIndexBudget"] = len(strict.PEDAILY_SECTOR_ROOTS) * strict.PEDAILY_CHIP_MAX_PAGES
        receipt["scope"] = "homepage-plus-four-sectors-first-five-pages"
        receipt["sectorPagesByRoot"] = {root: 0 for root in strict.PEDAILY_SECTOR_ROOTS}
        try:
            if clock() - started >= MAX_SECONDS:
                raise ValueError("discovery-deadline")
            body = transport.request(index)
            candidates = strict.discover_detail_candidates(index, body, publisher)
            # Round-robin across roots before following deeper pages so a
            # deadline cannot spend the entire scan on one category.
            pending = {root: root for root in strict.PEDAILY_SECTOR_ROOTS}
            for _ in range(strict.PEDAILY_CHIP_MAX_PAGES):
                for root in strict.PEDAILY_SECTOR_ROOTS:
                    index = pending.get(root)
                    if not index:
                        continue
                    if clock() - started >= MAX_SECONDS:
                        raise ValueError("discovery-deadline")
                    body = transport.request(index)
                    receipt["sectorIndexPages"] += 1
                    receipt["sectorPagesByRoot"][root] += 1
                    candidates.extend(strict.discover_detail_candidates(index, body, publisher))
                    pending[root] = strict.pedaily_sector_next_index_url(index, body)
                if not any(pending.values()):
                    break
        except (ValueError, OSError, RuntimeError) as exc:
            # Fail closed on denied/failed index access; keep collected hints
            # and do not switch to another origin to retry the failed page.
            receipt["errors"].append(str(exc)[:160])
    else:
        # A fixed request limit bounds every run. Rotate the configured list so
        # a deadline cannot permanently starve companies at the end of it.
        selected = list(companies[:MAX_QUERIES])
        if selected:
            offset = day.toordinal() % len(selected)
            selected = selected[offset:] + selected[:offset]
        for company in selected:
            if clock() - started >= MAX_SECONDS:
                receipt["errors"].append("discovery-deadline")
                break
            try:
                receipt["queryCount"] += 1
                result = search_chinaventure(company["company"], transport)
                candidates.extend(result["rows"])
            except (ValueError, OSError, RuntimeError) as exc:
                receipt["errors"].append(str(exc)[:160])
                # Stop access failures or exhausted transport budgets instead
                # of repeating the same failed anonymous surface 42 times.
                break
        receipt["scope"] = "configured-companies-first-search-page"

    receipt["discovered"] = len(candidates)
    unique: dict[str, dict] = {}
    for ordinal, candidate in enumerate(candidates, 1):
        url = strict.canonical_detail_url(candidate.get("url", ""), publisher)
        title = str(candidate.get("title") or "")
        if not url:
            record(spec["id"], ordinal, title, str(candidate.get("url") or ""),
                  "invalid-detail-url", detail_fetch_attempted=False)
        elif not any(_mentions(title, company) for company in companies):
            record(spec["id"], ordinal, title, url, "no-watchlist-title-mention",
                  detail_fetch_attempted=False)
        elif url in unique:
            record(spec["id"], ordinal, title, url, "duplicate-url",
                  detail_fetch_attempted=False)
        else:
            unique[url] = {**candidate, "url": url, "ordinal": ordinal}

    # Hints only rank a bounded detail budget; they never supply an accepted
    # publication date or cause a detail to pass the 45-day check.
    if publisher == "pedaily":
        # URL month/sequence are ordering hints only. The strict detail
        # parser still supplies every accepted date. This prioritizes newer
        # hints if the shared 16-detail budget is exhausted.
        def hint(row):
            match = re.search(r"/([0-9]{6})/([0-9]+)\.shtml$", row["url"])
            return (match[1], int(match[2])) if match else ("", 0)
        ordered = sorted(unique.values(), key=hint, reverse=True)
    else:
        ordered = sorted(unique.values(), key=lambda row: str(
            row.get("dateHint") or row.get("crtTimeLable") or ""), reverse=True)
    articles: list[dict] = []
    for candidate in ordered:
        ordinal, url = candidate["ordinal"], candidate["url"]
        title = str(candidate.get("title") or "")
        if receipt["detailAttempts"] >= MAX_DETAILS or clock() - started >= MAX_SECONDS:
            record(spec["id"], ordinal, title, url, "detail-budget-not-evaluated",
                  detail_fetch_attempted=False)
            continue
        fetched = False
        receipt["detailAttempts"] += 1
        try:
            html = transport.request(url)
            fetched = True
            fields = strict.parse_publisher_detail(url, html)
            result = strict.evaluate_watchlist_candidate(fields, companies, day)
            if not result["eligible"] or len(result["matches"]) != 1:
                reason = result["reason"] if not result["eligible"] else "ambiguous-company"
                record(spec["id"], ordinal, fields["title"], url, reason,
                      detail_fetch_attempted=True, detail_fetch_succeeded=True)
                continue
            name = result["matches"][0]["company"]
            company = next(row for row in companies if row["company"] == name)
            article = crawler._external_article(
                spec, title=fields["title"], summary=fields["body"][:700],
                url=url, published_at=fields["publishedAt"],
                source_name=ROUTES[spec["id"]][2],
                source_level=spec.get("sourceLevel", "待交叉验证"),
                platform=spec.get("platform", "用户媒体来源"),
                company=name, company_slug=company.get("companySlug"),
            )
            if not company.get("companySlug"):
                article.pop("companySlug", None)
            article["collectionEvidence"] = {
                "adapter": "venture-media-detail-v1", "publisher": publisher,
                "discoveryUrl": candidate.get("discoveryUrl", ""),
                "discoveredAutomatically": True,
                "dateEvidence": fields["dateEvidence"],
                "bodySha256": hashlib.sha256(fields["body"].encode()).hexdigest(),
                "htmlSha256": hashlib.sha256(html.encode()).hexdigest(),
            }
            articles.append(article)
            record(spec["id"], ordinal, fields["title"], url, "parser-accepted", article,
                  detail_fetch_attempted=True, detail_fetch_succeeded=True)
        except (ValueError, OSError, RuntimeError) as exc:
            reason = "detail-parse-rejected" if fetched else "detail-fetch-error"
            receipt["errors"].append(str(exc)[:160])
            record(spec["id"], ordinal, title, url, reason,
                  detail_fetch_attempted=True, detail_fetch_succeeded=fetched)
    receipt["verified"] = len(articles)
    receipt["candidateDecisions"] = dict(decisions)
    receipt["errors"] = sorted(set(receipt["errors"]))[:8]
    if publisher == "pedaily":
        # Under the unchanged final source cap, prefer the newest verified
        # publication days. URL hints cannot determine final freshness.
        articles.sort(key=lambda row: str(row.get("publishedAt") or ""), reverse=True)
    return articles, receipt


def crawl_with_venture_media(spec: dict, user_agent: str, crawler: Any,
                            original_crawl: Callable) -> tuple[list[dict], dict]:
    try:
        previous, status = original_crawl(spec, user_agent)
    except (ValueError, OSError, RuntimeError, ParseError) as exc:
        previous = []
        status = crawler._status(spec["id"], spec["name"], "error", 0, 0,
                                 failed=1, error=str(exc))
    transport = None
    try:
        companies = configured_companies()
        day = datetime.now(getattr(crawler, "PUBLICATION_TIMEZONE", timezone.utc)).date()
        transport = PublicTransport(max_requests=60)
        incoming, receipt = collect_verified_documents(
            spec, crawler, companies, transport, day
        )
    except (ValueError, OSError, RuntimeError) as exc:
        incoming, receipt = [], {"adapter": "venture-media-detail-v1",
                                "discoveryComplete": False, "verified": 0,
                                "discovered": 0, "errors": [str(exc)[:160]]}
    # Prefer detail evidence for duplicate URLs; preserve the existing RSS
    # candidates and the original source cap. All downstream gates still run.
    inputs = [*incoming, *previous]
    merged, seen = [], set()
    for article in inputs:
        raw_url = (article.get("source") or {}).get("url")
        url = crawler.normalize_url(str(raw_url)) if raw_url else ""
        if url and url not in seen:
            seen.add(url)
            merged.append(article)
    merged = merged[:max(1, int(spec.get("maxItems", 10)))]
    _record_final_selection(spec["id"], inputs, merged, crawler)
    result = dict(status)
    result["accepted"] = len(merged)
    result["scanned"] = int(result.get("scanned", 0)) + receipt["discovered"]
    result["ventureMediaDiscovery"] = receipt
    if incoming:
        result["status"] = "partial" if receipt["errors"] or status.get("status") in {"error", "partial"} else "ok"
        result.pop("retainedPrevious", None)
        result.pop("retainedPreviousCount", None)
    print("Venture media discovery: " + json.dumps(_discovery_diagnostic(
        spec, receipt, transport, status.get("status", ""), len(previous), len(merged),
    ), ensure_ascii=True, sort_keys=True), flush=True)
    return merged, result
