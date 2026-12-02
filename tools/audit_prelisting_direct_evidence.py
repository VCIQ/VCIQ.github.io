#!/usr/bin/env python3
"""Read-only direct-evidence pilot for reviewed watchlist source URLs.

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
    {"company": "北辰航天", "kind": "transaction-adviser-article", "parser": "deheheng",
     "url": "https://deheheng.com/zhCN/dynamic/news/2124702525044858881",
     "markers": ("北辰航天", "数千万元", "天使++轮融资"),
     "expectedDate": "2026-11-21", "scope": "reported-financing-not-closing-date",
     "priorSourceId": "beichen_legal"},
    {"company": "诺瓦聚变", "kind": "investor-visit-article", "parser": "huacontrol",
     "url": "https://www.thcapital.com.cn/article/371.html",
     "markers": ("诺瓦聚变", "华控基金", "深度调研"),
     "bodyMarkers": ("累计融资24亿元", "此后多轮投资"),
     "expectedDate": "2026-11-04", "scope": "historical-portfolio-context-not-new-round",
     "priorSourceId": "remaining-five-nova-huacontrol"},
    {"company": "芯联动力", "kind": "investor-financing-report", "parser": "zjfh",
     "url": "https://www.zjfh.cn/newsDetail_6_1410",
     "markers": ("芯联动力", "近20亿元", "C轮融资"),
     "bodyMarkers": ("芯联动力科技（绍兴）有限公司", "近20亿元", "C轮"),
     "expectedDate": "2026-11-04", "scope": "reported-round-not-new-investor-participation",
     "priorSourceId": "xin_zhejiang"},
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


def scoped_text(body, marker, *, required_classes=()):
    """One unique text field from an explicit class token; never page-wide dates."""
    class FieldParser(crawler.ArticleHTMLParser):
        DATE_CONTAINER_NAMES = {marker.casefold()}
        def handle_starttag(self, tag, attrs):
            if required_classes:
                classes = set((dict(attrs).get("class") or "").split())
                if not {marker, *required_classes}.issubset(classes):
                    attrs = [(key, " ".join(token for token in (value or "").split()
                                           if token.casefold() != marker.casefold()))
                             if key in {"class", "id"} else (key, value)
                             for key, value in attrs]
            super().handle_starttag(tag, attrs)
    parser = FieldParser()
    parser.feed(body)
    values = set(parser.date_values)
    return next(iter(values)) if len(values) == 1 else ""


def adviser_fields(body):
    """Read the publisher's Next.js article data without executing JavaScript."""
    scripts = re.findall(
        r'<script\b[^>]*\bid=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script\s*>',
        body, re.S | re.I,
    )
    if len(scripts) != 1:
        return "", None, ""
    try:
        stack = [json.loads(scripts[0])]
    except ValueError:
        return "", None, ""
    found = []
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if all(isinstance(node.get(k), str) for k in ("articleTitle", "sendTime", "articleBody")):
                found.append(node)
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    if len(found) != 1:
        return "", None, ""
    row = found[0]
    title = scoped_text(body, "print-sub-title")
    if not title or title != crawler.clean_title(row["articleTitle"]):
        return "", None, ""
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}", row["sendTime"])
    date_value = valid_date(match[1]) if match else None
    return title, date_value, scoped_text(body, "print-body")


def participant_fields(parser, body):
    if parser == "deheheng":
        return adviser_fields(body)
    if parser == "huacontrol":
        title = scoped_text(body, "newsDetTit")
        date_text = scoped_text(body, "newsDeTime")
        match = re.fullmatch(r"发布时间\s*[：:]\s*(\d{4}-\d{2}-\d{2})(?:\s*分享\s*[：:])?", date_text)
        return title, valid_date(match[1]) if match else None, scoped_text(body, "newsDeBot")
    title = scoped_text(body, "t1", required_classes=("f_32", "fbd"))
    date_text = scoped_text(body, "tim")
    match = re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text)
    return title, valid_date(date_text) if match else None, scoped_text(body, "edit")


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
    elif parser in {"deheheng", "huacontrol", "zjfh"}:
        title, date_value, detail = participant_fields(parser, body)
        text = title
        date_kind = "publisher-publication-date"
        if not detail or not all(marker.casefold() in detail.casefold()
                                 for marker in spec.get("bodyMarkers", (spec["company"],))):
            return {"status": "detail-body-unverified"}
    else:
        raise ValueError("unsupported direct-evidence parser")
    if not date_value:
        return {"status": "date-unverified"}
    if spec.get("expectedDate") and date_value != spec["expectedDate"]:
        return {"status": "date-changed-needs-review", "sourceDate": date_value,
                "dateKind": date_kind}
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
    for key in ("scope", "priorSourceId"):
        if key in spec:
            row[key] = spec[key]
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
