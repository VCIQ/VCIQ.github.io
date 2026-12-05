#!/usr/bin/env python3
"""Read-only, bounded public-page evidence for the configured 42 companies.

Only this site's exact snapshot, build provenance and registered company/track
routes are fetched. Visible static anchors are parsed; scripts and preload JSON
are not article-display evidence. No browser interaction is claimed.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener

from .article_candidate_ledger import private_ledger_path, write_private_ledger
from .audit_prelisting_direct_evidence import SameDocumentRedirect
from .prelisting_company_scope import ROOT, companies_for, title_company_mentions
from .prelisting_collection_report import digest
from .verify_article_publication import VerificationError, _json, _provenance, _snapshot

BASE = "https://vciq.github.io"
PROVENANCE = BASE + "/build-provenance.json"
ARTICLES = BASE + "/data/articles.json"
MAX_BYTES = 16 * 1024 * 1024
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
             "meta", "param", "source", "track", "wbr"}


def fetch_site_bytes(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc != "vciq.github.io" or parts.query or parts.fragment
            or not (url in {PROVENANCE, ARTICLES}
                    or parts.path.startswith(("/companies/", "/technology/")))):
        raise VerificationError("public-route-out-of-scope")
    request = Request(url, headers={"User-Agent": "VCIQ-publication-verifier/1.0",
                                   "Accept-Encoding": "identity", "Cache-Control": "no-cache"})
    with build_opener(SameDocumentRedirect(url)).open(request, timeout=6) as response:
        if response.status != 200 or response.geturl() != url:
            raise VerificationError("unexpected-public-response")
        if (response.headers.get("Content-Encoding") or "identity").lower() != "identity":
            raise VerificationError("unexpected-public-encoding")
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise VerificationError("public-document-too-large")
        return data


class StaticPage(HTMLParser):
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url, self.links, self.ids, self.text, self.stack = url, set(), set(), [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        inherited = bool(self.stack and self.stack[-1][1])
        style = str(attrs.get("style") or "").replace(" ", "").lower()
        hidden = (inherited or tag in {"head", "script", "style", "template", "noscript"}
                  or "hidden" in attrs or attrs.get("aria-hidden") == "true"
                  or "display:none" in style or "visibility:hidden" in style)
        if tag == "a" and not hidden:
            href = attrs.get("href")
            if isinstance(href, str):
                absolute = urljoin(self.url, href)
                if urlsplit(absolute).scheme in {"http", "https"}:
                    self.links.add(absolute)
            article_id = attrs.get("data-article-id")
            if isinstance(article_id, str) and article_id:
                self.ids.add(article_id)
        if tag not in VOID_TAGS:
            self.stack.append((tag, hidden))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if not (self.stack and self.stack[-1][1]):
            self.text.append(data)


def verify_company_display(config, registry, expected_commit, expected_snapshot_bytes, *, fetch=fetch_site_bytes):
    companies = companies_for(config, registry)
    expected_snapshot = _json(expected_snapshot_bytes)
    expected_count = expected_snapshot.get("articleCount")
    expected_hash = digest(expected_snapshot_bytes)
    _snapshot(expected_snapshot, expected_count)
    report = {"schemaVersion": 1, "kind": "prelisting-company-display",
              "observedAt": datetime.now(UTC).isoformat(),
              "deployedArticlesSha256": None, "deploymentRunId": None,
              "expectedSourceSha": expected_commit, "expectedArticlesSha256": expected_hash,
              "canonicalSnapshotVerified": False, "stableDeploymentVerified": False,
              "browserInteractionTested": False, "perCompany": [], "errors": []}
    before_bytes = None
    try:
        before_bytes = fetch(PROVENANCE)
        before = _provenance(_json(before_bytes), expected_commit)
        report["deploymentBefore"] = {**before, "sha256": digest(before_bytes)}
        deployed = fetch(ARTICLES)
        payload = _json(deployed)
        _snapshot(payload, expected_count)
        report["deployedArticlesSha256"] = digest(deployed)
        if digest(deployed) != expected_hash:
            raise VerificationError("deployed-article-bytes-mismatch")
        report["canonicalSnapshotVerified"] = True
        report["deploymentRunId"] = before["runId"]
    except Exception as error:
        code = str(error) if isinstance(error, VerificationError) else "public-snapshot-or-provenance-failed"
        if isinstance(error, HTTPError):
            error.close()
        report["errors"].append(code)
        report["passed"] = False
        return report

    routes = {company["company"]: BASE + ("/companies/" + company["companySlug"]
              if company["companySlug"] else "/technology/" + company["trackSlug"]) + "/"
              for company in companies}

    def capture(url):
        result = {"pageUrl": url, "fetchedAt": datetime.now(UTC).isoformat(),
                  "status": None, "pageSha256": None}
        try:
            data = fetch(url)
            if not isinstance(data, bytes) or len(data) > MAX_BYTES:
                raise VerificationError("invalid-public-page-bytes")
            parser = StaticPage(url)
            parser.feed(data.decode("utf-8", errors="strict"))
            result.update({"status": 200, "pageSha256": digest(data), "parsed": parser})
        except Exception as error:
            code = getattr(error, "code", None)
            result["status"] = code if type(code) is int else None
            result["error"] = str(error) if isinstance(error, VerificationError) else "public-page-fetch-or-parse-failed"
            if isinstance(error, HTTPError):
                error.close()
        return result

    # At most 42 distinct registered pages; current watchlist-only companies
    # share two track pages, fetched once each rather than once per company.
    urls = sorted(set(routes.values()))
    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = dict(zip(urls, pool.map(capture, urls)))
    snapshot_urls = {row["source"]["url"] for row in payload["articles"]}
    snapshot_ids = {row["id"] for row in payload["articles"]}
    for company in companies:
        capture_result = pages[routes[company["company"]]]
        parser = capture_result.get("parsed")
        visible = bool(parser and title_company_mentions(" ".join(parser.text), [company]))
        report["perCompany"].append({
            "company": company["company"], "companySlug": company["companySlug"],
            "trackSlug": company["trackSlug"],
            "pageKind": "company-profile" if company["companySlug"] else "watchlist-track",
            "companyVisible": visible,
            **{k: v for k, v in capture_result.items() if k != "parsed"},
            "observedArticleIds": sorted(parser.ids & snapshot_ids) if parser else [],
            "observedArticleUrls": sorted(parser.links & snapshot_urls) if parser else [],
            "linkEvidenceScope": "static-anchors-excluding-explicitly-hidden-content",
        })
    try:
        after_bytes = fetch(PROVENANCE)
        after = _provenance(_json(after_bytes), expected_commit)
        report["deploymentAfter"] = {**after, "sha256": digest(after_bytes)}
        if before_bytes != after_bytes:
            raise VerificationError("deployment-changed-during-company-page-capture")
        report["stableDeploymentVerified"] = True
    except Exception as error:
        report["errors"].append(str(error) if isinstance(error, VerificationError) else "final-provenance-fetch-failed")
        if isinstance(error, HTTPError):
            error.close()
    report["observedAt"] = datetime.now(UTC).isoformat()
    report["distinctPagesRequested"] = len(urls)
    report["companyPagesObserved"] = sum(row["status"] == 200 and row["companyVisible"]
                                          for row in report["perCompany"])
    report["passed"] = (not report["errors"] and report["companyPagesObserved"] == len(companies))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--tracking", type=Path, default=ROOT / "config/user_tracking.json")
    parser.add_argument("--registry", type=Path, default=ROOT / "config/company_registry.json")
    parser.add_argument("--articles", type=Path, default=ROOT / "public/data/articles.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    output = private_ledger_path(args.output)
    config_bytes, registry_bytes = args.tracking.read_bytes(), args.registry.read_bytes()
    result = verify_company_display(json.loads(config_bytes), json.loads(registry_bytes),
                                    args.expected_commit, args.articles.read_bytes())
    result["configSha256"] = digest(config_bytes)
    result["registrySha256"] = digest(registry_bytes)
    write_private_ledger(output, result)
    print(json.dumps({key: result.get(key) for key in ("kind", "deployedArticlesSha256", "deploymentRunId",
        "canonicalSnapshotVerified", "stableDeploymentVerified", "distinctPagesRequested",
        "companyPagesObserved", "passed", "errors")}, ensure_ascii=False, indent=2))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
