#!/usr/bin/env python3
"""Read-only paired search/native-route pilot for two reviewed publishers.

No source registry or article snapshot is written. Accepted rows are
diagnostic candidates, not publication approvals or financing evidence.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import time
import xml.etree.ElementTree as ET
from collections import Counter
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from unittest.mock import patch

from . import adaptive_public_sources as transport
from . import audit_institution_news_live as institution
from . import article_candidate_ledger as audit
from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from .audit_prelisting_direct_evidence import SameDocumentRedirect
from .audit_article_retention_live import plan_feed_sources

TARGETS = {
    "amd": ("user-source-source-auto-media-newsroom-amd-com-ai",
            "newsroom.amd.com", "https://newsroom.amd.com/rss.xml"),
    "qiming": ("user-source-source-auto-media-qimingvc-com-ai",
               "qimingvc.com", "https://www.qimingvc.com/cn/newsroom"),
}
MAX_BYTES = 4 * 1024 * 1024


def allowed_article(url, host):
    try:
        parts = urlsplit(url)
        return (parts.scheme == "https" and not parts.username and not parts.password
                and parts.port in (None, 443) and bool(parts.path.strip("/"))
                and (parts.hostname == host or
                     bool(parts.hostname and parts.hostname.endswith("." + host))))
    except ValueError:
        return False


def decode_document_payload(payload, url, content_encoding=None, charset=None):
    """Honor the declared encoding; bound both wire and expanded sizes."""
    if len(payload) > MAX_BYTES:
        raise ValueError("response exceeds diagnostic byte budget")
    encoding = (content_encoding or "identity").strip().lower()
    if encoding == "gzip":
        if not payload.startswith(b"\x1f\x8b"):
            raise ValueError("gzip response lacks gzip signature")
        with gzip.GzipFile(fileobj=io.BytesIO(payload)) as compressed:
            payload = compressed.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError("expanded response exceeds diagnostic byte budget")
    elif encoding != "identity":
        raise ValueError("unsupported response content encoding")
    elif payload.startswith(b"\x1f\x8b"):
        raise ValueError("undeclared gzip response")
    return transport.decode_public_bytes(payload, url, charset)


def fetch_exact(url):
    if urlsplit(url).scheme != "https":
        raise ValueError("HTTPS document required")
    opener = build_opener(SameDocumentRedirect(url))
    request = Request(url, headers={"User-Agent": transport.BROWSER_USER_AGENT,
                                    "Accept-Encoding": "identity"})
    with opener.open(request, timeout=6) as response:
        if response.geturl() != url:
            raise ValueError("unexpected final document URL")
        payload = response.read(MAX_BYTES + 1)
        return decode_document_payload(payload, url, response.headers.get("Content-Encoding"),
                                       response.headers.get_content_charset())


def rss_observation(body, spec, host):
    root = ET.fromstring(body)
    if crawler._xml_local(root.tag) not in {"rss", "feed", "rdf"}:
        raise ValueError("not an RSS or Atom document")
    raw = sum(crawler._xml_local(row.tag) in {"item", "entry"} for row in root.iter())
    ledger = audit.CandidateLedger("paired-route-shadow")
    token = audit.RAW_ACTIVE.set(ledger)
    try:
        rows = crawler.parse_feed_items(body, spec)
    finally:
        audit.RAW_ACTIVE.reset(token)
    urls = {row["source"]["url"] for row in rows}
    eligible = {url for url in urls if allowed_article(url, host)}
    return {
        "rawEntries": raw, "bodySha256": hashlib.sha256(body.encode()).hexdigest(),
        "parserAccepted": len(rows), "strictPublisherUniqueUrls": len(eligible),
        "rawDecisions": dict(Counter(row["parserDecision"] for row in ledger.raw_candidates)),
    }, eligible


def compare_routes(target, spec, native_spec, fetch=fetch_exact, *, detail_limit=5,
                   institution_spec=None, baseline_urls=()):
    source_id, host, direct_url = TARGETS[target]
    search = urlsplit(spec.get("url", ""))
    if (spec.get("id") != source_id or spec.get("allowedHosts") != [host]
            or search.scheme != "https" or search.hostname != "www.bing.com"
            or search.path != "/search" or not 1 <= detail_limit <= 5):
        raise ValueError("unexpected configured search route")
    result = {"target": target, "searchSourceId": source_id,
              "directRoute": direct_url, "publicationAuthorized": False,
              "scope": "bounded-paired-route-diagnostic"}
    started = time.monotonic()
    urls = {}
    baseline_urls = set(baseline_urls)
    # Replay exactly the same fetched publisher documents under the
    # separately configured institution policy. No second network capture
    # or change to the AI/AGI keyword filter is involved.
    documents = {}
    failures = {}

    def captured_fetch(url):
        if url in failures:
            raise failures[url]
        if url not in documents:
            try:
                documents[url] = fetch(url)
            except Exception as exc:
                failures[url] = exc
                raise
        return documents[url]

    for route, url in (("search", spec["url"]), ("direct", direct_url)):
        try:
            if route == "direct" and target == "qiming":
                incoming = []
                ledger = audit.CandidateLedger("paired-route-shadow")
                token = audit.RAW_ACTIVE.set(ledger)
                try:
                    report = institution.run_source("qiming", spec, detail_limit,
                                                    captured_fetch, accepted_rows=incoming)
                finally:
                    audit.RAW_ACTIVE.reset(token)
                eligible = {row["source"]["url"] for row in incoming
                            if allowed_article(row["source"]["url"], host)
                            and institution.detail_url("qiming", row["source"]["url"])}
                result[route] = {
                    "status": ("partial" if report.get("fetched", 0) < report.get("attempted", 0)
                               and report["status"] == "checked" else report["status"]),
                    "discoveredDetailLinks": report.get("discoveredDetailLinks", 0),
                    "attempted": report.get("attempted", 0),
                    "fetched": report.get("fetched", 0),
                    "legacyDateParserAccepted": report.get("legacyAccepted", 0),
                    "parserAccepted": report.get("proposedAccepted", 0),
                    "strictPublisherUniqueUrls": len(eligible),
                    "detailReceipts": report["results"],
                    "rawDecisions": dict(Counter(r["parserDecision"]
                                                 for r in ledger.raw_candidates)),
                }
                urls[route] = eligible
                if institution_spec is not None:
                    if (institution_spec.get("id") != institution.SOURCES["qiming"][0]
                            or not allowed_article(institution_spec.get("sourceUrl", ""), host)):
                        raise ValueError("institution route configuration changed")
                    proposed = institution.shadow_newsroom_spec("qiming", institution_spec)
                    scoped_rows = []
                    scoped_ledger = audit.CandidateLedger("paired-route-shadow")
                    token = audit.RAW_ACTIVE.set(scoped_ledger)
                    try:
                        scoped = institution.run_source("qiming", proposed, detail_limit,
                                                        captured_fetch, accepted_rows=scoped_rows)
                    finally:
                        audit.RAW_ACTIVE.reset(token)
                    scoped_urls = {row["source"]["url"] for row in scoped_rows
                                   if allowed_article(row["source"]["url"], host)
                                   and institution.detail_url("qiming", row["source"]["url"])}
                    result["existingInstitutionPolicy"] = {
                        "status": ("partial" if scoped.get("fetched", 0) < scoped.get("attempted", 0)
                                   and scoped["status"] == "checked" else scoped["status"]),
                        "policySourceId": institution_spec["id"],
                        "proposedSourceId": proposed["id"],
                        "sameCapturedDocuments": True,
                        "attempted": scoped.get("attempted", 0),
                        "fetched": scoped.get("fetched", 0),
                        "parserAccepted": scoped.get("proposedAccepted", 0),
                        "strictPublisherUniqueUrls": len(scoped_urls),
                        "alreadyInBaseline": len(scoped_urls & baseline_urls),
                        "newRelativeToBaseline": len(scoped_urls - baseline_urls),
                        "institutionOnlyUniqueUrls": len(scoped_urls - eligible),
                        "sharedWithAiPolicy": len(scoped_urls & eligible),
                        "detailReceipts": scoped["results"],
                        "rawDecisions": dict(Counter(r["parserDecision"] for r in scoped_ledger.raw_candidates)),
                    }
            else:
                body = fetch(url)
                # Same original search keywords, date parser, host restriction
                # and cap; only the fetched RSS document differs.
                result[route], urls[route] = rss_observation(body, {**spec, "url": url}, host)
                result[route]["status"] = "checked"
                if route == "direct" and target == "amd":
                    if (native_spec.get("id") != "amd-newsroom"
                            or native_spec.get("url") != direct_url
                            or native_spec.get("allowedHosts") != [host]):
                        raise ValueError("reviewed native feed configuration changed")
                    result["existingNativePolicy"], native_urls = rss_observation(body, native_spec, host)
                    result["existingNativePolicy"].update(
                        directAiUrlsAlreadyCovered=len(urls[route] & native_urls),
                        directAiUrlsNotCovered=len(urls[route] - native_urls),
                        alreadyInBaseline=len(native_urls & baseline_urls),
                        newRelativeToBaseline=len(native_urls - baseline_urls),
                    )
        except Exception as exc:
            result[route] = {"status": "error", "errorType": type(exc).__name__,
                             "httpStatus": getattr(exc, "code", None)}
    if "search" in urls and "direct" in urls and all(
            result[r]["status"] == "checked" for r in ("search", "direct")):
        result["directOnlyUniqueUrls"] = len(urls["direct"] - urls["search"])
        result["sharedUniqueUrls"] = len(urls["direct"] & urls["search"])
        result["searchOnlyUniqueUrls"] = len(urls["search"] - urls["direct"])
        result["directAlreadyInBaseline"] = len(urls["direct"] & baseline_urls)
        result["directNewRelativeToBaseline"] = len(urls["direct"] - baseline_urls)
    result["elapsedSeconds"] = round(time.monotonic() - started, 3)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=tuple(TARGETS), required=True)
    args = parser.parse_args()
    result = {}
    def run():
        specs, _ = plan_feed_sources(crawler.load_config())
        by_id = {row["id"]: row for row in specs}
        baseline = {crawler.normalize_url(row.get("source", {}).get("url", ""))
                    for row in crawler.load_existing_payload().get("articles", [])}
        result.update(compare_routes(args.target, by_id[TARGETS[args.target][0]],
                                     by_id.get("amd-newsroom", {}),
                                     institution_spec=by_id.get(institution.SOURCES["qiming"][0]),
                                     baseline_urls=baseline))
        return 0
    with patch.object(crawler, "main", side_effect=run):
        entry.main()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result.get("direct", {}).get("status") != "checked")


if __name__ == "__main__":
    raise SystemExit(main())
