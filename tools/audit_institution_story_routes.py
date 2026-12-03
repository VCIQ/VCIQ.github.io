#!/usr/bin/env python3
"""Bounded publisher-story metadata diagnostics, not a production adapter.

Index links are discovery evidence. No article is written or promoted;
Markdown document URLs are not assumed to be canonical HTML article URLs.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from unittest.mock import patch

from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from . import generic_web_sources as generic
from .article_body_summary import article_body_summary
from .audit_article_retention_live import plan_feed_sources
from .audit_institution_news_live import failure_receipt
from .audit_site_bounded_recall import fetch_exact

ROUTES = {
    'lightspeed': ('user-source-source-auto-institution-team-lightspeed-venture-partners',
                   'https://www.lsvp.com/stories.md'),
    'kleiner': ('user-source-source-auto-institution-team-kleiner-perkins',
                'https://www.kleinerperkins.com/perspectives/category/perspectives/'),
}
MAX_DETAILS = 6
SOURCE_BUDGET_SECONDS = 30


def valid_story_url(source, url):
    try:
        p = urlsplit(url)
    except ValueError:
        return False
    if p.scheme != 'https' or p.query or p.fragment:
        return False
    if source == 'lightspeed':
        return p.netloc == 'www.lsvp.com' and bool(re.fullmatch(r'/stories/[a-zA-Z0-9_-]+\.md', p.path))
    if source == 'kleiner':
        return p.netloc == 'www.kleinerperkins.com' and bool(re.fullmatch(r'/perspectives/[a-zA-Z0-9_-]+/?', p.path))
    return False


def strict_date(value, as_of):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        return value if date.fromisoformat(value) <= as_of else None
    except ValueError:
        return None


def normalized_title(value):
    return re.sub(r'\s+', ' ', html.unescape(value)).strip()


def lightspeed_index(body, as_of):
    candidates, conflicts = {}, set()
    counts = Counter()
    for line in body.splitlines():
        if not line.lstrip().startswith('- ['):
            continue
        counts['linkRows'] += 1
        m = re.fullmatch(r'- \[(.+)\]\((https://[^()\s]+)\) — (\d{4}-\d{2}-\d{2})', line.strip())
        if not m:
            counts['unrecognizedRow'] += 1
            continue
        title, url, published = m.groups()
        if not valid_story_url('lightspeed', url):
            counts['outOfScope'] += 1
            continue
        if not strict_date(published, as_of):
            counts['invalidOrFutureDate'] += 1
            continue
        value = (normalized_title(title), published)
        if url in candidates:
            counts['duplicateRow'] += 1
            if candidates[url] != value:
                conflicts.add(url)
            continue
        candidates[url] = value
    counts['conflictingUrls'] = len(conflicts)
    rows = [{'url': u, 'title': t, 'date': d} for u, (t, d) in candidates.items() if u not in conflicts]
    rows.sort(key=lambda row: row['date'], reverse=True)
    return rows, dict(counts)


def kleiner_index(body):
    parser = generic.PageParser()
    parser.feed(body)
    urls = list(dict.fromkeys(urljoin(ROUTES['kleiner'][1], href) for href, _ in parser.links
                              if valid_story_url('kleiner', urljoin(ROUTES['kleiner'][1], href))))
    return [{'url': url} for url in urls], {'rawHtmlLinks': len(parser.links)}


def lightspeed_detail(row, body, as_of):
    header, separator, content = body.partition('\n---\n')
    if not separator or not header.startswith('← [All stories](https://www.lsvp.com/stories.md)'):
        return None, 'unexpected-detail-template'
    headings = re.findall(r'^# ([^\n]+)$', header, flags=re.M)
    dates = re.findall(r'^- \*\*Published:\*\* ([^\n]+)$', header, flags=re.M)
    if len(headings) != 1 or len(dates) != 1:
        return None, 'missing-or-ambiguous-title-date'
    published = strict_date(dates[0], as_of)
    if not published or published != row['date']:
        return None, 'index-detail-date-mismatch'
    title = normalized_title(headings[0])
    if title != row['title']:
        return None, 'index-detail-title-mismatch'
    # Exclude image markup and link destinations before evaluating keywords.
    content = re.sub(r'!\[[^\]]*\]\([^\n]*?\)', '', content)
    content = re.sub(r'\[([^\]]+)\]\([^\n]*?\)', r'\1', content)
    summary = normalized_title(content)[:700]
    if len(summary) < 80:
        return None, 'insufficient-detail-content'
    return (title, published, summary), None


class ArticleMeta(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values = {}
        self.canonicals = set()
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'link' and 'canonical' in (a.get('rel') or '').lower().split():
            self.canonicals.add(a.get('href') or '')
        if tag != 'meta':
            return
        key = a.get('property') or a.get('name')
        if key in {'og:url', 'og:title', 'og:type', 'article:published_time'}:
            self.values.setdefault(key, set()).add(a.get('content') or '')


def kleiner_detail(row, body, as_of):
    meta = ArticleMeta()
    meta.feed(body)
    def one(key):
        values = meta.values.get(key, set())
        return next(iter(values)) if len(values) == 1 else None
    url, title, stamp = one('og:url'), one('og:title'), one('article:published_time')
    if one('og:type') != 'article' or not url or not valid_story_url('kleiner', url):
        return None, 'missing-or-invalid-article-metadata'
    canonical = next(iter(meta.canonicals)) if len(meta.canonicals) == 1 else None
    if not canonical or not valid_story_url('kleiner', canonical):
        return None, 'missing-or-invalid-canonical-link'
    if len({value.rstrip('/') for value in (url, canonical, row['url'])}) != 1:
        return None, 'canonical-url-mismatch'
    if not title or not stamp or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})', stamp):
        return None, 'missing-or-ambiguous-title-date'
    try:
        datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    except ValueError:
        return None, 'invalid-publication-timestamp'
    published = strict_date(stamp[:10], as_of)
    if not published:
        return None, 'invalid-or-future-date'
    summary = article_body_summary(body, 700)
    if len(summary) < 80:
        return None, 'insufficient-detail-content'
    return (normalized_title(title), published, summary), None


def policy_match(spec, title, summary):
    keywords = generic.localize_keywords(spec.get('keywords') or [], 'en')
    if not crawler._matches_keywords(title, summary, keywords,
                                     title_only=bool(spec.get('strictTitleKeywords'))):
        return 'keyword-mismatch'
    if not crawler._matches_required_keywords(title, summary, spec.get('requiredKeywords') or [],
                                              title_only=bool(spec.get('strictRequiredTitleKeywords'))):
        return 'required-keyword-mismatch'
    return 'policy-match'


def observe(source, spec, limit, as_of, fetch=fetch_exact, clock=time.monotonic, *, on_verified=None):
    if not 1 <= limit <= MAX_DETAILS or spec.get('id') != ROUTES[source][0]:
        raise ValueError('invalid reviewed route or detail budget')
    index = ROUTES[source][1]
    report = {'source': source, 'sourceId': spec['id'], 'publicationAuthorized': False,
              'detailBudget': limit, 'sourceSoftBudgetSeconds': SOURCE_BUDGET_SECONDS,
              'details': []}
    started = clock()
    try:
        body = fetch(index)
        rows, counts = lightspeed_index(body, as_of) if source == 'lightspeed' else kleiner_index(body)
        report.update(indexBodySha256=hashlib.sha256(body.encode()).hexdigest(),
                      discoveredDetailUrls=len(rows), indexCounts=counts)
    except Exception as ex:
        return {**report, 'status': 'index-error', 'captureComplete': False, **failure_receipt(ex)}
    if not rows:
        return {**report, 'status': 'index-unrecognized-or-empty', 'captureComplete': False}
    selected = rows[:limit]
    for row in selected:
        if clock() - started >= SOURCE_BUDGET_SECONDS:
            break
        receipt = {'urlSha256': hashlib.sha256(row['url'].encode()).hexdigest()}
        try:
            detail = fetch(row['url'])
            receipt['bodySha256'] = hashlib.sha256(detail.encode()).hexdigest()
            value, reason = (lightspeed_detail(row, detail, as_of) if source == 'lightspeed'
                             else kleiner_detail(row, detail, as_of))
            if value is None:
                receipt.update(status='rejected', reason=reason)
            else:
                title, published, summary = value
                receipt.update(status='metadata-verified', publishedAt=published,
                               canonicalHtmlVerified=source == 'kleiner',
                               policyDecision=policy_match(spec, title, summary))
                if on_verified is not None:
                    receipt['newsPolicy'] = on_verified(source, row, value, receipt['policyDecision'])
        except Exception as ex:
            receipt.update(status='error', **failure_receipt(ex))
        report['details'].append(receipt)
    verified = sum(r['status'] == 'metadata-verified' for r in report['details'])
    complete = len(report['details']) == len(selected) and all(r['status'] != 'error' for r in report['details'])
    report.update(status='checked' if complete else 'partial', captureComplete=complete,
                  attempted=len(report['details']), metadataVerified=verified,
                  policyMatches=sum(r.get('policyDecision') == 'policy-match' for r in report['details']),
                  notAttemptedByLimit=len(rows)-len(selected), notAttemptedByTime=len(selected)-len(report['details']),
                  elapsedSeconds=round(clock()-started, 3))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected-plan-sha256', required=True)
    p.add_argument('--lightspeed-limit', type=int, default=5, choices=range(1, 7))
    p.add_argument('--kleiner-limit', type=int, default=6, choices=range(1, 7))
    args = p.parse_args()
    result = {}
    def execute():
        specs, plan = plan_feed_sources(crawler.load_config())
        if plan['planSha256'] != args.expected_plan_sha256:
            raise ValueError('configured feed plan changed')
        by_id = {s['id']: s for s in specs}
        as_of = datetime.now(UTC).date()
        jobs = [('lightspeed', args.lightspeed_limit), ('kleiner', args.kleiner_limit)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows = list(pool.map(lambda j: observe(j[0], by_id[ROUTES[j[0]][0]], j[1], as_of), jobs))
        result.update(scope='institution-story-detail-metadata-shadow', planSha256=plan['planSha256'],
                      observedAt=datetime.now(UTC).isoformat(), publicationAuthorized=False, reports=rows)
        return 0
    with patch.object(crawler, 'main', side_effect=execute):
        entry.main()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(any(not row.get('captureComplete') for row in result['reports']))


if __name__ == '__main__':
    raise SystemExit(main())
