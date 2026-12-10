"""Bounded anonymous transport and the publisher's public news-search contract.

Search results are URL/title hints only. They do not establish publication dates,
company attribution, source health, quality scores, or permission to publish.
The contract is exposed by chinaventure's search_mob.js, common.js and utils.js;
the mobile search.html template resolves each returned item.url on its own host.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable
from urllib.parse import parse_qsl, quote, urlsplit
from urllib.robotparser import RobotFileParser


USER_AGENT = "VCIQPublicResearch/1.0"
MAX_RESPONSE_BYTES = 512 * 1024
MAX_TIMEOUT_SECONDS = 12
MAX_REQUESTS = 60
SEARCH_URL = "https://esdata.chinaventure.com.cn/search/api/es/search/fulltext/news"
MOBILE_ORIGIN = "https://m.chinaventure.com.cn"
ALLOWED_HOSTS = frozenset({"news.pedaily.cn", "www.pedaily.cn", "m.chinaventure.com.cn", "esdata.chinaventure.com.cn"})
_META_MARKER = b"\nVCIQ_CURL_META\t"
_FORBIDDEN_CHARACTERS = re.compile(r"[\x00-\x20\x7f\\]")


class DiscoveryTransportError(RuntimeError):
    """A bounded failure with a stable machine-readable reason."""

    def __init__(self, code: str, url: str = "", detail: str = "") -> None:
        self.code = code
        self.url = url
        self.detail = detail
        super().__init__(f"{code}: {detail or url}")


@dataclass(frozen=True)
class _Response:
    status: int
    content_type: str
    body: bytes


def _valid_article_path(host: str, path: str) -> bool:
    if host == "news.pedaily.cn":
        match = re.fullmatch(r"/(20\d{2})(\d{2})/\d+\.shtml", path)
        if not match:
            return False
        return 1 <= int(match[2]) <= 12
    if host == "m.chinaventure.com.cn":
        match = re.fullmatch(r"/news/\d+-(20\d{2})(\d{2})(\d{2})-\d+\.html", path)
        if not match:
            return False
        try:
            date(int(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            return False
        return True
    return False


def _validate_url(url: str, method: str) -> Any:
    if not isinstance(url, str) or not url or len(url) > 2048:
        raise DiscoveryTransportError("url_not_allowed")
    if _FORBIDDEN_CHARACTERS.search(url) or "#" in url:
        raise DiscoveryTransportError("url_not_allowed", url)
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise DiscoveryTransportError("url_not_allowed", url) from exc
    host = parts.hostname or ""
    if (
        parts.scheme != "https"
        or host not in ALLOWED_HOSTS
        or parts.username is not None
        or parts.password is not None
        or port not in {None, 443}
        or parts.netloc.lower() not in {host, f"{host}:443"}
        or "%" in parts.path
    ):
        raise DiscoveryTransportError("url_not_allowed", url)
    path = parts.path or "/"
    if path == "/robots.txt":
        allowed = method == "GET" and not parts.query and "?" not in url
    elif host == "esdata.chinaventure.com.cn":
        allowed = (
            path == "/search/api/es/search/fulltext/news"
            and method == "POST"
            and not parts.query
            and "?" not in url
        )
    elif host == "www.pedaily.cn":
        # The www host is used only for these reviewed index paths.
        # Details must remain on news.pedaily.cn; no cross-host fallback.
        allowed = method == "GET" and bool(
            re.fullmatch(r"/(?:i-ai|i107|i109)/(?:[2-5]/)?", path)
        ) and not parts.query and "?" not in url
    else:
        allowed = method == "GET" and (
            path == "/"
            or _valid_article_path(host, path)
            or (host == "news.pedaily.cn" and re.fullmatch(r"/[1-9]\d{0,2}/", path) and int(path.strip("/")) >= 2)
            or (host == "news.pedaily.cn" and re.fullmatch(r"/i-chip/(?:[2-5]/)?", path))
            or (host == "m.chinaventure.com.cn" and path in {"/search.html", "/searchword.html"})
        )
        if parts.query or "?" in url:
            pairs = parse_qsl(parts.query, keep_blank_values=True)
            allowed = (
                allowed
                and host == "m.chinaventure.com.cn"
                and path == "/search.html"
                and len(pairs) == 1
                and pairs[0][0] == "searchword"
                and 1 <= len(pairs[0][1]) <= 80
                and not re.search(r"[\x00-\x1f\x7f]", pairs[0][1])
            )
    if not allowed:
        raise DiscoveryTransportError("url_not_allowed", url)
    return parts


class PublicTransport:
    """HTTPS only; no redirects, credentials, cookies, retries or TLS bypass.

    The request budget includes robots requests and failed requests. A caller may
    reuse one instance across publishers; robots outcomes are cached per origin.
    ``runner`` is injectable for deterministic transport and budget tests.
    """

    def __init__(
        self,
        *,
        max_requests: int = 20,
        timeout_seconds: int = MAX_TIMEOUT_SECONDS,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
        runner: Callable[..., Any] | None = None,
    ) -> None:
        for value, cap, label in (
            (max_requests, MAX_REQUESTS, "max_requests"),
            (timeout_seconds, MAX_TIMEOUT_SECONDS, "timeout_seconds"),
            (max_response_bytes, MAX_RESPONSE_BYTES, "max_response_bytes"),
        ):
            if type(value) is not int or not 1 <= value <= cap:
                raise ValueError(f"{label} must be an integer between 1 and {cap}")
        self.max_requests = max_requests
        self.timeout_seconds = timeout_seconds
        self.max_response_bytes = max_response_bytes
        self.request_count = 0
        self.receipts: list[dict[str, Any]] = []
        self._runner = runner or subprocess.run
        self._robots: dict[str, RobotFileParser | bool | DiscoveryTransportError] = {}

    def _fetch(self, url: str, method: str, payload: dict[str, Any] | None) -> _Response:
        if self.request_count >= self.max_requests:
            raise DiscoveryTransportError("request_budget_exhausted", url)
        body = None
        if payload is not None:
            try:
                body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise DiscoveryTransportError("invalid_request_payload", url) from exc
            if len(body) > 8192:
                raise DiscoveryTransportError("invalid_request_payload", url)
        # --disable is first: a local .curlrc must not add cookies, redirects or -k.
        args = [
            "curl", "--disable", "--silent", "--show-error", "--compressed",
            "--proto", "=https", "--proto-redir", "=https", "--max-redirs", "0",
            "--connect-timeout", str(min(5, self.timeout_seconds)),
            "--max-time", str(self.timeout_seconds),
            "--max-filesize", str(self.max_response_bytes),
            "--user-agent", USER_AGENT,
        ]
        if method == "POST":
            args.extend(["--header", "Content-Type: application/json", "--data-binary", "@-"])
        args.extend(["--write-out", "\nVCIQ_CURL_META\t%{http_code}\t%{content_type}\t%{url_effective}", url])
        self.request_count += 1
        receipt: dict[str, Any] = {"url": url, "method": method, "requestNumber": self.request_count}
        self.receipts.append(receipt)
        try:
            result = self._runner(
                args, input=body, capture_output=True, timeout=self.timeout_seconds + 2, check=False
            )
        except subprocess.TimeoutExpired as exc:
            receipt["outcome"] = "transport_timeout"
            raise DiscoveryTransportError("transport_timeout", url) from exc
        except OSError as exc:
            receipt["outcome"] = "transport_error"
            raise DiscoveryTransportError("transport_error", url) from exc
        receipt["curlExit"] = result.returncode
        if result.returncode:
            code = "response_too_large" if result.returncode == 63 else "transport_error"
            receipt["outcome"] = code
            raise DiscoveryTransportError(code, url)
        output = result.stdout
        if not isinstance(output, bytes):
            receipt["outcome"] = "invalid_transport_receipt"
            raise DiscoveryTransportError("invalid_transport_receipt", url)
        content, marker, metadata = output.rpartition(_META_MARKER)
        if not marker or len(content) > self.max_response_bytes:
            code = "response_too_large" if len(content) > self.max_response_bytes else "invalid_transport_receipt"
            receipt["outcome"] = code
            raise DiscoveryTransportError(code, url)
        try:
            status_text, content_type, effective_url = metadata.decode("utf-8", "strict").split("\t")
            if not re.fullmatch(r"\d{3}", status_text):
                raise ValueError("invalid status")
            status = int(status_text)
        except (UnicodeDecodeError, ValueError) as exc:
            receipt["outcome"] = "invalid_transport_receipt"
            raise DiscoveryTransportError("invalid_transport_receipt", url) from exc
        if effective_url != url:
            receipt["outcome"] = "unexpected_effective_url"
            raise DiscoveryTransportError("unexpected_effective_url", url)
        receipt.update({"httpStatus": status, "contentType": content_type, "bytes": len(content), "outcome": "received"})
        return _Response(status, content_type.split(";", 1)[0].strip().lower(), content)

    @staticmethod
    def _text(response: _Response, url: str) -> str:
        try:
            return response.body.decode("utf-8", "strict")
        except UnicodeDecodeError as exc:
            raise DiscoveryTransportError("invalid_utf8", url) from exc

    def _check_robots(self, url: str, parts: Any) -> None:
        origin = f"https://{parts.netloc.lower()}"
        if origin not in self._robots:
            robots_url = origin + "/robots.txt"
            try:
                response = self._fetch(robots_url, "GET", None)
                if response.status in {404, 410}:
                    self._robots[origin] = True
                elif response.status == 200 and response.content_type == "text/plain":
                    parser = RobotFileParser(robots_url)
                    parser.parse(self._text(response, robots_url).splitlines())
                    self._robots[origin] = parser
                else:
                    raise DiscoveryTransportError("robots_unavailable", robots_url, f"HTTP {response.status}")
            except DiscoveryTransportError as exc:
                self._robots[origin] = exc
        policy = self._robots[origin]
        if isinstance(policy, DiscoveryTransportError):
            raise policy
        if policy is not True and not (
            policy.can_fetch(USER_AGENT, url) and policy.can_fetch("*", url)
        ):
            raise DiscoveryTransportError("robots_disallowed", url)

    def request(self, url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> str:
        if method not in {"GET", "POST"} or (method == "GET" and payload is not None):
            raise DiscoveryTransportError("method_not_allowed", url)
        if method == "POST" and not isinstance(payload, dict):
            raise DiscoveryTransportError("invalid_request_payload", url)
        parts = _validate_url(url, method)
        is_robots = parts.path == "/robots.txt"
        if not is_robots:
            self._check_robots(url, parts)
        response = self._fetch(url, method, payload)
        if is_robots and response.status in {404, 410}:
            return ""
        if response.status != 200:
            raise DiscoveryTransportError("http_status", url, f"HTTP {response.status}")
        expected = (
            {"text/plain"} if is_robots else {"application/json"} if method == "POST"
            else {"text/html", "application/xhtml+xml"}
        )
        if response.content_type not in expected:
            raise DiscoveryTransportError("unexpected_content_type", url, response.content_type)
        return self._text(response, url)


def _search_candidate_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    # search.html uses <a :href="item.url">; preserve that documented resolution.
    if value.startswith("/") and not value.startswith("//"):
        value = MOBILE_ORIGIN + value
    try:
        parts = _validate_url(value, "GET")
    except DiscoveryTransportError:
        return ""
    if parts.hostname != "m.chinaventure.com.cn" or not _valid_article_path(parts.hostname, parts.path):
        return ""
    return value


def search_chinaventure(query: str, transport: PublicTransport) -> dict[str, Any]:
    """Discover one public first-page result set; never promote its date hints."""
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 80 or re.search(r"[\x00-\x1f\x7f]", query):
        raise DiscoveryTransportError("invalid_search_query")
    query = query.strip()
    discovery_url = MOBILE_ORIGIN + "/search.html?searchword=" + quote(query, safe="")
    payload = {
        "data": {
            "keyword": query, "isHighlight": True, "highlightFields": "titleSmart,outline",
            "interceptSize": 30, "fragmentSize": 500,
            "preTags": '<span style="color:#0999F1">', "postTags": "</span>",
            "pageNum": 1, "pageSize": 10, "conditionalIndex": "",
        },
        "serviceId": "002", "serviceType": "0", "serviceVersion": "1.0.0",
        "user": {"userId": ""}, "device": {"useragent": USER_AGENT, "os": "Mac"},
    }
    raw = transport.request(SEARCH_URL, method="POST", payload=payload)
    try:
        result = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise DiscoveryTransportError("invalid_search_json", SEARCH_URL) from exc
    if not isinstance(result, dict) or type(result.get("code")) is not int or result["code"] != 200:
        raise DiscoveryTransportError("search_business_error", SEARCH_URL)
    data = result.get("data")
    if not isinstance(data, dict):
        raise DiscoveryTransportError("invalid_search_response", SEARCH_URL)
    items, total, page = data.get("list"), data.get("total"), data.get("page")
    if (
        not isinstance(items, list) or len(items) > 10
        or type(total) is not int or total < len(items)
        or not isinstance(page, dict)
        or type(page.get("currentPageNum")) is not int or page["currentPageNum"] != 1
        or type(page.get("pageSize")) is not int or page["pageSize"] != 10
        or type(page.get("totalPageNum")) is not int or page["totalPageNum"] < 0
        or page["totalPageNum"] != (total + 9) // 10
    ):
        raise DiscoveryTransportError("invalid_search_response", SEARCH_URL)
    rows: list[dict[str, str]] = []
    rejected: dict[str, int] = {}
    seen: set[str] = set()
    for item in items:
        reason = ""
        if not isinstance(item, dict):
            reason = "invalid_row"
        else:
            url = _search_candidate_url(item.get("url"))
            title = item.get("title")
            if not url:
                reason = "url_not_allowed"
            elif not isinstance(title, str) or not 1 <= len(title.strip()) <= 300 or re.search(r"[<>\x00-\x1f\x7f]", title):
                reason = "invalid_title"
            elif url in seen:
                reason = "duplicate_url"
            else:
                seen.add(url)
                row = {"url": url, "title": title.strip(), "discoveryUrl": discovery_url}
                # Scheduling hint only: never a verified detail publication date.
                hint = item.get("crtTimeLable")
                if isinstance(hint, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", hint):
                    try:
                        date.fromisoformat(hint)
                    except ValueError:
                        pass
                    else:
                        row["dateHint"] = hint
                rows.append(row)
        if reason:
            rejected[reason] = rejected.get(reason, 0) + 1
    return {
        "url": discovery_url, "requestUrl": SEARCH_URL, "query": query, "rows": rows,
        "returned": len(items), "total": total, "page": 1, "pageSize": 10,
        "totalPages": page["totalPageNum"], "queryComplete": len(items) == total,
        "rejectedByReason": rejected,
    }
