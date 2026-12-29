"""Read-only projections of public VC newsrooms. Network policy belongs to the caller."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

if __package__:
    from .wechat_link_policy import is_durable_wechat_article_url
else:
    from wechat_link_policy import is_durable_wechat_article_url

SOURCES = {
    "启明创投": "https://www.qimingvc.com/cn/newsroom",
    "经纬创投": "https://www.matrixpartners.com.cn/news",
    "深创投集团": "https://www.szvc.com.cn/group-news",
    "君联资本": "https://www.legendcapital.com.cn/c/news.html",
    "红杉中国": "https://www.hongshan.com/feed/",
    "中科创星": "https://www.casstar.com.cn/news-center/",
}
_PATH = {
    "启明创投": r"/cn/(?:news/[^/]+|node/\d+)",
    "经纬创投": r"/\d+\.html",
    "深创投集团": r"/article/\d+",
    "君联资本": r"/d/news/\d+\.html",
    "红杉中国": r"/article/[^/]+/?",
    "中科创星": r"/news/\d+\.html",
}
_SKIP = re.compile(r"荣获|荣登|荣誉|榜单|上榜|入选|排名|获奖|获评|奖项|周报|月报|盘点|汇总|招聘|实习|传闻|辟谣|否认|融资租赁|融资融券")
_TOPIC = re.compile(
    r"领投|独家投资|参投|跟投|轮投资|战略投资|完成.{0,24}融资|获.{1,24}(?:融资|投资)|轮融资|"
    r"募资|募集|首关|终关|新基金|基金.{0,12}(?:设立|成立|出资)|"
    r"投资(?:策略|观点|逻辑|人对话|趋势|方向)|(?:创投|合伙人).{0,20}(?:对谈|对话)|"
    r"(?:已投|被投|投资企业|成员企业).{0,42}(?:上市|挂牌|登陆.{0,8}(?:交所|板)|获批|并购)"
)
_CST = timezone(timedelta(hours=8))


class _Page(HTMLParser):
    """Small HTML tree for matching a date and a title in the same row."""

    def __init__(self, body):
        super().__init__()
        self.root = ET.Element("html-root")
        self.stack = [self.root]
        self.feed(re.sub(r"<(template|noscript)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S))
        self.close()

    def handle_starttag(self, tag, attrs):
        node = ET.SubElement(self.stack[-1], tag, {k: v or "" for k, v in attrs})
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input",
                       "link", "meta", "param", "source", "track", "wbr"):
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack[-1].tag not in ("script", "style") and data.strip():
            ET.SubElement(self.stack[-1], "text-fragment").text = data


def _nodes(root, tag, cls):
    return (e for e in root.iter(tag) if cls in e.get("class", "").split())


def _text(node):
    return "" if node is None else " ".join("".join(node.itertext()).split())


def _url(name, href):
    if not href or re.search(r"[\\\s\x00-\x1f]", href):
        return ""
    try:
        url = urljoin(SOURCES[name], href)
        p = urlsplit(url)
    except ValueError:
        return ""
    if name == "中科创星" and p.netloc == "mp.weixin.qq.com" and is_durable_wechat_article_url(url):
        return url
    if (p.scheme == "https" and p.netloc == urlsplit(SOURCES[name]).netloc
            and not p.query and not p.fragment and re.fullmatch(_PATH[name], p.path)):
        return url
    return ""


def _date(value, fmt="%Y-%m-%d"):
    try:
        return datetime.strptime(value, fmt).date().isoformat()
    except ValueError:
        return ""


def _detail_date(name, title, body):
    root = _Page(body).root
    if name == "启明创投":
        if title not in {_text(e) for e in root.iter("h2")}:
            return ""
        dates = [_date(_text(d), "%Y/%m/%d") for box in _nodes(root, "div", "news-source")
                 for d in _nodes(box, "span", "date-display-single")]
    else:
        if title not in {_text(e) for e in _nodes(root, "h3", "title")}:
            return ""
        dates = [_date(_text(d).removeprefix("发布时间：").strip()) for d in _nodes(root, "p", "mark")]
    return dates[0] if len(set(dates)) == 1 else ""


def _index(name, body):
    if name == "红杉中国":
        if re.search(r"<!DOCTYPE|<!ENTITY", body, re.I):
            raise ValueError("unexpected XML declaration")
        for row in ET.fromstring(body).findall("./channel/item"):
            try:
                stamp = parsedate_to_datetime(row.findtext("pubDate", ""))
            except (TypeError, ValueError, OverflowError):
                continue
            if stamp.tzinfo is not None:
                yield (unescape(row.findtext("title", "")), row.findtext("link", ""),
                       stamp.astimezone(_CST).date().isoformat())
        return

    root = _Page(body).root
    if name == "深创投集团":
        for box in _nodes(root, "div", "main"):
            date = _date(_text(next(_nodes(box, "div", "time"), None)))
            for title in _nodes(box, "div", "title"):
                for a in title.findall("./a"):
                    yield _text(a), a.get("href"), date
    elif name == "中科创星":
        for li in _nodes(root, "li", "item"):
            for a in li.findall("./a"):
                if _text(next(_nodes(a, "span", "more"), None)).replace(" ", "") not in ("来源：中科创星", "来源:中科创星"):
                    continue
                title = _text(next(_nodes(a, "h2", "title"), None))
                yield title, a.get("href"), _date(_text(next(_nodes(a, "span", "time"), None)))
    elif name == "经纬创投":
        for box in _nodes(root, "div", "newslist"):
            for row in box.iter("li"):
                for a in row.findall("./a"):
                    yield _text(a), a.get("href"), _date(_text(row.find("span")), "%d/%m/%Y")
    elif name == "启明创投":
        for box in _nodes(root, "div", "news-list"):
            for a in box.iter("a"):
                if a.get("data-node-id", "").isdigit():
                    yield _text(a), a.get("href"), None
    elif name == "君联资本":
        for a in root.iter("a"):
            if a.find("span") is not None:
                yield _text(a.find("span")), a.get("href"), None


def collect(name: str, fetch: Callable[[str], str]) -> list[dict]:
    """One listing plus at most two explicitly dated detail pages per publisher."""
    entries = {}
    attempted = set()
    details = 0
    detail_error = None
    for title, href, day in _index(name, fetch(SOURCES[name])):
        title = " ".join(title.split())
        if not 6 <= len(title) <= 200 or _SKIP.search(title) or not _TOPIC.search(title):
            continue
        url = _url(name, href)
        if not url or url in entries or url in attempted:
            continue
        if day is None:
            if details >= 2:
                break
            details += 1
            attempted.add(url)
            try:
                day = _detail_date(name, title, fetch(url))
            except (OSError, ValueError, RuntimeError) as exc:
                detail_error = exc
                continue
        if not day or day > datetime.now(_CST).date().isoformat():
            continue
        entries[url] = dict(title=title, url=url, date=day, publisher=name,
                            kind="wechat" if urlsplit(url).netloc == "mp.weixin.qq.com" else "official")
        if len(entries) >= 12:
            break
    if not entries and detail_error:
        raise detail_error
    return list(entries.values())
