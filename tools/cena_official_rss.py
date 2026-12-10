"""Bounded, source-specific CENA RSS adapter. Metadata only; no body retention."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import re
import unicodedata
from urllib.parse import urlsplit
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET

SOURCE_ID = "cena-official-rss"
HOST = "www.cena.com.cn"
FEED = f"https://{HOST}/index.rss"
ROBOTS = f"https://{HOST}/robots.txt"
PUBLISHER = "电子信息产业网"
MAX_BYTES = 2 * 1024 * 1024
MAX_ENTRIES = 100
MAX_DETAIL = 3
TOPICS = {
    "半导体": r"半导体|集成电路|芯片|晶圆|先进封装|光刻|功率器件",
    "AI / AGI": r"人工智能|大模型|(?<![A-Za-z0-9])AI(?![A-Za-z0-9])|算力|智能体",
    "机器人": r"机器人|具身智能",
}
NOISE = re.compile(r"报名|招募|优惠|促销|广告|推广|邀您|扫码|招商|加盟|培训", re.I)


def title_key(value):
    return re.sub(r"[^a-z0-9\u3400-\u9fff]", "", unicodedata.normalize("NFKC", str(value or "")).casefold())


def article_url(value):
    if not isinstance(value, str) or len(value) > 1600 or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return None
    try:
        u = urlsplit(value)
        if u.scheme != "https" or u.netloc != HOST or u.query or u.fragment:
            return None
        if re.fullmatch(r"/[A-Za-z0-9_-]+/\d{8}/\d+\.html", u.path):
            return value
    except ValueError:
        pass
    return None


def parse_timestamp(raw):
    if not isinstance(raw, str) or len(raw) > 100:
        return None
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            stamp = parsedate_to_datetime(raw)
        except (ValueError, TypeError, OverflowError):
            return None
    return stamp if stamp and stamp.tzinfo is not None and stamp.utcoffset() is not None else None


def parse_feed(payload, now):
    if now.tzinfo is None:
        raise ValueError("timezone required")
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_BYTES or b"\x00" in payload or re.search(br"<!\s*(?:DOCTYPE|ENTITY)", payload, re.I):
        raise ValueError("invalid XML")
    root = ET.fromstring(payload)
    ch = root.find("channel")
    if root.tag != "rss" or ch is None or ch.findtext("title", "").strip() != PUBLISHER:
        raise ValueError("publisher mismatch")
    link = urlsplit(ch.findtext("link", "").strip())
    if link.scheme != "https" or link.netloc != HOST:
        raise ValueError("publisher mismatch")
    items = ch.findall("item")
    if len(items) > MAX_ENTRIES:
        raise ValueError("feed item cap")
    decisions = []
    groups = defaultdict(list)
    for ordinal, node in enumerate(items, 1):
        title = " ".join(node.findtext("title", "").split())
        href = node.findtext("link", "").strip()
        stamp = parse_timestamp(node.findtext("pubDate"))
        row = {"ordinal": ordinal, "title": title, "url": href, "decision": "metadata-candidate"}
        decisions.append(row)
        if not title or len(title) > 220 or re.search(r"[<>\x00-\x1f\x7f]", title) or not title_key(title) or not article_url(href) or not stamp:
            row["decision"] = "invalid-metadata"
            continue
        row["stamp"] = stamp
        groups[href].append(row)
    for group in groups.values():
        if len({(x["title"], x["stamp"].isoformat()) for x in group}) > 1:
            for row in group:
                row["decision"] = "conflicting-url"
        else:
            for row in group[1:]:
                row["decision"] = "duplicate-url"
    seen = set()
    for row in decisions:
        if row["decision"] != "metadata-candidate":
            continue
        age = now - row["stamp"]
        if age < timedelta(0) or age > timedelta(days=7):
            row["decision"] = "outside-freshness-window"
            continue
        key = title_key(row["title"])
        if key in seen:
            row["decision"] = "duplicate-title"
            continue
        seen.add(key)
        topics = [sector for sector, pattern in TOPICS.items() if re.search(pattern, row["title"], re.I)]
        if len(topics) != 1 or NOISE.search(row["title"]):
            row["decision"] = "topic-or-noise-hold"
            continue
        row["sector"] = topics[0]
    return decisions


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, user_agent, cap):
    if url not in (FEED, ROBOTS) and not article_url(url):
        raise ValueError("unreviewed URL")
    req = Request(url, headers={"User-Agent": user_agent, "Accept-Encoding": "identity"})
    # A single retry is limited to transient timeouts on robots/feed.
    # Do not retry HTTP denial, rate limits, certificate errors or article pages.
    attempts = 2 if url in (FEED, ROBOTS) else 1
    for attempt in range(attempts):
        try:
            with build_opener(NoRedirect()).open(req, timeout=15) as response:
                if response.status != 200 or response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise ValueError("unverified response")
                data = response.read(cap + 1)
            if len(data) > cap:
                raise ValueError("response too large")
            return data
        except (TimeoutError, URLError) as exc:
            timed_out = isinstance(exc, TimeoutError) or (
                isinstance(exc, URLError) and isinstance(exc.reason, TimeoutError)
            )
            if not timed_out or attempt + 1 >= attempts:
                raise
    raise RuntimeError("unreachable transport state")


def robots_policy(payload):
    if not isinstance(payload, bytes) or len(payload) > 256000:
        raise ValueError("invalid robots")
    text = payload.decode("utf-8-sig", errors="strict")
    if "<html" in text.casefold() or not re.search(r"(?im)^\s*user-agent\s*:", text):
        raise ValueError("unverified robots")
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    return parser


class OriginalPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.titles = []
        self.title = None
        self.visible_dates = []
        self.hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style"):
            self.hidden_depth += 1
        if tag == "title":
            self.title = []
        if tag == "meta" and attrs.get("property", "").casefold() == "og:title":
            self.titles.append(attrs.get("content", ""))

    def handle_data(self, data):
        if self.title is not None and sum(map(len, self.title)) < 2000:
            self.title.append(data)
        if self.hidden_depth:
            return
        for match in re.finditer(r"(?:发布时间|发布日期|发表时间|发布于)\s*[:：]?\s*(20\d\d-\d{1,2}-\d{1,2} \d{1,2}:\d{2}(?::\d{2})?)", data):
            if len(self.visible_dates) < 20:
                self.visible_dates.append(match.group(1))

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden_depth = max(0, self.hidden_depth - 1)
        if tag == "title" and self.title is not None:
            self.titles.append("".join(self.title))
            self.title = None


def original_matches(payload, row):
    parser = OriginalPage()
    parser.feed(payload.decode("utf-8", errors="replace"))
    key = title_key(row["title"])
    if not any(key in title_key(t) for t in parser.titles):
        return False
    if not any(PUBLISHER in t or "中国电子报" in t for t in parser.titles):
        return False
    # The original page shows wall-clock minutes without an offset. Compare
    # them to the explicit RSS offset, without asserting an independent UTC time.
    expected = row["stamp"].replace(tzinfo=None)
    for value in parser.visible_dates:
        try:
            actual = datetime.fromisoformat(value)
        except ValueError:
            continue
        if actual.date() == expected.date() and abs(actual - expected) <= timedelta(minutes=2):
            return True
    return False


def collect(spec, user_agent, *, make_article, infer_sector, audit, transport=fetch, now=None):
    if spec.get("id") != SOURCE_ID or spec.get("url") != FEED or spec.get("name") != PUBLISHER or spec.get("adapter") != "cena_official_rss" or spec.get("sourceLevel") != "媒体报道":
        raise ValueError("unreviewed CENA source")
    if not user_agent or not isinstance(user_agent, str):
        raise ValueError("collector user agent required")
    robots = robots_policy(transport(ROBOTS, user_agent, 256000))
    if not robots.can_fetch(user_agent, FEED):
        raise ValueError("CENA feed blocked by robots")
    rows = parse_feed(transport(FEED, user_agent, MAX_BYTES), now or datetime.now(timezone.utc))
    accepted = []
    detail_attempts = 0
    cap = min(MAX_DETAIL, max(0, int(spec.get("maxItems", MAX_DETAIL))))
    for row in rows:
        article = None
        attempted = False
        fetched = None
        if row["decision"] == "metadata-candidate":
            if infer_sector(row["title"], "") != row["sector"]:
                row["decision"] = "sector-disagreement-hold"
            elif detail_attempts >= cap:
                row["decision"] = "detail-cap-hold"
            elif not robots.can_fetch(user_agent, row["url"]):
                row["decision"] = "robots-denied-original"
            else:
                attempted = True
                detail_attempts += 1
                try:
                    payload = transport(row["url"], user_agent, MAX_BYTES)
                    fetched = True
                    if not original_matches(payload, row):
                        row["decision"] = "original-identity-or-date-hold"
                    else:
                        stamp = row["stamp"]
                        article = make_article(spec, title=row["title"], summary="", url=row["url"], published_at=stamp.date().isoformat())
                        article["source"]["publisherRssPublishedAt"] = stamp.astimezone(timezone.utc).isoformat()
                        article["source"]["publisherDateEvidence"] = "rss-timezone-and-original-local-minute"
                        accepted.append(article)
                        row["decision"] = "parser-accepted"
                except (ValueError, OSError):
                    if fetched is None:
                        fetched = False
                    row["decision"] = "original-unverified"
        audit(SOURCE_ID, row["ordinal"], row["title"], row["url"], row["decision"], article, parser="cena-official-rss", detail_fetch_attempted=attempted, detail_fetch_succeeded=fetched)
    return accepted, len(rows), dict(Counter(row["decision"] for row in rows))
