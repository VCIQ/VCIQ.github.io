"""Dated, single-fund close leads from public PEdaily lists, without detail fetches."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date
from html import unescape
from unicodedata import normalize

from . import venture_calls

SOURCES = {
    "投资界·募资事件": "https://www.pedaily.cn/fundevent/",
    "投资界·解码LP": "https://www.pedaily.cn/s104/",
    "投资界·最新": "https://www.pedaily.cn/all/",
}

# Use the same PEdaily markup and strict news permalink contract as GP calls.
# The source page must contain actual dated cards even on a no-close day.
_CARD = re.compile(venture_calls._CARDS["投资界"], re.S)
# A public list card can outlive its article. Confirmed HTTP 404 on 2026-12-29.
_UNAVAILABLE = {"https://news.pedaily.cn/202611/571272.shtml"}
_REJECT = re.compile(
    r"公募|证券投资基金|理财产品|股票型|债券|混合型|指数基金|货币基金|慈善|公益|捐赠|ETF|REITs?|IPO|"
    r"上市公司|上市融资|定增|增发|融资融券|募投项目|募集资金|配套募集|[A-H]轮融资|"
    r"拟|计划|目标|预计|预期|将|有望|力争|寻求|冲刺|启动|推进|筹备|准备|开始募|募集期|"
    r"传闻|据传|或已|或于|辟谣|否认|未|没有|失败|取消|终止|澄清|延期|"
    r"招募|征集|遴选|首关备案|月报|周报|年报|日报|24h|盘点|合集|汇总|合计|累计|"
    r"(?<!第)(?:[两二三四五六七八九十多几]|[0-9]{2,}|[2-9])(?:只|支|个).{0,12}基金|系列基金|基金组合|"
    r"(?:基金|资本|创投).{0,10}[及与和、].{1,18}(?:基金|资本|创投)|[；;？?]",
    re.I,
)
_FUND = re.compile(r"基金|(?:创投|资本).{0,26}(?:首关|终关|二关|关账)")
_CLOSE = re.compile(
    r"(?:完成|实现|达成|迎来|顺利|圆满)[^,。!?]{0,36}(?:首关|二关|终关|关账|最终关闭|募集|募资)|"
    r"(?:募资|募集)(?:已|正式|顺利|圆满)?(?:完成|落地)|"
    r"(?:首关|二关|终关)(?:已|正式|顺利|圆满)?(?:完成|落地|达[到至]?\d|超?\d)|"
    r"(?:首关|二关|终关)(?:[,。!]|$)"
)


def collect(name: str, fetch: Callable[[str], str]) -> list[dict]:
    """Only retain metadata. Neither the publisher nor an LP is treated as GP."""
    body = venture_calls._IGNORE.sub("", fetch(SOURCES[name]))
    rows: dict[str, dict] = {}
    valid_cards = 0
    for card in _CARD.finditer(body):
        url, day = card["url"], card["date"]
        try:
            date.fromisoformat(day)
        except ValueError:
            continue
        if url.split("/")[-2] != day[:7].replace("-", ""):
            continue
        valid_cards += 1
        title = " ".join(unescape(card["title"]).split())
        normalized = normalize("NFKC", title)
        if (url in _UNAVAILABLE or _REJECT.search(normalized)
                or not _FUND.search(normalized) or not _CLOSE.search(normalized)):
            continue
        rows.setdefault(url, dict(publisher=name, kind="media", title=title, date=day, url=url))
    if not valid_cards:
        raise ValueError("PEdaily list has no dated article cards")
    return sorted(rows.values(), key=lambda row: row["date"], reverse=True)[:20]
