#!/usr/bin/env python3
"""Index external research-report links for every enabled listed company.

The crawler uses multiple public, unauthenticated discovery paths:

* Eastmoney's public research-report endpoint when it returns matching records;
* public web/RSS discovery for broker research, investor presentations, annual
  reports, prospectuses and other company-research PDFs;
* the company website recorded in the market-profile snapshot as a preferred
  domain when available.

Only metadata and HTTPS source links are saved. Full PDF copies are never
downloaded or persisted. Discovered links are not a guarantee of availability or a content
verification. A failed or empty refresh retains existing report links.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote_plus, urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

try:
    from tools.research_report_adapters import (
        discover_sec_candidates,
        discover_web_candidates,
        clean_report_title,
        sec_annual_report_title,
        is_rejected_text,
        load_sec_ticker_map,
    )
except ModuleNotFoundError:  # direct execution: python tools/crawl_research_reports.py
    from research_report_adapters import (
        discover_sec_candidates,
        discover_web_candidates,
        clean_report_title,
        sec_annual_report_title,
        is_rejected_text,
        load_sec_ticker_map,
    )

try:
    from tools.research_report_registry import (
        VERIFIED_SEC_REPORT_METADATA,
        load_curated_pdf_candidates,
        load_local_cik_map,
        load_official_websites,
        merge_source_maps,
    )
except ModuleNotFoundError:  # direct execution
    from research_report_registry import (
        VERIFIED_SEC_REPORT_METADATA,
        load_curated_pdf_candidates,
        load_local_cik_map,
        load_official_websites,
        merge_source_maps,
    )


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "user_tracking.json"
MARKET_PROFILE_PATH = ROOT / "public" / "data" / "market_profiles.json"
INDEX_PATH = ROOT / "public" / "data" / "research_reports.json"
REPORT_API = "https://reportapi.eastmoney.com/report/list"
PDF_TEMPLATE = "https://pdf.dfcfw.com/pdf/H3_{info_code}_1.pdf"
BING_RSS = "https://www.bing.com/search?format=rss&q={query}"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
)
MAX_REPORTS_PER_COMPANY = int(os.getenv("RESEARCH_REPORTS_PER_COMPANY", "3"))
MAX_TOTAL_REPORTS = int(os.getenv("RESEARCH_REPORTS_MAX_TOTAL", "48"))
MAX_REPORT_INDEX_BYTES = 2 * 1024 * 1024
MAX_DISCOVERY_BYTES = 3 * 1024 * 1024
MAX_SEARCH_RESULTS = int(os.getenv("RESEARCH_REPORT_SEARCH_RESULTS", "10"))
LOOKBACK_DAYS = int(os.getenv("RESEARCH_REPORT_LOOKBACK_DAYS", "1095"))
WORKERS = max(1, min(6, int(os.getenv("RESEARCH_REPORT_WORKERS", "4"))))
SUPPORTED_MARKETS = {"A股", "港股", "美股"}
US_TICKER = re.compile(r"^[A-Z][A-Z0-9.-]{0,14}$")
PDF_KEYWORDS = (
    "研报",
    "研究报告",
    "公司深度",
    "深度报告",
    "行业研究",
    "招股书",
    "年报",
    "年度报告",
    "业绩演示",
    "投资者演示",
    "research report",
    "equity research",
    "initiation",
    "deep dive",
    "investor presentation",
    "earnings presentation",
    "annual report",
    "prospectus",
    "fact sheet",
)
EXCLUDED_HOST_PARTS = (
    "scribd.com",
    "docin.com",
    "wenku.baidu.com",
    "pan.baidu.com",
    "drive.google.com",
)


def log(message: str) -> None:
    print(f"RESEARCH_REPORT: {message}", flush=True)


def read_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return fallback


def clean_text(value: Any, limit: int = 240) -> str:
    text = html.unescape(re.sub(r"\s+", " ", str(value or ""))).strip()
    return text[:limit]


def safe_slug(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-").lower()
    return normalized or hashlib.sha256(value.encode("utf-8")).hexdigest()[:20]


def canonical_url(value: str) -> str:
    """Normalize identity without removing signed or meaningful query parameters."""
    try:
        parsed = urlparse(html.unescape(str(value or "").strip()))
        if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
            return ""
        return parsed._replace(scheme="https", netloc=parsed.netloc.lower(), fragment="").geturl()
    except ValueError:
        return ""


def normalize_report_metadata(report: dict[str, Any]) -> dict[str, Any]:
    """Repair verified SEC metadata for both new and retained external links."""
    result = dict(report)
    original = canonical_url(result.get("originalPdfUrl", ""))
    metadata = VERIFIED_SEC_REPORT_METADATA.get(original, {})
    if metadata:
        result["title"] = sec_annual_report_title(
            result.get("companyName", ""), metadata["reportDate"]
        )
        result["reportType"] = "年度报告"
        result["sourcePageUrl"] = canonical_url(metadata["sourcePageUrl"])

    alternatives: list[str] = []
    for values in (result.get("alternatePdfUrls", []), metadata.get("alternatePdfUrls", [])):
        if not isinstance(values, list):
            continue
        for raw in values:
            url = canonical_url(raw)
            if url and url != original and url not in alternatives:
                alternatives.append(url)
    result.pop("alternatePdfUrls", None)
    if alternatives:
        result["alternatePdfUrls"] = alternatives
    return result


def external_report(report: dict[str, Any]) -> dict[str, Any] | None:
    """Migrate retained records too, so a refresh cannot restore local PDF paths."""
    original = canonical_url(report.get("originalPdfUrl", ""))
    source = canonical_url(report.get("sourcePageUrl", ""))
    if not (original or source) or not report.get("id") or not report.get("slug"):
        return None
    result = dict(report)
    result.pop("localPdfUrl", None)
    result["indexedAt"] = result.pop("archivedAt", "") or result.get("indexedAt") or datetime.now(timezone.utc).isoformat(timespec="seconds")
    result.update(storageMode="external", originalPdfUrl=original, sourcePageUrl=source or original)
    result["title"] = clean_report_title(result.get("title", ""), original or source, result.get("companyName", ""))
    result = normalize_report_metadata(result)
    result["summary"] = clean_text(result.get("summary", ""), 1000).replace("点击进入站内 PDF 阅读。", "通过原文链接前往来源网站阅读。")
    if not report_is_relevant(result):
        return None
    return result


def report_identity_keys(report: dict[str, Any]) -> set[str]:
    keys = {f"id:{report['id']}", f"slug:{report['slug']}"}
    keys.update(f"slug:{slug}" for slug in report.get("aliases", []))
    for url in [report.get("originalPdfUrl", ""), *report.get("alternatePdfUrls", [])]:
        if normalized := canonical_url(url):
            keys.add(f"pdf:{normalized}")
    # This is Git's verified historical blob identity, not a SHA256 of a URL.
    fingerprint = str(report.get("contentGitBlobSha1", ""))
    if re.fullmatch(r"[a-f0-9]{40}", fingerprint):
        keys.add(f"git-blob:{fingerprint}")
    # Do not use sourcePageUrl: a company's listing page links many reports.
    return keys


def merge_report_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    # Prefer an established canonical record; newly discovered aliases must not
    # churn its ID or invalidate bookmarks. All other slugs remain routable.
    primary = next((record for record in records if record.get("aliases")), None)
    primary = primary or next((record for record in records if record.get("contentGitBlobSha1")), records[0])
    merged = dict(primary)
    urls = list(dict.fromkeys(
        url for record in records
        for raw in [record.get("originalPdfUrl", ""), *record.get("alternatePdfUrls", [])]
        if (url := canonical_url(raw))
    ))
    aliases = sorted({slug for record in records for slug in [record["slug"], *record.get("aliases", [])]} - {merged["slug"]})
    if aliases:
        merged["aliases"] = aliases
    alternatives = [url for url in urls if url != merged.get("originalPdfUrl")]
    if alternatives:
        merged["alternatePdfUrls"] = alternatives
    source_selected = False
    for record in records:
        for field in ("contentGitBlobSha1", "fileSizeBytes", "publishedAt"):
            if not merged.get(field) and record.get(field):
                merged[field] = record[field]
        source = canonical_url(record.get("sourcePageUrl", ""))
        if not source_selected and source and source not in urls and ".pdf" not in urlparse(source).path.lower():
            merged["sourcePageUrl"] = source
            source_selected = True
    merged["indexedAt"] = max(record.get("indexedAt", "") for record in records)
    return merged


def deduplicate_reports(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: list[tuple[set[str], list[dict[str, Any]]]] = []
    for raw in records:
        report = external_report(raw)
        if report is None:
            continue
        keys = report_identity_keys(report)
        matches = [index for index, (known, _) in enumerate(groups) if known & keys]
        members = [report]
        for index in reversed(matches):
            known, existing = groups.pop(index)
            keys.update(known)
            members = existing + members
        groups.append((keys, members))
    return [merge_report_records(members) for _, members in groups]


def retain_reader_history(
    current: list[dict[str, Any]],
    previous: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Keep reader routes separate from the small directory display window."""
    active_keys = set().union(*(report_identity_keys(report) for report in current))
    active: list[dict[str, Any]] = []
    history: list[dict[str, Any]] = []
    for report in deduplicate_reports([*current, *previous]):
        (active if report_identity_keys(report) & active_keys else history).append(report)
    fields = {
        "id", "slug", "title", "publishedAt", "institution", "analysts", "reportType",
        "companySlug", "companyName", "ticker", "market", "sector", "summary", "sourceName",
        "sourcePageUrl", "originalPdfUrl", "storageMode", "indexedAt", "aliases",
        "alternatePdfUrls", "contentGitBlobSha1",
    }
    historical = [{key: value for key, value in report.items() if key in fields} for report in history]
    for report in historical:
        report["summary"] = clean_text(report.get("summary", ""), 400)
    return active, historical


def write_report_index(payload: dict[str, Any]) -> None:
    """Fail closed before replacing the last good index; never evict old routes."""
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    size = len(encoded.encode("utf-8"))
    if size > MAX_REPORT_INDEX_BYTES:
        raise ValueError(f"report-link index exceeds {MAX_REPORT_INDEX_BYTES} bytes ({size}); previous index preserved")
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = INDEX_PATH.with_name(f".{INDEX_PATH.name}.tmp")
    try:
        temporary.write_text(encoded, encoding="utf-8")
        temporary.replace(INDEX_PATH)
    finally:
        temporary.unlink(missing_ok=True)


class PdfDownloadDisabled(RuntimeError):
    pass


def request_bytes(
    url: str,
    *,
    timeout: int = 35,
    max_bytes: int | None = MAX_DISCOVERY_BYTES,
    referer: str = "https://www.bing.com/",
) -> bytes:
    if ".pdf" in urlparse(url).path.casefold():
        raise PdfDownloadDisabled("external-link indexing does not fetch PDF files")
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Referer": referer,
            "Accept": "application/json,text/xml,application/rss+xml,text/plain,*/*"
            if "reportapi" in url or "format=rss" in url
            else "application/pdf,text/html,*/*",
        },
    )
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=timeout) as response:
                if "application/pdf" in str(response.headers.get("Content-Type", "")).lower() or ".pdf" in urlparse(response.geturl()).path.lower():
                    raise PdfDownloadDisabled("discovery endpoint returned a PDF")
                content_length = int(response.headers.get("Content-Length") or 0)
                if max_bytes and content_length > max_bytes:
                    raise ValueError(f"response too large: {content_length}")
                chunks: list[bytes] = []
                total = 0
                while True:
                    chunk = response.read(128 * 1024)
                    if not chunk:
                        break
                    if total == 0 and chunk.lstrip().startswith(b"%PDF-"):
                        raise PdfDownloadDisabled("discovery endpoint returned PDF bytes")
                    total += len(chunk)
                    if max_bytes and total > max_bytes:
                        raise ValueError(f"response exceeded {max_bytes} bytes")
                    chunks.append(chunk)
                return b"".join(chunks)
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"request failed: {url}: {last_error}")


def parse_json_or_jsonp(raw: bytes) -> dict[str, Any]:
    text = raw.decode("utf-8", errors="replace").strip()
    if text.startswith("{"):
        return json.loads(text)
    match = re.search(r"\((\{[\s\S]*\})\)\s*;?\s*$", text)
    if not match:
        raise ValueError("unexpected research report response")
    return json.loads(match.group(1))


def split_people(value: Any) -> list[str]:
    text = clean_text(value)
    if not text:
        return []
    return [item for item in re.split(r"[,，、;/\s]+", text) if item][:8]


def parse_date(value: Any) -> str:
    raw = clean_text(value)
    match = re.search(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", raw)
    if match:
        parts = re.split(r"[-/.]", match.group(0))
        try:
            return datetime(*map(int, parts)).date().isoformat()
        except ValueError:
            return ""
    try:
        return parsedate_to_datetime(raw).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        return ""


def report_date(record: dict[str, Any]) -> str:
    return parse_date(
        record.get("publishDate")
        or record.get("publishTime")
        or record.get("date")
        or record.get("updateTime")
    )


def record_info_code(record: dict[str, Any]) -> str:
    return clean_text(
        record.get("infoCode") or record.get("infocode") or record.get("info_code"),
        96,
    )


def normalize_ticker(value: Any, market: str) -> str:
    text = clean_text(value, 40).upper().replace(" ", "")
    if market == "A股":
        digits = re.sub(r"\D", "", text)
        return digits if len(digits) == 6 else ""
    if market == "港股":
        text = text.removeprefix("HK").removesuffix(".HK")
        digits = re.sub(r"\D", "", text)
        return digits.zfill(5) if 1 <= len(digits) <= 5 else ""
    if market == "美股":
        return text if US_TICKER.fullmatch(text) else ""
    return ""


def normalize_company(raw: dict[str, Any]) -> dict[str, str] | None:
    market = clean_text(raw.get("market"), 20)
    if raw.get("enabled") is False or market not in SUPPORTED_MARKETS:
        return None
    ticker = normalize_ticker(raw.get("ticker"), market)
    name = clean_text(raw.get("name"), 120)
    if not ticker or not name:
        return None
    company_id = clean_text(raw.get("id"), 120)
    slug = clean_text(raw.get("catalogSlug") or company_id, 120)
    if not slug:
        slug = f"{market}-{safe_slug(ticker)}"
    return {
        "id": company_id,
        "slug": slug,
        "name": name,
        "ticker": ticker,
        "market": market,
        "sector": clean_text(raw.get("sector") or "未分类", 80),
    }


def company_aliases(company: dict[str, str]) -> list[str]:
    values = [company["name"], company["ticker"]]
    if company["market"] == "港股":
        values.extend([company["ticker"].lstrip("0"), f"HK{company['ticker']}"])
    return [value for value in dict.fromkeys(values) if value]


def load_company_websites() -> dict[str, str]:
    snapshot = read_json(MARKET_PROFILE_PATH, {})
    profiles = snapshot.get("profiles") if isinstance(snapshot, dict) else {}
    if not isinstance(profiles, dict):
        return {}
    result: dict[str, str] = {}
    for slug, profile in profiles.items():
        if not isinstance(profile, dict):
            continue
        company = profile.get("company")
        website = clean_text(company.get("website") if isinstance(company, dict) else "", 500)
        if website.startswith(("http://", "https://")):
            result[str(slug)] = website
    return result


def eastmoney_ticker_variants(company: dict[str, str]) -> list[str]:
    ticker = company["ticker"]
    if company["market"] == "A股":
        return [ticker]
    if company["market"] == "港股":
        return [ticker, ticker.lstrip("0"), f"HK{ticker}", f"{ticker}.HK"]
    return [ticker]


def fetch_eastmoney_reports(company: dict[str, str]) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    begin = (now - timedelta(days=LOOKBACK_DAYS)).date().isoformat()
    end = (now + timedelta(days=1)).date().isoformat()
    combined: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ticker_variant in eastmoney_ticker_variants(company):
        params = {
            "industryCode": "*",
            "pageSize": "40",
            "industry": "*",
            "rating": "*",
            "ratingChange": "*",
            "beginTime": begin,
            "endTime": end,
            "pageNo": "1",
            "fields": "",
            "qType": "0",
            "orgCode": "",
            "code": ticker_variant,
            "rcode": "",
            "p": "1",
            "pageNum": "1",
            "pageNumber": "1",
        }
        try:
            payload = parse_json_or_jsonp(
                request_bytes(
                    f"{REPORT_API}?{urlencode(params)}",
                    referer="https://data.eastmoney.com/report/index",
                )
            )
        except Exception as error:
            log(f"{company['ticker']} Eastmoney {ticker_variant} failed: {error}")
            continue
        data = payload.get("data")
        if not isinstance(data, list):
            result = payload.get("result") or payload.get("Result") or {}
            data = result.get("data") if isinstance(result, dict) else []
        for record in data if isinstance(data, list) else []:
            if not isinstance(record, dict) or not record_matches_company(record, company):
                continue
            key = record_info_code(record) or clean_text(record.get("title"), 320)
            if key and key not in seen:
                seen.add(key)
                combined.append(record)
        if combined:
            break
    return combined


def record_matches_company(record: dict[str, Any], company: dict[str, str]) -> bool:
    code = clean_text(
        record.get("stockCode")
        or record.get("stockcode")
        or record.get("secuCode")
        or record.get("code"),
        40,
    )
    if code:
        normalized = normalize_ticker(code, company["market"])
        if normalized and normalized != company["ticker"]:
            return False
    stock_name = clean_text(record.get("stockName") or record.get("securityName"), 120)
    if stock_name and company["name"] not in stock_name and stock_name not in company["name"]:
        if company["ticker"] not in clean_text(record, 1000):
            return False
    return True


def build_eastmoney_report(
    record: dict[str, Any], company: dict[str, str]
) -> dict[str, Any] | None:
    info_code = record_info_code(record)
    title = clean_text(record.get("title") or record.get("reportTitle"), 320)
    if not info_code or not title:
        return None
    pdf_url = PDF_TEMPLATE.format(info_code=info_code)
    institution = clean_text(
        record.get("orgSName")
        or record.get("orgName")
        or record.get("organization")
        or "研究机构",
        120,
    )
    rating = clean_text(
        record.get("emRatingName") or record.get("ratingName") or record.get("rating"),
        40,
    )
    rating_change = clean_text(
        record.get("ratingChange") or record.get("ratingChangeName"), 40
    )
    details = [institution, f"关联 {company['name']}（{company['ticker']}）"]
    if rating:
        details.append(f"评级 {rating}")
    return {
        "id": info_code,
        "slug": f"eastmoney-{safe_slug(info_code)}",
        "title": title,
        "publishedAt": report_date(record),
        "institution": institution,
        "analysts": split_people(record.get("researcher") or record.get("author")),
        "reportType": classify_report(title),
        "companySlug": company["slug"],
        "companyName": clean_text(record.get("stockName") or company["name"], 120),
        "ticker": company["ticker"],
        "market": company["market"],
        "sector": clean_text(record.get("industryName") or company["sector"], 80),
        "rating": rating or None,
        "ratingChange": rating_change or None,
        "summary": " · ".join(details) + "。通过原文链接前往来源网站阅读。",
        "sourceName": "东方财富研报中心",
        "sourcePageUrl": f"https://data.eastmoney.com/report/stock.jshtml?stockcode={company['ticker']}",
        "originalPdfUrl": pdf_url,
        "storageMode": "external",
        "indexedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def classify_report(title: str) -> str:
    lowered = title.casefold()
    if any(value in lowered for value in ("招股书", "prospectus")):
        return "招股书"
    if any(value in lowered for value in ("年报", "年度报告", "annual report")):
        return "年度报告"
    if any(
        value in lowered
        for value in ("业绩演示", "投资者演示", "investor presentation", "earnings presentation")
    ):
        return "投资者演示"
    if any(value in lowered for value in ("行业", "industry", "sector")):
        return "行业研报"
    return "个股研报"


def bing_queries(company: dict[str, str], website: str) -> list[str]:
    name = company["name"]
    ticker = company["ticker"]
    if company["market"] == "美股":
        queries = [
            f'"{name}" "{ticker}" ("equity research" OR "investor presentation" OR "annual report") filetype:pdf',
            f'"{name}" ("research report" OR "earnings presentation" OR prospectus) filetype:pdf',
        ]
    elif company["market"] == "港股":
        queries = [
            f'"{name}" "{ticker}" (研报 OR 研究报告 OR 招股书 OR 业绩演示) filetype:pdf',
            f'"{name}" (annual report OR investor presentation OR research) filetype:pdf',
        ]
    else:
        queries = [
            f'"{name}" "{ticker}" (研报 OR 公司深度 OR 研究报告) filetype:pdf',
            f'"{name}" (行业研究 OR 年报 OR 业绩演示) filetype:pdf',
        ]
    if website:
        host = urlparse(website).netloc.removeprefix("www.")
        if host:
            queries.insert(
                0,
                f'site:{host} "{name}" ("investor presentation" OR "annual report" OR 业绩演示 OR 年报) filetype:pdf',
            )
    return queries[:3]


def unwrap_search_url(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    for key in ("url", "r", "target"):
        candidate = query.get(key, [""])[0]
        if candidate.startswith(("http://", "https://")):
            return candidate
    return url


def parse_bing_rss(raw: bytes) -> list[dict[str, str]]:
    root = ET.fromstring(raw.decode("utf-8", errors="replace"))
    items: list[dict[str, str]] = []
    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title"), 320)
        link = canonical_url(unwrap_search_url(clean_text(item.findtext("link"), 800)))
        description = clean_text(item.findtext("description"), 500)
        published = clean_text(item.findtext("pubDate"), 100)
        if title and link.startswith(("http://", "https://")):
            items.append(
                {
                    "title": title,
                    "url": link,
                    "description": description,
                    "publishedAt": parse_date(published),
                }
            )
    return items


def discover_public_pdf_candidates(
    company: dict[str, str], website: str
) -> list[dict[str, str]]:
    return discover_web_candidates(
        company,
        website,
        request_bytes,
        max_results=MAX_SEARCH_RESULTS,
    )


def is_research_candidate(
    item: dict[str, str], company: dict[str, str], website: str
) -> bool:
    url = item["url"]
    parsed = urlparse(url)
    host = parsed.netloc.casefold().removeprefix("www.")
    if not host or any(part in host for part in EXCLUDED_HOST_PARTS):
        return False
    combined = f"{item.get('title', '')} {item.get('description', '')} {url}".casefold()
    has_pdf_signal = ".pdf" in parsed.path.casefold() or "pdf" in combined
    if not has_pdf_signal:
        return False
    keyword_hit = any(keyword.casefold() in combined for keyword in PDF_KEYWORDS)
    alias_hit = any(alias.casefold() in combined for alias in company_aliases(company))
    website_host = urlparse(website).netloc.casefold().removeprefix("www.") if website else ""
    trusted_company_host = bool(website_host and (host == website_host or host.endswith(f".{website_host}")))
    return (keyword_hit and alias_hit) or (trusted_company_host and keyword_hit)


def source_name_from_url(url: str) -> str:
    host = urlparse(url).netloc.removeprefix("www.")
    return host or "公开 PDF 来源"


def build_public_report(
    candidate: dict[str, Any], company: dict[str, str]
) -> dict[str, Any]:
    url = canonical_url(candidate["url"])
    if not url:
        raise ValueError("report must have an HTTPS original URL")
    if is_rejected_text(f"{candidate.get('title', '')} {candidate.get('description', '')} {url}"):
        raise ValueError("unrelated document is not a research report")
    # A verified same-filing mirror must hash to the established SEC identity,
    # even when public-web discovery finds it before the original SEC record.
    for original, metadata in VERIFIED_SEC_REPORT_METADATA.items():
        if any(url == canonical_url(mirror) for mirror in metadata.get("alternatePdfUrls", [])):
            url = original
            break
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]
    slug = f"public-{digest}"
    title = clean_report_title(candidate.get("title", ""), url, company["name"])
    institution = source_name_from_url(url)
    return normalize_report_metadata({
        "id": slug,
        "slug": slug,
        "title": title,
        "publishedAt": parse_date(candidate.get("publishedAt", "")),
        "institution": institution,
        "analysts": [],
        "reportType": "年度报告" if candidate.get("secForm") == "ARS" else classify_report(title),
        "companySlug": company["slug"],
        "companyName": company["name"],
        "ticker": company["ticker"],
        "market": company["market"],
        "sector": company["sector"],
        "rating": None,
        "ratingChange": None,
        "summary": f"{institution} · 关联 {company['name']}（{company['ticker']}）。通过原文链接前往来源网站阅读。",
        "sourceName": institution,
        "sourcePageUrl": canonical_url(candidate.get("sourcePageUrl", "")) or url,
        "originalPdfUrl": url,
        "alternatePdfUrls": candidate.get("alternatePdfUrls", []),
        "storageMode": "external",
        "indexedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })


def report_is_relevant(report: dict[str, Any]) -> bool:
    text = " ".join(
        str(report.get(key) or "")
        for key in ("title", "summary", "sourcePageUrl", "originalPdfUrl")
    )
    return not is_rejected_text(text)


def crawl_company(
    company: dict[str, str],
    website: str,
    cik: str,
    curated_candidates: list[dict[str, str]],
    previous_reports: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    new_reports: list[dict[str, Any]] = []
    errors: list[str] = []
    fetched = 0

    for candidate in curated_candidates:
        fetched += 1
        try:
            report = build_public_report(candidate, company)
        except Exception as error:
            errors.append(f"curated PDF {candidate.get('url', '')}: {error}")
            continue
        new_reports = deduplicate_reports([*new_reports, report])
        if len(new_reports) >= MAX_REPORTS_PER_COMPANY:
            break

    try:
        eastmoney_records = fetch_eastmoney_reports(company)
        fetched += len(eastmoney_records)
        for record in eastmoney_records:
            try:
                report = build_eastmoney_report(record, company)
            except Exception as error:
                errors.append(f"Eastmoney PDF: {error}")
                continue
            if report:
                new_reports = deduplicate_reports([*new_reports, report])
            if len(new_reports) >= MAX_REPORTS_PER_COMPANY:
                break
    except Exception as error:
        errors.append(f"Eastmoney: {error}")

    if len(new_reports) < MAX_REPORTS_PER_COMPANY and cik:
        sec_candidates = discover_sec_candidates(company, cik, request_bytes)
        fetched += len(sec_candidates)
        for candidate in sec_candidates:
            try:
                report = build_public_report(candidate, company)
            except Exception as error:
                errors.append(f"SEC PDF {candidate.get('url', '')}: {error}")
                continue
            new_reports = deduplicate_reports([*new_reports, report])
            if len(new_reports) >= MAX_REPORTS_PER_COMPANY:
                break

    if len(new_reports) < MAX_REPORTS_PER_COMPANY:
        candidates = discover_public_pdf_candidates(company, website)
        fetched += len(candidates)
        for candidate in candidates:
            try:
                report = build_public_report(candidate, company)
            except Exception as error:
                errors.append(f"public PDF {candidate.get('url', '')}: {error}")
                continue
            new_reports = deduplicate_reports([*new_reports, report])
            if len(new_reports) >= MAX_REPORTS_PER_COMPANY:
                break

    reports = sorted(
        deduplicate_reports([*new_reports, *previous_reports]),
        key=lambda report: report.get("publishedAt") or report.get("indexedAt", ""), reverse=True
    )[:MAX_REPORTS_PER_COMPANY]
    status = "ok" if new_reports else ("retained" if reports else "empty")
    return reports, {
        "source": f"公开研报链接 · {company['name']} {company['ticker']}",
        "companySlug": company["slug"],
        "market": company["market"],
        "status": status,
        "fetched": fetched,
        "indexed": len(new_reports),
        "retained": max(0, len(reports) - len(new_reports)),
        "adapters": [
            *( ["verified-direct"] if curated_candidates else [] ),
            "Eastmoney",
            *( ["SEC"] if cik else [] ),
            "public-web",
            *( ["company-domain"] if website else [] ),
        ],
        **({"errors": errors[:5]} if errors else {}),
    }


def main() -> int:
    config = read_json(CONFIG_PATH, {})
    previous = read_json(INDEX_PATH, {"reports": []})
    websites = merge_source_maps(
        load_company_websites(),
        load_official_websites(ROOT),
    )
    curated_candidates = load_curated_pdf_candidates()
    sec_tickers = merge_source_maps(
        load_sec_ticker_map(request_bytes),
        load_local_cik_map(ROOT),
    )
    companies = [
        company
        for raw in config.get("listedCompanies", [])
        if isinstance(raw, dict) and (company := normalize_company(raw))
    ]
    previous_by_company: dict[str, list[dict[str, Any]]] = {}
    for report in previous.get("reports", []):
        if isinstance(report, dict) and report.get("companySlug"):
            previous_by_company.setdefault(str(report["companySlug"]), []).append(report)

    collected: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        futures = {
            executor.submit(
                crawl_company,
                company,
                websites.get(company["slug"], ""),
                sec_tickers.get(company["ticker"], ""),
                curated_candidates.get(company["slug"], []),
                previous_by_company.get(company["slug"], []),
            ): company
            for company in companies
        }
        for future in as_completed(futures):
            company = futures[future]
            try:
                reports, status = future.result()
            except Exception as error:
                log(f"{company['ticker']} unexpected failure: {error}")
                reports = deduplicate_reports(previous_by_company.get(company["slug"], []))[:MAX_REPORTS_PER_COMPANY]
                status = {
                    "source": f"公开研报链接 · {company['name']} {company['ticker']}",
                    "companySlug": company["slug"],
                    "market": company["market"],
                    "status": "retained" if reports else "failed",
                    "fetched": 0,
                    "indexed": 0,
                    "retained": len(reports),
                    "errors": [str(error)[:300]],
                }
            collected.extend(reports)
            statuses.append(status)

    reports = sorted(
        deduplicate_reports(collected),
        key=lambda report: report.get("publishedAt") or report.get("indexedAt", ""), reverse=True
    )[:MAX_TOTAL_REPORTS]
    previous_routes = [*previous.get("reports", []), *previous.get("historicalReports", [])]
    preserved_slugs = previous.get("preservedSlugs", [
        slug for report in previous_routes for slug in [report["slug"], *report.get("aliases", [])]
    ])
    reports, historical_reports = retain_reader_history(reports, previous_routes)

    market_counts = {
        market: sum(1 for company in companies if company["market"] == market)
        for market in sorted(SUPPORTED_MARKETS)
    }
    payload = {
        "schemaVersion": 4,
        "storageMode": "external-links",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "trackedCompanies": len(companies),
        "marketCounts": market_counts,
        "archiveBytes": 0,
        "reports": reports,
        "historicalReports": historical_reports,
        "preservedSlugs": preserved_slugs,
        "excludedReports": previous.get("excludedReports", []),
        "sourceStatus": sorted(statuses, key=lambda item: (item.get("market", ""), item.get("source", ""))),
    }
    write_report_index(payload)
    log(
        f"indexed {len(reports)} external report link(s) for "
        f"{len(companies)} enabled listed companies across {market_counts}"
    )
    return 0 if len(statuses) == len(companies) else 1


if __name__ == "__main__":
    raise SystemExit(main())
