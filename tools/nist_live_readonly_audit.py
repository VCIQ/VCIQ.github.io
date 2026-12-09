"""Manual, read-only NIST RSS evidence probe for VCIQ Issue #764.

This command is NEVER scheduled, imported by the publisher, or wired to
sourceStatus. It reads only the official NIST robots.txt and two official
RSS endpoints. No article body, image, description, or full-text is fetched
or stored; only minimal provenance + metadata are emitted to stdout.

Usage (a deliberate one-off research action):
    python -m tools.nist_live_readonly_audit --run-once
    python -m tools.nist_live_readonly_audit --run-once --transport curl

A feed HTTP 200 or published RSS timestamp is NOT a claim of article body
access, independent date verification, redistribution permission or recovery
of an unrelated original media source.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from urllib import error, request, robotparser
from uuid import uuid4

from tools.nist_official_rss_shadow import (
    FEEDS, MAX_BYTES, merge_nist_shadow_reports, project_nist_rss_shadow,
)

ROBOTS_URL = "https://www.nist.gov/robots.txt"
USER_AGENT_TOKEN = "VCIQReadOnlyShadowBot"
USER_AGENT = (
    "VCIQReadOnlyShadowBot/0.1 (+https://github.com/VCIQ/VCIQ.github.io/issues/764)"
)
MAX_ROBOTS_BYTES = 64_000
CONTENT_TYPES = {"application/rss+xml", "application/xml", "text/xml"}


@dataclass(frozen=True)
class EvidenceResponse:
    status: int
    content_type: str
    body: bytes


class RejectRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("redirect rejected: not an approved endpoint")


def fetch_official_endpoint(url: str, byte_limit: int) -> EvidenceResponse:
    """Bounded HTTPS request for *fixed*, allowlisted first-party endpoints.

    Does not accept dynamically discovered URLs or redirects. HTTPS
    certificate validation remains enabled by the standard library; this
    is not independent proof of publisher rights or downstream page access.
    """
    if url not in {*FEEDS, ROBOTS_URL} or byte_limit <= 0:
        raise ValueError("unapproved NIST read-only endpoint")
    req = request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, text/plain"}
    )
    opener = request.build_opener(RejectRedirect())
    try:
        with opener.open(req, timeout=15) as response:
            data = response.read(byte_limit + 1)
            if len(data) > byte_limit:
                raise ValueError("response exceeded strict byte bound")
            return EvidenceResponse(
                status=response.status,
                content_type=response.headers.get("Content-Type", ""),
                body=data,
            )
    except error.HTTPError as exc:
        # Do not retry or bypass access restrictions or anti-bot challenges.
        raise ValueError("HTTP access denied or redirected: " + str(exc.code)) from exc



def fetch_official_endpoint_curl(
    url: str, byte_limit: int, *, runner: Callable = subprocess.run,
) -> EvidenceResponse:
    """Same fixed-endpoint policy using system curl TLS verification.

    Explicit option for macOS Python environments without a configured CA
    trust bundle. Never sets --insecure, follows redirects, or reads ~/.curlrc.
    A nonzero exit status or ambiguous response metadata fails closed.
    """
    if url not in {*FEEDS, ROBOTS_URL} or byte_limit <= 0:
        raise ValueError("unapproved NIST read-only endpoint")
    command = [
        "/usr/bin/curl", "--disable", "--silent", "--show-error", "--fail",
        "--proto", "=https", "--max-redirs", "0", "--retry", "0",
        "--max-time", "15", "--max-filesize", str(byte_limit),
        "--user-agent", USER_AGENT,
        "--header", "Accept: application/rss+xml, text/plain",
        "--write-out",
        "%{stderr}\nVCIQ_HTTP_CODE=%{http_code}\nVCIQ_CONTENT_TYPE=%{content_type}\n",
        url,
    ]
    try:
        result = runner(command, capture_output=True, timeout=20, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise ValueError("curl could not securely fetch the NIST endpoint") from exc
    if result.returncode != 0:
        raise ValueError("curl refused HTTP, TLS, time, or size policy")
    if not isinstance(result.stdout, bytes) or len(result.stdout) > byte_limit:
        raise ValueError("invalid or oversized curl response body")
    if not isinstance(result.stderr, bytes):
        raise ValueError("curl response metadata missing")
    match = re.search(
        rb"VCIQ_HTTP_CODE=(\d{3})\r?\nVCIQ_CONTENT_TYPE=([^\r\n]*)\r?\n?\Z",
        result.stderr,
    )
    if match is None or int(match.group(1)) != 200:
        raise ValueError("curl status or content-type evidence is untrusted")
    return EvidenceResponse(
        status=200,
        content_type=match.group(2).decode("ascii", "strict"),
        body=result.stdout,
    )


def _media_type(response: EvidenceResponse) -> str:
    return response.content_type.split(";", 1)[0].strip().lower()


def collect_nist_readonly_evidence(
    *,
    fetch: Callable[[str, int], EvidenceResponse],
    now: datetime,
    batch_id: str,
) -> dict:
    """One audited, fail-closed snapshot from official NIST RSS endpoints.

    The fetch callback is injectable for network-free CI. A successful
    snapshot proves only that these bytes were observed by the transport.
    """
    if now.tzinfo is None or not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("timezone-aware now and nonempty batch id required")
    robots = fetch(ROBOTS_URL, MAX_ROBOTS_BYTES)
    if robots.status != 200 or _media_type(robots) != "text/plain":
        raise ValueError("robots policy unavailable; no RSS requests allowed")
    if not robots.body or len(robots.body) > MAX_ROBOTS_BYTES:
        raise ValueError("invalid robots policy bytes")
    policy = robotparser.RobotFileParser()
    policy.parse(robots.body.decode("utf-8-sig").splitlines())
    # Require a genuinely parsed wildcard rule, not a comment or an
    # unmatched named bot. Python's robotparser may place User-agent: *
    # either in default_entry or entries depending on its implementation.
    entries = list(policy.entries)
    if policy.default_entry is not None:
        entries.append(policy.default_entry)
    if not any("*" in entry.useragents for entry in entries):
        raise ValueError("robots policy lacks applicable wildcard rules")
    for feed_url in FEEDS:
        if not policy.can_fetch(USER_AGENT_TOKEN, feed_url):
            raise ValueError("robots disallows official RSS path: " + feed_url)

    batch_now = now.astimezone(timezone.utc).isoformat()
    feed_evidence = []
    classified = []
    for feed_url in FEEDS:
        result = fetch(feed_url, MAX_BYTES)
        if result.status != 200:
            raise ValueError("RSS source failed or was blocked: " + feed_url)
        if _media_type(result) not in CONTENT_TYPES:
            raise ValueError("RSS media type invalid or challenge page: " + feed_url)
        if not 0 < len(result.body) <= MAX_BYTES:
            raise ValueError("RSS content empty or exceeds size limit")
        snapshot = project_nist_rss_shadow(
            result.body, feed_url, now=now, http_status=result.status,
            waf_challenge=False,
        )
        classified.append(snapshot)
        feed_evidence.append({
            "source_id": "nist-official-news",
            "collection_endpoint": FEEDS[feed_url],
            "feed_url": feed_url,
            "crawlBatchId": batch_id,
            "fetchedAt": batch_now,
            "httpStatus": 200,
            "contentType": _media_type(result),
            "bytes": len(result.body),
            "sha256": hashlib.sha256(result.body).hexdigest(),
            "classificationCounts": snapshot["classification_counts"],
            "candidateCount": len(snapshot["observations"]),
            "articleBodyVerified": False,
            "publicationAllowed": False,
        })
    merged = merge_nist_shadow_reports(classified)
    observations = []
    for row in merged["observations"]:
        observations.append({
            **row,
            "crawlBatchId": batch_id,
            "fetchedAt": batch_now,
            "publishedAtVerified": False,
            "bodyVerified": False,
            "publisherRightsVerified": False,
            "publicationAllowed": False,
            "originalSourceRecovered": False,
        })
    return {
        "schema_version": 1,
        "mode": "manual-readonly-shadow",
        "crawlBatchId": batch_id,
        "observedAt": batch_now,
        "publisher_source_id": "nist-official-news",
        "robots": {
            "url": ROBOTS_URL,
            "status": robots.status,
            "sha256": hashlib.sha256(robots.body).hexdigest(),
            "allowedEndpoints": list(FEEDS),
            "checkedAt": batch_now,
        },
        "feedEvidence": feed_evidence,
        "observations": observations,
        "conflictingArticleUrls": merged["conflicting_article_urls"],
        "bodyVerified": False,
        "publisherRightsVerified": False,
        "publicationAllowed": False,
        "originalSourceRecovered": False,
        "productionSourceStatusUpdated": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-once", action="store_true",
        help="Manually fetch only NIST robots.txt and two official RSS feeds once",
    )
    parser.add_argument(
        "--transport", choices=("python", "curl"), default="python",
        help="Use explicit system curl TLS transport on macOS if Python CA validation fails",
    )
    args = parser.parse_args(argv)
    if not args.run_once:
        parser.error("no network is used unless --run-once is explicitly passed")
    transport = fetch_official_endpoint if args.transport == "python" else fetch_official_endpoint_curl
    try:
        report = collect_nist_readonly_evidence(
            fetch=transport, now=datetime.now(timezone.utc),
            batch_id="nist-shadow-" + uuid4().hex,
        )
    except (ValueError, OSError, UnicodeError) as exc:
        print("NIST shadow audit refused: " + str(exc), file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
