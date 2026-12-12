"""Bounded read-only audit of staged public WeChat RSS candidates.

Explicit --live fetches each approved feed once, with TLS verification and no
redirects or retries. Only metadata is emitted; article bodies are not retained.
This tool never changes production configuration, the publication gate or Gold.

The live path streams curl's decompressed stdout directly into an XML target.
It never accumulates a whole response: at most one item tree, a 64 KiB input
chunk and 100 metadata rows are retained. Each item is released on completion.
The 8 MB decompressed-byte limit, XML depth limit and per-item element limit
bound the input and tree size; they are not a claim that peak Python RAM is
exactly 8 MB. fetch_feed remains a bounded byte-returning compatibility helper;
the CLI uses fetch_parsed_feed and does not retain body bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import selectors
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from wechat_link_policy import classify_wechat_article_url

MAX_BYTES = 8_000_000
MAX_ITEMS = 100
READ_CHUNK_BYTES = 64 * 1024
MAX_DIAGNOSTIC_BYTES = 16 * 1024
MAX_XML_DEPTH = 64
MAX_ITEM_ELEMENTS = 20_000
MAX_FEED_TITLE_CHARS = 1024
TOTAL_TIMEOUT_SECONDS = 45.0
MAX_TOTAL_TIMEOUT_SECONDS = 60.0
CONNECT_TIMEOUT_SECONDS = 8.0
FEED_PATHS = {
    "wechat2rss.xlab.app": re.compile(r"/feed/[a-f0-9]{32,64}\.xml"),
    "wechat2rss.bestblogs.dev": re.compile(r"/feed/[a-f0-9]{32,64}\.xml"),
    "raw.githubusercontent.com": re.compile(
        r"/osnsyc/Wechat-Scholar/main/channels/gh_[a-f0-9]{12}\.xml"
    ),
}
MARKER = b"\nVCIQ_HTTP_META:"


def approved_feed(url: str) -> bool:
    try:
        p = urlsplit(url)
        return bool(p.scheme == "https" and not p.username and not p.password
                    and p.port in (None, 443) and not p.query and not p.fragment
                    and p.hostname in FEED_PATHS
                    and FEED_PATHS[p.hostname].fullmatch(p.path))
    except ValueError:
        return False


def _timeout(value: float) -> float:
    value = float(value)
    if not math.isfinite(value) or not 0 < value <= MAX_TOTAL_TIMEOUT_SECONDS:
        raise ValueError("timeout must be positive and at most 60 seconds")
    return value


def _number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value >= 0 else None
    except (TypeError, ValueError):
        return None


def _timings(meta: dict, wall_seconds: float) -> dict:
    milestones = {name: _number(meta.get("time_" + name)) for name in (
        "namelookup", "connect", "appconnect", "pretransfer", "starttransfer", "total"
    )}

    def elapsed(end, begin):
        end, begin = milestones[end], milestones[begin]
        return round(max(0.0, end - begin), 6) if end and begin is not None else None

    return {
        "dnsSeconds": milestones["namelookup"],
        "connectSeconds": elapsed("connect", "namelookup"),
        "tlsSeconds": elapsed("appconnect", "connect"),
        "firstByteWaitSeconds": elapsed("starttransfer", "pretransfer"),
        "transferSeconds": elapsed("total", "starttransfer") if milestones["starttransfer"] else None,
        "curlTotalSeconds": milestones["total"],
        "wallSeconds": round(wall_seconds, 6),
        "milestonesSeconds": milestones,
        "availability": "curl" if meta else "watchdog-only",
    }


def _timeout_phase(timings: dict) -> str:
    values = timings["milestonesSeconds"]
    if values["starttransfer"]:
        return "transfer"
    if values["appconnect"]:
        return "first-byte"
    if values["connect"]:
        return "tls"
    if values["namelookup"]:
        return "connect"
    return "dns-or-connect"


def _stream_curl(url: str, on_chunk, *, timeout_seconds=TOTAL_TIMEOUT_SECONDS) -> dict:
    """Read one approved URL, enforcing limits on *decompressed* stdout.

    One extra byte may be read as an overflow sentinel; it is never passed to
    the parser or stored. curl's --max-filesize remains an additional check on
    the transfer, not the decompressed-size safety boundary. stderr is drained
    concurrently into a bounded tail so diagnostics cannot deadlock the reader.
    The Python deadline includes process startup and gives curl a short grace
    period to emit timings before the independent watchdog terminates it.
    """
    if not approved_feed(url):
        return {"status": "blocked-url", "requests": 0}
    timeout_seconds = _timeout(timeout_seconds)
    curl_timeout = timeout_seconds - min(0.25, timeout_seconds / 10)
    command = [
        "curl", "--disable", "--silent", "--show-error", "--compressed",
        "--proto", "=https", "--max-redirs", "0", "--retry", "0",
        "--connect-timeout", str(min(CONNECT_TIMEOUT_SECONDS, curl_timeout)),
        "--max-time", str(curl_timeout), "--max-filesize", str(MAX_BYTES),
        "--user-agent", "VCIQ-RSS-Audit/1.1",
        "--write-out", "%{stderr}\nVCIQ_HTTP_META:%{json}\n", url,
    ]
    started = time.monotonic()
    deadline = started + timeout_seconds
    bytes_read = 0
    bytes_accepted = 0
    diagnostics = bytearray()
    forced_status = None
    error_type = None
    process = None
    try:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, bufsize=0,
        )
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, "body")
            selector.register(process.stderr, selectors.EVENT_READ, "diagnostics")
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    forced_status = "timeout"
                    break
                for key, _ in selector.select(min(remaining, 0.25)):
                    size = (min(READ_CHUNK_BYTES, MAX_BYTES + 1 - bytes_read)
                            if key.data == "body" else READ_CHUNK_BYTES)
                    chunk = os.read(key.fd, size)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    if key.data == "body":
                        bytes_read += len(chunk)
                        if bytes_read > MAX_BYTES:
                            forced_status = "response-too-large"
                            break
                        bytes_accepted += len(chunk)
                        on_chunk(chunk)
                    else:
                        diagnostics.extend(chunk)
                        if len(diagnostics) > MAX_DIAGNOSTIC_BYTES:
                            del diagnostics[:-MAX_DIAGNOSTIC_BYTES]
                if forced_status:
                    break
        if not forced_status:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                forced_status = "timeout"
            else:
                try:
                    process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    forced_status = "timeout"
    except (OSError, subprocess.SubprocessError) as exc:
        forced_status = "transport-error"
        error_type = type(exc).__name__
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
                # Cleanup is bounded independently; no network retry is made.
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
            for stream in (process.stdout, process.stderr):
                if stream is not None:
                    stream.close()
    _, separator, encoded = bytes(diagnostics).rpartition(MARKER)
    try:
        meta = json.loads(encoded) if separator else {}
        if not isinstance(meta, dict):
            meta = {}
    except (ValueError, UnicodeError):
        meta = {}
    status_value = _number(meta.get("http_code", meta.get("response_code")))
    status = int(status_value) if status_value is not None else 0
    returncode = process.returncode if process is not None else None
    details = {"requests": 1, "httpStatus": status, "curlExitCode": returncode,
               "contentType": str(meta.get("content_type") or "")[:160],
               "bytes": bytes_read, "decompressedByteLimit": MAX_BYTES,
               "decompressedBytesAccepted": bytes_accepted,
               "wireBytes": _number(meta.get("size_download")),
               "timeoutSeconds": timeout_seconds,
               "timings": _timings(meta, time.monotonic() - started)}
    if forced_status:
        details["status"] = forced_status
    elif returncode:
        details["status"] = {60: "tls-verification-failed", 28: "timeout",
                             6: "dns-error", 7: "connection-error",
                             63: "response-too-large"}.get(returncode, "transport-error")
    elif not meta:
        details["status"] = "missing-http-metadata"
    elif 300 <= status < 400:
        details["status"] = "redirect-blocked"
    elif status == 429:
        details["status"] = "rate-limited"
    elif status != 200:
        details["status"] = "http-error"
    else:
        details["status"] = "ok"
    if error_type:
        details["errorType"] = error_type
    if details["status"] == "timeout":
        details["timeoutPhase"] = _timeout_phase(details["timings"])
    return details


def fetch_feed(url: str, *, timeout_seconds=TOTAL_TIMEOUT_SECONDS) -> tuple[bytes, dict]:
    """Compatibility helper; the CLI avoids this bounded whole-body buffer."""
    body = bytearray()
    details = _stream_curl(url, body.extend, timeout_seconds=timeout_seconds)
    return (bytes(body) if details["status"] == "ok" else b""), details


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].casefold()


def child_text(node: ET.Element, *names: str) -> str:
    # Callers provide a semantic preference order: Atom's published date must
    # win over updated even when updated occurs first in the XML document.
    for name in names:
        for child in node:
            if local_name(child.tag) == name:
                value = "".join(child.itertext()).strip()
                if value:
                    return value
    return ""


class TextOnly(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_chars = 0
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip:
            length = len(re.sub(r"\s+", " ", data).strip())
            if length:
                self.text_chars += length + bool(self.text_chars)


def body_chars(value: str) -> int:
    parser = TextOnly()
    parser.feed(value)
    parser.close()
    return parser.text_chars


def parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        result = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        try:
            result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    # Do not invent the source timezone for ambiguous timestamps.
    return result.astimezone(UTC) if result.tzinfo else None


def article_key(url: str) -> str | None:
    if classify_wechat_article_url(url) != "durable":
        return None
    p = urlsplit(url)
    if p.path.startswith("/s/"):
        return "wechat-short:" + p.path[3:]
    params = parse_qs(p.query)
    return "wechat:" + "|".join(params[x][0] for x in ("__biz", "mid", "idx"))


def normalized_name(value: str) -> str:
    return re.sub(r"[^a-z0-9\u3400-\u9fff]", "", value.casefold())


class _FeedAccumulator:
    def __init__(self, spec: dict, observed_at: datetime):
        self.spec = spec
        self.observed_at = observed_at
        self.root_kind = ""
        self.title = ""
        self.raw_items = 0
        self.rows = []
        self.seen = set()
        self.counts = Counter()
        self.latest = None

    def inspect(self, item: ET.Element) -> None:
        counts = self.counts
        link = child_text(item, "link")
        if not link:
            for child in item:
                if local_name(child.tag) == "link" and child.attrib.get("rel", "alternate") == "alternate":
                    link = child.attrib.get("href", "").strip()
                    if link:
                        break
        item_title = child_text(item, "title")
        date_text = child_text(item, "pubdate", "published", "date", "updated")
        published = parse_date(date_text)
        if published and (self.latest is None or published > self.latest):
            self.latest = published
        link_status = classify_wechat_article_url(link)
        key = article_key(link)
        counts["link:" + link_status] += 1
        content = child_text(item, "encoded", "content")
        description = child_text(item, "description", "summary")
        text_length = body_chars(content or description)
        if not published:
            counts["missingOrAmbiguousDate"] += 1
        if published and published > self.observed_at:
            counts["futureDateItems"] += 1
        if text_length >= 200:
            counts["substantiveBodyItems"] += 1
        if key and key in self.seen:
            counts["duplicateArticleItems"] += 1
            return
        if key:
            self.seen.add(key)
        reasons = []
        if not item_title:
            reasons.append("missing-title")
        if link_status != "durable":
            reasons.append("non-durable-or-proxy-link")
        if not published:
            reasons.append("date-review")
        if published and published > self.observed_at:
            reasons.append("future-date")
        candidate_id = hashlib.sha256((self.spec["id"] + "|" + (key or link or item_title)).encode()).hexdigest()[:24]
        self.rows.append({
            "id": candidate_id, "title": item_title[:220], "url": link[:2048],
            "articleKey": key, "publishedAt": published.isoformat() if published else None,
            "linkStructure": link_status, "bodyTextChars": text_length,
            "bodyField": "content" if content else "description" if description else "none",
            "contentSha256": hashlib.sha256((content or description).encode()).hexdigest(),
            "candidateState": "review-required" if reasons else "discovery-candidate",
            "holdReasons": reasons, "originalVerified": False, "factVerified": False,
        })
    def finish(self) -> dict:
        aliases = [self.spec["name"], *self.spec.get("expectedTitleAliases", [])]
        name_matches = normalized_name(self.title) in {normalized_name(n) for n in aliases}
        if not name_matches:
            for row in self.rows:
                row["holdReasons"].insert(0, "feed-name-review")
                row["candidateState"] = "review-required"
        age_days = round((self.observed_at - self.latest).total_seconds() / 86400, 2) if self.latest else None
        return {
            "format": self.root_kind, "feedTitle": self.title,
            "identityStatus": "name-matched" if name_matches else "name-review",
            "rawItems": self.raw_items, "inspectedItems": min(MAX_ITEMS, self.raw_items),
            "truncatedItems": max(0, self.raw_items - MAX_ITEMS), "uniqueArticleKeys": len(self.seen),
            "latestPublishedAt": self.latest.isoformat() if self.latest else None, "latestAgeDays": age_days,
            "freshnessStatus": "unknown" if age_days is None else "future-date" if age_days < 0 else "older-than-30-days" if age_days > 30 else "recent-within-30-days",
            "counts": dict(self.counts), "candidates": self.rows,
        }


class _FeedTarget:
    """Build only the current direct item/entry, never a complete feed tree."""
    def __init__(self, spec: dict, observed_at: datetime, item_consumer=None):
        self.audit = _FeedAccumulator(spec, observed_at)
        # Optional consumers may keep only bounded, provisional derived values.
        # They must not publish until both transport and XML close succeed.
        # The callback sees duplicate items too, before the live tree is cleared.
        self.item_consumer = item_consumer
        self.depth = 0
        self.channel_depth = None
        self.channel_seen = False
        self.item_depth = None
        self.item_elements = 0
        self.builder = None
        self.title_depth = None
        self.title_parts = []
        self.title_chars = 0

    def start(self, tag, attrs):
        self.depth += 1
        if self.depth > MAX_XML_DEPTH:
            raise ValueError("XML nesting limit exceeded")
        kind = local_name(tag)
        if self.depth == 1:
            if kind not in ("rss", "feed"):
                raise ValueError("unsupported feed root")
            self.audit.root_kind = kind
            if kind == "feed":
                self.channel_depth = 1
                self.channel_seen = True
            return
        if self.item_depth is not None:
            if self.builder is not None:
                self.item_elements += 1
                if self.item_elements > MAX_ITEM_ELEMENTS:
                    raise ValueError("XML item element limit exceeded")
                self.builder.start(tag, attrs)
            return
        if self.audit.root_kind == "rss" and self.depth == 2 and kind == "channel":
            if self.channel_seen:
                raise ValueError("multiple RSS channels rejected")
            self.channel_depth = 2
            self.channel_seen = True
        elif self.channel_depth is not None and self.depth == self.channel_depth + 1:
            item_kind = "item" if self.audit.root_kind == "rss" else "entry"
            if kind == item_kind:
                self.audit.raw_items += 1
                self.item_depth = self.depth
                if self.audit.raw_items <= MAX_ITEMS:
                    self.builder = ET.TreeBuilder()
                    self.item_elements = 1
                    self.builder.start(tag, attrs)
            elif kind == "title" and not self.audit.title:
                self.title_depth = self.depth
                self.title_chars = 0

    def data(self, value):
        if self.builder is not None:
            self.builder.data(value)
        elif self.title_depth is not None:
            if self.title_chars + len(value) > MAX_FEED_TITLE_CHARS:
                raise ValueError("feed title limit exceeded")
            self.title_parts.append(value)
            self.title_chars += len(value)

    def end(self, tag):
        if self.item_depth is not None:
            if self.builder is not None:
                self.builder.end(tag)
            if self.depth == self.item_depth:
                if self.builder is not None:
                    item = self.builder.close()
                    self.builder = None
                    try:
                        self.audit.inspect(item)
                        if self.item_consumer is not None:
                            self.item_consumer(item)
                    finally:
                        item.clear()
                self.item_depth = None
        elif self.title_depth is not None and self.depth == self.title_depth:
            self.audit.title = "".join(self.title_parts).strip()
            self.title_parts.clear()
            self.title_depth = None
        if self.channel_depth is not None and self.depth == self.channel_depth:
            self.channel_depth = None
        self.depth -= 1

    def doctype(self, name, pubid, system):
        # A parser callback catches split tokens and UTF-16 declarations too.
        raise ValueError("XML size/declaration rejected")

    def close(self):
        if not self.channel_seen:
            raise ValueError("RSS channel missing")
        return self.audit.finish()


class StreamingFeedParser:
    def __init__(self, spec: dict, observed_at: datetime, *, item_consumer=None):
        self.target = _FeedTarget(spec, observed_at, item_consumer=item_consumer)
        self.parser = ET.XMLParser(target=self.target)
        self.bytes_accepted = 0

    def feed(self, chunk: bytes):
        if self.bytes_accepted + len(chunk) > MAX_BYTES:
            raise ValueError("XML size/declaration rejected")
        self.bytes_accepted += len(chunk)
        self.parser.feed(chunk)

    def close(self) -> dict:
        return self.parser.close()


def parse_feed(raw: bytes, spec: dict, observed_at: datetime) -> dict:
    """Compatible byte input, parsed incrementally with the live-path limits."""
    if len(raw) > MAX_BYTES:
        raise ValueError("XML size/declaration rejected")
    parser = StreamingFeedParser(spec, observed_at)
    for offset in range(0, len(raw), READ_CHUNK_BYTES):
        parser.feed(raw[offset:offset + READ_CHUNK_BYTES])
    return parser.close()


def fetch_parsed_feed(url: str, spec: dict, observed_at: datetime, *,
                      timeout_seconds=TOTAL_TIMEOUT_SECONDS) -> tuple[dict | None, dict, str | None]:
    parser = StreamingFeedParser(spec, observed_at)
    failure = None

    def consume(chunk):
        nonlocal parser, failure
        if failure is None:
            try:
                parser.feed(chunk)
            except (ET.ParseError, ValueError) as exc:
                failure = str(exc)[:160]
                parser = None

    details = _stream_curl(url, consume, timeout_seconds=timeout_seconds)
    if details["status"] != "ok":
        return None, details, None
    if failure is None:
        try:
            return parser.close(), details, None
        except (ET.ParseError, ValueError) as exc:
            failure = str(exc)[:160]
    return None, details, failure


def run_audit(specs: list[dict], observed_at: datetime, fetch=None, *,
              timeout_seconds=TOTAL_TIMEOUT_SECONDS):
    for spec in specs:
        feed = None
        failure = None
        if fetch is None:
            feed, transport, failure = fetch_parsed_feed(
                spec["url"], spec, observed_at, timeout_seconds=timeout_seconds,
            )
        else:
            # Retain the injected byte-fetch hook used by offline callers.
            raw, transport = fetch(spec["url"])
            if transport["status"] == "ok":
                try:
                    feed = parse_feed(raw, spec, observed_at)
                except (ET.ParseError, ValueError) as exc:
                    failure = str(exc)[:160]
        report = {"sourceId": spec["id"], "configuredName": spec["name"],
                  "feedUrl": spec["url"], "observedAt": observed_at.isoformat(),
                  "productionEnabled": bool(spec.get("enabled")), "transport": transport}
        if transport["status"] == "ok":
            if failure is not None:
                report["status"] = "parse-error"
                report["error"] = failure
            else:
                report["feed"] = feed
                report["status"] = "empty-feed" if feed["rawItems"] == 0 else "parsed"
        else:
            report["status"] = transport["status"]
        yield report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--live", action="store_true", help="fetch each staged public feed once")
    parser.add_argument("--timeout-seconds", type=_timeout, default=TOTAL_TIMEOUT_SECONDS,
                        help="per-source total deadline, at most 60 seconds (default: 45)")
    args = parser.parse_args()
    document = json.loads(args.config.read_text(encoding="utf-8"))
    specs = document["feeds"]
    if not specs or len(specs) > 30 or len({s["id"] for s in specs}) != len(specs):
        raise ValueError("expected 1-30 unique staged sources")
    if any(s.get("enabled") is not False or not approved_feed(s["url"]) for s in specs):
        raise ValueError("only disabled approved public RSS candidates can be audited")
    if not args.live:
        print(json.dumps({"mode": "offline-preflight", "sources": len(specs), "networkRequests": 0}))
        return 0
    observed = datetime.now(UTC)
    totals = Counter()
    for result in run_audit(specs, observed, timeout_seconds=args.timeout_seconds):
        totals[result["status"]] += 1
        print(json.dumps({"type": "source", **result}, ensure_ascii=False), flush=True)
    print(json.dumps({"type": "summary", "observedAt": observed.isoformat(),
                      "sourceCount": len(specs), "statusCounts": dict(totals),
                      "networkRequestsMax": len(specs), "productionWrites": 0,
                      "originalRequests": 0, "factVerificationChanges": 0}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
