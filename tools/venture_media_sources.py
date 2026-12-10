"""Strict, side-effect-free discovery and detail parsing for two media sites.

This module does not fetch pages, create source identities, score articles or
change publication policy.  A caller supplies public HTML and a watchlist, then
runs the ordinary crawler's attribution, quality and publication gates.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit


DETAIL_HOSTS = {
    "pedaily": "news.pedaily.cn",
    "chinaventure": "m.chinaventure.com.cn",
}
INDEX_HOSTS = {
    "pedaily": frozenset({"pedaily.cn", "www.pedaily.cn", "news.pedaily.cn"}),
    "chinaventure": frozenset({
        "chinaventure.com.cn", "www.chinaventure.com.cn", "m.chinaventure.com.cn",
    }),
}
PEDAILY_CHIP_ROOT = "https://news.pedaily.cn/i-chip/"
PEDAILY_CHIP_MAX_PAGES = 5
# Independently verified publisher category roots; these are discovery
# surfaces, not alternative hosts for a rejected article or archive.
PEDAILY_SECTOR_ROOTS = (
    PEDAILY_CHIP_ROOT,
    "https://www.pedaily.cn/i-ai/",
    "https://www.pedaily.cn/i107/",
    "https://www.pedaily.cn/i109/",
)
MAX_WINDOW_DAYS = 45
MAX_HTML_CHARS = 2_000_000
MIN_BODY_CHARS = 80

_DETAIL_PATHS = {
    "pedaily": re.compile(r"/([0-9]{6})/([0-9]+)\.shtml"),
    "chinaventure": re.compile(r"/news/([0-9]+)-([0-9]{8})-([0-9]+)\.html"),
}
_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
})
_IGNORED_TAGS = frozenset({"script", "style", "noscript", "template"})
_HIDDEN_CLASSES = frozenset({"hidden", "d-none", "visually-hidden", "sr-only"})
_FIELD_MARKERS = {
    "newstitle": "publisher_headline",
    "news-content": "pedaily_body",
    "article_resource": "chinaventure_date",
    "article_container": "chinaventure_body",
}
_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})"
)
_VISIBLE_TIMESTAMP = re.compile(
    r"^([0-9]{4}-[0-9]{2}-[0-9]{2})[ T]([0-9]{2}:[0-9]{2}:[0-9]{2})(?=\s|$)"
)
_DATE_TOKEN = re.compile(r"(?<![0-9])[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}(?![0-9])")


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _url_parts(url: Any):
    if (not isinstance(url, str) or not url or len(url) > 8192
            or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url)
            or "\\" in url):
        return None
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.netloc
                or parts.username is not None or parts.password is not None
                or ":" in parts.netloc or "%" in parts.netloc or "%" in parts.path):
            return None
    except ValueError:
        return None
    return parts


def canonical_detail_url(url: str, publisher: str) -> str:
    """Accept only the reviewed HTTPS host and exact detail path shape.

    Query strings, fragments, credentials, explicit ports and encoded paths are
    rejected instead of being silently rewritten into a different request.
    Dates in paths validate URL syntax only; they never supply publication dates.
    """
    if (not isinstance(publisher, str) or publisher not in DETAIL_HOSTS
            or "?" in str(url) or "#" in str(url)):
        return ""
    parts = _url_parts(url)
    if parts is None or parts.netloc.casefold() != DETAIL_HOSTS[publisher]:
        return ""
    match = _DETAIL_PATHS[publisher].fullmatch(parts.path)
    if not match:
        return ""
    try:
        if publisher == "pedaily":
            month = match[1]
            date(int(month[:4]), int(month[4:]), 1)
        else:
            stamp = match[2]
            date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:]))
    except ValueError:
        return ""
    return f"https://{DETAIL_HOSTS[publisher]}{parts.path}"


def _trusted_index_url(url: str, publisher: str) -> bool:
    parts = _url_parts(url)
    return bool(
        parts is not None and isinstance(publisher, str) and publisher in INDEX_HOSTS
        and parts.netloc.casefold() in INDEX_HOSTS[publisher]
        and not parts.fragment
        and not any(part in {".", ".."} for part in parts.path.split("/"))
    )


@dataclass
class _TextField:
    name: str
    chunks: list[str] = field(default_factory=list)
    closed: bool = False
    href: str = ""

    def text(self) -> str:
        return _clean_text(" ".join(self.chunks))


@dataclass
class _Frame:
    tag: str
    hidden: bool
    fields: list[_TextField]


def _hidden_node(tag: str, values: dict[str, str], markers: set[str]) -> bool:
    if (tag in _IGNORED_TAGS or "hidden" in values
            or values.get("aria-hidden", "").strip().casefold() == "true"
            or "newsai" in markers or bool(markers & _HIDDEN_CLASSES)):
        return True
    style = re.sub(r"/\*.*?\*/", "", values.get("style", ""), flags=re.S)
    return bool(re.search(
        r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|"
        r"content-visibility\s*:\s*hidden)\s*(?:!important\s*)?(?:;|$)",
        style, flags=re.I,
    ))


class _VisiblePublisherHTML(HTMLParser):
    """Capture scoped visible fields, with explicit counts and scope closure."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[_Frame] = []
        self.fields: dict[str, list[_TextField]] = {}
        self.links: list[_TextField] = []
        self.publication_times: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, self_closing=tag in _VOID_TAGS)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, self_closing=True)

    def _start(self, tag, attrs, *, self_closing):
        values: dict[str, str] = {}
        duplicates: set[str] = set()
        for key, value in attrs:
            key = key.casefold()
            if key in values:
                duplicates.add(key)
            values[key] = value or ""
        classes = set(values.get("class", "").casefold().split())
        markers = set(classes)
        if values.get("id"):
            markers.add(values["id"].strip().casefold())
        hidden = bool(self.stack and self.stack[-1].hidden) or _hidden_node(tag, values, markers)
        captures: list[_TextField] = []
        if not hidden:
            in_chinaventure_article = any(
                captured.name == "chinaventure_article"
                for frame in self.stack for captured in frame.fields
            )
            names = ["headline"] if tag == "h1" else []
            names.extend(
                name for marker, name in _FIELD_MARKERS.items()
                if marker in markers
                and (not name.startswith("chinaventure_") or in_chinaventure_article)
            )
            # The mobile template uses h1 for related links and comments too.
            # Only its observed article wrapper owns title/date/body evidence.
            if tag == "div" and "article_content_mob" in classes:
                names.append("chinaventure_article")
            if tag == "h1" and in_chinaventure_article:
                names.append("chinaventure_scoped_headline")
                if "maintitle_mob" in classes:
                    names.append("chinaventure_headline")
            if names and duplicates & {"id", "class", "style", "aria-hidden"}:
                self.errors.append("ambiguous_field_attributes")
            for name in names:
                captured = _TextField(name)
                self.fields.setdefault(name, []).append(captured)
                captures.append(captured)
            if tag == "meta":
                key = (values.get("property") or values.get("name") or "").strip().casefold()
                published_attribute = any(
                    attr.casefold() in {"property", "name"}
                    and (value or "").strip().casefold() == "article:published_time"
                    for attr, value in attrs
                )
                if published_attribute and duplicates & {"property", "name", "content"}:
                    self.errors.append("ambiguous_publication_attributes")
                if key == "article:published_time":
                    self.publication_times.append(values.get("content", "").strip())
            if tag == "a" and values.get("href") and "href" not in duplicates:
                link = _TextField("link", href=values["href"])
                self.links.append(link)
                captures.append(link)
        if self_closing:
            for captured in captures:
                captured.closed = True
        else:
            self.stack.append(_Frame(tag, hidden, captures))

    def handle_endtag(self, tag):
        index = next((i for i in range(len(self.stack) - 1, -1, -1)
                      if self.stack[i].tag == tag), None)
        if index is None:
            return
        for i in range(len(self.stack) - 1, index - 1, -1):
            frame = self.stack.pop()
            for captured in frame.fields:
                # An implicitly closed target container cannot borrow the rest
                # of the page as its body. Unclosed ordinary p/li nodes are OK.
                captured.closed = i == index

    def handle_data(self, data):
        if self.stack and self.stack[-1].hidden:
            return
        for frame in self.stack:
            for captured in frame.fields:
                captured.chunks.append(data)

    def unique_text(self, name: str) -> str:
        values = self.fields.get(name, [])
        if not values:
            raise ValueError(f"{name}_missing")
        if len(values) != 1:
            raise ValueError(f"{name}_ambiguous")
        if not values[0].closed:
            raise ValueError(f"{name}_scope_unclosed")
        value = values[0].text()
        if not value:
            raise ValueError(f"{name}_missing")
        return value


def _parse_html(html: str) -> _VisiblePublisherHTML:
    if not isinstance(html, str) or not html.strip():
        raise ValueError("html_missing")
    if len(html) > MAX_HTML_CHARS:
        raise ValueError("html_exceeds_budget")
    parser = _VisiblePublisherHTML()
    parser.feed(html)
    parser.close()
    return parser


def discover_detail_candidates(index_url: str, html: str, publisher: str) -> list[dict[str, str]]:
    """Return distinct visible anchors to exact publisher detail URLs only.

    The supplied index is the base URL. An HTML ``base`` element cannot change
    request destinations. Link titles are discovery hints, never body evidence.
    """
    if not _trusted_index_url(index_url, publisher):
        return []
    parser = _parse_html(html)
    found: dict[str, dict[str, str]] = {}
    for link in parser.links:
        if not link.closed:
            continue
        try:
            # urljoin normalizes dot segments and some repeated slashes. Check
            # the unmodified href first, so unsafe paths cannot disappear.
            raw = urlsplit(link.href)
            if (any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in link.href)
                    or any(char in link.href for char in ("\\", "?", "#"))
                    or "%" in raw.path or "//" in raw.path
                    or any(part in {".", ".."} for part in raw.path.split("/"))):
                continue
            absolute = urljoin(index_url, link.href)
        except ValueError:
            continue
        url = canonical_detail_url(absolute, publisher)
        if not url:
            continue
        title = link.text()
        if url not in found:
            found[url] = {"url": url, "title": title, "discoveryUrl": index_url}
        elif not found[url]["title"] and title:
            found[url]["title"] = title
    return list(found.values())


def pedaily_sector_next_index_url(index_url: str, html: str) -> str:
    """Follow only an observed visible sequential link in an approved category."""
    root = next((value for value in PEDAILY_SECTOR_ROOTS
                 if index_url == value or re.fullmatch(re.escape(value) + r"[2-5]/", index_url)), "")
    if not root:
        return ""
    page = 1 if index_url == root else int(index_url[len(root):].rstrip("/"))
    if page >= PEDAILY_CHIP_MAX_PAGES:
        return ""
    parser = _parse_html(html)
    expected = root + str(page + 1) + "/"
    links = set()
    for link in parser.links:
        if not link.closed or link.text() != "下一页":
            continue
        # Restrict raw links to the two observed forms before normalization.
        if link.href not in (expected, urlsplit(expected).path):
            return ""
        links.add(link.href)
    return expected if links else ""


def pedaily_chip_next_index_url(index_url: str, html: str) -> str:
    """Retain the existing chip-only helper contract for existing callers."""
    if index_url != PEDAILY_CHIP_ROOT and not re.fullmatch(
            re.escape(PEDAILY_CHIP_ROOT) + r"[2-5]/", index_url):
        return ""
    return pedaily_sector_next_index_url(index_url, html)


def _metadata_date(parser: _VisiblePublisherHTML, *, required: bool) -> str | None:
    values = parser.publication_times
    if not values and not required:
        return None
    if not values:
        raise ValueError("publication_time_missing")
    if len(values) != 1:
        raise ValueError("publication_time_ambiguous")
    value = values[0]
    if not _TIMESTAMP.fullmatch(value):
        raise ValueError("publication_time_invalid")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError
    except ValueError as exc:
        raise ValueError("publication_time_invalid") from exc
    return stamp.date().isoformat()


def parse_publisher_detail(url: str, html: str) -> dict[str, str]:
    """Read one canonical page; raise ``ValueError(reason)`` on uncertainty.

    The publication day comes only from the reviewed detail field. The parser
    neither asserts a financing event nor extracts amounts or round labels.
    """
    publisher = next((key for key in DETAIL_HOSTS if canonical_detail_url(url, key)), "")
    if not publisher:
        raise ValueError("invalid_detail_url")
    parser = _parse_html(html)
    if parser.errors:
        raise ValueError(parser.errors[0])
    if publisher == "pedaily":
        title = parser.unique_text("headline")
        if parser.unique_text("publisher_headline") != title:
            raise ValueError("headline_mismatch")
        published = _metadata_date(parser, required=True)
        body = parser.unique_text("pedaily_body")
        method = "detail_article_published_time"
    else:
        parser.unique_text("chinaventure_article")
        title = parser.unique_text("chinaventure_headline")
        if parser.unique_text("chinaventure_scoped_headline") != title:
            raise ValueError("headline_mismatch")
        visible = parser.unique_text("chinaventure_date")
        if len(_DATE_TOKEN.findall(visible)) != 1:
            raise ValueError("publication_date_ambiguous")
        match = _VISIBLE_TIMESTAMP.match(visible)
        if not match:
            raise ValueError("publication_time_invalid")
        try:
            published = datetime.fromisoformat(f"{match[1]}T{match[2]}").date().isoformat()
        except ValueError as exc:
            raise ValueError("publication_time_invalid") from exc
        metadata = _metadata_date(parser, required=False)
        if metadata is not None and metadata != published:
            raise ValueError("publication_date_conflict")
        body = parser.unique_text("chinaventure_body")
        method = "detail_article_resource"
    if len(title) > 220:
        raise ValueError("headline_too_long")
    return {
        "url": canonical_detail_url(url, publisher), "publisher": publisher,
        "title": title, "body": body, "publishedAt": str(published),
        "dateEvidence": method,
    }


def _terms(values: Any, label: str) -> list[str]:
    if not isinstance(values, (list, tuple)):
        raise ValueError(f"invalid_watchlist_{label}")
    result: list[str] = []
    for value in values:
        if not isinstance(value, str) or len(_clean_text(value)) < 2:
            raise ValueError(f"invalid_watchlist_{label}")
        cleaned = _clean_text(value)
        if cleaned not in result:
            result.append(cleaned)
    return result


def _watchlist_rows(watchlist: Iterable[str | Mapping[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(watchlist, (str, bytes, Mapping)):
        raise ValueError("invalid_watchlist")
    rows = []
    for raw in watchlist:
        row = {"company": raw} if isinstance(raw, str) else raw
        if not isinstance(row, Mapping):
            raise ValueError("invalid_watchlist_row")
        company = _terms([row.get("company")], "company")[0]
        aliases = _terms(row.get("aliases", []), "aliases")
        tracks = row.get("trackSlugs", [])
        if not isinstance(tracks, (list, tuple)):
            raise ValueError("invalid_watchlist_tracks")
        tracks = [*tracks, *([row["trackSlug"]] if row.get("trackSlug") else [])]
        if any(not isinstance(track, str) or not track.strip() for track in tracks):
            raise ValueError("invalid_watchlist_tracks")
        parsed = {"company": company, "terms": [company, *aliases],
                  "trackSlugs": list(dict.fromkeys(track.strip() for track in tracks))}
        if row.get("sector"):
            if not isinstance(row["sector"], str):
                raise ValueError("invalid_watchlist_sector")
            parsed["sector"] = row["sector"].strip()
        rows.append(parsed)
    return rows


def _contains_term(text: str, term: str) -> bool:
    text = unicodedata.normalize("NFKC", text).casefold()
    term = unicodedata.normalize("NFKC", term).casefold()
    # CJK inline markup can insert whitespace inside a supplied entity name.
    # ASCII names retain word boundaries, so OpenAI does not match OpenAIFake.
    if re.search(r"[\u3400-\u9fff]", term):
        text, term = re.sub(r"\s+", "", text), re.sub(r"\s+", "", term)
    # Observed false discovery on a Deep Medical financing article: the
    # ordinary phrase 加速显微镜 contains 速显微 but does not name the company.
    # Mask only this reviewed collision, retaining any separate company mention.
    if term == "速显微":
        text = text.replace("加速显微镜", " ")
    left = r"(?<![a-z0-9_])" if term[0].isascii() and term[0].isalnum() else ""
    right = r"(?![a-z0-9_])" if term[-1].isascii() and term[-1].isalnum() else ""
    return bool(re.search(left + re.escape(term) + right, text))


def evaluate_watchlist_candidate(
    fields: Mapping[str, Any],
    watchlist: Iterable[str | Mapping[str, Any]],
    day: date,
    *,
    window_days: int = MAX_WINDOW_DAYS,
) -> dict[str, Any]:
    """Require a recent detail and the same supplied entity in title and body.

    String watchlist entries are supported. Rich entries may supply ``company``,
    ``aliases``, ``trackSlug``/``trackSlugs`` and ``sector``. No other companies,
    aliases or event assertions are inferred. ``eligible`` is a parser result,
    not permission to publish and not a source-health accepted count.
    """
    if type(day) is not date:
        raise ValueError("evaluation_day_must_be_date")
    if type(window_days) is not int or not 0 <= window_days <= MAX_WINDOW_DAYS:
        raise ValueError("window_must_not_exceed_45_days")
    rows = _watchlist_rows(watchlist)
    result: dict[str, Any] = {
        "eligible": False, "reason": "", "matches": [], "windowDays": window_days,
    }
    if not isinstance(fields, Mapping):
        return {**result, "reason": "invalid_detail_fields"}
    publisher = fields.get("publisher")
    if (not isinstance(publisher, str) or publisher not in DETAIL_HOSTS or
            not canonical_detail_url(fields.get("url"), publisher)):
        return {**result, "reason": "invalid_detail_fields"}
    title, body, published = (fields.get(key) for key in ("title", "body", "publishedAt"))
    if not all(isinstance(value, str) and value.strip() for value in (title, body, published)):
        return {**result, "reason": "invalid_detail_fields"}
    try:
        stamp = date.fromisoformat(published)
        if stamp.isoformat() != published:
            raise ValueError
    except ValueError:
        return {**result, "reason": "publication_date_invalid"}
    age = (day - stamp).days
    result["ageDays"] = age
    if age < 0 or age > window_days:
        return {**result, "reason": "detail_date_outside_window"}
    if len(body) < MIN_BODY_CHARS:
        return {**result, "reason": "scoped_body_too_short"}
    title_seen = False
    matches: dict[str, dict[str, Any]] = {}
    for row in rows:
        title_term = next((term for term in row["terms"] if _contains_term(title, term)), "")
        title_seen = title_seen or bool(title_term)
        body_term = next((term for term in row["terms"] if _contains_term(body, term)), "")
        if not title_term or not body_term:
            continue
        key = unicodedata.normalize("NFKC", row["company"]).casefold()
        if key not in matches:
            matches[key] = {"company": row["company"], "titleMatch": title_term,
                            "bodyMatch": body_term, "trackSlugs": list(row["trackSlugs"])}
            if row.get("sector"):
                matches[key]["sector"] = row["sector"]
        else:
            matches[key]["trackSlugs"] = list(dict.fromkeys([
                *matches[key]["trackSlugs"], *row["trackSlugs"],
            ]))
    if not matches:
        return {**result, "reason": "watchlist_body_missing" if title_seen else "watchlist_title_missing"}
    return {**result, "eligible": True, "matches": list(matches.values())}
