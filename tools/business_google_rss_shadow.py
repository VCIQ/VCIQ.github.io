"""One-off read-only business RSS query comparison; never invokes publication."""
from __future__ import annotations

import concurrent.futures
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, urlopen

from tools import crawl_with_tracking as tracking, tracking_taxonomy as taxonomy

QUERIES = [
    ("cn-model-refined", '"AI" ("按需付费" OR "结果付费" OR "AI商业化") when:7d', True),
    ("cn-org-targeted", '"AI" ("组织重构" OR "组织变革") (site:infoq.cn OR site:36kr.com OR site:nbd.com.cn) when:7d', True),
    ("en-org-targeted", '"AI" ("operating model" OR "decision rights" OR "team structure") (site:cmswire.com OR site:infoworld.com OR site:computerworld.com) when:7d', False),
    ("cn-supply-refined", '"AI" ("供应链协同" OR "采购流程" OR "精益配送") when:7d', True),
    ("en-supply-targeted", '"AI" "supply chain" ("planning" OR "procurement") (site:supplychainbrain.com OR site:arcweb.com OR site:logisticsviewpoints.com) when:7d', False),
]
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
    # Google index discovery only. No destination crawling, no credentials,
    # no publisher-body copying, no retries, no production file writes.
    query = parse_qs(urlsplit(url).query).get("q", [""])[0]
    result = {"name": name, "query": query, "status": "error", "raw": None, "recent": None}
    try:
        if urlsplit(url).hostname != "news.google.com":
            raise ValueError("unexpected host")
        request = Request(url, headers={"User-Agent": "VCIQ RSS research probe/1.0", "Accept": "application/rss+xml, application/xml, text/xml"})
        with urlopen(request, timeout=17) as response:
            result["http"] = response.status
            if urlsplit(response.geturl()).hostname != "news.google.com":
                raise ValueError("non-Google-News redirect")
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("response exceeded bound")
        root = ET.fromstring(body)
        if root.tag != "rss" or root.find("channel") is None:
            raise ValueError("not an RSS channel")
        rows = root.findall("./channel/item")
        recent = []
        seen = set()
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
            recent.append({"title": title, "source": source, "published": date.isoformat(), "titleSignal": bool(TITLE_SIGNAL.search(title))})
        result.update(status="ok", raw=len(rows), recent=len(recent), titleSignal=sum(row["titleSignal"] for row in recent), sample=recent[:8])
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {str(exc)[:240]}"
    return result


def main() -> None:
    now = datetime.now(UTC)
    urls = controls() + [(name, news_url(q, chinese)) for name, q, chinese in QUERIES]
    print("SHADOW_STARTED", now.isoformat(), "queries", len(urls), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda item: probe(*item, now), urls))
    for result in results:
        print("SHADOW_RESULT", json.dumps(result, ensure_ascii=False), flush=True)
    print("SHADOW_SUMMARY", json.dumps({"ok": sum(r["status"] == "ok" for r in results), "errors": sum(r["status"] != "ok" for r in results), "publication": 0, "note": "title signal is not editorial acceptance"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
