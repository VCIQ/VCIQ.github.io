"""Exact The Paper document for Nova's announcement. No network or registry writes."""
import hashlib
import json
import re
from datetime import date

from tools.crawl_articles import ArticleHTMLParser

URL = "https://www.thepaper.cn/newsDetail_forward_34806112"
STAMP = "2026-12-29T06:01:12.181Z"
DAY = date(2026, 12, 29)
TITLE = "核聚变核心装置如一节高铁列车，目标每度电7分钱：诺瓦聚变点亮等离子体迈出发电第一步"
HTML_SHA = "c0664234d4046c3da2285df8b352ea7d1983490f0430626d95ab419099e5a1e8"
BODY_SHA = "a633df8cf79f685c285062639531f06f2f7158a697aef0104d41b15311dfbf28"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def fields(url, page):
    """Return the common (title, publication date, scoped text) tuple or fail closed."""
    empty = ("", None, "")
    if url != URL or not isinstance(page, str) or digest(page) != HTML_SHA:
        return empty
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    if len(scripts) != 1:
        return empty
    try:
        item = json.loads(scripts[0])
        if (item["@type"] != "NewsArticle" or item["headline"] != TITLE
                or item["author"]["name"] != "杨漾" or item["publisher"]["name"] != "澎湃新闻"
                or item["mainEntityOfPage"]["@id"] != URL or item["datePublished"] != STAMP):
            return empty
    except (KeyError, ValueError, TypeError):
        return empty
    clean = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>|<!--.*?-->", " ", page)
    parser = ArticleHTMLParser()
    parser.feed(clean)
    if (parser.texts("h1") != (TITLE,)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', clean) != [URL]
            or re.findall(r'<meta property="og:url" content="([^"]+)"', clean) != [URL]
            or clean.count(f'<time dateTime="{STAMP}">2026-12-29 14:01</time>') != 1
            or clean.count('class="cententWrap__UojXm"') != 1):
        return empty
    from tools.audit_prelisting_direct_evidence import scoped_text
    body = scoped_text(clean, "cententWrap__UojXm")
    if digest(body) != BODY_SHA or not all(
            marker in body for marker in ("诺瓦聚变", "诺瓦一号", "首次等离子体点亮", "物理实验阶段")):
        return empty
    return TITLE, DAY.isoformat(), body


def review(url, page, day):
    """The date is publication only. No inferred experiment date or commercial outcome."""
    title, stamp, body = fields(url, page)
    if not stamp:
        return {"status": "held"}
    if not 0 <= (day - DAY).days <= 45:
        return {"status": "outside_window"}
    return {"status": "review_candidate", "company": "诺瓦聚变", "url": URL,
            "title": title, "publishedAt": stamp, "bodySha256": digest(body),
            "htmlSha256": digest(page), "scope": "first-plasma-announcement-only"}
