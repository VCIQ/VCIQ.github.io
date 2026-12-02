#!/usr/bin/env python3
"""Bounded, read-only comparison of two verified VC newsroom templates.

Uses the existing source specs for keyword/quality semantics, but does not
replace the configured team-page routes or publish any articles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from unittest.mock import patch

try:
    from . import adaptive_public_sources as transport
    from . import crawl_articles as crawler
    from . import crawl_with_innovation_listing_watchlist as entry
    from . import generic_web_sources as generic
    from .article_candidate_ledger import write_private_ledger
except ImportError:
    import adaptive_public_sources as transport
    import crawl_articles as crawler
    import crawl_with_innovation_listing_watchlist as entry
    import generic_web_sources as generic
    from article_candidate_ledger import write_private_ledger


SOURCES = {
    "qiming": (
        "user-source-source-auto-institution-team-131095855545",
        "https://www.qimingvc.com/cn/newsroom",
    ),
    "matrix": (
        "user-source-source-auto-institution-team-01c16fcd4581",
        "https://www.matrixpartners.com.cn/news",
    ),
}


def detail_url(source: str, url: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username or parts.password or parts.query or parts.fragment:
        return False
    if source == "qiming":
        return parts.netloc == "www.qimingvc.com" and bool(
            re.fullmatch(r"/(?:cn|en)/(?:news/[^/]+|node/\d+)", parts.path)
        )
    if source == "matrix":
        return parts.netloc == "www.matrixpartners.com.cn" and bool(
            re.fullmatch(r"/\d+\.html", parts.path)
        )
    return False


class NewsIndex(HTMLParser):
    def __init__(self, source: str, index: str):
        super().__init__(convert_charrefs=True)
        self.source, self.index = source, index
        self.links: list[str] = []
        self.seen: set[str] = set()
        self.div_depth = 0
        self.list_depth: int | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            self.div_depth += 1
            marker = "news-list" if self.source == "qiming" else "newslist"
            if self.list_depth is None and marker in (attrs.get("class") or "").split():
                self.list_depth = self.div_depth
        if self.list_depth is None:
            return
        if tag != "a":
            return
        href = attrs.get("href")
        if not href:
            return
        # Qiming uses data-node-id on its actual news-list links; its
        # featured content/navigation must not consume the detail budget.
        if self.source == "qiming" and not re.fullmatch(
            r"\d+", attrs.get("data-node-id") or ""
        ):
            return
        url = urljoin(self.index, href)
        if detail_url(self.source, url) and url not in self.seen:
            self.seen.add(url)
            self.links.append(url)

    def handle_endtag(self, tag):
        if tag == "div":
            if self.list_depth == self.div_depth:
                self.list_depth = None
            self.div_depth = max(0, self.div_depth - 1)


def newsroom_links(source: str, body: str) -> list[str]:
    parser = NewsIndex(source, SOURCES[source][1])
    parser.feed(body)
    return parser.links


class QimingDateParser(crawler.ArticleHTMLParser):
    DATE_CONTAINER_NAMES = {"news-source"}


def qiming_date(url: str, body: str) -> str | None:
    """Read only the publisher's detail-date container, never recommendations."""
    if not detail_url("qiming", url):
        return None
    parser = QimingDateParser()
    parser.feed(body)
    # Detail templates have both an article heading and news-main body.
    if not parser.text("h2") or not re.search(r'class=["\'][^"\']*\bnews-main\b', body):
        return None
    dates = set()
    chinese = urlsplit(url).path.startswith("/cn/")
    for raw in parser.date_values:
        pattern = r"(\d{4})/(\d{2})/(\d{2})" if chinese else r"(\d{2})/(\d{2})/(\d{4})"
        match = re.fullmatch(pattern, raw.strip())
        if not match:
            continue
        first, month, last = map(int, match.groups())
        year, day = (first, last) if chinese else (last, first)
        try:
            normalized = date(year, month, day).isoformat()
        except ValueError:
            return None
        if crawler.normalize_date(normalized) != normalized:
            return None
        dates.add(normalized)
    return next(iter(dates)) if len(dates) == 1 else None


class PublisherDateProxy:
    """Only the pilot's current detail page may use the explicit date."""
    def __init__(self, source, url):
        self.source, self.url = source, url

    def __getattr__(self, name):
        return getattr(crawler, name)

    def _published_value(self, parser, body):
        if self.source == "qiming":
            # For the identified template, conflicting/missing dates fail
            # closed instead of falling back to dates in unrelated page text.
            return qiming_date(self.url, body)
        return crawler._published_value(parser, body)


def run_source(source, spec, limit, fetch):
    _, index = SOURCES[source]
    report = {"source": source, "index": index, "detailBudget": limit, "results": []}
    try:
        links = newsroom_links(source, fetch(index))
    except Exception as exc:
        report.update(status="index-error", errorType=type(exc).__name__)
        return report
    report["discoveredDetailLinks"] = len(links)
    keywords = generic.localize_keywords(spec.get("keywords", []), "zh-Hans")
    runtime = {**spec, "sourceUrl": index}
    for url in links[:limit]:
        row = {"urlSha256": hashlib.sha256(url.encode()).hexdigest()}
        try:
            body = fetch(url)
        except Exception as exc:
            row.update(status="detail-error", errorType=type(exc).__name__)
        else:
            row["bodySha256"] = hashlib.sha256(body.encode()).hexdigest()
            old = generic.parse_article(runtime, url, body, crawler, keywords)
            new = generic.parse_article(runtime, url, body, PublisherDateProxy(source, url), keywords)
            row.update(status="parsed", legacyAccepted=bool(old), proposedAccepted=bool(new),
                       publisherDate=qiming_date(url, body) if source == "qiming" else None,
                       legacyDate=old.get("publishedAt") if old else None,
                       proposedDate=new.get("publishedAt") if new else None)
        report["results"].append(row)
    rows = report["results"]
    report.update(status="checked", attempted=len(rows),
                  fetched=sum(r["status"] == "parsed" for r in rows),
                  legacyAccepted=sum(bool(r.get("legacyAccepted")) for r in rows),
                  proposedAccepted=sum(bool(r.get("proposedAccepted")) for r in rows))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=tuple(SOURCES), required=True)
    parser.add_argument("--limit", type=int, default=5, choices=range(1, 11))
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = {}
    def capture():
        config = crawler.load_config()
        specs = {s["id"]: s for group in ("feeds", "publicDiscovery") for s in config.get(group, [])}
        source_id, _ = SOURCES[args.source]
        result.update(run_source(
            args.source, specs[source_id], args.limit,
            lambda url: transport.fetch_public_text(url, crawler.DEFAULT_USER_AGENT, timeout=6, attempts=1),
        ))
        return 0
    with patch.object(crawler, "main", side_effect=capture):
        entry.main()
    write_private_ledger(args.report, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not result.get("proposedAccepted"))


if __name__ == "__main__":
    raise SystemExit(main())
