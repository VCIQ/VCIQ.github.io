"""Use Sogou discovery only when no account-scoped public index is configured.

Configured public indexes follow their own bounded route: detail resolver first,
then at most two title lookups.  Running broad Sogou discovery ahead of that
route used to spend up to ten redirect requests and could trip the shared CAPTCHA
circuit breaker before the bounded compatibility layer was reached.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any
import re
from urllib.error import HTTPError

try:
    from . import article_candidate_ledger
    from . import wechat_sogou_index
    from . import wechat_source_registry
except ImportError:
    import article_candidate_ledger
    import wechat_sogou_index
    import wechat_source_registry


def _is_recent(value: Any, max_age_days: int, crawler: Any) -> bool:
    normalized = crawler.normalize_date(value)
    if not normalized:
        return True
    try:
        published = datetime.fromisoformat(normalized).date()
    except ValueError:
        return True
    return published >= datetime.now(UTC).date() - timedelta(days=max_age_days)


def _status(
    spec: dict[str, Any],
    status: str,
    scanned: int,
    accepted: int,
    failed: int,
    *,
    error: str | None = None,
    provider: str = "sogou-weixin",
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": spec["id"],
        "name": spec["name"],
        "status": status,
        "scanned": scanned,
        "accepted": accepted,
        "failed": failed,
        "platform": "微信",
        "discoveryProvider": provider,
    }
    if error:
        result["error"] = error
    return result


def _failure_kind(error: Any) -> str:
    """Expose a bounded reason code, not raw exception text or signed URLs."""
    if not error:
        return ""
    if isinstance(error, HTTPError):
        code = error.code
    else:
        message = str(error).casefold()
        match = re.search(r"http(?:\s+error|\s+status)?[ :]+(\d{3})", message)
        code = int(match.group(1)) if match else 0
    message = str(error).casefold()
    if "cooldown" in message and ("captcha" in message or "anti-spider" in message):
        return "captcha-cooldown"
    if any(marker in message for marker in ("captcha", "anti-spider", "antispider", "验证码")):
        return "anti-bot"
    if code == 429 or "too many requests" in message or "rate limit" in message:
        return "rate-limited"
    if code in {401, 403}:
        return "access-denied"
    if 500 <= code < 600:
        return "upstream-http-error"
    if 400 <= code < 500:
        return "http-client-error"
    if "certificate" in message or "ssl" in message or "tls" in message:
        return "tls-error"
    if isinstance(error, TimeoutError) or "timed out" in message or "timeout" in message:
        return "timeout"
    if any(marker in message for marker in ("connection", "name resolution", "name or service not known", "network is unreachable")):
        return "network-error"
    if "no verified" in message or "verification" in message:
        return "no-verified-original"
    return "unclassified-error"


def _sogou_diagnostics(
    meta: dict[str, Any],
    discovery_failure: str,
    rejected: Counter[str],
    fetch_failures: Counter[str],
) -> dict[str, Any]:
    scanned = int(meta.get("scanned", 0) or 0)
    return {
        "discoveryOutcome": "failed" if discovery_failure else ("results" if scanned else "empty"),
        "discoveryFailureKind": discovery_failure,
        "searchRows": scanned,
        "resolvedRows": int(meta.get("resolved", 0) or 0),
        "discoveryFailures": int(meta.get("failed", 0) or 0),
        "queryAttemptCount": len(meta.get("queryAttempts") or []),
        "queryFallbackUsed": bool(meta.get("queryFallbackUsed")),
        "candidateRejectCounts": dict(sorted(rejected.items())),
        "originalFetchFailureKinds": dict(sorted(fetch_failures.items())),
    }


def install(wechat: Any) -> None:
    original_crawl = wechat.crawl_wechat_source
    if getattr(original_crawl, "_wechat_sogou_primary", False):
        return

    def crawl_wechat_source(
        spec: dict[str, Any], user_agent: str, crawler: Any
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if spec.get("publicIndexUrls"):
            try:
                articles, original_status = original_crawl(
                    spec,
                    user_agent,
                    crawler,
                )
            except Exception as exc:  # noqa: BLE001 - retain branch diagnostics.
                articles = []
                original_status = _status(
                    spec,
                    "error",
                    0,
                    0,
                    1,
                    error=f"{type(exc).__name__}: {exc}",
                    provider="bing-or-public-index",
                )
            result = dict(original_status)
            result.setdefault("discoveryProvider", "bing-or-public-index")
            result["sogouPrimarySkipped"] = True
            result["publicIndexTitleQueries"] = int(
                spec.get("_publicIndexTitleSearchQueries", 0) or 0
            )
            result["publicIndexTitleRedirects"] = int(
                spec.get("_publicIndexTitleRedirectAttempts", 0) or 0
            )
            result["publicIndexTitleFailureKinds"] = list(
                spec.get("_publicIndexTitleFailureKinds", [])
            )
            if not articles:
                result["status"] = "error"
                result["accepted"] = 0
                result["failed"] = max(1, int(result.get("failed", 0) or 0))
                result["retainedPrevious"] = True
                result.setdefault(
                    "error",
                    "No current-run public-index article passed original-page "
                    "verification; previous snapshot retained",
                )
            return articles, result

        del user_agent
        accepted: list[dict[str, Any]] = []
        seen: set[str] = set()
        failures = 0
        meta: dict[str, Any] = {"scanned": 0, "resolved": 0, "failed": 0}
        sogou_error = ""
        discovery_failure = ""
        rejected: Counter[str] = Counter()
        fetch_failures: Counter[str] = Counter()
        max_items = int(spec.get("maxItems", 6))
        max_age_days = int(spec.get("maxArticleAgeDays", 45))

        try:
            rows, meta = wechat_sogou_index.discover(spec)
            failures += int(meta.get("failed", 0) or 0)
            provider = str(meta.get("provider") or "sogou-weixin")
            for ordinal, row in enumerate(rows, 1):
                direct_url = str(row.get("directUrl") or "")
                def observe(reason: str, article: dict[str, Any] | None = None) -> None:
                    article_candidate_ledger.record_html_attempt(
                        str(spec.get("id") or ""), ordinal, direct_url,
                        reason, article, parser="wechat-sogou-discovery",
                    )
                if not direct_url:
                    rejected["unresolved-original-url"] += 1
                    observe("unresolved-original-url")
                    continue
                if direct_url in seen:
                    rejected["duplicate-original-url"] += 1
                    observe("duplicate-original-url")
                    continue
                observed_account = str(row.get("account") or "")
                if (
                    observed_account
                    and spec.get("expectedAccounts")
                    and not wechat_source_registry.account_matches(
                        spec, observed_account
                    )
                ):
                    rejected["account-mismatch"] += 1
                    observe("account-mismatch")
                    continue
                if not _is_recent(
                    row.get("publishedAt"), max_age_days, crawler
                ):
                    rejected["discovery-date-stale"] += 1
                    observe("discovery-date-stale")
                    continue
                try:
                    body = wechat.fetch_public_wechat_page(direct_url)
                    article = wechat.parse_wechat_article(
                        spec,
                        direct_url,
                        body,
                        crawler,
                        fallback_title=str(row.get("title") or ""),
                        fallback_summary=str(row.get("summary") or ""),
                        fallback_date=(
                            str(row.get("publishedAt"))
                            if row.get("publishedAt")
                            else None
                        ),
                        **({"audit_ordinal": ordinal}
                           if article_candidate_ledger.RAW_ACTIVE.get() is not None else {}),
                    )
                except Exception as exc:  # noqa: BLE001 - fallback chain handles failure.
                    observe("original-fetch-or-parse-error")
                    failures += 1
                    fetch_failures[_failure_kind(exc) or "unclassified-error"] += 1
                    continue
                if not article:
                    rejected["original-verification-rejected"] += 1
                    observe("original-verification-rejected")
                    continue
                if not _is_recent(
                    article.get("publishedAt"), max_age_days, crawler
                ):
                    rejected["original-date-stale"] += 1
                    observe("original-date-stale", article)
                    continue
                article["wechatDiscoveryProvider"] = provider
                accepted.append(article)
                observe("original-parser-accepted", article)
                seen.add(direct_url)
                if len(accepted) >= max_items:
                    break
        except Exception as exc:  # CAPTCHA/network errors are not bypassed.
            sogou_error = f"{type(exc).__name__}: {exc}"
            discovery_failure = _failure_kind(exc)
            failures += 1

        diagnostics = _sogou_diagnostics(meta, discovery_failure, rejected, fetch_failures)
        if accepted:
            result = _status(
                spec,
                "partial" if failures else "ok",
                int(meta.get("scanned", 0) or 0),
                len(accepted),
                failures,
                error=sogou_error or None,
                provider=str(meta.get("provider") or "sogou-weixin"),
            )
            result["wechatDiscoveryDiagnostics"] = {"sogou": diagnostics}
            return accepted, result

        # Existing Bing/public-index logic remains the conservative fallback.
        fallback_failure = ""
        try:
            fallback_articles, fallback_status = original_crawl(
                spec, crawler.DEFAULT_USER_AGENT, crawler
            )
        except Exception as exc:  # noqa: BLE001 - return a retained snapshot status.
            fallback_failure = _failure_kind(exc)
            fallback_articles = []
            fallback_status = _status(
                spec,
                "error",
                int(meta.get("scanned", 0) or 0),
                0,
                max(1, failures),
                error=f"Sogou: {sogou_error or 'no verified result'}; fallback: {type(exc).__name__}: {exc}",
                provider=str(meta.get("provider") or "sogou-weixin"),
            )

        # Keep branch-level evidence even when the public summary must remain generic.
        fallback_diagnostics = {
            "status": str(fallback_status.get("status") or "unknown"),
            "scanned": 0 if fallback_failure else int(fallback_status.get("scanned", 0) or 0),
            "accepted": len(fallback_articles),
            "failed": 1 if fallback_failure else int(fallback_status.get("failed", 0) or 0),
            "failureKind": fallback_failure or _failure_kind(fallback_status.get("error")),
        }
        branch_diagnostics = {"sogou": diagnostics, "fallback": fallback_diagnostics}
        if fallback_articles:
            result = dict(fallback_status)
            result["wechatDiscoveryDiagnostics"] = branch_diagnostics
            result["discoveryProvider"] = result.get(
                "discoveryProvider", "bing-or-public-index"
            )
            result["sogouScanned"] = int(meta.get("scanned", 0) or 0)
            result["sogouResolved"] = int(meta.get("resolved", 0) or 0)
            return fallback_articles, result

        result = dict(fallback_status)
        result["wechatDiscoveryDiagnostics"] = branch_diagnostics
        result["status"] = "error"
        result["failed"] = max(1, int(result.get("failed", 0) or 0), failures)
        result["retainedPrevious"] = True
        result["discoveryProvider"] = (
            f"{meta.get('provider', 'sogou-weixin')}+fallback"
        )
        result["sogouScanned"] = int(meta.get("scanned", 0) or 0)
        result["sogouResolved"] = int(meta.get("resolved", 0) or 0)
        result["error"] = (
            "No verified public WeChat article passed account and entity checks; "
            "previous snapshot retained"
        )
        return [], result

    setattr(crawl_wechat_source, "_wechat_sogou_primary", True)
    wechat.crawl_wechat_source = crawl_wechat_source
