"""Metadata-only discovery from public WeChat subscriptions. No article body fetches."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

if __package__:
    from .wechat_link_policy import is_durable_wechat_article_url
else:
    from wechat_link_policy import is_durable_wechat_article_url

# Public directory: github.com/ginobefun/BestBlogs/blob/main/opml/platforms/wechat.opml
# Pin both the catalog feed ID and publisher identity on the original article.
_ACCOUNTS = {
    "真格基金": ("47798a14d51da72e68fae4f7a259f096750cf03e", "MjM5NDk5MTA0MQ=="),
    "经纬创投": ("05efb1c4cf91e5a37443cc323150ea38a838e9fd", "MzA3ODk5OTEzOA=="),
    "峰瑞资本": ("add0d6261e87b188e868179f1dc5afc0a5d06c3f", "MzIzMDAzMTgzOA=="),
    "红杉汇": ("fb9c7a3ba3666dc1b0956b0dac916cd5c56ecf9f", "MzAwODE5NDg3NQ=="),
    "高瓴创投": ("c678fe78920139132d57163ee5612dc880566ce4", "Mzg4ODAwNDczMw=="),
    "常春藤资本": ("6b099aeb43acd74c8d9e1ad0deaa572f39979116", "MzA4MzQ0ODQ4NA=="),
    "山行资本": ("76787a745daab4bbc83fe3155aa74aaa1d54c7a0", "MzIwOTIzMjM4NA=="),
    "鼎晖百孚平台": ("63c854e146c1e6ed58509c8a3ba865a5a61276e7", "MzIxMzExNzIzNg=="),
    "上海未来产业基金": ("6dfa2f018676c14a44aca11a7e51fd18df3442f7", "MzkwNjg3NDk2Nw=="),
    "投资界": ("94251955e48961a24956ccb721652d02c75a75d0", "MzI5ODk1NjY1MA=="),
}
SOURCES = {name: f"https://wechat2rss.bestblogs.dev/feed/{key}.xml"
           for name, (key, _) in _ACCOUNTS.items()}
_BEIJING = timezone(timedelta(hours=8))
_IGNORE = re.compile(
    r"荣誉|荣获|荣登|入选|榜单|上榜|排名|获奖|获评|奖项|TOP\s*\d|招聘|实习|活动回顾|"
    r"盘点|周报|月报|日报|汇总|合集|辟谣|传闻|否认|融资租赁|融资融券|两融余额|债券融资", re.I
)
_INTEREST = re.compile(
    r"领投|跟投|参投|独家投资|追加投资|持续加注|投资.{1,28}轮|完成.{0,25}融资|"
    r"获.{1,25}(?:投资|融资)|轮融资|融资.{0,8}(?:亿元|万元|美元)|"
    r"募资|募集|首关|终关|新基金|基金.{0,18}(?:设立|成立|出资|征集|遴选|招募)|"
    r"投资(?:人月会|人预判|人对话|策略|逻辑|趋势|方向|观点)|"
    r"对话.{0,12}(?:资本|创投|投资人|合伙人)|"
    r"(?:被投|已投|成员企业|Portfolio).{0,35}(?:IPO|上市|并购|挂牌)|IPO\s*辅导.{0,20}Portfolio", re.I
)


def collect(name: str, fetch: Callable[[str], str]) -> list[dict]:
    """Return dated leads from one feed. The caller owns retention and cutoffs."""
    body = fetch(SOURCES[name])
    if re.search(r"<!DOCTYPE|<!ENTITY", body, re.I):
        raise ValueError("unexpected RSS declaration")
    channels = ET.fromstring(body).findall("./channel")
    if len(channels) != 1 or channels[0].findtext("title", "").strip() != name:
        raise ValueError("unexpected WeChat publisher")
    rows, seen = [], set()
    for item in channels[0].findall("item")[:40]:
        title = " ".join(item.findtext("title", "").split())
        url = item.findtext("link", "").strip()
        if not 5 <= len(title) <= 180 or _IGNORE.search(title) or not _INTEREST.search(title):
            continue
        if len(url) > 1024 or re.search(r"[\\\s\x00-\x1f]", url) or not is_durable_wechat_article_url(url):
            continue
        parts = urlsplit(url)
        if parts.netloc != "mp.weixin.qq.com" or parts.path != "/s":
            continue
        params = parse_qs(parts.query, keep_blank_values=True)
        if params.get("__biz") != [_ACCOUNTS[name][1]]:
            continue
        key = params["mid"][0], params["idx"][0]
        if key in seen:
            continue
        try:
            stamp = parsedate_to_datetime(item.findtext("pubDate", ""))
            if stamp.tzinfo is None:
                continue
            date = stamp.astimezone(_BEIJING).date().isoformat()
        except (TypeError, ValueError, OverflowError):
            continue
        seen.add(key)
        rows.append({"title": title, "url": url, "date": date, "publisher": name, "kind": "wechat"})
    return rows
