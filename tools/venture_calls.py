"""Public GP selection notices. List rows remain unverified discovery leads."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime
from html import unescape
from urllib.parse import urljoin

SOURCES = {
    "投资界": "https://www.pedaily.cn/s803/",
    "南京市创新投资集团": "https://www.njicg.com/notice/announcement",
    "陕西财金投资": "https://www.sxcjtz.cn/zxzx/gsgg1.htm",
}

# Date, href and title must be explicit neighbours on one list card. Restrict
# paths before resolving a URL, never follow arbitrary links in the content.
_DATE = r"(?P<date>20[0-9]{2}-[0-9]{2}-[0-9]{2})"
_TITLE = r"(?P<title>[^<>]{5,160})"
_CARDS = {
    "投资界": (
        r'<h3\b[^>]*>\s*<a\b[^>]*\shref="(?P<url>https://news\.pedaily\.cn/20[0-9]{4}/[0-9]+\.shtml)"[^>]*>'
        + _TITLE + r'</a>\s*</h3>\s*<span\b[^>]*\sclass="date"[^>]*>\s*(?:<i\b[^>]*></i>)?\s*'
        + _DATE + r'(?: [0-9]{2}:[0-9]{2})?\s*</span>'
    ),
    "南京市创新投资集团": (
        r'<div\b[^>]*>\s*' + _DATE + r'\s*</div>\s*<a\b[^>]*\shref="(?P<url>/article/[0-9]+)"[^>]*>'
        r'\s*<div\b[^>]*>' + _TITLE + r'</div>\s*</a>'
    ),
    "陕西财金投资": (
        r'<a\b[^>]*\shref="(?P<url>\.\./info/1011/[0-9]+\.htm)"[^>]*>'
        r'(?:(?!</?a\b).){0,900}?<h3\b[^>]*>' + _TITLE + r'</h3>\s*'
        r'<time\b[^>]*>\s*(?:<img\b[^>]*>)?\s*<span\b[^>]*>\s*' + _DATE + r'\s*</span>'
    ),
}
_IGNORE = re.compile(r'<!--.*?-->|<(script|style|template|noscript)\b[^>]*>.*?</\1>', re.I | re.S)
_ACTION = re.compile(r'征集|遴选|招募|申报(?:通知|须知|指南|公告)|招\s*GP', re.I)
_EXCLUDE = re.compile(
    r'公示|结果|候选|名单|公选结束|中标|成交|选聘结果|拟出资|拟投资|已投资|'
    r'终止|中止|暂停|废标|流标|取消|撤回|预公告|更正|意见稿|托管|采购|管理办法|周报|解读'
)
_CUT = re.compile(
    r'(?:申报|报名|递交响应文件|征集受理期限的)截止(?:日期|时间)?[为至:：]*'
    r'(?P<date>20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日)(?P<time>[0-9]{1,2}[:：][0-9]{2})?'
    r'(?:[（(]北京时间[）)])?(?=。|；|;|$)'
)


def _cutoff(page: str, title: str) -> str | None:
    heading = re.search(r'<h1\b[^>]*\sid="newstitle"[^>]*>([^<>]+)</h1>', page)
    body = re.search(r'<!--content_start-->(.*?)<!--content_end-->', page, re.S)
    if not heading or not body or unescape(heading[1]).strip() != title:
        return None
    text = re.sub(r'\s+', '', unescape(re.sub('<[^>]+>', '', _IGNORE.sub('', body[1]))))
    dates = set(_CUT.findall(text))
    if len(dates) != 1 or re.search(r'延期|延长至|另行通知|原截止', text):
        return None
    day, clock = dates.pop()
    fmt = '%Y年%m月%d日' + ('%H:%M' if clock else '')
    try:
        stamp = datetime.strptime(day + clock.replace('：', ':'), fmt)
    except ValueError:
        return None
    return stamp.strftime('%Y-%m-%d %H:%M' if clock else '%Y-%m-%d')


def collect(name: str, fetch: Callable[[str], str]) -> list[dict]:
    index = SOURCES[name]
    html = _IGNORE.sub('', fetch(index))
    by_url: dict[str, dict] = {}
    for match in re.finditer(_CARDS[name], html, re.S):
        title = unescape(match['title']).strip()
        if '基金' not in title or not _ACTION.search(title) or _EXCLUDE.search(title):
            continue
        try:
            datetime.strptime(match['date'], '%Y-%m-%d')
        except ValueError:
            continue
        url = urljoin(index, match['url'])
        by_url.setdefault(url, dict(title=title, url=url, date=match['date'], publisher=name, kind='call'))
        if len(by_url) >= 20:
            break
    rows = sorted(by_url.values(), key=lambda r: r['date'], reverse=True)
    if name == "投资界":
        for row in rows[:3]:
            try:
                deadline = _cutoff(fetch(row['url']), row['title'])
            except (OSError, ValueError, RuntimeError):
                continue
            if deadline and deadline[:10] >= row['date']:
                row['deadline'] = deadline
    return rows
