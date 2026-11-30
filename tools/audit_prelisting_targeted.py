#!/usr/bin/env python3
"""Second-pass per-company discovery for the PR #692 pre-listing universe.

Read-only: queries each company independently through the production RSS parser,
writes a JSON artifact, and does not commit or publish fetched articles.
"""
from __future__ import annotations

import argparse
import codecs
import hashlib
from email.utils import parsedate_to_datetime
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.request import HTTPRedirectHandler, Request, build_opener
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import crawl_with_source_categories as base  # noqa: E402
from tools import crawl_with_wechat_registry as registry  # noqa: E402
from tools.google_news_url_resolver import resolve_google_news_url  # noqa: E402
from tools.prelisting_event_dedupe import cluster_candidates, extract_investor_mentions, extract_round  # noqa: E402
from tools.prelisting_article_evidence import extract_article_evidence, is_safe_public_http_url  # noqa: E402

TARGETS = ("track-jq5v2n", "track-6l9y0y")
DEFAULT_EXPORT_LIMIT = 30
EXPORT_LIMIT_OVERRIDES = {
    "共绩科技": 30,
    "开源中国": 30,
    "DeepSeek": 50,
    "蓝点触控": 60,
    "脑虎科技": 60,
    "零一万物": 60,
    "原力无限": 60,
}


def export_limit(company: str) -> int:
    return EXPORT_LIMIT_OVERRIDES.get(company, DEFAULT_EXPORT_LIMIT)


def resolution_rotation_offset(run_number: int, company_count: int, *, stride: int = 12) -> int:
    """Rotate the bounded publisher-resolution window across companies by CI run."""
    if company_count <= 0:
        return 0
    return (max(int(run_number), 0) * stride) % company_count


def is_google_news_rate_limit_error(exc: Exception) -> bool:
    """Recognize Google News HTTP 429 so the audit can stop further resolver calls."""
    return getattr(exc, "code", None) == 429 or "HTTP Error 429" in str(exc)


def resolve_google_news_url_with_retry(
    url: str, *, max_attempts: int = 3, base_delay: float = 2.0, max_delay: float = 30.0,
    attempt_log: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Retry transient Google News 429 responses without creating a request storm.

    Honor numeric or HTTP-date Retry-After values, cap each wait, and leave the
    caller's global circuit breaker in charge after the bounded retry budget.
    Non-429 failures are not retried. An optional caller-owned log retains every
    resolver invocation, including 429s followed by successful or unresolved
    returns. An invocation can issue more than one underlying HTTP request.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    attempts = attempt_log if attempt_log is not None else []
    for attempt in range(max_attempts):
        observation: dict[str, Any] = {"attempt": attempt + 1}
        attempts.append(observation)
        try:
            result = resolve_google_news_url(url)
            observation.update({
                "outcome": "resolved" if result.get("resolved") else "unresolved",
                "method": result.get("method"),
            })
            return result
        except Exception as exc:
            close_error = getattr(exc, "close", None)
            if callable(close_error):
                close_error()
            hit_rate_limit = is_google_news_rate_limit_error(exc)
            observation.update({
                "outcome": "rate_limited" if hit_rate_limit else "error",
                "httpStatus": getattr(exc, "code", None),
                "errorType": type(exc).__name__,
            })
            if not hit_rate_limit:
                observation["stopReason"] = "non-429-error"
                raise
            headers = getattr(exc, "headers", None)
            retry_after = headers.get("Retry-After") if headers is not None else None
            observation["retryAfter"] = str(retry_after) if retry_after else None
            delay = None
            server_directed_delay = False
            if retry_after:
                try:
                    delay = float(retry_after)
                    server_directed_delay = True
                except (TypeError, ValueError):
                    try:
                        retry_at = parsedate_to_datetime(str(retry_after))
                        if retry_at.tzinfo is None:
                            retry_at = retry_at.replace(tzinfo=UTC)
                        delay = (retry_at - datetime.now(UTC)).total_seconds()
                        server_directed_delay = True
                    except (TypeError, ValueError, OverflowError):
                        delay = None
            if delay is None or delay < 0:
                delay = base_delay * (2 ** attempt)
                delay = min(delay, max_delay)
            # Never retry earlier than Google's explicit Retry-After value.
            # If the requested cooldown exceeds this run's wait budget, let the
            # caller's circuit breaker preserve the unresolved URL for a later run.
            if server_directed_delay and delay > max_delay:
                observation["stopReason"] = "retry-after-exceeds-wait-budget"
                raise
            if attempt + 1 >= max_attempts:
                observation["stopReason"] = "attempt-budget-exhausted"
                raise
            observation["retryDelaySeconds"] = delay
            time.sleep(delay)
    raise RuntimeError("Google News resolver retry loop exited unexpectedly")


def summarize_resolution_attempts(resolved_cache: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Summarize unique wrapper attempts, never duplicated candidate rows.

    A recovery requires a final publisher URL, not merely a return without an
    exception. Keep the legacy terminal-wrapper count separate from observed
    429 responses. Resolver invocation counts are not HTTP request counts.
    """
    logs = [
        {
            "googleNewsUrl": url,
            "resolved": bool(resolution.get("resolved")),
            "method": resolution.get("method"),
            "attempts": resolution.get("attempts", []),
        }
        for url, resolution in resolved_cache.items()
    ]
    rate_limited_logs = [
        log for log in logs
        if any(attempt.get("outcome") == "rate_limited" for attempt in log["attempts"])
    ]
    return {
        "publisherUrlResolverAttemptCount": sum(len(log["attempts"]) for log in logs),
        "publisherUrlRetryAttemptCount": sum(max(len(log["attempts"]) - 1, 0) for log in logs),
        "publisherUrlObserved429ResponseCount": sum(
            attempt.get("outcome") == "rate_limited"
            for log in logs for attempt in log["attempts"]
        ),
        "publisherUrlRateLimitedWrapperCount": len(rate_limited_logs),
        "publisherUrlRecoveredAfter429Count": sum(log["resolved"] for log in rate_limited_logs),
        "publisherUrlUnresolvedAfter429Count": sum(not log["resolved"] for log in rate_limited_logs),
        "publisherUrlResolutionAttemptLog": logs,
        "publisherUrlRetryTelemetryPolicy": (
            "one entry per unique attempted wrapper; attempts count resolver invocations, "
            "not underlying HTTP requests; recovery requires a resolved publisher URL"
        ),
        "publisherUrlRateLimitResponseCountDefinition": (
            "legacy count of unique wrappers ending in a 429 exception; "
            "use publisherUrlObserved429ResponseCount for all observed 429 responses"
        ),
    }


EVENTS = (
    "融资 OR 投资 OR 战略合作 OR 产品发布 OR 量产 OR 商业化 OR "
    "订单 OR IPO OR 上市辅导 OR 招股 OR 研发进展"
)


def install_adapters() -> None:
    crawler = base.tracking.crawler
    registry.core_official_adapters.install(crawler)
    registry.http_policy_bridge.install(crawler)
    registry.search_index_feed_redirects.install(crawler)
    registry.wechat_fetch_compat.install(registry.wechat_public_sources)
    registry.wechat_registry_bridge.install(registry.wechat_public_sources)
    registry.wechat_original_redirect_bridge.install(
        registry.wechat_public_sources, registry.wechat_registry_bridge
    )
    registry.wechat_index_context_guard.install(registry.wechat_registry_bridge)
    registry.wechat_index_record_fallback.install(
        registry.wechat_public_sources, registry.wechat_registry_bridge
    )
    registry.wechat_sogou_redirect_compat.install(registry.wechat_sogou_index)
    registry.wechat_sogou_link_compat.install(registry.wechat_sogou_index)
    registry.wechat_public_index_title_fallback.install(
        registry.wechat_registry_bridge, registry.wechat_sogou_index
    )
    registry.wechat_public_aggregator.install(registry.wechat_sogou_index)
    registry.wechat_sogou_bridge.install(registry.wechat_public_sources)
    registry.toutiao_public_feed.install(base.tracking)
    registry._install_professional_media()
    registry._install_source_governance()
    registry._install_snapshot_quality()
    base._install_strict_tracking_validation()
    base.tracking_taxonomy.install(base.tracking)
    base.x_rate_limit.install(crawler)
    base.wechat_public_sources.install(base.tracking)
    base.tracking._custom_sources = base._custom_sources
    base._install_generic_adapter()


def normalize(value: Any) -> str:
    import re
    import unicodedata
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"[\s._:：\-—–/／|｜,，;；、&＆+＋()（）\[\]【】]+", "", text)


def article_text(row: dict[str, Any]) -> str:
    source = row.get("source") if isinstance(row.get("source"), dict) else {}
    return " ".join(str(x or "") for x in (
        row.get("title"), row.get("summary"), row.get("company"),
        row.get("sector"), source.get("name")
    ))


def is_financing_or_investment_title(title: str) -> bool:
    """Only extract investor lists from articles whose title reports a capital event."""
    import re
    return bool(re.search(r"(?:融资|投资|入股|增资|收购|并购|获投|获得投资)", str(title or "")))


def classify_subject_role(title: str, company: str) -> str:
    """Conservative title-only role heuristic; never upgrades to verified entity."""
    import re
    title = str(title or "").strip()
    name = re.escape(str(company or "").strip())
    if not name or not title:
        return "unknown"
    # Target company is the recipient/investee in "A invests in B".
    if re.search(rf"(?:投资|入股|收购|并购|增资|战略投资).{{0,18}}{name}", title):
        return "investee"
    # Target company is the investor in "A invests in B".
    if re.search(rf"{name}.{{0,12}}(?:投资|入股|收购|并购|增资|战略投资)", title):
        return "investor"
    # The company is the grammatical subject raising capital.
    if re.search(rf"{name}.{{0,18}}(?:完成|获得|获|融资|募资|新一轮|Pre-[A-Z]|[A-F][轮＋+])", title, re.I):
        return "funding_subject"
    # The company is named as a collaborator/partner, not necessarily event owner.
    if re.search(rf"{name}.{{0,18}}(?:合作|联合|携手|签约|战略伙伴)", title):
        return "partner"
    if name in title:
        return "mentioned"
    return "unknown"


def classify_date_window(value: Any) -> str:
    from datetime import date
    import re
    raw = str(value or "").strip()
    match = re.search(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})?", raw)
    if not match:
        return "date_missing"
    try:
        event_date = date(int(match.group(1)), int(match.group(2)), int(match.group(3) or 1))
    except ValueError:
        return "date_missing"
    age_days = (date.today() - event_date).days
    if age_days < 0:
        return "future_or_invalid"
    return "last_12_months" if age_days <= 365 else "historical"


class _SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_safe_public_http_url(newurl):
            raise ValueError("redirect target is not a public HTTP(S) URL")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _HtmlCharsetProbe(HTMLParser):
    """Read an actual meta declaration without treating comments/scripts as tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.charset: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "meta" or self.charset:
            return
        values = dict(attrs)
        charset = values.get("charset")
        if not charset and str(values.get("http-equiv", "")).lower() == "content-type":
            match = re.search(
                r"""(?:^|;)\s*charset\s*=\s*["']?([^;"'\s]+)""",
                str(values.get("content", "")), re.I,
            )
            charset = match.group(1) if match else None
        if charset:
            self.charset = charset.strip()


def decode_article_html(payload: bytes, http_charset: str | None) -> tuple[str | None, dict[str, Any]]:
    """Decode strictly from BOM, HTTP or HTML declarations; otherwise try UTF-8.

    Never guess a legacy encoding after a failure or replace malformed bytes.
    GB2312/GBK web labels use their GB18030-compatible decoder. The probe reads
    only an ASCII-compatible header window; the full bounded payload is decoded.
    """
    probe = _HtmlCharsetProbe()
    probe.feed(payload[:8192].decode("latin-1"))
    charset = http_charset or probe.charset or "utf-8"
    source = "http-header" if http_charset else "html-meta" if probe.charset else "default-utf-8"
    for marker, bom_charset in (
        (codecs.BOM_UTF8, "utf-8-sig"),
        (codecs.BOM_UTF32_LE, "utf-32"),
        (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF16_LE, "utf-16"),
        (codecs.BOM_UTF16_BE, "utf-16"),
    ):
        if payload.startswith(marker):
            charset, source = bom_charset, "bom"
            break
    diagnostic: dict[str, Any] = {
        "status": "decoded",
        "httpCharset": http_charset,
        "htmlCharset": probe.charset,
        "charsetSource": source,
        "selectedCharset": charset,
        "payloadByteCount": len(payload),
        "payloadSha256": hashlib.sha256(payload).hexdigest(),
    }
    try:
        encoding = codecs.lookup(charset).name
        if encoding in {"gb2312", "gbk"}:
            encoding = "gb18030"
        diagnostic["effectiveCharset"] = encoding
        text = payload.decode(encoding, errors="strict")
    except LookupError as exc:
        diagnostic.update({"status": "unknown_charset", "error": str(exc)[:200]})
        return None, diagnostic
    except UnicodeError as exc:
        diagnostic.update({
            "status": "invalid_bytes",
            "error": str(exc)[:200],
            "byteErrorStart": getattr(exc, "start", None),
            "byteErrorEnd": getattr(exc, "end", None),
        })
        return None, diagnostic
    diagnostic["replacementCharacterCount"] = text.count("\ufffd")
    return text, diagnostic


def fetch_public_article(url: str, *, event_round: str | None = None, reference_date: str | None = None, allow_investor_extraction: bool = True) -> dict[str, Any]:
    if not is_safe_public_http_url(url):
        return {"fetchStatus": "skipped_unsafe_url"}
    request = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; VCIQResearchAudit/1.0)",
        "Accept": "text/html,application/xhtml+xml",
    })
    try:
        opener = build_opener(_SafeRedirectHandler())
        with opener.open(request, timeout=8) as response:
            final_url = response.geturl()
            if not is_safe_public_http_url(final_url):
                return {"fetchStatus": "skipped_unsafe_redirect"}
            content_type = response.headers.get("Content-Type", "").lower()
            if "html" not in content_type:
                return {"fetchStatus": "skipped_non_html", "contentType": content_type[:120]}
            payload = response.read(1_000_001)
            if len(payload) > 1_000_000:
                return {
                    "fetchStatus": "skipped_too_large",
                    "payloadBytesRead": len(payload), "payloadByteLimit": 1_000_000,
                    "fetchedUrl": final_url, "contentType": content_type[:120],
                }
            text, decoding = decode_article_html(payload, response.headers.get_content_charset())
            if text is None:
                return {
                    "fetchStatus": "decode_error",
                    "fetchedUrl": final_url, "contentType": content_type[:120],
                    "articleBody": "", "bodyAvailability": "unavailable",
                    "bodyUnavailableReason": "character_decoding_error",
                    "bodyAvailabilityEvidence": [decoding["status"]],
                    "decoding": decoding,
                    "investorMentionsFromBody": [], "investorsExtractedFromBody": [],
                    "investorExtractionEventRound": event_round,
                    "investorExtractionAllowedByTitle": bool(allow_investor_extraction),
                }
            parsed = extract_article_evidence(text)
            decoding["bodyReplacementCharacterCount"] = parsed.get("articleBody", "").count("\ufffd")
            if decoding["bodyReplacementCharacterCount"]:
                decoding["status"] = "replacement_characters_in_body"
                parsed.update({
                    "bodyAvailability": "unavailable",
                    "bodyUnavailableReason": "decoded_replacement_characters",
                    "bodyAvailabilityEvidence": [decoding["status"]],
                })
            parsed["decoding"] = decoding
            parsed["fetchStatus"] = (
                "decode_error" if decoding["status"] != "decoded"
                else "blocked_challenge"
                if parsed.get("bodyUnavailableReason") == "security_challenge"
                else "unrendered_template"
                if parsed.get("bodyUnavailableReason") == "unrendered_article_template"
                else "unavailable_article_shell"
                if parsed.get("bodyUnavailableReason") == "app_redirect_shell"
                else "fetched"
            )
            parsed["fetchedUrl"] = final_url
            parsed["contentType"] = content_type[:120]
            parsed["investorExtractionEventRound"] = event_round
            parsed["investorExtractionAllowedByTitle"] = bool(allow_investor_extraction)
            parsed["investorMentionsFromBody"] = (
                extract_investor_mentions(parsed.get("articleBody", ""), event_round=event_round, reference_date=reference_date)
                if parsed.get("bodyAvailability") == "available" and allow_investor_extraction else []
            )
            parsed["investorsExtractedFromBody"] = sorted({
                item["name"] for item in parsed["investorMentionsFromBody"]
            })
            parsed["investorBodyExtractionMethod"] = parsed.get("bodyExtractionMethod")
            parsed["canonicalUrlSafe"] = (
                is_safe_public_http_url(parsed["canonicalUrl"])
                if parsed.get("canonicalUrl") else False
            )
            return parsed
    except Exception as exc:
        return {"fetchStatus": "fetch_error", "fetchError": f"{type(exc).__name__}: {exc}"[:200]}


def summarize_article_evidence(companies: list[dict[str, Any]]) -> dict[str, Any]:
    """Count every observed status/method, including unavailable parsed pages.

    A successful HTTP response is not evidence that an article body is usable.
    In particular, a security challenge must not enter the zero-mention sample.
    Unknown future methods are retained instead of disappearing from totals.
    """
    pages = [
        candidate.get("articleEvidence", {})
        for company in companies for candidate in company["candidates"]
    ]
    statuses = Counter(page.get("fetchStatus", "missing") for page in pages)
    methods = Counter(
        page["bodyExtractionMethod"] for page in pages if page.get("bodyExtractionMethod")
    )
    usable = [page for page in pages if page.get("bodyAvailability") == "available"]
    return {
        "publisherArticleFetchCounts": dict(sorted(statuses.items())),
        "publisherBodyExtractionMethods": dict(sorted(methods.items())),
        "publisherParsedPageCount": sum(methods.values()),
        "publisherUsableBodyCount": len(usable),
        "publisherUnavailableBodyCount": sum(
            page.get("bodyAvailability") == "unavailable" for page in pages
        ),
        "publisherUsableBodyZeroMentionCount": sum(
            not page.get("investorMentionsFromBody") for page in usable
        ),
        "publisherInvestorRoleMentionCount": sum(
            len(page.get("investorMentionsFromBody", [])) for page in usable
        ),
        "publisherBodyInvestorExtractionCount": sum(
            bool(page.get("investorsExtractedFromBody")) for page in usable
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="/tmp/prelisting-targeted-audit.json")
    args = parser.parse_args()

    tracking = base.tracking.load_tracking()
    tracks = {
        str(row.get("slug")): row for row in tracking.get("tracks", [])
        if isinstance(row, dict) and row.get("enabled", True) is not False
    }
    companies = []
    for slug in TARGETS:
        row = tracks.get(slug)
        if not row:
            raise SystemExit(f"missing target track {slug}")
        companies.extend((slug, row["name"], name) for name in row.get("sampleCompanies", []))
    if len(companies) != 42 or len({normalize(x[2]) for x in companies}) != 42:
        raise SystemExit("expected exactly 42 unique target companies")

    install_adapters()
    crawler = base.tracking.crawler
    base_config = crawler.load_config()
    merged, sec_specs, active_ids = base.tracking.build_merged_config(base_config, tracking)
    base.tracking._install_runtime_overrides(merged, sec_specs, active_ids)

    specs = []
    for slug, track_name, company in companies:
        query = f'("{company}") ({EVENTS})'
        specs.append({
            "id": f"prelisting-targeted-{slug}-{normalize(company)[:36]}",
            "name": f"{track_name} · {company} · 精准发现",
            "url": base.tracking_taxonomy._google_news_url(query, chinese=True),
            "adapter": "rss",
            "platform": "Google News 中文精准检索",
            "sourceLevel": "待交叉验证",
            "region": "中国",
            "sector": track_name,
            "company": company,
            "keywords": [company],
            "maxItems": export_limit(company),
            "strictTitleKeywords": False,
            "enabled": True,
        })

    user_agent = os.environ.get("SEC_USER_AGENT", "").strip() or crawler.DEFAULT_USER_AGENT
    articles, statuses, errors = crawler._crawl_config_group(specs, user_agent)
    status_map = {str(x.get("id")): x for x in statuses}

    # Resolve a bounded sample per company to publisher URLs. Keep the Google
    # wrapper URL regardless of resolution outcome; resolution is best-effort.
    resolved_cache = {}
    resolution_rate_limited = False
    rate_limited_wrappers: set[str] = set()
    global_resolution_budget = 24
    global_resolution_attempts = 0
    run_number = int(os.environ.get("GITHUB_RUN_NUMBER", "0") or 0)
    resolution_rotation_stride = 12
    resolution_rotation = resolution_rotation_offset(run_number, len(companies), stride=resolution_rotation_stride)
    resolution_companies = companies[resolution_rotation:] + companies[:resolution_rotation]
    company_order = {(slug, normalize(company)): index for index, (slug, _, company) in enumerate(companies)}
    results = []
    for slug, track_name, company in resolution_companies:
        source_id = f"prelisting-targeted-{slug}-{normalize(company)[:36]}"
        status = status_map.get(source_id, {})
        key = normalize(company)
        matches = []
        # Publisher resolution is the expensive/rate-limited stage. The article
        # fetch budget is two pages per company, so resolving more than two
        # wrappers per company adds load without increasing body-evidence yield.
        resolution_attempts = 0
        for row in articles:
            title_key = normalize(row.get("title"))
            company_key = normalize(row.get("company"))
            # Avoid false positives caused by a company name appearing only in
            # a summary, sector label, or publisher name.
            if not key or (key not in title_key and key not in company_key):
                continue
            source = row.get("source") if isinstance(row.get("source"), dict) else {}
            wrapper_url = str(source.get("url") or "")
            resolution = resolved_cache.get(wrapper_url)
            if wrapper_url and resolution is None and resolution_attempts < 2 and global_resolution_attempts < global_resolution_budget and not resolution_rate_limited:
                resolution_attempts += 1
                global_resolution_attempts += 1
                attempt_log: list[dict[str, Any]] = []
                try:
                    resolution = resolve_google_news_url_with_retry(wrapper_url, attempt_log=attempt_log)
                except Exception as exc:  # resolver is best-effort and audited
                    hit_rate_limit = is_google_news_rate_limit_error(exc)
                    error_headers = getattr(exc, "headers", None)
                    retry_after_value = (
                        error_headers.get("Retry-After") if error_headers is not None else None
                    )
                    if hit_rate_limit:
                        resolution_rate_limited = True
                        rate_limited_wrappers.add(wrapper_url)
                    resolution = {
                        "resolved": False,
                        "url": wrapper_url,
                        "method": "resolver-rate-limited" if hit_rate_limit else "resolver-error",
                        "error": f"{type(exc).__name__}: {exc}"[:240],
                        "retryAfter": str(retry_after_value) if retry_after_value else None,
                    }
                resolution["attempts"] = attempt_log
                resolved_cache[wrapper_url] = resolution
                # Avoid hammering Google News when resolving a per-company sample.
                time.sleep(1.0)
            if resolution is None:
                if resolution_rate_limited:
                    method = "not-attempted-global-rate-limit"
                elif global_resolution_attempts >= global_resolution_budget:
                    method = "not-attempted-global-resolution-budget"
                elif resolution_attempts >= 2:
                    method = "not-attempted-company-resolution-limit"
                else:
                    method = "not-attempted-no-wrapper-url"
                resolution = {
                    "resolved": False,
                    "url": wrapper_url,
                    "method": method,
                }
            matches.append({
                "title": row.get("title"),
                "publishedAt": row.get("publishedAt"),
                "googleNewsUrl": wrapper_url,
                "publisherUrl": (resolution or {}).get("url", wrapper_url),
                "publisherUrlResolved": bool((resolution or {}).get("resolved")),
                "publisherDomain": (resolution or {}).get("publisherDomain"),
                "urlResolutionMethod": (resolution or {}).get("method", "not-attempted"),
                "urlResolutionRetryAfter": (resolution or {}).get("retryAfter"),
                "urlResolutionAttempts": (resolution or {}).get("attempts", []),
                "platform": source.get("platform"),
                "sourceLevel": source.get("sourceLevel"),
                "entityMatchBasis": "title-or-company-field",
                "subjectRole": classify_subject_role(str(row.get("title") or ""), company),
                "dateWindow": classify_date_window(row.get("publishedAt")),
                "urlResolutionError": (resolution or {}).get("error"),
            })
        # Fetch at most two publisher pages per company. This is best-effort,
        # bounded, and read-only; RSS discovery remains successful if a publisher
        # blocks automated access.
        fetched_pages = 0
        for candidate in matches:
            publisher_url = candidate.get("publisherUrl") or ""
            if fetched_pages >= 2:
                candidate["articleEvidence"] = {"fetchStatus": "not_attempted_company_limit"}
                continue
            if candidate.get("publisherUrlResolved") and publisher_url:
                candidate["articleEvidence"] = fetch_public_article(
                    publisher_url, event_round=extract_round(candidate["title"]), reference_date=candidate.get("publishedAt"), allow_investor_extraction=is_financing_or_investment_title(candidate["title"])
                )
                canonical = candidate["articleEvidence"].get("canonicalUrl")
                if canonical and candidate["articleEvidence"].get("canonicalUrlSafe"):
                    candidate["publisherCanonicalUrl"] = canonical
                fetched_pages += 1
                time.sleep(0.2)
            else:
                candidate["articleEvidence"] = {"fetchStatus": "not_attempted_unresolved_url"}

        limit = export_limit(company)
        results.append({
            "track": track_name,
            "slug": slug,
            "company": company,
            "routeStatus": status.get("status", "missing"),
            "scanned": int(status.get("scanned", 0) or 0),
            "accepted": int(status.get("accepted", 0) or 0),
            "error": status.get("error"),
            "candidateCount": len(matches),
            "exportLimit": limit,
            "exportedCandidateCount": min(len(matches), limit),
            "truncated": len(matches) > limit,
            # The adapter itself is bounded by maxItems. No extra export
            # truncation does not imply complete search recall.
            "sourceLimitReached": int(status.get("scanned", 0) or 0) >= limit,
            "candidates": matches[:limit],
        })

    # Restore the canonical 42-company order after rotating only the
    # publisher URL resolution window.
    results.sort(key=lambda row: company_order[(row["slug"], normalize(row["company"]))])

    event_candidates = []
    for company_row in results:
        for candidate in company_row["candidates"]:
            event_candidates.append({
                "company": company_row["company"],
                "title": candidate["title"],
                "publishedAt": candidate["publishedAt"],
                "publisherUrl": candidate.get("publisherCanonicalUrl") or candidate["publisherUrl"],
                "googleNewsUrl": candidate["googleNewsUrl"],
                "publisherDomain": candidate["publisherDomain"],
                "publisherUrlResolved": candidate["publisherUrlResolved"],
                "subjectRole": candidate["subjectRole"],
                "investors": candidate.get("articleEvidence", {}).get("investorsExtractedFromBody", []),
                "investorMentions": candidate.get("articleEvidence", {}).get("investorMentionsFromBody", []),
                "eventType": {
                    "funding_subject": "financing",
                    "investor": "investment",
                    "investee": "investment_received",
                    "partner": "partnership",
                    "mentioned": "mention",
                }.get(candidate["subjectRole"], "unclassified"),
            })
    event_groups = cluster_candidates(event_candidates)

    report = {
        "schemaVersion": 1,
        "mode": "read-only-per-company-google-news-zh-discovery",
        "generatedAt": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "gitSha": os.environ.get("GITHUB_SHA", ""),
        "checkoutSha": os.environ.get("GITHUB_SHA", ""),
        "sourceHead": os.environ.get("PRELISTING_SOURCE_HEAD_SHA", ""),
        "checkoutRef": os.environ.get("GITHUB_REF", ""),
        "companyCount": len(results),
        "matchedCompanyCount": sum(x["candidateCount"] > 0 for x in results),
        "emptyCompanyCount": sum(x["candidateCount"] == 0 for x in results),
        "routeErrorCount": sum(x["routeStatus"] == "error" for x in results),
        "publisherUrlResolvedCount": sum(
            candidate["publisherUrlResolved"]
            for company in results for candidate in company["candidates"]
        ),
        "publisherUrlUnresolvedCount": sum(
            not candidate["publisherUrlResolved"]
            for company in results for candidate in company["candidates"]
        ),
        "publisherUrlResolutionAttemptCount": sum(
            candidate.get("urlResolutionMethod") not in {
                "not-attempted-company-resolution-limit",
                "not-attempted-global-rate-limit",
                "not-attempted-global-resolution-budget",
                "not-attempted-no-wrapper-url",
                "not-attempted-beyond-export-limit",
            }
            for company in results for candidate in company["candidates"]
        ),
        "publisherUrlNotAttemptedCount": sum(
            candidate.get("urlResolutionMethod", "").startswith("not-attempted-")
            for company in results for candidate in company["candidates"]
        ),
        "publisherUrlRateLimitTriggered": resolution_rate_limited,
        "publisherUrlResolutionRotationOffset": resolution_rotation,
        "publisherUrlResolutionRotationStride": resolution_rotation_stride,
        "publisherUrlGlobalResolutionBudget": global_resolution_budget,
        "publisherUrlGlobalResolutionAttempts": global_resolution_attempts,
        "publisherUrlGlobalResolutionBudgetSkippedCount": sum(
            candidate.get("urlResolutionMethod") == "not-attempted-global-resolution-budget"
            for company in results for candidate in company["candidates"]
        ),
        "publisherUrlRateLimitResponseCount": len(rate_limited_wrappers),
        **summarize_resolution_attempts(resolved_cache),
        "publisherUrlGlobalRateLimitSkippedCount": sum(
            candidate.get("urlResolutionMethod") == "not-attempted-global-rate-limit"
            for company in results for candidate in company["candidates"]
        ),
        "truncatedCompanyCount": sum(x["truncated"] for x in results),
        "sourceLimitReachedCompanyCount": sum(x["sourceLimitReached"] for x in results),
        "coveragePolicy": "bounded discovery sample; no export truncation is not a complete-recall claim",
        "dateWindowCounts": {
            bucket: sum(
                candidate["dateWindow"] == bucket
                for company in results for candidate in company["candidates"]
            )
            for bucket in ("last_12_months", "historical", "date_missing", "future_or_invalid")
        },
        "subjectRoleCounts": {
            role: sum(
                candidate["subjectRole"] == role
                for company in results for candidate in company["candidates"]
            )
            for role in ("funding_subject", "investor", "investee", "partner", "mentioned", "unknown")
        },
        "entityMatchBasis": "title-or-company-field-only; subjectRole is heuristic, not verified entity resolution",
        "sourceErrors": errors,
        **summarize_article_evidence(results),
        "publisherArticleCanonicalUrlCount": sum(
            bool(candidate.get("publisherCanonicalUrl"))
            for company in results for candidate in company["candidates"]
        ),
        "companies": results,
        "eventCandidateCount": len(event_candidates),
        "eventEvidenceCount": sum(group["candidateCount"] for group in event_groups),
        "duplicateCandidateRowsRemoved": len(event_candidates) - sum(group["candidateCount"] for group in event_groups),
        "proposedEventGroupCount": len(event_groups),
        "eventGroups": event_groups,
        "eventGroupingPolicy": "conservative heuristic; DISCOVERED only; never official confirmation",
        "discoveryOnly": True,
        "officialDisclosureClaimed": False,
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "companyCount": report["companyCount"],
        "matchedCompanyCount": report["matchedCompanyCount"],
        "emptyCompanyCount": report["emptyCompanyCount"],
        "routeErrorCount": report["routeErrorCount"],
        "articleCount": len(articles),
        "report": str(out),
    }, ensure_ascii=False))
    return 1 if errors or len(statuses) != 42 else 0


if __name__ == "__main__":
    raise SystemExit(main())
