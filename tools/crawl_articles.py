"""Build the public intelligence snapshot from traceable public sources.

The job intentionally uses only Python's standard library so it can run in
GitHub Actions without a paid API, database, server, or package-install step.
It stores metadata and short factual summaries, never full copyrighted text.

Output:
    public/data/articles.json

Source families:
    * official company newsrooms and investor-relations pages
    * SEC EDGAR submissions and Company Facts
    * configured RSS/Atom feeds and Sina's public finance roll
    * X's public profile syndication pages
    * OpenAlex and arXiv
    * public search indexes with strict destination-host allowlists
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import ContextVar, copy_context
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable, Sequence

try:
    from . import article_candidate_ledger
    from . import bytedance_official_sources
    from .source_evidence import publication_priority
    from .article_observation import (
        apply_incoming_observations,
        prepare_existing_articles,
        validate_observation_metadata,
    )
    from .article_publication_gate import financing_event_supported, is_known_source_navigation
except ImportError:
    import article_candidate_ledger
    import bytedance_official_sources
    from source_evidence import publication_priority
    from article_observation import (
        apply_incoming_observations,
        prepare_existing_articles,
        validate_observation_metadata,
    )
    from article_publication_gate import financing_event_supported, is_known_source_navigation
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote_plus, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "public" / "data" / "articles.json"
LEGACY_PATH = ROOT / "data" / "public" / "dashboard.json"
CONFIG_PATH = ROOT / "config" / "intelligence_sources.json"
MAX_ARTICLES = 1200
MAX_NEWS_PER_SOURCE = 10
MAX_FILINGS_PER_COMPANY = 6
REQUEST_TIMEOUT = 18
REQUEST_ATTEMPTS = 3
PUBLICATION_TIMEZONE = ZoneInfo("Asia/Taipei")
TRACKING_PARAMETERS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "spm",
}
DEFAULT_USER_AGENT = (
    "LizeRoadOne/3.0 contact=VCIQ@users.noreply.github.com "
    "(+https://github.com/VCIQ/VCIQ.github.io)"
)
VALID_EVENT_TYPES = {
    "融资",
    "产业投资",
    "产品发布",
    "技术突破",
    "商业进展",
    "公司动态",
    "并购",
    "财报",
    "政策",
    "监管文件",
    "IPO",
    "论文",
    "人物观点",
}
VALID_REGIONS = {"中国", "美国", "全球"}
VALID_SOURCE_LEVELS = {
    "官方披露",
    "原始材料",
    "监管文件",
    "媒体报道",
    "数据库记录",
    "待交叉验证",
}


@dataclass(frozen=True)
class NewsSource:
    id: str
    name: str
    index_url: str
    company: str
    company_slug: str
    region: str
    sector: str
    path_prefixes: tuple[str, ...]


NEWS_SOURCES = (
    NewsSource(
        "openai",
        "OpenAI",
        "https://openai.com/news/",
        "OpenAI",
        "openai",
        "美国",
        "AI / AGI",
        ("/index/",),
    ),
    NewsSource(
        "anthropic",
        "Anthropic",
        "https://www.anthropic.com/news",
        "Anthropic",
        "anthropic",
        "美国",
        "AI / AGI",
        ("/news/",),
    ),
    NewsSource(
        "figure",
        "Figure AI",
        "https://www.figure.ai/news",
        "Figure AI",
        "figure-ai",
        "美国",
        "机器人",
        ("/news/",),
    ),
    NewsSource(
        "xai",
        "xAI",
        "https://x.ai/news",
        "xAI",
        "xai",
        "美国",
        "AI / AGI",
        ("/news/",),
    ),
    NewsSource(
        "pony-ai",
        "Pony.ai Investor Relations",
        "https://ir.pony.ai/news-events/press-releases",
        "小马智行",
        "pony-ai",
        "中国",
        "机器人",
        ("/news-releases/news-release-details/",),
    ),
    NewsSource(
        "weride",
        "WeRide Investor Relations",
        "https://ir.weride.ai/news-events/news-releases/",
        "文远知行",
        "weride",
        "中国",
        "机器人",
        ("/news-releases/news-release-details/",),
    ),
    NewsSource(
        "rocket-lab",
        "Rocket Lab Investor Relations",
        "https://investors.rocketlabcorp.com/news",
        "Rocket Lab",
        "rocket-lab",
        "美国",
        "商业航天",
        ("/news-releases/news-release-details/",),
    ),
    NewsSource(
        "ionq",
        "IonQ",
        "https://ionq.com/news",
        "IonQ",
        "ionq",
        "美国",
        "量子计算",
        ("/news/",),
    ),
    NewsSource(
        "catl",
        "CATL",
        "https://www.catl.com/en/news/",
        "宁德时代",
        "catl",
        "中国",
        "新能源",
        ("/en/news/",),
    ),
)


# CIKs are resolved from SEC's current ticker directory rather than hard-coded.
SEC_TRACKED = {
    "PONY": ("小马智行", "pony-ai", "机器人", "中国"),
    "WRD": ("文远知行", "weride", "机器人", "中国"),
    "RGTI": ("Rigetti Computing", "rigetti", "量子计算", "美国"),
    "IONQ": ("IonQ", "ionq", "量子计算", "美国"),
    "RKLB": ("Rocket Lab", "rocket-lab", "商业航天", "美国"),
    "TEM": ("Tempus AI", "tempus-ai", "生物科技", "美国"),
    "RXRX": ("Recursion Pharmaceuticals", "recursion", "生物科技", "美国"),
    "MBLY": ("Mobileye", "mobileye", "半导体", "美国"),
    "AUR": ("Aurora Innovation", "aurora", "机器人", "美国"),
    "JOBY": ("Joby Aviation", "joby", "商业航天", "美国"),
}
SUPPORTED_FORMS = {"10-K", "10-Q", "20-F", "6-K", "8-K", "S-1", "F-1", "424B4"}
FINANCIAL_CONCEPTS = (
    (
        "revenue",
        "营业收入",
        ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"),
    ),
    ("netIncome", "净利润", ("NetIncomeLoss", "ProfitLoss")),
    ("researchAndDevelopment", "研发投入", ("ResearchAndDevelopmentExpense",)),
    (
        "operatingCashFlow",
        "经营现金流",
        ("NetCashProvidedByUsedInOperatingActivities",),
    ),
)
COMPANY_ALIASES = (
    (("openai", "chatgpt"), ("OpenAI", "openai", "美国")),
    (("anthropic", "claude"), ("Anthropic", "anthropic", "美国")),
    (("deepseek", "深度求索"), ("DeepSeek", "deepseek", "中国")),
    (("kimi", "moonshot", "月之暗面"), ("月之暗面", "moonshot-ai", "中国")),
    (("qwen", "通义千问", "阿里云"), ("阿里云 / Qwen", None, "中国")),
    (("元宝", "hunyuan", "混元"), ("腾讯 / 元宝", None, "中国")),
    (("智谱", "zhipu", "glm"), ("智谱AI", "zhipu-ai", "中国")),
    (("字节", "bytedance", "豆包", "doubao"), ("字节跳动", None, "中国")),
    (("小马智行", "pony.ai", "pony ai"), ("小马智行", "pony-ai", "中国")),
    (("文远知行", "weride"), ("文远知行", "weride", "中国")),
    (("figure ai",), ("Figure AI", "figure-ai", "美国")),
    (("rocket lab",), ("Rocket Lab", "rocket-lab", "美国")),
    (("ionq",), ("IonQ", "ionq", "美国")),
    (("宁德时代", "catl"), ("宁德时代", "catl", "中国")),
)


class ArticleHTMLParser(HTMLParser):
    DATE_CONTAINER_NAMES = {
        "article-date-info",
        "article-date",
        "post-date",
        "publish-date",
        "published-date",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.links: list[str] = []
        self.time_values: list[str] = []
        self.date_values: list[str] = []
        self._date_capture_tag: str | None = None
        self._date_capture_depth = 0
        self._date_current: list[str] = []
        self._capture: str | None = None
        self._current: list[str] = []
        self._texts: dict[str, list[str]] = {
            "h1": [],
            "h2": [],
            "h3": [],
            "time": [],
            "title": [],
        }

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        tag = tag.lower()
        values = {key.lower(): value or "" for key, value in attrs}
        if self._date_capture_tag:
            if tag == self._date_capture_tag:
                self._date_capture_depth += 1
        else:
            date_markers = {
                token
                for value in (values.get("class", ""), values.get("id", ""))
                for token in re.split(r"\s+", value.casefold())
                if token
            }
            if date_markers & self.DATE_CONTAINER_NAMES:
                self._date_capture_tag = tag
                self._date_capture_depth = 1
                self._date_current = []
        if tag == "meta":
            key = (values.get("property") or values.get("name") or "").lower()
            content = values.get("content", "").strip()
            if key and content:
                self.meta[key] = content
        elif tag == "a" and values.get("href"):
            self.links.append(values["href"])
        elif tag == "time":
            if values.get("datetime"):
                self.time_values.append(values["datetime"])
            self._capture = tag
            self._current = []
        elif tag in self._texts:
            self._capture = tag
            self._current = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == self._date_capture_tag:
            self._date_capture_depth -= 1
            if self._date_capture_depth == 0:
                text = clean_text(" ".join(self._date_current))
                if text:
                    self.date_values.append(text)
                self._date_capture_tag = None
                self._date_current = []
        if tag.lower() == self._capture:
            text = clean_text(" ".join(self._current))
            if text:
                self._texts[self._capture].append(text)
            self._capture = None
            self._current = []

    def handle_data(self, data: str) -> None:
        if self._date_capture_tag:
            self._date_current.append(data)
        if self._capture:
            self._current.append(data)

    def text(self, tag: str) -> str:
        values = self._texts.get(tag, [])
        return values[0] if values else ""

    def texts(self, tag: str) -> tuple[str, ...]:
        return tuple(self._texts.get(tag, []))


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def strip_html(value: str) -> str:
    value = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", value or "")
    return clean_text(re.sub(r"(?s)<[^>]+>", " ", value))


def clean_title(value: str) -> str:
    title = strip_html(value)
    title = re.sub(
        r"\s*(?:\||—|-)\s*(?:OpenAI|Anthropic|Figure(?: AI)?|"
        r"Rocket Lab|PR Newswire|VentureBeat|TechCrunch)\s*$",
        "",
        title,
        flags=re.IGNORECASE,
    )
    return clean_text(title)


_URL_AMP_ENTITY = re.compile(
    r"&(?:amp|#0*38|#x0*26);",
    flags=re.IGNORECASE,
)


def _clean_url(value: str) -> str:
    """Clean URL whitespace without permissive HTML entity decoding.

    ``html.unescape`` treats the ``&times`` prefix in a legitimate
    ``&timestamp`` query parameter as the multiplication-sign entity. Decode
    only explicit ampersand entities here so signed URLs retain their query
    boundaries.
    """

    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return _URL_AMP_ENTITY.sub("&", text)


def normalize_url(url: str) -> str:
    parts = urlsplit(_clean_url(url))
    query = urlencode(
        sorted(
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key.lower() not in TRACKING_PARAMETERS
        )
    )
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))


def article_id(prefix: str, url: str) -> str:
    digest = hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def fetch_text(
    url: str,
    user_agent: str,
    timeout: int = REQUEST_TIMEOUT,
    attempts: int = REQUEST_ATTEMPTS,
) -> str:
    last_error: Exception | None = None
    for attempt in range(attempts):
        request = Request(
            url,
            headers={
                "User-Agent": user_agent,
                "Accept": "text/html,application/json,application/xml,text/xml;q=0.9,*/*;q=0.8",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read().decode(
                    response.headers.get_content_charset() or "utf-8",
                    errors="replace",
                )
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(0.5 * (2**attempt))
    assert last_error is not None
    raise last_error


def normalize_date(value: str | int | float | None) -> str | None:
    if value is None or value == "":
        return None
    latest_allowed = datetime.now(PUBLICATION_TIMEZONE).date()
    if isinstance(value, (int, float)) or str(value).isdigit():
        try:
            number = float(value)
            if number > 10_000_000_000:
                number /= 1000
            parsed = datetime.fromtimestamp(number, tz=UTC).date()
            if parsed <= latest_allowed:
                return parsed.isoformat()
            return None
        except (OSError, OverflowError, ValueError):
            return None
    text = clean_text(str(value))
    iso_match = re.search(r"\d{4}-\d{2}-\d{2}", text)
    if iso_match:
        try:
            parsed = date.fromisoformat(iso_match.group(0))
            if parsed > latest_allowed:
                return None
            return parsed.isoformat()
        except ValueError:
            pass
    localized = re.search(
        r"(?<!\d)(\d{4})\s*(?:年|[/.])\s*(\d{1,2})"
        r"\s*(?:月|[/.])\s*(\d{1,2})\s*日?",
        text,
    )
    if localized:
        try:
            parsed = date(*(int(part) for part in localized.groups()))
            if parsed > latest_allowed:
                return None
            return parsed.isoformat()
        except ValueError:
            pass
    # Bing's Chinese-market RSS localizes both weekday and month in an
    # otherwise RFC-style publication date. Parse only this explicit format;
    # do not infer a date from missing or ambiguous text.
    localized_rss = re.fullmatch(
        r"(?:周|星期)[一二三四五六日天][,，]\s*(\d{1,2})\s+(\d{1,2})月"
        r"\s+(\d{4})\s+(\d{2}):(\d{2}):(\d{2})\s+(?:GMT|UTC)",
        text,
        flags=re.IGNORECASE,
    )
    if localized_rss:
        day, month, year, hour, minute, second = map(int, localized_rss.groups())
        try:
            parsed = datetime(year, month, day, hour, minute, second).date()
        except ValueError:
            return None
        return parsed.isoformat() if parsed <= latest_allowed else None
    try:
        parsed_dt = parsedate_to_datetime(text)
        if parsed_dt:
            parsed_date = parsed_dt.date()
            if parsed_date <= latest_allowed:
                return parsed_date.isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    named = re.search(
        r"(January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+(\d{1,2}),?\s+(\d{4})",
        text,
        flags=re.IGNORECASE,
    )
    if named:
        try:
            parsed = datetime.strptime(" ".join(named.groups()), "%B %d %Y").date()
            if parsed <= latest_allowed:
                return parsed.isoformat()
            return None
        except ValueError:
            return None
    return None


def infer_event_type(
    title: str, summary: str = "", *, forced_type: str | None = None
) -> tuple[str, int]:
    if forced_type in VALID_EVENT_TYPES and (
        forced_type != "融资"
        or financing_event_supported(title, summary)
    ):
        return forced_type, 84 if forced_type == "论文" else 81
    text = title.casefold()
    if financing_event_supported(title, summary):
        return "融资", 91
    rules = (
        (
            (
                "series a",
                "series b",
                "series c",
                "series d",
                "series e",
                "series f",
                "seed round",
                "funding round",
                "raises funding",
                "raised funding",
                "raises $",
                "raised $",
                "融资",
                "领投",
            ),
            "融资",
            91,
        ),
        (("acquisition", "acquires", "acquire ", "merger", "并购", "收购"), "并购", 89),
        (
            (
                "initial public offering",
                "files for ipo",
                "ipo filing",
                "招股书",
                "首次公开募股",
                "申请上市",
            ),
            "IPO",
            90,
        ),
        (("financial results", "earnings", "annual report", "财报", "业绩"), "财报", 84),
        (
            (
                "partnership",
                "agreement",
                "deploys",
                "deployment",
                "customer",
                "expands",
                "expansion",
                "commercial service",
                "selected by",
                "selects ",
                "contract",
                "合作",
                "携手",
                "签署",
                "落地",
                "扩展",
                "扩张",
                "商业化",
                "获选",
                "中标",
            ),
            "商业进展",
            84,
        ),
        (
            (
                "launch ",
                "launches",
                "launching",
                "introducing",
                "introduces",
                "unveils",
                "new product",
                "now available",
                "发布",
                "推出",
                "上线",
            ),
            "产品发布",
            82,
        ),
        (
            (
                "regulation",
                "regulatory",
                "policy",
                "government rule",
                "executive order",
                "监管",
                "政策",
                "法规",
                "条例",
                "办法",
            ),
            "政策",
            86,
        ),
        (
            (
                "investment in",
                "invests in",
                "new fund",
                "infrastructure investment",
                "capital expenditure",
                "产业投资",
                "投资",
                "设立基金",
                "战略投资",
            ),
            "产业投资",
            84,
        ),
        (
            (
                "research",
                "breakthrough",
                "benchmark",
                "state of the art",
                " award",
                "奖",
                "技术突破",
                "研究成果",
            ),
            "技术突破",
            85,
        ),
    )
    for keywords, event_type, importance in rules:
        if not any(keyword in text for keyword in keywords):
            continue
        if event_type == "融资" and not financing_event_supported(title, summary):
            continue
        return event_type, importance
    return "公司动态", 76


def _company_alias_in_title(alias: str, folded_title: str) -> bool:
    normalized = clean_text(alias).casefold()
    if not normalized:
        return False
    if re.fullmatch(r"[a-z0-9 .-]+", normalized):
        return bool(
            re.search(
                rf"(?<![a-z0-9]){re.escape(normalized)}(?![a-z0-9])",
                folded_title,
            )
        )
    return normalized in folded_title


def infer_company(
    title: str, summary: str, fallback: str = "科技产业"
) -> tuple[str, str | None, str | None]:
    """Attribute a media item only when its title identifies one company.

    Feed summaries often mention competitors or add generic context. Using that
    text for ownership caused Claude stories to be assigned to OpenAI and
    unrelated stories to inherit whichever alias appeared first. The summary
    argument remains for call-site compatibility but is intentionally excluded
    from entity attribution.
    """

    del summary
    folded_title = clean_text(title).casefold()
    matches = {
        result
        for aliases, result in COMPANY_ALIASES
        if any(_company_alias_in_title(alias, folded_title) for alias in aliases)
    }
    if len(matches) == 1:
        return next(iter(matches))
    return fallback, None, None


def infer_region(title: str, summary: str, fallback: str = "全球") -> str:
    _, _, company_region = infer_company(title, summary)
    if company_region:
        return company_region
    text = f"{title} {summary}".casefold()
    china = ("中国", "北京", "上海", "深圳", "杭州", "hong kong", "china", "chinese")
    usa = ("美国", "u.s.", "united states", "silicon valley", "washington", "california")
    if any(value in text for value in china):
        return "中国"
    if any(value in text for value in usa):
        return "美国"
    return fallback if fallback in VALID_REGIONS else "全球"


def infer_sector(title: str, summary: str, fallback: str = "AI / AGI") -> str:
    text = f"{title} {summary}".casefold()
    rules = (
        (("robot", "robotaxi", "autonomous driving", "机器人", "自动驾驶"), "机器人"),
        (("chip", "semiconductor", "gpu", "芯片", "半导体"), "半导体"),
        (("battery", "energy", "fusion", "电池", "新能源", "储能"), "新能源"),
        (("biotech", "drug", "genomic", "生物", "药物", "基因"), "生物科技"),
        (("quantum", "量子"), "量子计算"),
        (("space", "rocket", "satellite", "航天", "火箭", "卫星"), "商业航天"),
        (("manufacturing", "industrial", "制造", "工业"), "智能制造"),
        (("material", "材料"), "新材料"),
        # Label must equal the enabled track name; "Web3 / 区块链" entries were
        # filtered out by the exact sector match on the technology channel.
        (("blockchain", "crypto", "web3", "区块链"), "Web3"),
        (("ai", "model", "agent", "人工智能", "大模型", "智能体"), "AI / AGI"),
    )
    for keywords, sector in rules:
        if any(keyword in text for keyword in keywords):
            return sector
    return fallback


class _CerebrasArticleParser(ArticleHTMLParser):
    """Only a plain date paragraph directly before the first main heading."""

    _MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    _VOID = set("area base br col embed hr img input link meta param source track wbr".split())
    _NON_ARTICLE = re.compile(
        r"nav(?:igation)?|menu|footer|sidebar|related|recommend|suggested|teaser",
        re.IGNORECASE,
    )

    def __init__(self) -> None:
        super().__init__()
        self.published_at: str | None = None
        self.headline: str | None = None
        self._parents: list[tuple[str, bool]] = []
        self._paragraph: str | None = None
        self._adjacent_dates: list[str] = []
        self._seen_heading = False

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if self._seen_heading:
            return
        values = dict(attrs)
        marker = " ".join(values.get(k) or "" for k in ("id", "class", "role", "aria-label"))
        excluded = (tag in {"a", "nav", "aside", "footer", "template", "noscript"}
                    or "hidden" in values or values.get("aria-hidden") == "true"
                    or bool(self._NON_ARTICLE.search(marker)))
        if tag == "h1":
            self._seen_heading = True
            self._paragraph = None
            if (not excluded and len(self._adjacent_dates) == 1
                    and any(t == "main" for t, _ in self._parents)
                    and not any(blocked for _, blocked in self._parents)):
                self.published_at = normalize_date(self._adjacent_dates[0])
            return
        if tag not in self._VOID:
            self._parents.append((tag, excluded))
        self._paragraph = "" if tag == "p" and not excluded else None
        if self._paragraph is None:
            self._adjacent_dates.clear()

    def handle_data(self, data):
        super().handle_data(data)
        if self._seen_heading:
            return
        if self._paragraph is not None:
            self._paragraph += data
        elif data.strip():
            self._adjacent_dates.clear()

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if self._seen_heading:
            if tag == "h1" and self.headline is None:
                self.headline = self.text("h1")
            return
        if self._parents and self._parents[-1][0] == tag:
            self._parents.pop()
        match = re.fullmatch(
            r"([A-Z][a-z]{2}) ([0-9]{2}) ([0-9]{4})", clean_text(self._paragraph or "")
        )
        self._paragraph = None
        if tag == "p" and match and match[1] in self._MONTHS:
            self._adjacent_dates.append(
                f"{match[3]}-{self._MONTHS.index(match[1]) + 1:02d}-{match[2]}"
            )
        else:
            self._adjacent_dates.clear()


def _published_value(parser: ArticleHTMLParser, body: str) -> str | None:
    candidates = (
        parser.meta.get("article:published_time"),
        parser.meta.get("date"),
        parser.meta.get("datepublished"),
        parser.meta.get("publishdate"),
        parser.time_values[0] if parser.time_values else None,
        parser.text("time"),
    )
    for candidate in candidates:
        if normalize_date(candidate):
            return candidate
    for pattern in (
        r'"datePublished"\s*:\s*"([^"]+)"',
        r'"dateCreated"\s*:\s*"([^"]+)"',
        r'"publishDate"\s*:\s*"([^"]+)"',
    ):
        for match in re.finditer(pattern, body, flags=re.IGNORECASE):
            if normalize_date(match.group(1)):
                return match.group(1)
    for candidate in parser.date_values:
        if normalize_date(candidate):
            return candidate

    # A first heading is used as a date on a small number of legacy newsroom
    # templates, but it is weaker evidence than an explicitly named date
    # container.
    if normalize_date(parser.text("h3")):
        return parser.text("h3")

    # Full-page text can contain event dates, replay deadlines and future
    # meeting dates. Only use it when every recognizable date agrees; choosing
    # the latest date silently turns those unrelated dates into publication
    # timestamps.
    page_text = strip_html(body)
    fallback_dates = {
        normalized
        for raw in re.findall(r"\d{4}-\d{2}-\d{2}", body)
        if (normalized := normalize_date(raw))
    }
    fallback_dates.update(
        normalized
        for match in re.finditer(
            r"(?<!\d)\d{4}\s*(?:年|[/.])\s*\d{1,2}"
            r"\s*(?:月|[/.])\s*\d{1,2}\s*日?",
            page_text,
        )
        if (normalized := normalize_date(match.group(0)))
    )
    named_dates = re.findall(
        r"(?:January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+\d{1,2},?\s+\d{4}",
        page_text,
        flags=re.IGNORECASE,
    )
    fallback_dates.update(
        normalized
        for raw in named_dates
        if (normalized := normalize_date(raw))
    )
    return next(iter(fallback_dates)) if len(fallback_dates) == 1 else None


def _source(
    name: str, url: str, level: str, platform: str
) -> dict[str, str]:
    return {
        "name": clean_text(name),
        "url": normalize_url(url),
        "level": level if level in VALID_SOURCE_LEVELS else "待交叉验证",
        "platform": clean_text(platform),
    }


def parse_news_article(
    source: NewsSource, url: str, body: str
) -> dict[str, Any] | None:
    parser = _CerebrasArticleParser() if source.id == "cerebras" else ArticleHTMLParser()
    parser.feed(body)
    canonical_url = normalize_url(parser.meta.get("og:url", "") or url)
    if canonical_url == normalize_url(source.index_url):
        return None
    candidates = (
        parser.meta.get("og:title", ""),
        parser.text("h1"),
        parser.text("title"),
    )
    if isinstance(parser, _CerebrasArticleParser):
        # The site's og:title may be just "Cerebras". Never take a date
        # from related posts, navigation, an unrelated title or the page body.
        if (not re.fullmatch(r"https://www\.cerebras\.ai/blog/[a-z0-9-]+", canonical_url)
                or canonical_url != normalize_url(url) or not parser.published_at):
            return None
        candidates = (parser.headline or "",)
    if source.id == "bytedance":
        if (canonical_url != normalize_url(url) or not re.fullmatch(
                r"https://www\.bytedance\.com/newsroom/[a-z0-9]+(?:-[a-z0-9]+)*\?locale=zh", url)):
            return None
        # The text may mention several historical dates. Use only this H1's byline.
        bylines = re.findall(
            r'<h1>([^<]+)</h1>\s*<p class="articleMeta-[\w-]+">'
            r'(\d{4}年\d{1,2}月\d{1,2}日)(?=<!--|</p>)', body,
        )
        if len(bylines) != 1 or clean_text(bylines[0][0]) != parser.text("h1"):
            return None
        candidates = (parser.text("h1"),)
    if source.id == "doubao":
        if canonical_url != normalize_url(url):
            return None
        candidates = (parser.text("h1"),)
    raw_title = next((value for value in candidates if clean_title(value)), "")
    title_suffix_date = re.search(r"\|\s*(\d{4}-\d{2}-\d{2})\s*$", raw_title)
    title = clean_title(raw_title)
    title = re.sub(r"\s*\|\s*\d{4}-\d{2}-\d{2}\s*$", "", title)
    for suffix in (source.name, source.company, "WeRide Inc.", "PONY AI Inc."):
        title = re.sub(
            rf"\s*\|\s*{re.escape(suffix)}\s*$",
            "",
            title,
            flags=re.IGNORECASE,
        )
        title = re.sub(
            rf"^{re.escape(suffix)}\s*\|\s*",
            "",
            title,
            flags=re.IGNORECASE,
        )
    title = re.sub(
        r"\s*\|\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s*"
        r"\d{2}/\d{2}/\d{4}\s*-\s*\d{2}:\d{2}\s*$",
        "",
        title,
        flags=re.IGNORECASE,
    )
    title = clean_text(title)
    if (
        not title
        or len(title) < 8
        or title.casefold() in {"news", "newsroom", "updates", source.name.casefold()}
        or "newsroom | product" in title.casefold()
    ):
        return None
    if isinstance(parser, _CerebrasArticleParser):
        published_at = parser.published_at
    elif source.id == "bytedance":
        published_at = normalize_date(bylines[0][1])
    elif source.id == "doubao":
        published_at = normalize_date(bytedance_official_sources.seed_blog_detail_date(body, url))
    else:
        published_at = normalize_date(
            title_suffix_date.group(1) if title_suffix_date else None
        ) or normalize_date(_published_value(parser, body))
    if not published_at:
        return None
    summary = strip_html(
        parser.meta.get("description", "")
        or parser.meta.get("og:description", "")
        or parser.meta.get("twitter:description", "")
    )
    if not summary:
        summary = f"{source.name} 发布“{title}”；完整事实与数据见原文。"
    summary = summary[:500].rstrip()
    event_type, importance = infer_event_type(title, summary)
    return {
        "id": article_id(source.id, canonical_url),
        "sourceId": source.id,
        "title": title[:220],
        "summary": summary,
        "type": event_type,
        "region": source.region,
        "sector": source.sector,
        "company": source.company,
        "companySlug": source.company_slug,
        "publishedAt": published_at,
        "importance": importance,
        "source": _source(source.name, canonical_url, "官方披露", "官方网站"),
    }


def discover_news_urls(source: NewsSource, body: str) -> list[str]:
    parser = ArticleHTMLParser()
    parser.feed(body)
    index_url = normalize_url(source.index_url)
    index_host = urlsplit(index_url).netloc
    aliases = bytedance_official_sources.seed_blog_aliases(body) if source.id == "doubao" else {}
    discovered: list[str] = []
    for href in parser.links:
        absolute = normalize_url(urljoin(source.index_url, href))
        parts = urlsplit(absolute)
        if parts.netloc != index_host or absolute == index_url:
            continue
        if not any(parts.path.startswith(prefix) for prefix in source.path_prefixes):
            continue
        if source.id == "bytedance":
            if not re.fullmatch(
                r"https://www\.bytedance\.com/newsroom/[a-z0-9]+(?:-[a-z0-9]+)*(?:\?locale=zh)?",
                absolute,
            ):
                continue
            absolute = f"https://www.bytedance.com{parts.path}?locale=zh"
        elif source.id == "doubao":
            if parts.scheme != "https" or parts.netloc != "seed.bytedance.com":
                continue
            key = aliases.get(unquote(parts.path.removeprefix("/zh/blog/")))
            if not key:
                continue
            absolute = f"https://seed.bytedance.com/zh/blog/{key}"
        if absolute not in discovered:
            discovered.append(absolute)
    return discovered[:MAX_NEWS_PER_SOURCE]


def _status(
    source_id: str,
    name: str,
    status: str,
    scanned: int,
    accepted: int,
    *,
    failed: int = 0,
    platform: str = "",
    error: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": source_id,
        "name": name,
        "status": status,
        "scanned": scanned,
        "accepted": accepted,
        "failed": failed,
    }
    if platform:
        result["platform"] = platform
    if error:
        result["error"] = clean_text(error)[:240]
    return result


def crawl_news_source(
    source: NewsSource, user_agent: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    started = time.monotonic()
    index_body = fetch_text(source.index_url, user_agent)
    urls = discover_news_urls(source, index_body)
    articles: list[dict[str, Any]] = []
    failures = 0
    for ordinal, url in enumerate(urls, 1):
        detail_fetch_succeeded = False
        try:
            detail_body = fetch_text(url, user_agent)
            detail_fetch_succeeded = True
            parsed = parse_news_article(source, url, detail_body)
            if parsed:
                articles.append(parsed)
            article_candidate_ledger.record_raw(
                source.id, ordinal, str(parsed.get("title") or "") if parsed else "", url,
                "parser-accepted" if parsed else "detail-parse-rejected",
                parsed, parser="builtin-company-html",
                detail_fetch_attempted=True, detail_fetch_succeeded=True,
            )
        except (HTTPError, URLError, TimeoutError, OSError, ValueError):
            failures += 1
            article_candidate_ledger.record_raw(
                source.id, ordinal, "", url,
                "detail-parse-error" if detail_fetch_succeeded else "detail-fetch-error",
                parser="builtin-company-html", detail_fetch_attempted=True,
                detail_fetch_succeeded=detail_fetch_succeeded,
            )
            article_candidate_ledger.record_html_attempt(
                source.id, ordinal, url, "detail-fetch-or-parse-error",
                parser="builtin-company-detail",
            )
    if not articles:
        raise RuntimeError(f"no dated articles parsed from {len(urls)} discovered links")
    elapsed = time.monotonic() - started
    print(
        f"source={source.id} accepted={len(articles)} scanned={len(urls)} "
        f"seconds={elapsed:.2f}",
        file=sys.stderr,
    )
    return articles, _status(
        source.id,
        source.name,
        "ok" if failures == 0 else "partial",
        len(urls),
        len(articles),
        failed=failures,
        platform="官方网站",
    )


def crawl_company_news(
    user_agent: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    articles: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=min(6, len(NEWS_SOURCES))) as executor:
        future_map = {
            executor.submit(copy_context().run, crawl_news_source, source, user_agent): source
            for source in NEWS_SOURCES
        }
        for future in as_completed(future_map):
            source = future_map[future]
            try:
                incoming, status = future.result()
                articles.extend(incoming)
                statuses.append(status)
            except Exception as exc:
                message = f"{source.id}: {type(exc).__name__}: {exc}"
                errors.append(message)
                statuses.append(
                    _status(
                        source.id,
                        source.name,
                        "error",
                        0,
                        0,
                        failed=1,
                        platform="官方网站",
                        error=str(exc),
                    )
                )
                print(f"Company source warning: {message}", file=sys.stderr)
    return articles, sorted(statuses, key=lambda item: item["id"]), errors


def sec_article(
    *,
    cik: str,
    company: str,
    company_slug: str,
    sector: str,
    form: str,
    filing_date: str,
    accession_number: str,
    primary_document: str,
    region: str = "美国",
) -> dict[str, Any]:
    accession_path = accession_number.replace("-", "")
    url = (
        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
        f"{accession_path}/{primary_document}"
    )
    importance = {
        "S-1": 94,
        "F-1": 94,
        "424B4": 92,
        "10-K": 87,
        "20-F": 87,
        "10-Q": 82,
        "6-K": 79,
        "8-K": 80,
    }.get(form, 74)
    event_type = (
        "IPO"
        if form in {"S-1", "F-1", "424B4"}
        else "财报"
        if form in {"10-K", "10-Q", "20-F"}
        else "监管文件"
    )
    label = {
        "10-K": "年度报告",
        "20-F": "年度报告",
        "10-Q": "季度报告",
        "6-K": "境外发行人报告",
        "8-K": "重大事项报告",
        "S-1": "上市注册文件",
        "F-1": "境外发行人上市注册文件",
        "424B4": "最终招股文件",
    }.get(form, "监管文件")
    return {
        "id": article_id("sec", url),
        "sourceId": "sec",
        "title": f"{company} 提交 {form}（{label}）",
        "summary": (
            f"SEC EDGAR 于 {filing_date} 收录 {company} 的 {form} 文件。"
            "原始文件包含本次披露的完整正文、附件和财务口径。"
        ),
        "type": event_type,
        "region": region,
        "sector": sector,
        "company": company,
        "companySlug": company_slug,
        "publishedAt": filing_date,
        "importance": importance,
        "source": _source("SEC EDGAR", url, "监管文件", "SEC"),
    }


def _resolve_sec_companies(
    user_agent: str,
) -> dict[str, tuple[str, str, str, str, str]]:
    body = fetch_text("https://www.sec.gov/files/company_tickers.json", user_agent)
    ticker_rows = json.loads(body)
    by_ticker = {
        row["ticker"].upper(): str(row["cik_str"]).zfill(10)
        for row in ticker_rows.values()
    }
    resolved: dict[str, tuple[str, str, str, str, str]] = {}
    for ticker, (company, slug, sector, region) in SEC_TRACKED.items():
        cik = by_ticker.get(ticker)
        if cik:
            resolved[ticker] = (cik, company, slug, sector, region)
    return resolved


def _sec_filing_rows(
    recent: dict[str, Any],
) -> Iterable[tuple[int, dict[str, str] | None, str]]:
    """Keep source-array ordinals and the existing pre-cap filing filters."""
    for index, form in enumerate(recent.get("form", [])):
        if form not in SUPPORTED_FORMS:
            yield index + 1, None, "unsupported-form"
            continue
        try:
            filing_date = normalize_date(recent["filingDate"][index])
            if not filing_date:
                yield index + 1, None, "invalid-or-missing-date"
                continue
            filing = {
                "form": form,
                "filingDate": filing_date,
                "accessionNumber": recent["accessionNumber"][index],
                "primaryDocument": recent["primaryDocument"][index],
            }
        except (IndexError, KeyError):
            yield index + 1, None, "missing-filing-field"
            continue
        yield index + 1, filing, "eligible-filing"


def _filing_arrays(recent: dict[str, Any]) -> Iterable[dict[str, str]]:
    for _, filing, _ in _sec_filing_rows(recent):
        if filing is not None:
            yield filing


def _record_sec_filing(
    recent: dict[str, Any], ordinal: int, cik: str, reason: str,
    article: dict[str, Any] | None = None,
) -> None:
    if article_candidate_ledger.RAW_ACTIVE.get() is None:
        return
    # Submissions provide no article title. The URL is the canonical EDGAR
    # address derived from the source accession/document, never a guessed ID.
    url = ""
    if article is not None:
        url = str(article["source"]["url"])
    else:
        try:
            accession = recent["accessionNumber"][ordinal - 1]
            document = recent["primaryDocument"][ordinal - 1]
            if isinstance(accession, str) and accession and isinstance(document, str) and document:
                url = (f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
                       f"{accession.replace('-', '')}/{document}")
        except (IndexError, KeyError, TypeError, ValueError):
            pass
    article_candidate_ledger.record_raw(
        "sec", ordinal, "", url, reason, article, parser="sec-submissions-json"
    )


def _latest_metric(
    company_facts: dict[str, Any],
    metric_id: str,
    label: str,
    concepts: tuple[str, ...],
) -> dict[str, Any] | None:
    namespace = company_facts.get("facts", {}).get("us-gaap", {})
    candidates: list[dict[str, Any]] = []
    for concept in concepts:
        units = namespace.get(concept, {}).get("units", {})
        for unit in ("USD", "USD/shares"):
            for fact in units.get(unit, []):
                if fact.get("form") not in {"10-K", "10-Q", "20-F", "6-K"}:
                    continue
                if not all(key in fact for key in ("val", "filed", "end")):
                    continue
                candidates.append(
                    {
                        "id": metric_id,
                        "label": label,
                        "value": fact["val"],
                        "unit": unit,
                        "periodEnd": fact["end"],
                        "filedAt": fact["filed"],
                        "form": fact.get("form"),
                        "fiscalYear": fact.get("fy"),
                        "fiscalPeriod": fact.get("fp"),
                        "accessionNumber": fact.get("accn"),
                        "concept": concept,
                    }
                )
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda item: (
            item.get("filedAt", ""),
            item.get("periodEnd", ""),
            str(item.get("accessionNumber", "")),
        ),
    )


def _company_financials(
    *,
    cik: str,
    ticker: str,
    company: str,
    company_slug: str,
    body: str,
) -> dict[str, Any]:
    company_facts = json.loads(body)
    metrics = [
        metric
        for metric_id, label, concepts in FINANCIAL_CONCEPTS
        if (metric := _latest_metric(company_facts, metric_id, label, concepts))
    ]
    return {
        "company": company,
        "companySlug": company_slug,
        "ticker": ticker,
        "cik": cik,
        "entityName": company_facts.get("entityName") or company,
        "metrics": metrics,
        "source": _source(
            "SEC Company Facts",
            f"https://www.sec.gov/edgar/browse/?CIK={int(cik)}",
            "监管文件",
            "SEC",
        ),
    }


def crawl_sec(
    user_agent: str,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    company_facts: dict[str, Any] = {}
    resolved = _resolve_sec_companies(user_agent)
    failures = 0
    for ticker, (cik, company, company_slug, sector, region) in resolved.items():
        try:
            submissions = json.loads(
                fetch_text(f"https://data.sec.gov/submissions/CIK{cik}.json", user_agent)
            ).get("filings", {}).get("recent", {})
            filing_rows = list(_sec_filing_rows(submissions))
            # The original cap applies after form/date/field filtering. Keep
            # that order, including ordinary Python slicing semantics.
            selected = set([
                ordinal for ordinal, filing, _ in filing_rows if filing is not None
            ][:MAX_FILINGS_PER_COMPANY])
            for ordinal, filing, reason in filing_rows:
                if filing is None:
                    _record_sec_filing(submissions, ordinal, cik, reason)
                    continue
                if ordinal not in selected:
                    _record_sec_filing(submissions, ordinal, cik, "source-item-cap-not-selected")
                    continue
                article = sec_article(
                    cik=cik,
                    company=company,
                    company_slug=company_slug,
                    sector=sector,
                    region=region,
                    form=filing["form"],
                    filing_date=filing["filingDate"],
                    accession_number=filing["accessionNumber"],
                    primary_document=filing["primaryDocument"],
                )
                articles.append(article)
                _record_sec_filing(submissions, ordinal, cik, "parser-accepted", article)
            company_facts[company_slug] = _company_financials(
                cik=cik,
                ticker=ticker,
                company=company,
                company_slug=company_slug,
                body=fetch_text(
                    f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                    user_agent,
                ),
            )
        except Exception as exc:
            failures += 1
            print(f"SEC warning: {ticker} ({type(exc).__name__}: {exc})", file=sys.stderr)
    if not articles:
        raise RuntimeError("SEC returned no supported filings")
    return (
        articles,
        company_facts,
        _status(
            "sec",
            "SEC EDGAR",
            "ok" if failures == 0 else "partial",
            len(resolved),
            len(articles),
            failed=failures,
            platform="SEC",
        ),
    )


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"missing source configuration: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("source configuration must be a JSON object")
    return payload


def _xml_local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _xml_text(node: ET.Element, names: Sequence[str]) -> str:
    wanted = {name.lower() for name in names}
    for child in node.iter():
        if _xml_local(child.tag) in wanted:
            text = clean_text(" ".join(child.itertext()))
            if text:
                return text
    return ""


def _xml_link(node: ET.Element) -> str:
    for child in node.iter():
        if _xml_local(child.tag) != "link":
            continue
        href = clean_text(child.attrib.get("href", ""))
        relation = child.attrib.get("rel", "alternate")
        if href and relation in {"alternate", ""}:
            return href
        text = clean_text(child.text or "")
        if text:
            return text
    return ""


def _matches_keywords(
    title: str,
    summary: str,
    keywords: Sequence[str],
    *,
    title_only: bool = False,
) -> bool:
    if not keywords:
        return True
    haystack = title if title_only else f"{title} {summary}"
    folded = haystack.casefold()
    return any(_keyword_in_text(keyword, folded) for keyword in keywords)


def _keyword_in_text(keyword: str, folded_haystack: str) -> bool:
    normalized = keyword.casefold().strip()
    if not normalized:
        return False
    if re.fullmatch(r"[a-z0-9 ]+", normalized):
        return bool(
            re.search(
                rf"(?<![a-z0-9]){re.escape(normalized)}(?![a-z0-9])",
                folded_haystack,
            )
        )
    return normalized in folded_haystack


def _matches_required_keywords(
    title: str,
    summary: str,
    required_keywords: Sequence[str],
    *,
    title_only: bool = False,
) -> bool:
    if not required_keywords:
        return True
    folded = (title if title_only else f"{title} {summary}").casefold()
    return any(_keyword_in_text(keyword, folded) for keyword in required_keywords)


def _external_article(
    spec: dict[str, Any],
    *,
    title: str,
    summary: str,
    url: str,
    published_at: str,
    forced_type: str | None = None,
    source_name: str | None = None,
    source_level: str | None = None,
    platform: str | None = None,
    company: str | None = None,
    company_slug: str | None = None,
    person_slug: str | None = None,
    authors: list[str] | None = None,
) -> dict[str, Any]:
    inferred_company, inferred_slug, inferred_company_region = infer_company(title, summary)
    region = spec.get("region") or inferred_company_region or infer_region(title, summary)
    sector = infer_sector(title, summary, spec.get("sector", "AI / AGI"))
    event_type, importance = infer_event_type(
        title, summary, forced_type=forced_type or spec.get("eventType")
    )
    result: dict[str, Any] = {
        "id": article_id(spec["id"], url),
        "sourceId": spec["id"],
        "title": clean_title(title)[:220],
        "summary": strip_html(summary)[:500].rstrip()
        or f"{source_name or spec['name']} 发布相关公开信息，完整内容见原文。",
        "type": event_type,
        "region": region if region in VALID_REGIONS else "全球",
        "sector": sector,
        "company": company or inferred_company,
        "publishedAt": published_at,
        "importance": int(spec.get("importance", importance)),
        "source": _source(
            source_name or spec["name"],
            url,
            source_level or spec.get("sourceLevel", "媒体报道"),
            platform or spec.get("platform", spec["name"]),
        ),
    }
    slug = company_slug or inferred_slug
    if slug:
        result["companySlug"] = slug
    if person_slug:
        result["personSlug"] = person_slug
    if authors:
        result["authors"] = authors[:12]
    return result


_CAPITAL_GOOGLE_FEEDS = {
    "user-track-innovation-capital-google-cn",
    "user-track-innovation-capital-google-us",
}
# Reviewed issuer names only. Do not derive a company from a search term,
# a publisher name or an unverified title fragment.
# https://news.pedaily.cn/202612/573299.shtml
# https://www.chinaventure.com.cn/news/111-20261216-394494.html
_CAPITAL_ISSUERS = {
    "士泽生物": "士泽生物",
    "士泽生物医药股份有限公司": "士泽生物",
}


def _capital_google_text(
    title: str, summary: str, publisher: str,
) -> tuple[str, str]:
    """Only strip Google News' exact attribution for this RSS item."""
    if publisher and title.endswith(f" - {publisher}"):
        headline = title.removesuffix(f" - {publisher}").strip()
        if headline:
            if summary in {title, f"{headline} {publisher}"}:
                summary = headline
            title = headline
    return title, summary


def _capital_financing_issuer(title: str) -> str | None:
    """Require an unambiguous completed-round subject in the headline."""
    if title.count("融资") != 1 or not financing_event_supported(title):
        return None
    match = re.fullmatch(
        r"(?P<issuer>[^，。、：；\s]{2,36}?)(?:宣布)?(?:已)?完成"
        r"(?:(?:逾|超|近|约)?(?:\d+(?:\.\d+)?|数)(?:亿|万)?(?:元人民币|人民币|美元|元))?"
        r"(?:[A-Z]\+?|天使|种子)轮融资"
        r"(?:[，,](?:加速|推进|用于|资金将)[^，,。；;！？!?]{1,60})?。?",
        title,
    )
    return _CAPITAL_ISSUERS.get(match["issuer"]) if match else None


def parse_feed_items(body: str, spec: dict[str, Any]) -> list[dict[str, Any]]:
    root = ET.fromstring(body)
    entries = [
        node
        for node in root.iter()
        if _xml_local(node.tag) in {"item", "entry"}
    ]
    accepted: list[dict[str, Any]] = []
    seen: set[str] = set()
    at_capacity = False
    for ordinal, node in enumerate(entries, 1):
        title = clean_title(_xml_text(node, ("title",)))
        url = _xml_link(node)
        def audit(reason: str, article: dict[str, Any] | None = None) -> None:
            article_candidate_ledger.record_raw(
                str(spec.get("id") or ""), ordinal, title, url, reason, article,
                detail_fetch_attempted=False,
            )
        if at_capacity:
            audit("source-item-cap-not-evaluated")
            continue
        summary = strip_html(_xml_text(node, ("description", "summary", "content")))
        published_at = normalize_date(
            _xml_text(node, ("pubdate", "published", "updated", "date"))
        )
        if not title or not url or not published_at:
            audit("missing-title" if not title else "missing-url" if not url
                  else "invalid-or-missing-date")
            continue
        normalized = normalize_url(url)
        if is_known_source_navigation(spec.get("id"), normalized):
            audit("known-source-navigation")
            continue
        if normalized in seen:
            audit("duplicate-url")
            continue
        allowed_hosts = tuple(spec.get("allowedHosts", []))
        hostname = (urlsplit(normalized).hostname or "").lower()
        if allowed_hosts and not any(
            hostname == host or hostname.endswith(f".{host}") for host in allowed_hosts
        ):
            audit("host-not-allowed")
            continue
        capital_google = (
            spec.get("id") in _CAPITAL_GOOGLE_FEEDS
            and hostname == "news.google.com"
            and not spec.get("company") and not spec.get("companySlug")
        )
        if capital_google:
            title, summary = _capital_google_text(
                title, summary, _xml_text(node, ("source",))
            )
        if not _matches_keywords(
            title,
            summary,
            spec.get("keywords", []),
            title_only=bool(spec.get("strictTitleKeywords")),
        ):
            audit("keyword-mismatch")
            continue
        if not _matches_required_keywords(
            title,
            summary,
            spec.get("requiredKeywords", []),
            title_only=bool(spec.get("strictRequiredTitleKeywords")),
        ):
            audit("required-keyword-mismatch")
            continue
        article = _external_article(
            spec,
            title=title,
            summary=summary,
            url=normalized,
            published_at=published_at,
            forced_type=spec.get("eventType"),
        )
        if capital_google and article.get("type") == "融资":
            issuer = _capital_financing_issuer(title)
            if issuer:
                if article["company"] not in {"科技产业", issuer}:
                    # A known second entity in the headline makes attribution
                    # ambiguous. Do not assign the financing to the partner.
                    article["company"] = "科技产业"
                    article.pop("companySlug", None)
                elif not article.get("companySlug"):
                    article["company"] = issuer
        accepted.append(article)
        audit("parser-accepted", accepted[-1])
        seen.add(normalized)
        if len(accepted) >= int(spec.get("maxItems", 12)):
            if article_candidate_ledger.RAW_ACTIVE.get() is None:
                break
            at_capacity = True
    return accepted


def parse_sina_items(body: str, spec: dict[str, Any]) -> list[dict[str, Any]]:
    payload = json.loads(body)
    rows = payload.get("result", {}).get("data", payload.get("data", []))
    if isinstance(rows, dict):
        rows = rows.get("data", rows.get("list", []))
    accepted: list[dict[str, Any]] = []
    at_capacity = False
    for ordinal, row in enumerate(rows if isinstance(rows, list) else [], 1):
        if not isinstance(row, dict):
            article_candidate_ledger.record_raw(str(spec.get("id") or ""), ordinal, "", "",
                                                "invalid-json-row", parser="sina-json")
            continue
        title = clean_title(str(row.get("title") or ""))
        url = str(row.get("url") or row.get("wapurl") or "")
        def audit(reason: str, article: dict[str, Any] | None = None) -> None:
            article_candidate_ledger.record_raw(str(spec.get("id") or ""), ordinal, title, url,
                                                reason, article, parser="sina-json")
        if at_capacity:
            audit("source-item-cap-not-evaluated")
            continue
        summary = strip_html(str(row.get("intro") or row.get("summary") or ""))
        published_at = normalize_date(
            row.get("createtime") or row.get("ctime") or row.get("time")
        )
        if not title or not url or not published_at:
            audit("missing-title" if not title else "missing-url" if not url
                  else "invalid-or-missing-date")
            continue
        if not _matches_keywords(
            title,
            summary,
            spec.get("keywords", []),
            title_only=True,
        ):
            audit("keyword-mismatch")
            continue
        if not _matches_required_keywords(
            title,
            summary,
            spec.get("requiredKeywords", []),
            title_only=bool(spec.get("strictRequiredTitleKeywords")),
        ):
            audit("required-keyword-mismatch")
            continue
        accepted.append(
            _external_article(
                spec,
                title=title,
                summary=summary,
                url=url,
                published_at=published_at,
                source_name=spec.get("name", "新浪财经"),
                source_level=spec.get("sourceLevel", "媒体报道"),
                platform=spec.get("platform", "新浪"),
            )
        )
        audit("parser-accepted", accepted[-1])
        if len(accepted) >= int(spec.get("maxItems", 15)):
            if article_candidate_ledger.RAW_ACTIVE.get() is None:
                break
            at_capacity = True
    return accepted


def parse_mittrchina_items(body: str, spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Read the same public news list used by the publisher's browser frontend.

    The HTML entry point is a JavaScript shell, not an RSS feed. Never treat an
    API error or a changed response schema as a successful empty collection.
    Article links are built from validated publisher IDs, not supplied URLs.
    """
    payload = json.loads(body)
    if not isinstance(payload, dict) or payload.get("code") != 10000:
        raise ValueError("mittrchina public news API did not return success")
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ValueError("mittrchina public news list schema changed")
    limit = max(0, min(int(spec.get("maxItems", 12)), 20))
    if limit == 0 and article_candidate_ledger.RAW_ACTIVE.get() is None:
        return []
    accepted: list[dict[str, Any]] = []
    seen: set[int] = set()
    at_capacity = limit == 0
    for ordinal, row in enumerate(data["items"], 1):
        if ordinal > 100 and article_candidate_ledger.RAW_ACTIVE.get() is None:
            break
        if not isinstance(row, dict):
            article_candidate_ledger.record_raw(str(spec.get("id") or ""), ordinal, "", "",
                                                "invalid-json-row", parser="mittrchina-json")
            continue
        article_id = row.get("id")
        raw_title = row.get("name")
        title = clean_title(raw_title) if isinstance(raw_title, str) else ""
        valid_id = type(article_id) is int and 0 < article_id < 1_000_000_000
        url = f"https://www.mittrchina.com/news/detail/{article_id}" if valid_id else ""
        def audit(reason: str, article: dict[str, Any] | None = None) -> None:
            article_candidate_ledger.record_raw(str(spec.get("id") or ""), ordinal, title, url,
                                                reason, article, parser="mittrchina-json")
        if ordinal > 100:
            audit("source-scan-cap-not-evaluated")
            continue
        if at_capacity:
            audit("source-item-cap-not-evaluated")
            continue
        if not valid_id:
            audit("invalid-publisher-id")
            continue
        if article_id in seen:
            audit("duplicate-publisher-id")
            continue
        raw_summary = row.get("summary")
        timestamp = row.get("start_time")
        if not isinstance(raw_title, str) or type(timestamp) not in (int, float) or timestamp <= 0:
            audit("missing-title" if not isinstance(raw_title, str) else "invalid-or-missing-date")
            continue
        summary = strip_html(raw_summary) if isinstance(raw_summary, str) else ""
        published_at = normalize_date(timestamp)
        if not title or not published_at:
            audit("missing-title" if not title else "invalid-or-missing-date")
            continue
        if not _matches_keywords(title, summary, spec.get("keywords", []),
                                 title_only=bool(spec.get("strictTitleKeywords"))):
            audit("keyword-mismatch")
            continue
        accepted.append(_external_article(
            spec, title=title, summary=summary,
            url=f"https://www.mittrchina.com/news/detail/{article_id}",
            published_at=published_at,
            source_name=spec.get("name", "麻省理工科技评论中文网"),
            source_level="媒体报道", platform="专业媒体",
        ))
        audit("parser-accepted", accepted[-1])
        seen.add(article_id)
        if len(accepted) >= limit:
            if article_candidate_ledger.RAW_ACTIVE.get() is None:
                break
            at_capacity = True
    return accepted


def _crawl_config_source(
    spec: dict[str, Any], user_agent: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    started = time.monotonic()
    if spec.get("adapter") == "cena_official_rss":
        try:
            from . import cena_official_rss
        except ImportError:
            import cena_official_rss
        articles, scanned, reasons = cena_official_rss.collect(
            spec, user_agent, make_article=_external_article,
            infer_sector=infer_sector, audit=article_candidate_ledger.record_raw,
        )
        status = _status(
            spec["id"], spec["name"], "ok" if articles else "empty",
            scanned, len(articles), platform=spec["platform"],
        )
        status["rssRawEntries"] = scanned
        status["rssAdmissionCounts"] = reasons
        return articles, status
    body = fetch_text(spec["url"], user_agent)
    raw_feed_entries: int | None = None
    if spec.get("adapter") == "sina_json":
        articles = parse_sina_items(body, spec)
    elif spec.get("adapter") == "mittrchina_json":
        articles = parse_mittrchina_items(body, spec)
    else:
        # Preserve the legacy scanned/accepted counters; record the actual
        # pre-filter RSS/Atom volume separately for source coverage diagnosis.
        # A compatibility adapter may recover non-XML responses, in which
        # case the raw entry count is unknown rather than zero.
        try:
            root = ET.fromstring(body)
            if _xml_local(root.tag) in {"rss", "feed", "rdf"}:
                raw_feed_entries = sum(
                    _xml_local(node.tag) in {"item", "entry"} for node in root.iter()
                )
        except ET.ParseError:
            pass
        articles = parse_feed_items(body, spec)
    elapsed = time.monotonic() - started
    print(
        f"source={spec['id']} accepted={len(articles)} seconds={elapsed:.2f}",
        file=sys.stderr,
    )
    status_value = "ok" if articles else "empty"
    status = _status(
        spec["id"],
        spec["name"],
        status_value,
        len(articles),
        len(articles),
        platform=spec.get("platform", spec["name"]),
    )
    if raw_feed_entries is not None:
        status["rssRawEntries"] = raw_feed_entries
    return articles, status


def _crawl_config_group(
    specs: Sequence[dict[str, Any]], user_agent: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    articles: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    errors: list[str] = []
    if not specs:
        return articles, statuses, errors
    with ThreadPoolExecutor(max_workers=min(6, len(specs))) as executor:
        future_map = {
            executor.submit(copy_context().run, _crawl_config_source, spec, user_agent): spec
            for spec in specs
            if spec.get("enabled", True)
        }
        for future in as_completed(future_map):
            spec = future_map[future]
            try:
                incoming, status = future.result()
                articles.extend(incoming)
                statuses.append(status)
            except Exception as exc:
                message = f"{spec['id']}: {type(exc).__name__}: {exc}"
                errors.append(message)
                statuses.append(
                    _status(
                        spec["id"],
                        spec["name"],
                        "error",
                        0,
                        0,
                        failed=1,
                        platform=spec.get("platform", spec["name"]),
                        error=str(exc),
                    )
                )
                print(f"Source warning: {message}", file=sys.stderr)
    return articles, sorted(statuses, key=lambda item: item["id"]), errors


def parse_x_timeline(body: str, spec: dict[str, Any]) -> list[dict[str, Any]]:
    accepted: list[dict[str, Any]] = []
    seen: set[str] = set()
    next_data = re.search(
        r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
        body,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if next_data:
        try:
            payload = json.loads(html.unescape(next_data.group(1)))
            entries = (
                payload.get("props", {})
                .get("pageProps", {})
                .get("timeline", {})
                .get("entries", [])
            )
            for ordinal, entry in enumerate(entries, 1):
                tweet = entry.get("content", {}).get("tweet", {})
                tweet_id = str(
                    tweet.get("id_str")
                    or tweet.get("conversation_id_str")
                    or ""
                )
                text_value = clean_text(
                    str(tweet.get("full_text") or tweet.get("text") or "")
                )
                visible_text = re.sub(r"https?://\S+", "", text_value).strip()
                published_at = normalize_date(tweet.get("created_at"))
                if (
                    not tweet_id
                    or len(visible_text) < 20
                    or not published_at
                ):
                    article_candidate_ledger.record_raw(
                        spec["id"], ordinal, text_value, "",
                        "missing-id-short-text-or-invalid-date", parser="x-timeline-json",
                    )
                    continue
                url = normalize_url(
                    f"https://x.com/{spec.get('handle', spec['id'])}/status/{tweet_id}"
                )
                forced_type = "人物观点" if spec.get("kind") == "person" else None
                accepted.append(
                    _external_article(
                        spec,
                        title=f"{spec['name']}：{text_value[:150]}",
                        summary=text_value,
                        url=url,
                        published_at=published_at,
                        forced_type=forced_type,
                        source_name=f"{spec['name']} on X",
                        source_level="原始材料",
                        platform="X",
                        company=spec.get("company") or spec["name"],
                        company_slug=spec.get("companySlug"),
                        person_slug=spec.get("personSlug"),
                    )
                )
                seen.add(url)
                article_candidate_ledger.record_raw(
                    spec["id"], ordinal, text_value, url, "parser-accepted",
                    accepted[-1], parser="x-timeline-json",
                )
                if len(accepted) >= int(spec.get("maxItems", 6)):
                    return accepted
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass
    status_pattern = re.compile(
        r'href=["\'](https?://(?:x|twitter)\.com/[^"\']+/status/\d+[^"\']*)["\']',
        flags=re.IGNORECASE,
    )
    for ordinal, match in enumerate(status_pattern.finditer(body), 1):
        url = normalize_url(html.unescape(match.group(1)))
        if url in seen:
            article_candidate_ledger.record_raw(
                spec["id"], ordinal, "", url, "duplicate-url", parser="x-timeline-html-heuristic",
            )
            continue
        window = body[max(0, match.start() - 4500) : min(len(body), match.end() + 4500)]
        text_matches = re.findall(
            r'<p[^>]*class=["\'][^"\']*timeline-Tweet-text[^"\']*["\'][^>]*>(.*?)</p>',
            window,
            flags=re.IGNORECASE | re.DOTALL,
        )
        time_matches = re.findall(
            r'<time[^>]*datetime=["\']([^"\']+)["\']', window, flags=re.IGNORECASE
        )
        text_value = strip_html(text_matches[-1] if text_matches else "")
        visible_text = re.sub(r"https?://\S+", "", text_value).strip()
        published_at = next(
            (value for raw in reversed(time_matches) if (value := normalize_date(raw))),
            None,
        )
        if len(visible_text) < 20 or not published_at:
            article_candidate_ledger.record_raw(
                spec["id"], ordinal, text_value, url, "short-text-or-invalid-date",
                parser="x-timeline-html-heuristic",
            )
            continue
        name = spec["name"]
        title = f"{name}：{text_value[:150]}"
        forced_type = "人物观点" if spec.get("kind") == "person" else None
        accepted.append(
            _external_article(
                spec,
                title=title,
                summary=text_value,
                url=url,
                published_at=published_at,
                forced_type=forced_type,
                source_name=f"{name} on X",
                source_level="原始材料",
                platform="X",
                company=spec.get("company") or name,
                company_slug=spec.get("companySlug"),
                person_slug=spec.get("personSlug"),
            )
        )
        seen.add(url)
        article_candidate_ledger.record_raw(
            spec["id"], ordinal, text_value, url, "parser-accepted",
            accepted[-1], parser="x-timeline-html-heuristic",
        )
        if len(accepted) >= int(spec.get("maxItems", 6)):
            break
    return accepted


def crawl_x_profile(
    spec: dict[str, Any], user_agent: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    profile_url = spec.get("url") or (
        "https://syndication.twitter.com/srv/timeline-profile/screen-name/"
        f"{quote_plus(spec['handle'])}"
    )
    body = fetch_text(profile_url, user_agent)
    articles = parse_x_timeline(body, spec)
    return articles, _status(
        spec["id"],
        spec["name"],
        "ok" if articles else "empty",
        len(articles),
        len(articles),
        platform="X",
    )


def crawl_x(
    specs: Sequence[dict[str, Any]], user_agent: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    articles: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=min(5, len(specs))) as executor:
        future_map = {
            executor.submit(copy_context().run, crawl_x_profile, spec, user_agent): spec
            for spec in specs
            if spec.get("enabled", True)
        }
        for future in as_completed(future_map):
            spec = future_map[future]
            try:
                incoming, status = future.result()
                articles.extend(incoming)
                statuses.append(status)
            except Exception as exc:
                message = f"{spec['id']}: {type(exc).__name__}: {exc}"
                errors.append(message)
                statuses.append(
                    _status(
                        spec["id"],
                        spec["name"],
                        "error",
                        0,
                        0,
                        failed=1,
                        platform="X",
                        error=str(exc),
                    )
                )
                print(f"X source warning: {message}", file=sys.stderr)
    return articles, sorted(statuses, key=lambda item: item["id"]), errors


def parse_openalex(body: str, spec: dict[str, Any]) -> list[dict[str, Any]]:
    payload = json.loads(body)
    accepted: list[dict[str, Any]] = []
    at_capacity = False
    for ordinal, work in enumerate(payload.get("results", []), 1):
        if at_capacity:
            # The normal parser never evaluates these rows. Capture only
            # observable identity fields; malformed tail data must not change
            # an already accepted result or run author/date parsing.
            tail = work if isinstance(work, dict) else {}
            location = tail.get("primary_location")
            location = location if isinstance(location, dict) else {}
            title = clean_title(str(tail.get("title") or tail.get("display_name") or ""))
            url = str(location.get("landing_page_url") or tail.get("doi") or tail.get("id") or "")
            article_candidate_ledger.record_raw(
                str(spec.get("id") or ""), ordinal, title, url,
                "source-item-cap-not-evaluated", parser="openalex-json"
            )
            continue
        title = clean_title(str(work.get("title") or work.get("display_name") or ""))
        published_at = normalize_date(work.get("publication_date"))
        location = work.get("primary_location") or {}
        url = (
            location.get("landing_page_url")
            or work.get("doi")
            or work.get("id")
            or ""
        )
        def audit(reason: str, article: dict[str, Any] | None = None) -> None:
            article_candidate_ledger.record_raw(
                str(spec.get("id") or ""), ordinal, title, str(url), reason, article,
                parser="openalex-json"
            )
        if not title or not published_at or not url:
            audit("missing-title" if not title else "missing-url" if not url
                  else "invalid-or-missing-date")
            continue
        if not _matches_keywords(
            title,
            "",
            spec.get("keywords", []),
            title_only=True,
        ):
            audit("keyword-mismatch")
            continue
        authors = [
            item.get("author", {}).get("display_name", "")
            for item in work.get("authorships", [])
            if item.get("author", {}).get("display_name")
        ]
        venue = (location.get("source") or {}).get("display_name") or "OpenAlex"
        summary = (
            f"OpenAlex 收录的人工智能研究成果；作者："
            f"{'、'.join(authors[:5]) or '详见记录'}；发表载体：{venue}。"
        )
        accepted.append(
            _external_article(
                spec,
                title=title,
                summary=summary,
                url=url,
                published_at=published_at,
                forced_type="论文",
                source_name=f"OpenAlex · {venue}",
                source_level="数据库记录",
                platform="OpenAlex",
                company="AI 研究",
                authors=authors,
            )
        )
        audit("parser-accepted", accepted[-1])
        if len(accepted) >= int(spec.get("maxItems", 12)):
            if article_candidate_ledger.RAW_ACTIVE.get() is None:
                break
            at_capacity = True
    return accepted


def crawl_paper_source(
    spec: dict[str, Any], user_agent: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source_url = spec["url"].replace(
        "{today}", datetime.now(UTC).date().isoformat()
    )
    body = fetch_text(source_url, user_agent)
    if spec.get("adapter") == "openalex":
        articles = parse_openalex(body, spec)
    else:
        feed_spec = {
            **spec,
            "eventType": "论文",
            "sourceLevel": spec.get("sourceLevel", "原始材料"),
        }
        articles = parse_feed_items(body, feed_spec)
    return articles, _status(
        spec["id"],
        spec["name"],
        "ok" if articles else "empty",
        len(articles),
        len(articles),
        platform=spec.get("platform", spec["name"]),
    )


def crawl_papers(
    specs: Sequence[dict[str, Any]], user_agent: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    articles: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    errors: list[str] = []
    for spec in specs:
        if not spec.get("enabled", True):
            statuses.append(
                _status(
                    spec["id"],
                    spec["name"],
                    "disabled",
                    0,
                    0,
                    platform=spec.get("platform", spec["name"]),
                )
            )
            continue
        try:
            incoming, status = crawl_paper_source(spec, user_agent)
            articles.extend(incoming)
            statuses.append(status)
        except Exception as exc:
            message = f"{spec['id']}: {type(exc).__name__}: {exc}"
            errors.append(message)
            statuses.append(
                _status(
                    spec["id"],
                    spec["name"],
                    "error",
                    0,
                    0,
                    failed=1,
                    platform=spec.get("platform", spec["name"]),
                    error=str(exc),
                )
            )
            print(f"Paper source warning: {message}", file=sys.stderr)
    return articles, sorted(statuses, key=lambda item: item["id"]), errors


def load_existing_payload(
    output_path: Path = OUTPUT_PATH, legacy_path: Path = LEGACY_PATH
) -> dict[str, Any]:
    if output_path.exists():
        return json.loads(output_path.read_text(encoding="utf-8"))
    if legacy_path.exists():
        legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
        return {
            "schemaVersion": 3,
            "generatedAt": legacy.get("updated_at"),
            "articleCount": len(legacy.get("events", [])),
            "articles": legacy.get("events", []),
            "companyFacts": {},
            "sourceStatus": [],
            "qualityGate": {},
        }
    return {
        "schemaVersion": 3,
        "generatedAt": None,
        "articleCount": 0,
        "articles": [],
        "companyFacts": {},
        "sourceStatus": [],
        "qualityGate": {},
    }


def _title_fingerprint(article: dict[str, Any]) -> str:
    title = re.sub(r"[^\w\u4e00-\u9fff]+", "", article.get("title", "").casefold())
    return "|".join(
        (
            article.get("companySlug") or article.get("company", ""),
            article.get("publishedAt", ""),
            title,
        )
    )


def merge_articles(
    existing: list[dict[str, Any]], incoming: list[dict[str, Any]],
    *, apply_capacity: bool = True,
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for article in existing:
        source_url = article.get("source", {}).get("url")
        if source_url:
            merged[normalize_url(source_url)] = article
    for article in incoming:
        source_url = article["source"]["url"]
        key = normalize_url(source_url)
        if key in merged:
            previous = merged[key]
            curated = bool(previous.get("curated"))
            merged[key] = {
                **previous,
                **article,
                "id": previous.get("id", article["id"]),
                "title": (
                    previous.get("title") if curated else article.get("title")
                )
                or previous.get("title")
                or article["title"],
                "summary": (
                    previous.get("summary") if curated else article.get("summary")
                )
                or previous.get("summary")
                or article["summary"],
                "importance": max(
                    int(previous.get("importance", 0)),
                    int(article.get("importance", 0)),
                ),
            }
        else:
            merged[key] = article
    article_candidate_ledger.record_stage(
        "canonical-url-dedup", [*existing, *incoming], list(merged.values())
    )
    if (article_candidate_ledger.ACTIVE.get() is not None
            or article_candidate_ledger.PASSIVE_ACTIVE.get() is not None):
        for row in [*existing, *incoming]:
            url = row.get("source", {}).get("url")
            if url and normalize_url(url) in merged:
                article_candidate_ledger.record_duplicate(row, merged[normalize_url(url)])
    deduplicated: dict[str, dict[str, Any]] = {}
    for article in sorted(
        merged.values(),
        key=lambda item: (
            item.get("publishedAt", ""),
            int(item.get("importance", 0)),
            item.get("id", ""),
        ),
        reverse=True,
    ):
        fingerprint = _title_fingerprint(article)
        if fingerprint not in deduplicated:
            deduplicated[fingerprint] = article
        else:
            article_candidate_ledger.record_duplicate(article, deduplicated[fingerprint])
    unique = list(deduplicated.values())
    article_candidate_ledger.record_stage("title-dedup", list(merged.values()), unique)
    if not apply_capacity:
        return unique
    retained = unique[:MAX_ARTICLES]
    article_candidate_ledger.record_stage("capacity-retention", unique, retained)
    return retained


def repair_media_company_attribution(
    articles: list[dict[str, Any]],
    *, social_manifest: dict | None = None,
) -> list[dict[str, Any]]:
    """Repair generated media ownership and stale financing labels.

    This function runs over the merged existing+incoming snapshot, so rule
    fixes can migrate previously published non-primary media rows on the next
    crawler run rather than protecting stale classifications behind URL
    deduplication.  Curated and primary rows retain their authored labels.
    """

    repaired: list[dict[str, Any]] = []
    for article in articles:
        verified_prelisting_identity = False
        verified_social_identity = False
        if str(article.get("sourceId", "")).startswith("user-source-social-reviewed-"):
            try:
                from .social_reviewed_publications import verified_publication
            except ImportError:
                from social_reviewed_publications import verified_publication
            verified_social_identity = verified_publication(article, social_manifest) is not None
        if str(article.get("sourceId", "")).startswith("prelisting-direct-"):
            try:
                from .prelisting_direct_sources import verified_company_attribution, is_evergreen_company_profile
            except ImportError:
                from prelisting_direct_sources import verified_company_attribution, is_evergreen_company_profile
            verified_prelisting_identity = verified_company_attribution(article)
            if verified_prelisting_identity and is_evergreen_company_profile(article.get("title")):
                continue
        source = article.get("source", {})
        source_role = str(
            source.get("sourceRole") or article.get("sourceRole") or ""
        ).casefold()
        is_primary = source_role == "primary" or str(
            source.get("evidenceGrade") or ""
        ).upper() in {"A", "B"}
        if article.get("curated") or is_primary or source.get("level") != "媒体报道":
            repaired.append(article)
            continue
        next_article = dict(article)
        if not (verified_prelisting_identity or verified_social_identity):
            company, company_slug, _ = infer_company(str(article.get("title", "")), "")
            next_article["company"] = company
            if company_slug:
                next_article["companySlug"] = company_slug
            else:
                next_article.pop("companySlug", None)
        if (
            not is_primary
            and article.get("type") == "融资"
            and not financing_event_supported(
                article.get("title"), article.get("summary")
            )
        ):
            event_type, importance = infer_event_type(
                str(article.get("title", "")),
                str(article.get("summary", "")),
            )
            next_article["type"] = event_type
            next_article["importance"] = importance
        repaired.append(next_article)
    return repaired


def replace_source_batches(
    existing: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
    statuses: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if article_candidate_ledger.source_window_preservation_active():
        # A rolling source window is not an authoritative deletion manifest.
        # Keep previously published rows until the normal quality gate, unless
        # the source was explicitly disabled. Do not deduplicate or truncate
        # before quality and classification have been evaluated.
        disabled_ids = {
            status["id"] for status in statuses
            if status.get("status") == "disabled"
        }
        preserved = [
            article for article in existing
            if article.get("curated") or article.get("sourceId") not in disabled_ids
        ]
        staged = [*preserved, *(article for article in incoming
                                if article.get("sourceId") not in disabled_ids)]
        article_candidate_ledger.record_stage(
            "source-window-preservation", [*existing, *incoming], staged
        )
        return staged
    successful_ids = {
        status["id"]
        for status in statuses
        if status.get("status") == "disabled"
        or (
            status.get("status") in {"ok", "partial"}
            and status.get("accepted", 0) > 0
            # A bounded first-page prelisting scan is not a deletion manifest.
            # Normal retention, not this partial source batch, expires history.
            and not str(status.get("id", "")).startswith("prelisting-direct-")
        )
    }
    preserved = [
        article
        for article in existing
        if article.get("curated")
        or not article.get("sourceId")
        or article.get("sourceId") not in successful_ids
    ]
    # Observe legacy source-batch replacement before URL/title deduplication.
    # PASSIVE_ACTIVE records only; it must not select rolling retention or
    # change the candidate list used by the production policy.
    if article_candidate_ledger.PASSIVE_ACTIVE.get() is not None:
        article_candidate_ledger.record_stage(
            "source-window-preservation", [*existing, *incoming],
            [*preserved, *incoming],
        )
    return merge_articles(preserved, incoming)


def post_publication_dedup(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The tracking adapter installs its event-clustering implementation."""
    return articles


def merge_approved_articles(
    old: list[dict[str, Any]], new: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Select an approved whole record, never blend weaker source metadata.

    Keep a baseline ID only for the same source and URL. Cross-source winners
    keep their own IDs and the ledger links the displaced candidate to them.
    """
    try:
        from .snapshot_retention import canonical_article_url
    except ImportError:
        from snapshot_retention import canonical_article_url
    def rank(row: dict[str, Any]) -> tuple:
        return (*publication_priority(row), row.get("lastVerifiedAt", ""),
                int(row.get("qualityScore", 0)), int(row.get("importance", 0)),
                row.get("id", ""))

    # Use both the historic crawler key and the final snapshot URL key;
    # the latter prevents another deduplication from leaving spare capacity.
    merged: dict[str, dict[str, Any]] = {}
    for article in [*old, *new]:
        key = normalize_url(article["source"]["url"])
        previous = merged.get(key)
        if previous is None:
            merged[key] = article
            continue
        winner = article if rank(article) >= rank(previous) else previous
        if winner is article and article.get("sourceId") == previous.get("sourceId"):
            winner = {**article, "id": previous["id"]}
        article_candidate_ledger.record_duplicate(previous, winner)
        article_candidate_ledger.record_duplicate(article, winner)
        merged[key] = winner
    unique_urls = list(merged.values())
    article_candidate_ledger.record_stage("canonical-url-dedup", [*old, *new], unique_urls)
    by_url: dict[str, dict[str, Any]] = {}
    for article in sorted(unique_urls, key=rank, reverse=True):
        key = canonical_article_url(article)
        if key in by_url:
            article_candidate_ledger.record_duplicate(article, by_url[key])
        else:
            by_url[key] = article
    canonical = list(by_url.values())
    article_candidate_ledger.record_stage("snapshot-url-dedup", unique_urls, canonical)
    by_title: dict[str, dict[str, Any]] = {}
    for article in sorted(canonical, key=rank, reverse=True):
        key = _title_fingerprint(article)
        if key in by_title:
            article_candidate_ledger.record_duplicate(article, by_title[key])
        else:
            by_title[key] = article
    unique = list(by_title.values())
    article_candidate_ledger.record_stage("title-dedup", canonical, unique)
    return unique


def apply_adaptive_source_limits(
    articles: list[dict[str, Any]], incoming: list[dict[str, Any]],
    statuses: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Apply existing adaptive-source history bounds to eligible rows only."""
    try:
        from .adaptive_public_sources import DEFAULT_HISTORY_LIMIT
    except ImportError:
        from adaptive_public_sources import DEFAULT_HISTORY_LIMIT
    limits = {}
    for status in statuses:
        if (status.get("adapter") == "adaptive-public-v1"
                and not status.get("publisherHandoff")
                and not status.get("publicationWithheld")
                and status.get("status") in {"ok", "partial"}
                and int(status.get("accepted", 0) or 0) > 0):
            try:
                limit = int(status.get("historyLimit", DEFAULT_HISTORY_LIMIT) or DEFAULT_HISTORY_LIMIT)
            except (TypeError, ValueError):
                limit = DEFAULT_HISTORY_LIMIT
            limits[status["id"]] = max(1, min(60, limit))
    seen: Counter[str] = Counter()
    retained = []
    for article in articles:
        source_id = article.get("sourceId", "")
        if source_id in limits and not article.get("curated"):
            if seen[source_id] >= limits[source_id]:
                continue
            seen[source_id] += 1
        retained.append(article)
    return retained


def select_refresh_candidates(
    existing: list[dict[str, Any]], incoming: list[dict[str, Any]],
    statuses: list[dict[str, Any]], observation_at: str,
    *, capacity_tail: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Apply staged source-history preservation without owning a ledger.

    An opt-in in-memory tail captures only rows lost to the final capacity
    slice, never rows rejected earlier. The caller must still verify the
    final snapshot and later publication/metadata checks before using it.
    No additional rows are published by this hook.
    """
    if capacity_tail is not None:
        capacity_tail.clear()
    token = article_candidate_ledger.SOURCE_WINDOW_PRESERVATION_ACTIVE.set(True)
    try:
        staged = replace_source_batches(existing, incoming, statuses)
        article_candidate_ledger.record_stage(
            "source-policy", [*existing, *incoming], staged
        )
        approved = repair_media_company_attribution(staged)
        article_candidate_ledger.record_stage(
            "classification-and-publication", staged, approved
        )
        baseline_keys = {
            article_candidate_ledger.identity(row) for row in existing
        }
        old = [row for row in approved
               if article_candidate_ledger.identity(row) in baseline_keys
               and row.get("lastVerifiedAt") != observation_at]
        new = [row for row in approved
               if article_candidate_ledger.identity(row) not in baseline_keys
               or row.get("lastVerifiedAt") == observation_at]
        unique = merge_approved_articles(old, new)
        clustered = post_publication_dedup(unique)
        article_candidate_ledger.record_stage("event-dedup", unique, clustered)
        ranked = sorted(
            clustered,
            key=lambda row: (
                row.get("publishedAt", ""), int(row.get("importance", 0)),
                row.get("id", ""),
            ),
            reverse=True,
        )
        bounded = apply_adaptive_source_limits(ranked, incoming, statuses)
        article_candidate_ledger.record_stage(
            "adaptive-source-retention", ranked, bounded
        )
        retained = bounded[:MAX_ARTICLES]
        article_candidate_ledger.record_stage("capacity-retention", bounded, retained)
        for status in statuses:
            if status.get("adapter") == "adaptive-public-v1" and not status.get("publisherHandoff"):
                source_id = status.get("id")
                source_incoming = [row for row in incoming if row.get("sourceId") == source_id]
                source_retained = [row for row in retained if row.get("sourceId") == source_id]
                incoming_urls = {normalize_url(row["source"]["url"]) for row in source_incoming}
                previous = sum(normalize_url(row["source"]["url"]) not in incoming_urls
                               for row in source_retained)
                status["newAccepted"] = len(source_incoming)
                status["retainedCount"] = len(source_retained)
                if previous:
                    status["retainedPrevious"] = True
                    status["retainedPreviousCount"] = previous
                else:
                    status.pop("retainedPrevious", None)
                    status.pop("retainedPreviousCount", None)
        if any("candidateCount" in row for row in statuses):
            try:
                from .source_performance import annotate_publication_metrics
            except ImportError:
                from source_performance import annotate_publication_metrics
            annotate_publication_metrics(
                incoming, retained, statuses,
                withheld_source_ids={
                    row["id"] for row in statuses if row.get("publicationWithheld")
                },
            )
        if capacity_tail is not None:
            capacity_tail.extend(deepcopy(bounded[MAX_ARTICLES:]))
        return retained
    finally:
        article_candidate_ledger.SOURCE_WINDOW_PRESERVATION_ACTIVE.reset(token)


def process_refresh_candidates(
    existing: list[dict[str, Any]], incoming: list[dict[str, Any]],
    statuses: list[dict[str, Any]], observation_at: str,
    *, ledger: article_candidate_ledger.CandidateLedger | None = None,
    capacity_tail: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], article_candidate_ledger.CandidateLedger]:
    """Attach the private rolling ledger to the storage-free selector."""
    ledger = ledger or article_candidate_ledger.CandidateLedger(observation_at)
    ledger.add(existing, "baseline")
    ledger.add(incoming, "crawl-accepted")
    token = article_candidate_ledger.ACTIVE.set(ledger)
    try:
        retained = select_refresh_candidates(
            existing, incoming, statuses, observation_at,
            capacity_tail=capacity_tail,
        )
        return retained, ledger
    finally:
        article_candidate_ledger.ACTIVE.reset(token)


def merge_source_status(
    existing: list[dict[str, Any]], incoming: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    statuses = {item["id"]: item for item in existing if item.get("id")}
    statuses.update({item["id"]: item for item in incoming if item.get("id")})
    return [statuses[key] for key in sorted(statuses)]


def validate_article(article: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in ("id", "title", "summary", "type", "region", "sector", "company", "publishedAt"):
        if not article.get(field):
            errors.append(f"missing:{field}")
    if article.get("type") not in VALID_EVENT_TYPES:
        errors.append("invalid:type")
    if article.get("region") not in VALID_REGIONS:
        errors.append("invalid:region")
    if normalize_date(article.get("publishedAt")) != article.get("publishedAt"):
        errors.append("invalid:date")
    source = article.get("source", {})
    url = source.get("url", "")
    if urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).netloc:
        errors.append("invalid:url")
    if source.get("level") not in VALID_SOURCE_LEVELS:
        errors.append("invalid:source-level")
    if not (0 <= int(article.get("importance", -1)) <= 100):
        errors.append("invalid:importance")
    errors.extend(validate_observation_metadata(article))
    return errors


def evaluate_quality(
    articles: list[dict[str, Any]],
    source_status: list[dict[str, Any]],
    settings: dict[str, Any],
) -> dict[str, Any]:
    invalid = [
        {"id": article.get("id", "unknown"), "errors": validate_article(article)}
        for article in articles
        if validate_article(article)
    ]
    urls = [normalize_url(item.get("source", {}).get("url", "")) for item in articles]
    platforms = {
        item.get("source", {}).get("platform")
        for item in articles
        if item.get("source", {}).get("platform")
    }
    levels = {item.get("source", {}).get("level") for item in articles}
    regions = {item.get("region") for item in articles}
    event_types = {item.get("type") for item in articles}
    healthy_sources = sum(
        1
        for item in source_status
        if item.get("status") in {"ok", "partial"} and item.get("accepted", 0) > 0
    )
    counts = Counter(
        item.get("sourceId") or item.get("source", {}).get("name", "unknown")
        for item in articles
    )
    max_share = (max(counts.values()) / len(articles)) if articles and counts else 1.0
    checks = {
        "minimumArticles": {
            "actual": len(articles),
            "required": int(settings.get("minimumArticles", 30)),
            "passed": len(articles) >= int(settings.get("minimumArticles", 30)),
        },
        "minimumHealthySources": {
            "actual": healthy_sources,
            "required": int(settings.get("minimumHealthySources", 4)),
            "passed": healthy_sources >= int(settings.get("minimumHealthySources", 4)),
        },
        "minimumRegions": {
            "actual": len(regions),
            "required": int(settings.get("minimumRegions", 2)),
            "passed": len(regions) >= int(settings.get("minimumRegions", 2)),
        },
        "minimumSourceLevels": {
            "actual": len(levels),
            "required": int(settings.get("minimumSourceLevels", 2)),
            "passed": len(levels) >= int(settings.get("minimumSourceLevels", 2)),
        },
        "minimumPlatforms": {
            "actual": len(platforms),
            "required": int(settings.get("minimumPlatforms", 3)),
            "passed": len(platforms) >= int(settings.get("minimumPlatforms", 3)),
        },
        "minimumEventTypes": {
            "actual": len(event_types),
            "required": int(settings.get("minimumEventTypes", 5)),
            "passed": len(event_types) >= int(settings.get("minimumEventTypes", 5)),
        },
        "minimumChinaArticles": {
            "actual": sum(item.get("region") == "中国" for item in articles),
            "required": int(settings.get("minimumChinaArticles", 5)),
            "passed": sum(item.get("region") == "中国" for item in articles)
            >= int(settings.get("minimumChinaArticles", 5)),
        },
        "minimumUsArticles": {
            "actual": sum(item.get("region") == "美国" for item in articles),
            "required": int(settings.get("minimumUsArticles", 10)),
            "passed": sum(item.get("region") == "美国" for item in articles)
            >= int(settings.get("minimumUsArticles", 10)),
        },
        "maximumSingleSourceShare": {
            "actual": round(max_share, 4),
            "required": float(settings.get("maximumSingleSourceShare", 0.6)),
            "passed": max_share <= float(settings.get("maximumSingleSourceShare", 0.6)),
        },
        "invalidArticles": {
            "actual": len(invalid),
            "required": 0,
            "passed": not invalid,
        },
        "uniqueUrls": {
            "actual": len(set(urls)),
            "required": len(urls),
            "passed": len(set(urls)) == len(urls),
        },
    }
    return {
        "passed": all(check["passed"] for check in checks.values()),
        "checks": checks,
        "invalidArticles": invalid[:20],
    }


def write_if_changed(
    articles: list[dict[str, Any]],
    previous_payload: dict[str, Any],
    output_path: Path = OUTPUT_PATH,
    *,
    company_facts: dict[str, Any] | None = None,
    source_status: list[dict[str, Any]] | None = None,
    quality_gate: dict[str, Any] | None = None,
) -> bool:
    next_company_facts = (
        company_facts if company_facts is not None else previous_payload.get("companyFacts", {})
    )
    next_source_status = (
        source_status if source_status is not None else previous_payload.get("sourceStatus", [])
    )
    next_quality_gate = (
        quality_gate if quality_gate is not None else previous_payload.get("qualityGate", {})
    )
    unchanged = (
        articles == previous_payload.get("articles", [])
        and next_company_facts == previous_payload.get("companyFacts", {})
        and next_source_status == previous_payload.get("sourceStatus", [])
        and next_quality_gate == previous_payload.get("qualityGate", {})
        and output_path.exists()
        and previous_payload.get("schemaVersion") == 3
    )
    if unchanged:
        print(f"No snapshot changes ({len(articles)} articles).")
        return False
    preserved_metadata = {
        key: previous_payload[key]
        for key in (
            "refreshAudit",
            "trackingConfigHash",
            "trackingEnrichedAt",
            "trackCoverage",
        )
        if key in previous_payload
    }
    payload = {
        **preserved_metadata,
        "schemaVersion": 3,
        "generatedAt": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "articleCount": len(articles),
        "articles": articles,
        "companyFacts": next_company_facts,
        "sourceStatus": next_source_status,
        "qualityGate": next_quality_gate,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Updated {output_path.relative_to(ROOT)} "
        f"({len(articles)} articles, {len(next_company_facts)} financial profiles)."
    )
    return True


def _selected_groups(source: str) -> tuple[str, ...]:
    if source == "all":
        return ("company", "prelisting", "feeds", "x", "papers", "discovery", "sec")
    if source == "news":
        return ("company", "prelisting", "feeds", "x", "discovery")
    if source == "company":
        return ("company", "prelisting")
    return (source,)


_PRIVATE_CAPACITY_CAPTURE: ContextVar[dict[str, Any] | None] = ContextVar(
    "private_prelisting_capacity_capture", default=None
)
_PRIVATE_CAPACITY_STRICT: ContextVar[bool] = ContextVar(
    "private_prelisting_capacity_strict", default=True
)


@contextmanager
def capture_prelisting_capacity(*, strict: bool = True):
    """Opt-in private, in-process handoff; never a public index or approval.

    The caller must run the ordinary governed crawler and check its exit
    status. Later writers still require separate deterministic processing
    and final snapshot validation before any publication.
    """
    if _PRIVATE_CAPACITY_CAPTURE.get() is not None:
        raise RuntimeError("nested capacity capture is not supported")
    result: dict[str, Any] = {}
    token = _PRIVATE_CAPACITY_CAPTURE.set(result)
    strict_token = _PRIVATE_CAPACITY_STRICT.set(strict)
    try:
        yield result
    except BaseException:
        result.clear()
        raise
    finally:
        _PRIVATE_CAPACITY_STRICT.reset(strict_token)
        _PRIVATE_CAPACITY_CAPTURE.reset(token)


def _main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source",
        choices=("all", "news", "company", "prelisting", "feeds", "x", "papers", "discovery", "sec"),
        default="all",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Only normalize and validate the existing snapshot.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the current snapshot without fetching or writing.",
    )
    parser.add_argument(
        "--rolling-retention",
        action="store_true",
        help="Use the staged rolling-window pipeline; initially for frequent news refresh.",
    )
    parser.add_argument(
        "--preserve-source-history",
        action="store_true",
        help="Use staged source-history preservation without a private candidate ledger.",
    )
    args = parser.parse_args()

    capture = _PRIVATE_CAPACITY_CAPTURE.get()
    capacity_tail = None
    if capture is not None:
        capture.clear()
        if (args.offline or args.validate_only
                or not (args.rolling_retention or args.preserve_source_history)
                or args.source not in {"all", "news"}
                or not getattr(repair_media_company_attribution,
                               "_article_publication_gate", False)):
            raise ValueError("capacity capture requires a governed staged live refresh")
        capacity_tail = []

    config = load_config()
    payload = load_existing_payload()
    observation_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    existing_articles = prepare_existing_articles(
        payload.get("articles", []), payload.get("generatedAt")
    )
    if args.validate_only:
        quality = evaluate_quality(
            payload.get("articles", []),
            payload.get("sourceStatus", []),
            config.get("qualityGate", {}),
        )
        print(json.dumps(quality, ensure_ascii=False))
        return 0 if quality["passed"] else 1

    incoming: list[dict[str, Any]] = []
    company_facts = dict(payload.get("companyFacts", {}))
    new_statuses: list[dict[str, Any]] = []
    errors: list[str] = []
    selected = _selected_groups(args.source)
    user_agent = os.environ.get("SEC_USER_AGENT", "").strip() or DEFAULT_USER_AGENT
    raw_ledger = (article_candidate_ledger.CandidateLedger(observation_at)
                  if args.rolling_retention and not args.offline else None)
    raw_token = article_candidate_ledger.RAW_ACTIVE.set(raw_ledger)
    direct_scan = {}

    if not args.offline:
        for group in selected:
            try:
                if group == "company":
                    items, statuses, group_errors = crawl_company_news(user_agent)
                elif group == "prelisting":
                    try:
                        from .prelisting_direct_sources import crawl_all as crawl_prelisting
                    except ImportError:
                        from prelisting_direct_sources import crawl_all as crawl_prelisting
                    if capture is not None:
                        from .prelisting_history_recheck import observe_crawl
                        items, statuses, group_errors = observe_crawl(
                            ledger=raw_ledger or article_candidate_ledger.PASSIVE_ACTIVE.get(),
                            capture=direct_scan, crawl=crawl_prelisting)
                    else:
                        items, statuses, group_errors = crawl_prelisting(
                            ledger=raw_ledger or article_candidate_ledger.PASSIVE_ACTIVE.get())
                elif group == "feeds":
                    items, statuses, group_errors = _crawl_config_group(
                        config.get("feeds", []), user_agent
                    )
                elif group == "x":
                    items, statuses, group_errors = crawl_x(
                        config.get("xProfiles", []), user_agent
                    )
                elif group == "papers":
                    items, statuses, group_errors = crawl_papers(
                        config.get("papers", []), user_agent
                    )
                elif group == "discovery":
                    items, statuses, group_errors = _crawl_config_group(
                        config.get("publicDiscovery", []), user_agent
                    )
                else:
                    sec_items, sec_facts, sec_status = crawl_sec(user_agent)
                    items, statuses, group_errors = sec_items, [sec_status], []
                    company_facts.update(sec_facts)
                incoming.extend(items)
                new_statuses.extend(statuses)
                errors.extend(group_errors)
            except Exception as exc:
                errors.append(f"{group}: {type(exc).__name__}: {exc}")

    article_candidate_ledger.RAW_ACTIVE.reset(raw_token)
    article_candidate_ledger.observe_crawl_accepted(incoming)
    ledger = None
    staged_selection = False
    if args.offline:
        merged = merge_articles([], existing_articles)
    else:
        incoming = apply_incoming_observations(
            existing_articles, incoming, observation_at
        )
        if args.rolling_retention:
            merged, ledger = process_refresh_candidates(
                existing_articles, incoming, new_statuses, observation_at, ledger=raw_ledger,
                capacity_tail=capacity_tail,
            )
            staged_selection = True
        elif args.preserve_source_history:
            merged = select_refresh_candidates(
                existing_articles, incoming, new_statuses, observation_at,
                capacity_tail=capacity_tail,
            )
            staged_selection = True
        else:
            merged = replace_source_batches(
                existing_articles, incoming, new_statuses
            )
    if not staged_selection:
        merged = repair_media_company_attribution(merged)
    source_status = merge_source_status(
        payload.get("sourceStatus", []), new_statuses
    )
    quality = evaluate_quality(
        merged, source_status, config.get("qualityGate", {})
    )
    result = {
        "sources": list(selected),
        "incoming": len(incoming),
        "total": len(merged),
        "financialProfiles": len(company_facts),
        "healthySources": sum(
            item.get("status") in {"ok", "partial"} and item.get("accepted", 0) > 0
            for item in source_status
        ),
        "qualityPassed": quality["passed"],
        "errors": errors,
    }
    if not quality["passed"]:
        if ledger is not None:
            ledger.finish(existing_articles, "quality-gate-failed-baseline-retained")
        print("Quality gate failed; previous snapshot retained.", file=sys.stderr)
        print(json.dumps({"result": result, "qualityGate": quality}, ensure_ascii=False))
        return 1
    write_if_changed(
        merged,
        payload,
        company_facts=company_facts,
        source_status=source_status,
        quality_gate=quality,
    )
    if ledger is not None:
        ledger.finish(merged, "crawler-snapshot-written")
    print(json.dumps(result, ensure_ascii=False))
    if not args.offline and not incoming:
        return 1
    if capture is not None:
        # Bind only to the exact core snapshot actually written. This digest
        # is not the terminal digest: subsequent writers must not simply
        # relabel these rows with a new hash.
        try:
            snapshot_bytes = OUTPUT_PATH.read_bytes()
            written = json.loads(snapshot_bytes)
            if (written.get("articles") != merged
                    or written.get("articleCount") != len(merged)
                    or written.get("qualityGate", {}).get("passed") is not True):
                raise ValueError("capacity capture does not match written core snapshot")
            capture.update({"coreSnapshotSha256": hashlib.sha256(snapshot_bytes).hexdigest(),
                            "observedAt": observation_at,
                            "rows": deepcopy(capacity_tail),
                            "directScan": deepcopy(direct_scan),
                            "currentInputUrls": sorted({
                                normalize_url(r["source"]["url"])
                                for r in [*existing_articles, *incoming]
                                if r.get("source", {}).get("url")
                            })})
        except (OSError, ValueError, TypeError, AttributeError):
            capture.clear()
            if _PRIVATE_CAPACITY_STRICT.get():
                raise
            print("Independent index capture unavailable; no candidate handoff.", file=sys.stderr)
    return 0


def _full_refresh_audit_enabled(argv: list[str]) -> bool:
    effective = [arg for arg in argv if arg != "--preserve-source-history"]
    return effective in ([], ["--source", "all"], ["--source=all"])


def _frequent_refresh_audit_enabled(argv: list[str]) -> bool:
    return argv in (["--source", "news", "--preserve-source-history"],
                    ["--source=news", "--preserve-source-history"])


def main() -> int:
    try:
        from .full_refresh_candidate_audit import observe_phase, SCOPE_ENV, FREQUENT_SCOPE
    except ImportError:
        from full_refresh_candidate_audit import observe_phase, SCOPE_ENV, FREQUENT_SCOPE
    scope = os.environ.get(SCOPE_ENV, "full")
    enabled = (_frequent_refresh_audit_enabled(sys.argv[1:]) if scope == FREQUENT_SCOPE
               else scope == "full" and _full_refresh_audit_enabled(sys.argv[1:]))
    with observe_phase("core", OUTPUT_PATH, enabled=enabled) as observer:
        result = _main()
        observer.complete(result)
        return result


if __name__ == "__main__":
    raise SystemExit(main())
