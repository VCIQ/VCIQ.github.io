"""One-off read-only business RSS query comparison; never invokes publication."""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, urlopen

from tools import crawl_with_tracking as tracking, tracking_taxonomy as taxonomy

QUERIES = [
    ("cn-model-case", '"AI" ("按量计费" OR "按效果付费" OR "按需付费") (site:36kr.com OR site:leiphone.com OR site:tmtpost.com OR site:nbd.com.cn) when:7d', True),
    ("en-model-case", '"AI" ("usage-based pricing" OR "outcome-based pricing" OR "per seat") (site:computerworld.com OR site:techcrunch.com OR site:cio.com OR site:venturebeat.com) when:7d', False),
    ("cn-org-targeted", '"AI" ("组织重构" OR "组织变革") (site:infoq.cn OR site:36kr.com OR site:nbd.com.cn) when:7d', True),
    ("en-org-targeted", '"AI" ("operating model" OR "decision rights" OR "team structure") (site:cmswire.com OR site:infoworld.com OR site:computerworld.com) when:7d', False),
    ("en-supply-targeted", '"AI" "supply chain" ("planning" OR "procurement") (site:supplychainbrain.com OR site:arcweb.com OR site:logisticsviewpoints.com) when:7d', False),
    ("cn-supply-ops", '"AI" "供应链" ("采购" OR "排产" OR "补货") ("协同" OR "订单") -股价 -评级 -涨停 when:7d', True),
    ("cn-supply-scenario", '"AI" ("生产排程" OR "精益配送" OR "供应链计划" OR "智能补货" OR "产销协同") -股价 -中标 when:7d', True),
]
# Alternative weekly searches, paired with the exact previous controls.
COMPARISON = [
    ("cn-supply-ops", '"AI" "供应链" ("采购" OR "排产" OR "补货") ("协同" OR "订单") -股价 -评级 -涨停 when:7d', True),
    ("cn-workflow", '"AI" ("排产" OR "智能补货" OR "精益配送" OR "产销协同") ("订单" OR "库存" OR "工时" OR "交付") -股价 -评级 -涨停 -证券 -site:csdn.net when:7d', True),
    ("cn-org-targeted", '"AI" ("组织重构" OR "组织变革") (site:infoq.cn OR site:36kr.com OR site:nbd.com.cn) when:7d', True),
    ("cn-org-staff", '"AI" ("团队" OR "组织") ("决策权" OR "人效" OR "流程再造" OR "分工") (site:infoq.cn OR site:36kr.com OR site:nbd.com.cn) -涨停 -股价 -大会 when:7d', True),
    ("en-supply-targeted", '"AI" "supply chain" ("planning" OR "procurement") (site:supplychainbrain.com OR site:arcweb.com OR site:logisticsviewpoints.com) when:7d', False),
    ("en-scb-interviews", 'site:supplychainbrain.com ("Watch" OR "Podcast") ("planning" OR "inventory" OR "procurement" OR "warehouse") when:7d', False),
    ("en-warehouse", '("warehouse" OR "fulfillment") ("inventory" OR "orders" OR "productivity") (site:logisticsviewpoints.com OR site:supplychainbrain.com) -webinar when:7d', False),
]
# Shorter site filters for investigating zero-result and noisy combinations.
FOCUSED = [
    ("cn-workflow", '"AI" ("排产" OR "智能补货" OR "精益配送" OR "产销协同") ("订单" OR "库存" OR "工时" OR "交付") -股价 -评级 -涨停 -证券 -site:csdn.net when:7d', True),
    ("cn-plant-sources", '"排产" ("智能" OR "AI") (site:cctv.com OR site:news.cn OR site:people.com.cn OR site:gov.cn) when:7d', True),
    ("cn-org-staff", '"AI" ("团队" OR "组织") ("决策权" OR "人效" OR "流程再造" OR "分工") (site:infoq.cn OR site:36kr.com OR site:nbd.com.cn) -涨停 -股价 -大会 when:7d', True),
    ("cn-org-decisions", '"AI" ("绩效" OR "决策权" OR "资源配置") (site:36kr.com OR site:infoq.cn OR site:nbd.com.cn) when:7d', True),
    ("en-supply-targeted", '"AI" "supply chain" ("planning" OR "procurement") (site:supplychainbrain.com OR site:arcweb.com OR site:logisticsviewpoints.com) when:7d', False),
    ("en-scb-watch", 'site:supplychainbrain.com intitle:Watch when:7d', False),
    ("en-lv-warehouse", 'site:logisticsviewpoints.com warehouse when:7d', False),
]
# The personal OPML contains six baseline topics and two supply-chain refinements.
SHORTLIST = [row for row in QUERIES if row[0] != "cn-supply-scenario"] + [
    row for row in FOCUSED if row[0] in {"cn-plant-sources", "en-scb-watch"}
]
FEEDS = {
    "cmswire": "https://feeds.feedburner.com/CMSWire",
    "supplychainbrain": "https://www.supplychainbrain.com/rss/articles",
    "logisticsviewpoints": "https://logisticsviewpoints.com/feed/",
    "supplychaindive": "https://www.supplychaindive.com/feeds/news/",
}
WINDOW = timedelta(days=7)
MAX_BYTES = 2_000_000
TITLE_SIGNAL = re.compile(
    r"商业模式|商业化|定价|计费|付费|组织变革|组织重构|供应链|管理创新|流程再造|"
    r"business model|pricing|monetiz|organizational transformation|operating model|supply chain|workflow|management",
    re.I,
)


def news_url(query: str, chinese: bool) -> str:
    locale = dict(hl="zh-CN", gl="CN", ceid="CN:zh-Hans") if chinese else dict(hl="en-US", gl="US", ceid="US:en")
    return "https://news.google.com/rss/search?" + urlencode(dict(q=query, **locale))


def controls() -> list[tuple[str, str]]:
    tracks = tracking._enabled_tracks(tracking.load_tracking())
    generated = taxonomy.generated_track_sources(tracks, tracking)
    wanted = {"user-track-track-1hsv4v2-google-cn": "control-cn", "user-track-track-1hsv4v2-google-us": "control-en"}
    rows = [(wanted[row["id"]], row["url"]) for row in generated if row["id"] in wanted]
    if len(rows) != 2 or len({name for name, _ in rows}) != 2:
        raise RuntimeError("Expected two exact baseline URLs from current configuration")
    return sorted(rows)


def probe(name: str, url: str, now: datetime) -> dict:
    # Public Google News and publisher RSS metadata only. No destination crawling, no credentials,
    # no publisher-body copying, no retries, no production file writes.
    query = parse_qs(urlsplit(url).query).get("q", [""])[0]
    result = {"name": name, "query": query, "status": "error", "raw": None, "recent": None}
    try:
        if urlsplit(url).hostname != "news.google.com" and FEEDS.get(name) != url:
            raise ValueError("unexpected host")
        request = Request(url, headers={"User-Agent": "VCIQ RSS research probe/1.0", "Accept": "application/rss+xml, application/xml, text/xml"})
        with urlopen(request, timeout=17) as response:
            result["http"] = response.status
            if urlsplit(response.geturl()).hostname != urlsplit(url).hostname or urlsplit(response.geturl()).scheme != "https":
                raise ValueError("redirect outside expected feed")
            result["mime"] = response.headers.get_content_type()
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("response exceeded bound")
        if b"<!ENTITY" in body.upper():
            raise ValueError("Unexpected entities")
        root = ET.fromstring(body)
        if root.tag == "{http://www.w3.org/2005/Atom}feed":
            entries = root.findall("{http://www.w3.org/2005/Atom}entry")
            result.update(status="atom", raw=len(entries))
            return result
        if root.tag != "rss" or root.find("channel") is None:
            raise ValueError("not an RSS channel")
        rows = root.findall("./channel/item")
        recent = []
        seen = set()
        urls = []
        for row in rows:
            title = " ".join((row.findtext("title") or "").split())[:300]
            source = " ".join((row.findtext("source") or "").split())[:120]
            try:
                date = parsedate_to_datetime(row.findtext("pubDate") or "")
                if date.tzinfo is None:
                    continue
                date = date.astimezone(UTC)
            except (TypeError, ValueError, OverflowError):
                continue
            key = (title.casefold(), source.casefold())
            if not title or key in seen or not now - WINDOW <= date <= now:
                continue
            seen.add(key)
            if name in FEEDS and name != "cmswire":
                original = urlsplit(row.findtext("link") or "")
                if original.scheme == "https" and original.hostname == urlsplit(url).hostname:
                    urls.append([original.path[:250],date.isoformat()])
            recent.append({"title": title, "source": source, "published": date.isoformat(), "titleSignal": bool(TITLE_SIGNAL.search(title))})
        result["keys"] = [normalized(r["title"], r["source"]) for r in recent]
        result.update(paths=urls, status="ok", raw=len(rows), recent=len(recent), titleSignal=sum(row["titleSignal"] for row in recent), sample=recent[:8] if name not in FEEDS else [], matches=[r["published"] for r in recent if any(s in r["title"] for s in ("Customer Context Disappear", "Departmental Bots", "Producers Into Reviewers", "Contact Center Taxonomy"))] if name == "cmswire" else [])
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {str(exc)[:240]}"
    return result


def normalized(title: str, source: str = "") -> str:
    # Remove the exact Google attribution only. A headline match is a review signal.
    if source:
        title = title.removesuffix(" - " + source)
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", title).casefold())


def coverage(available: dict[str, set[str]], publishers: set[str]) -> dict:
    """Index matches only. Never interpret a new string as a new event or a grant to publish."""
    wanted = {name for name, _, _ in SHORTLIST}
    groups = {name: available[name] - {""} for name in sorted(wanted & available.keys())}
    candidates = set().union(*groups.values())
    direct = set().union(*(available.get(k, set()) for k in publishers)) - {""}
    positions = sum(len(titles) for titles in groups.values())
    return {
        "availableTopics": len(groups), "missingTopics": sorted(wanted - groups.keys()),
        "missingPublishers": sorted(publishers - available.keys()),
        "distinctPerTopic": {k: len(v) for k, v in groups.items()},
        "distinctOverall": len(candidates), "repeatPositions": positions - len(candidates),
        "matchingPublisherHeadlines": len(direct & candidates),
        # Short hashes let later runs compare complete sets without logging all headlines.
        "headlineKeys": sorted(hashlib.sha256(t.encode("utf-8")).hexdigest()[:20] for t in candidates),
    }


def main() -> None:
    now = datetime.now(UTC)
    comparing = "--compare" in sys.argv
    focused = "--focused" in sys.argv
    selected = FOCUSED if focused else COMPARISON if comparing else QUERIES
    comparing = comparing or focused
    shortlist = "--shortlist" in sys.argv
    if shortlist:
        selected = SHORTLIST
    publishers = {k: v for k, v in FEEDS.items() if k != "supplychaindive"}
    urls = controls() + [(name, news_url(q, chinese)) for name, q, chinese in selected]
    print("SHADOW_STARTED", now.isoformat(), "queries", len(urls), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda item: probe(*item, now), urls))
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        feeds = list(pool.map(lambda item: probe(*item, now), publishers.items()))
    available = {r["name"]: set(r.pop("keys")) for r in feeds + results if "keys" in r}
    if shortlist:
        print("TOPIC_COVERAGE", json.dumps(coverage(available, set(publishers))), flush=True)
    elif comparing:
        # No article content or extra publisher requests. Use the same index snapshot for each comparison.
        publishers_seen = set().union(*(available.get(k, set()) for k in publishers)) - {""}
        for lidx, ridx in ((0, 1), (2, 3), (4, 5), (4, 6)):
            left, right = selected[lidx][0], selected[ridx][0]
            if left not in available or right not in available:
                continue
            a, b = available[left] - {""}, available[right] - {""}
            print("PAIR_RESULT", json.dumps(dict(left=left, right=right, leftUnique=len(a), rightUnique=len(b),
                overlap=len(a & b), onlyRight=len(b - a), publisherMatches=len(b & publishers_seen),
                publisherFeedsChecked=sorted(set(publishers) & set(available)))), flush=True)
    for feed in feeds:
        print("FEED_RESULT", json.dumps(feed, ensure_ascii=False), flush=True)
    for result in results:
        print("SHADOW_RESULT", json.dumps(result, ensure_ascii=False), flush=True)
    print("SHADOW_SUMMARY", json.dumps({"ok": sum(r["status"] == "ok" for r in results), "errors": sum(r["status"] != "ok" for r in results), "publication": 0, "note": "title signal is not editorial acceptance"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
