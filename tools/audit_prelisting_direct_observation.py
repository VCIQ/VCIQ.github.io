"""Strict official-news parser for the observed QZB route.

Only a fresh fetch can supply HTML to the production adapter. Historical route
validation is never imported as a current candidate. The first index page and
at most two eligible details are selected; publication days must be explicit
in both the card and the detail header. No day is inferred from a URL, an image,
body text, a month-only field, or the retrieval time.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from . import audit_prelisting_direct_expanded as common

SITES = {"qzb": ("泉智博", "https://www.motorevo.cn/news/")}
WINDOW = 45
MAX_DETAILS = 2
DETAIL_PATH = re.compile(r"/news/(20\d{2}-\d{2}-\d{2})-[1-9]\d{0,7}\.html")


def publication_day(value):
    """Accept one complete, valid, visible day. Month precision remains unknown."""
    value = common.clean(value) if isinstance(value, str) else ""
    if not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def scoped_url(kind, href):
    if kind not in SITES:
        raise ValueError("unsupported observation route")
    try:
        url = urlsplit(urljoin(SITES[kind][1], href))
        match = DETAIL_PATH.fullmatch(url.path)
        if (url.scheme != "https" or url.netloc != "www.motorevo.cn"
                or url.username or url.password or url.query or url.fragment
                or match is None or publication_day(match[1]) is None):
            return None
        return url.geturl()
    except (ValueError, TypeError):
        return None


def visible(node):
    while node is not None:
        style = re.sub(r"\s+", "", str(node.attrs.get("style") or "")).casefold()
        if (node.tag in common.SKIP or "hidden" in node.attrs
                or node.attrs.get("aria-hidden") == "true"
                or "display:none" in style or "visibility:hidden" in style):
            return False
        node = node.parent
    return True


class Page(common.Page):
    def handle_data(self, value):
        if self.stack and not visible(self.stack[-1]):
            return
        super().handle_data(value)


class NewsMetadata(HTMLParser):
    """Read only declarative JSON-LD; never execute page scripts."""
    def __init__(self, html):
        super().__init__(convert_charrefs=False)
        self.blocks = []
        self.active = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self.blocks.append([])
            self.active = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False

    def handle_data(self, value):
        if self.active:
            self.blocks[-1].append(value)


def news_metadata(html):
    documents = []
    for block in NewsMetadata(html).blocks:
        raw = "".join(block)
        if len(raw) > 100_000:
            return None
        try:
            document = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if isinstance(document, dict) and document.get("@type") == "NewsArticle":
            documents.append(document)
    return documents[0] if len(documents) == 1 else None


def inside(node, parent):
    node = node.parent
    while node is not None:
        if node is parent:
            return True
        node = node.parent
    return False


def select(page, *, tag=None, cls=None, parent=None):
    return [node for node in page.nodes if visible(node)
            and (tag is None or node.tag == tag)
            and (cls is None or cls in node.classes)
            and (parent is None or inside(node, parent))]


def one(nodes):
    return nodes[0] if len(nodes) == 1 else None


def one_text(nodes):
    node = one(nodes)
    return node.text if node is not None else ""


def inspect_index(kind, html):
    """Pure index inspection, including explicitly dated historical rows."""
    if kind not in SITES:
        raise ValueError("unsupported observation route")
    page = Page(html)
    stats = {"scopedDetailUrls": 0, "indexDateMissing": 0,
             "indexDateConflict": 0, "indexConflicts": 0}
    root = one(select(page, cls="news-page"))
    listing = one(select(page, cls="news-list", parent=root)) if root else None
    if (listing is None or one_text(select(page, tag="title")) != "新闻资讯 · 泉智博科技"):
        return [], {**stats, "indexConflicts": 1}
    found = {}
    for card in select(page, tag="a", cls="news-item", parent=listing):
        url = scoped_url(kind, card.attrs.get("href") or "")
        if url is None:
            continue
        title = one_text(select(page, cls="title", parent=card))
        day = publication_day(one_text(select(page, tag="span", cls="date", parent=card)))
        found.setdefault(url, set()).add((title, day))
    stats["scopedDetailUrls"] = len(found)
    rows = []
    for url, observations in found.items():
        if len(observations) != 1:
            stats["indexDateConflict"] += 1
            stats["indexConflicts"] += 1
            continue
        title, day = next(iter(observations))
        if not title or len(title) > 220 or day is None:
            stats["indexDateMissing"] += 1
            stats["indexConflicts"] += 1
            continue
        if DETAIL_PATH.fullmatch(urlsplit(url).path)[1] != day:
            stats["indexDateConflict"] += 1
            stats["indexConflicts"] += 1
            continue
        rows.append({"url": url, "indexTitle": title, "indexDate": day,
                     "publicationPrecision": "day"})
    rows.sort(key=lambda row: (row["indexDate"], row["url"]), reverse=True)
    return rows, stats


def discover(kind, html, as_of):
    rows, stats = inspect_index(kind, html)
    eligible = []
    stats["indexOutsideWindow"] = 0
    for row in rows:
        age = (as_of - date.fromisoformat(row["indexDate"])).days
        if age < 0:
            stats["indexDateConflict"] += 1
            stats["indexConflicts"] += 1
        elif age > WINDOW:
            stats["indexOutsideWindow"] += 1
        else:
            eligible.append(row)
    stats["eligibleForDetail"] = len(eligible)
    stats["omittedByLimit"] = max(0, len(eligible) - MAX_DETAILS)
    return eligible[:MAX_DETAILS], stats


def verify(kind, row, html, as_of):
    company = SITES[kind][0]
    url = row.get("url")
    if not url or scoped_url(kind, url) != url:
        raise ValueError("out of scope detail URL")
    result = {**row, "company": company, "publishedAt": None,
              "htmlSha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
              "eventDate": None, "canonicalEventId": None,
              "goldEligible": False, "financingFactsAdjudicated": False}

    def held(reason):
        return {**result, "status": "held", "reason": reason}

    page = Page(html)
    root = one(select(page, cls="news-detail-page"))
    if root is None:
        return held("missing_or_ambiguous_detail_container")
    header = one(select(page, cls="detail-header", parent=root))
    if header is None:
        return held("missing_or_ambiguous_detail_header")
    title = one_text(select(page, tag="h1", cls="title", parent=header))
    body = one_text(select(page, cls="detail-content", parent=root))
    if not title or len(title) > 220 or title != row.get("indexTitle"):
        return held("index_detail_title_conflict")
    result["title"] = title
    if one_text(select(page, tag="title")) != title + " · 泉智博科技":
        return held("publisher_identity_unverified")
    canonical = [n.attrs.get("content") for n in page.nodes
                 if n.tag == "meta" and n.attrs.get("property") == "og:url"]
    if canonical != [url]:
        return held("detail_canonical_url_conflict")
    if len(body) < 80:
        return held("missing_or_ambiguous_body")
    # A site header, related-story title or footer is insufficient attribution.
    if company not in body:
        return held("entity_not_in_article_body")
    result.update(bodyLength=len(body), bodySha256=common.fingerprint(body),
                  bodyFingerprintVersion=common.HASH_VERSION)
    raw_day = one_text(select(page, tag="span", cls="date", parent=header))
    published = publication_day(raw_day)
    if published is None:
        return held("publication_date_month_only" if re.fullmatch(r"20\d{2}-\d{2}", raw_day)
                    else "missing_or_ambiguous_publication_date")
    if publication_day(row.get("indexDate")) != published:
        return held("index_detail_date_conflict")
    if DETAIL_PATH.fullmatch(urlsplit(url).path)[1] != published:
        return held("detail_url_date_conflict")
    structured = news_metadata(html)
    if structured is None:
        return held("missing_or_ambiguous_news_metadata")
    if (structured.get("headline") != title or structured.get("mainEntityOfPage") != url
            or structured.get("datePublished") != published):
        return held("structured_title_url_or_date_conflict")
    publisher = structured.get("publisher")
    if (not isinstance(publisher, dict) or publisher.get("@type") != "Organization"
            or publisher.get("name") != "泉智博科技"):
        return held("structured_publisher_identity_conflict")
    author = structured.get("author")
    header_meta = one(select(page, cls="meta", parent=header))
    author_nodes = ([node for node in select(page, tag="span", parent=header_meta)
                     if select(page, tag="i", cls="fa-user", parent=node)]
                    if header_meta is not None else [])
    visible_author = one_text(author_nodes)
    if (not isinstance(author, dict) or author.get("@type") != "Organization"
            or not visible_author or author.get("name") != visible_author):
        return held("structured_author_identity_conflict")
    metadata = [n.attrs.get("content") for n in page.nodes
                if n.tag == "meta" and n.attrs.get("property") == "article:published_time"]
    for value in metadata:
        try:
            stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return held("publication_metadata_unverified")
        if stamp.tzinfo is None or stamp.date().isoformat() != published:
            return held("publication_metadata_date_conflict")
    result.update(publishedAt=published, publicationPrecision="day", dateEvidence="index_and_detail",
                  sourceRole="company_news", originHint=None, originIndependence="unverified",
                  categoryHint="business_or_technical_news")
    if not 0 <= (as_of - date.fromisoformat(published)).days <= WINDOW:
        return {**result, "status": "outside_window", "reason": "detail_date_outside_window"}
    if common.RECRUIT.search(title):
        return {**result, "status": "excluded_recruitment", "reason": "recruitment_title"}
    return {**result, "status": "review_candidate"}
