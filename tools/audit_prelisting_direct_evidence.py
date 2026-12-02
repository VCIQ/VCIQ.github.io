#!/usr/bin/env python3
"""Read-only direct-evidence pilot for three reviewed watchlist source URLs.

These are explicitly selected evidence documents, not an automatically
resolved RSS batch, an exhaustive news crawl or verified financing events.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

try:
    from . import crawl_articles as crawler
    from . import crawl_with_tracking as tracking
    from . import audit_institution_news_live as institution
    from . import adaptive_public_sources as transport
    from .article_candidate_ledger import private_ledger_path, write_private_ledger
    from .validate_prelisting_track_routes import TARGETS, validate
except ImportError:
    import crawl_articles as crawler
    import crawl_with_tracking as tracking
    import audit_institution_news_live as institution
    import adaptive_public_sources as transport
    from article_candidate_ledger import private_ledger_path, write_private_ledger
    from validate_prelisting_track_routes import TARGETS, validate


EVIDENCE = (
    {"company": "凌川科技", "kind": "publisher-article", "parser": "qiming",
     "url": "https://www.qimingvc.com/en/node/7704",
     "markers": ("凌川科技", "10亿元", "B轮融资", "联合领投")},
    {"company": "仁烁光能", "kind": "university-article", "parser": "nju",
     "url": "https://eng.nju.edu.cn/d5/e5/c4967a841189/page.htm",
     "markers": ("仁烁光能", "钙钛矿", "22%")},
    {"company": "DeepSeek", "kind": "repository-update", "parser": "readme",
     "url": "https://raw.githubusercontent.com/DeepSeek-ai/FlashMLA/main/README.md",
     "markers": ("Update of Ascend Attention Kernels", "98.5%", "Ascend 950")},
)
MAX_BYTES = 2_000_000


def watched_names(config):
    validate(config)
    return {name for track in config["tracks"]
            if track.get("slug") in TARGETS and track.get("enabled", True)
            for name in track["sampleCompanies"]}


def inventory(config, official):
    """Exact registry-name/alias matches are leads, not verified live coverage."""
    names = watched_names(config)
    matches = set()
    for row in official.get("companies", []):
        if not row.get("newsUrls"):
            continue
        aliases = {str(v).strip().casefold() for v in [row.get("name"), *row.get("aliases", [])]}
        matches.update(name for name in names if name.casefold() in aliases)
    seeded = {row["company"] for row in EVIDENCE} & names
    return {"watchlistCompanies": len(names), "selectedDirectEvidenceCompanies": len(seeded),
            "registryExactMatchCompanies": len(matches),
            "registryExactMatchNames": sorted(matches),
            "remainingWithoutSelectedEvidence": len(names - seeded)}


class NjuDateParser(crawler.ArticleHTMLParser):
    DATE_CONTAINER_NAMES = {"arti_update"}


def valid_date(value):
    return value if crawler.normalize_date(value) == value else None


def extract_evidence(spec, body):
    """Require explicit source-specific date and marker evidence; fail closed."""
    parser = spec["parser"]
    date_value = None
    text = ""
    title = ""
    if parser in {"qiming", "nju"}:
        page = NjuDateParser() if parser == "nju" else crawler.ArticleHTMLParser()
        page.feed(body)
        title = page.text("h1") or page.text("h2")
        if parser == "qiming":
            date_value = institution.qiming_date(spec["url"], body)
        else:
            dates = set()
            for value in page.date_values:
                match = re.fullmatch(r"发布时间\s*[：:]\s*(\d{4}-\d{2}-\d{2})", value)
                if not match or not valid_date(match[1]):
                    return {"status": "date-unverified"}
                dates.add(match[1])
            date_value = next(iter(dates)) if len(dates) == 1 else None
        # The selected cases carry their entity and event in the actual
        # article heading, not just a site-wide sidebar or keyword footer.
        text = title
        date_kind = "publisher-publication-date"
    elif parser == "readme":
        # Check a single dated update block in the authoritative README.
        # Do not use repository metadata, crawl time or an unrelated release.
        match = re.search(
            r"(?m)^\s*[-*]\s+\*\*(2026\.11\.26) Update of Ascend Attention Kernels\*\*[^\n]*",
            body,
        )
        if match:
            date_value = valid_date(match[1].replace(".", "-"))
            text = match.group(0)
        date_kind = "repository-update-date"
    else:
        raise ValueError("unsupported direct-evidence parser")
    if not date_value:
        return {"status": "date-unverified"}
    if not all(marker.casefold() in text.casefold() for marker in spec["markers"]):
        return {"status": "entity-or-event-marker-missing", "sourceDate": date_value,
                "dateKind": date_kind}
    return {"status": "source-evidence-observed", "sourceDate": date_value, "dateKind": date_kind,
            "titleSha256": hashlib.sha256(title.encode()).hexdigest() if title else None,
            "matchedMarkers": len(spec["markers"])}


class SameDocumentRedirect(HTTPRedirectHandler):
    def __init__(self, original):
        self.original = urlsplit(original)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme, target.netloc.casefold(), target.path, target.query, target.fragment) != (
            "https", self.original.netloc.casefold(), self.original.path, self.original.query, ""
        ):
            raise ValueError("unexpected evidence-document redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_document(url):
    # Only the exact reviewed public documents may be fetched by this CLI.
    if url not in {row["url"] for row in EVIDENCE}:
        raise ValueError("unreviewed evidence URL")
    opener = build_opener(SameDocumentRedirect(url))
    request = Request(url, headers={"User-Agent": transport.BROWSER_USER_AGENT})
    with opener.open(request, timeout=8) as response:
        payload = response.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError("evidence response exceeds byte budget")
        return transport.decode_public_bytes(payload, url, response.headers.get_content_charset())


def observe(spec, fetch):
    row = {key: spec[key] for key in ("company", "kind", "parser", "url")}
    try:
        body = fetch(spec["url"])
    except Exception as exc:
        row.update(status="fetch-error", errorType=type(exc).__name__)
        return row
    row["bodySha256"] = hashlib.sha256(body.encode()).hexdigest()
    row.update(extract_evidence(spec, body))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    target = private_ledger_path(args.report)
    if target.exists():
        parser.error("use a new diagnostic report filename")
    config = tracking.load_tracking()
    official = json.loads((crawler.ROOT / "config/official_company_sources.json").read_text())
    coverage = inventory(config, official)
    names = watched_names(config)
    if not all(row["company"] in names for row in EVIDENCE):
        raise ValueError("selected evidence outside current watchlist")
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda spec: observe(spec, fetch_document), EVIDENCE))
    report = {"kind": "direct-evidence-shadow-pilot", "observedAt": datetime.now(UTC).isoformat(),
              "coverage": coverage, "observations": rows, "snapshotPublished": False,
              "observedEvidence": sum(r["status"] == "source-evidence-observed" for r in rows),
              "note": "Direct evidence observations, not automated RSS resolution, event truth verification or published articles."}
    write_private_ledger(target, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report["observedEvidence"] != len(EVIDENCE))


if __name__ == "__main__":
    raise SystemExit(main())
