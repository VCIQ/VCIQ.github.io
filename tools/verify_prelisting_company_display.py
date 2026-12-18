#!/usr/bin/env python3
"""Read-only, bounded public-page evidence for the configured 42 companies.

Only this site's exact snapshot, build provenance and registered company/track
routes are fetched. Visible static anchors are parsed; scripts and preload JSON
are not article-display evidence. No browser interaction is claimed.
"""
from __future__ import annotations

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener

from .article_candidate_ledger import private_ledger_path, write_private_ledger
from .audit_prelisting_direct_evidence import SameDocumentRedirect
from .prelisting_company_scope import ROOT, companies_for, classified_company, title_company_mentions
from .prelisting_index_governance import governance_sha256
from .snapshot_retention import canonical_article_url
from .prelisting_collection_report import digest
from .verify_article_publication import VerificationError, _json, _provenance, _snapshot

BASE = "https://vciq.github.io"
PROVENANCE = BASE + "/build-provenance.json"
ARTICLES = BASE + "/data/articles.json"
INDEX = BASE + "/data/prelisting_independent_index.json"
MAX_BYTES = 16 * 1024 * 1024
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
             "meta", "param", "source", "track", "wbr"}


def fetch_site_bytes(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc != "vciq.github.io" or parts.query or parts.fragment
            or not (url in {PROVENANCE, ARTICLES, INDEX}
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


def _index_expectations(raw, snapshot, snapshot_hash, policy, companies):
    """Validate the expected deployment artifact contract, not publication eligibility."""
    index = _json(raw)
    if (not isinstance(policy, str) or not re.fullmatch(r"[0-9a-f]{64}", policy)
            or index.get("schemaVersion") != 2 or index.get("windowDays") != 45
            or index.get("companyCount") != len(companies)
            or index.get("snapshotSha256") != snapshot_hash
            or index.get("snapshotGeneratedAt") != snapshot.get("generatedAt")
            or index.get("governanceSha256") != policy
            or not isinstance(index.get("rows"), list)
            or index.get("articleCount") != len(index["rows"])
            or len(index["rows"]) > 4200 or len(raw) > 8 * 1024 * 1024):
        raise VerificationError("expected-independent-index-contract-mismatch")
    mapping = {c["company"]: c for c in companies}
    expected = {name: [] for name in mapping}
    snapshot_ids = {a["id"]: a for a in snapshot["articles"]}
    snapshot_urls = {canonical_article_url(a) for a in snapshot["articles"]}
    snapshot_clusters = {a.get("eventClusterId") for a in snapshot["articles"] if a.get("eventClusterId")}
    ids, urls, clusters = set(), set(), set()
    for entry in index["rows"]:
        article, name, origin = entry["article"], entry["company"], entry["origin"]
        aid, url = article["id"], article["source"]["url"]
        canonical, cluster = canonical_article_url(article), article.get("eventClusterId")
        parts = urlsplit(url)
        if (name not in mapping or entry["trackSlug"] != mapping[name]["trackSlug"]
                or classified_company(article, companies) != name
                or origin not in {"snapshot", "capacity", "history"}
                or not isinstance(aid, str) or not aid or not canonical
                or parts.scheme not in {"http", "https"} or not parts.hostname
                or parts.username or parts.password
                or aid in ids or canonical in urls or (cluster and cluster in clusters)
                or (origin == "snapshot" and snapshot_ids.get(aid) != article)
                or (origin != "snapshot" and (aid in snapshot_ids or canonical in snapshot_urls
                    or (cluster and cluster in snapshot_clusters)))):
            raise VerificationError("expected-independent-index-row-mismatch")
        ids.add(aid)
        urls.add(canonical)
        if cluster:
            clusters.add(cluster)
        expected[name].append(url)
    return expected


def verify_company_display(config, registry, expected_commit, expected_snapshot_bytes, *,
                           fetch=fetch_site_bytes, expected_index_bytes=None,
                           expected_governance_sha256=None):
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
    index_expected = None
    if expected_index_bytes is not None:
        report["independentIndex"] = {"expectedIndexSha256": digest(expected_index_bytes),
            "deployedIndexSha256": None, "governanceSha256": expected_governance_sha256,
            "bytesVerified": False, "allOriginalLinksVerified": False,
            "expectedCompanyCoverage": None, "verifiedCompanyCoverage": None}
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
        if expected_index_bytes is not None:
            index_expected = _index_expectations(expected_index_bytes, expected_snapshot,
                                                 expected_hash, expected_governance_sha256, companies)
            info = report["independentIndex"]
            info["expectedCompanyCoverage"] = sum(bool(v) for v in index_expected.values())
            info["expectedArticleCount"] = sum(map(len, index_expected.values()))
            deployed_index = fetch(INDEX)
            info["deployedIndexSha256"] = digest(deployed_index)
            if deployed_index != expected_index_bytes:
                raise VerificationError("deployed-independent-index-bytes-mismatch")
            info["bytesVerified"] = True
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
    urls = sorted(set(routes.values()) | ({BASE + "/technology/" + c["trackSlug"] + "/"
                                              for c in companies} if index_expected is not None else set()))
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
    if index_expected is not None:
        for company, row in zip(companies, report["perCompany"]):
            required = set(index_expected[company["company"]])
            track = pages[BASE + "/technology/" + company["trackSlug"] + "/"].get("parsed")
            page = pages[routes[company["company"]]].get("parsed")
            both = (page.links & track.links) if page and track else set()
            row["independentIndexExpectedCount"] = len(required)
            row["independentIndexObservedCount"] = len(required & both) if page and track else None
            row["independentIndexLinksVerified"] = bool(
                page and track and row["companyVisible"]
                and title_company_mentions(" ".join(track.text), [company])
                and required <= both)
        if not all(row["independentIndexLinksVerified"] for row in report["perCompany"]):
            report["errors"].append("independent-index-original-links-or-track-missing")
    try:
        if index_expected is not None:
            if fetch(ARTICLES) != expected_snapshot_bytes or fetch(INDEX) != expected_index_bytes:
                raise VerificationError("independent-index-or-snapshot-changed-during-capture")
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
    if index_expected is not None:
        info = report["independentIndex"]
        info["allOriginalLinksVerified"] = bool(report["passed"])
        if report["stableDeploymentVerified"]:
            info["verifiedCompanyCoverage"] = sum(
                row["independentIndexLinksVerified"] and row["independentIndexExpectedCount"] > 0
                for row in report["perCompany"])
        else:
            for row in report["perCompany"]:
                row["independentIndexObservedCount"] = None
                row["independentIndexLinksVerified"] = False
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--tracking", type=Path, default=ROOT / "config/user_tracking.json")
    parser.add_argument("--registry", type=Path, default=ROOT / "config/company_registry.json")
    parser.add_argument("--articles", type=Path, default=ROOT / "public/data/articles.json")
    parser.add_argument("--expected-index", type=Path,
                        help="Approved index file from the exact deployed checkout")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    output = private_ledger_path(args.output)
    config_bytes, registry_bytes = args.tracking.read_bytes(), args.registry.read_bytes()
    result = verify_company_display(json.loads(config_bytes), json.loads(registry_bytes),
                                    args.expected_commit, args.articles.read_bytes(),
                                    expected_index_bytes=(args.expected_index.read_bytes()
                                                          if args.expected_index else None),
                                    expected_governance_sha256=(governance_sha256()
                                                                if args.expected_index else None))
    result["configSha256"] = digest(config_bytes)
    result["registrySha256"] = digest(registry_bytes)
    write_private_ledger(output, result)
    print(json.dumps({key: result.get(key) for key in ("kind", "deployedArticlesSha256", "deploymentRunId",
        "canonicalSnapshotVerified", "stableDeploymentVerified", "distinctPagesRequested",
        "companyPagesObserved", "independentIndex", "passed", "errors")}, ensure_ascii=False, indent=2))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
