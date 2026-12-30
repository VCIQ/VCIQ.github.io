"""Single-page, dated product and company leads. These are not verified deals."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

from .venture_official import _Page, _date, _nodes, _text

_NOUMENA = "物自体科技（Noumena）"
SOURCES = {
    "LeapMind Growth": "https://docs.growthgpt.com/zh/blog",
    "深演智能": "https://www.deepzero.com/news/news_center/",
    "易点天下": "https://www.eclicktech.com.cn/html/company/",
    "飞书深诺": "https://www.meetsocial.com/news",
    _NOUMENA: "https://www.noumena.com.cn/news/index.html",
    "Madgicx": "https://madgicx.com/changelog",
    "Skai": "https://skai.io/newsroom/",
}

# Each entry allows only this newsroom's concrete article links. Eclicktech
# publishes both static pages and numeric CMS permalinks on the same list.
_LINKS = {
    "LeapMind Growth": r"/zh/blog/[a-z0-9][a-z0-9-]+",
    "深演智能": r"/news/news_center/[0-9]+\.html",
    "易点天下": r"/(?:html/company/[0-9]+\.html|index\.php\?c=show&id=[0-9]+)",
    "飞书深诺": r"/news/[0-9]+",
    _NOUMENA: r"/news/(?!index\.html)[a-z0-9][a-z0-9-]+\.html",
    "Madgicx": r"/changelog/[a-z0-9][a-z0-9-]+",
    "Skai": r"/press-releases/[a-z0-9][a-z0-9-]+/",
}


def _url(name, href):
    if not href or href.startswith("//") or re.search(r"[\s\\#\x00-\x1f]|\.\./", href):
        return ""
    try:
        url = urljoin(SOURCES[name], href)
        parts = urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme != "https" or parts.netloc != urlsplit(SOURCES[name]).netloc:
        return ""
    path = parts.path + ("?" + parts.query if parts.query else "")
    return url if re.fullmatch(_LINKS[name], path) else ""


def _cards(name, root):
    if name == "深演智能":
        # Image, teaser and "read more" each have a link too. Pair only the
        # linked heading and its footer within this card's text column.
        for box in _nodes(root, "div", "txt"):
            links = box.findall("./div[@class='top']/a[h5]")
            if len(links) == 1:
                yield links[0], links[0].findall("./h5"), box.findall("./div[@class='bot']/div[@class='date']")
        return

    for a in root.iter("a"):
        if a.find(".//a") is not None:
            continue
        if name == "易点天下":
            for block in a.findall("./div"):
                yield a, block.findall("./h4") + block.findall("./h5"), block.findall("./h6")
        elif name == "飞书深诺":
            for block in _nodes(a, "div", "new_s_txt"):
                yield a, block.findall("./h3"), block.findall("./div[@class='new_m_box']/time")
        elif name == _NOUMENA:
            yield a, a.findall("./b") + a.findall("./div/h2"), a.findall("./time") + a.findall("./div/time")
        elif name == "Madgicx":
            yield a, a.findall("./h3[@class='changelog-card-title']"), a.findall("./p[@class='changelog-card-date']/time")
        elif name == "Skai":
            yield a, a.findall("./h2"), a.findall("./span[@class='tab-content__post-date']")
        elif name == "LeapMind Growth":
            yield a, a.findall("./h2"), a.findall("./time")


def _day(node):
    label = _text(node)
    if "datetime" in node.attrib:
        stamp = _date(node.get("datetime"))
        if not stamp or not label:
            return stamp
    else:
        stamp = ""
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y"):
        day = _date(label, fmt)
        if day:
            return day if not stamp or day == stamp else ""
    return ""


def collect(name: str, fetch: Callable[[str], str]) -> list[dict]:
    """Fetch one list only. Leave topic selection and deal attribution to the reader."""
    root = _Page(fetch(SOURCES[name])).root
    today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    rows = {}
    conflicts = set()
    for link, titles, dates in _cards(name, root):
        if len(titles) != 1 or len(dates) != 1:
            continue
        url = _url(name, link.get("href"))
        title = _text(titles[0])
        if not url or not 5 <= len(title) <= 200 or title.endswith(("...", "…")):
            continue
        day = _day(dates[0])
        if not day or day > today:
            continue
        row = dict(kind="official", publisher=name, title=title, date=day, url=url)
        if url in rows and rows[url] != row:
            conflicts.add(url)
        rows[url] = row
    for url in conflicts:
        del rows[url]
    if not rows:
        raise ValueError("No unambiguous dated peer articles on the official list")
    # Pinned articles may precede recent releases.
    return sorted(rows.values(), key=lambda row: row["date"], reverse=True)[:20]
