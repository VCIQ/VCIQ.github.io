#!/usr/bin/env python3
"""One-document, read-only diagnostics for configured direct HTML routes.

No discovered URLs are fetched. Link and embedded-candidate counts are
discovery evidence, not dated article or publication verification.
"""
import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from unittest.mock import patch

from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from . import generic_web_sources as generic
from . import robust_web_fallback as robust
from .audit_article_retention_live import plan_feed_sources
from .audit_institution_news_live import SOURCES, failure_receipt, newsroom_index
from .audit_native_route_inventory import SEARCH_HOSTS, endpoint_host, host_matches, inventory
from .audit_site_bounded_recall import fetch_exact


def route_hint(url):
    parts = [p.lower() for p in urlsplit(url).path.split('/') if p]
    if not parts:
        return 'homepage'
    if parts[-1] in {'news', 'newsroom', 'blog', 'press', 'insights', 'updates'}:
        return 'news-index-path'
    if any(p in {'people', 'our_team', 'team', 'about', 'about.html'} for p in parts):
        return 'team-or-profile-path'
    if any(p in {'news', 'blog', 'press', 'company'} for p in parts[:-1]):
        return 'detail-or-profile-path'
    return 'unclassified-path'


def direct_routes(specs):
    result = {}
    for spec in specs:
        if not spec.get('enabled', True) or spec.get('adapter') != 'generic_web':
            continue
        url = spec.get('sourceUrl') or spec.get('url')
        host = endpoint_host({'url': url})
        if host and host not in SEARCH_HOSTS:
            result[spec['id']] = (spec, url, host)
    return result


def reuse_candidates(specs):
    direct = direct_routes(specs)
    unmatched = set(inventory(specs)['unmatchedSearchSourceIds'])
    matches = []
    for spec in specs:
        if spec['id'] not in unmatched:
            continue
        ids = sorted(sid for sid, (_, _, host) in direct.items()
                     if host_matches(host, spec.get('allowedHosts', [])))
        if ids:
            matches.append({'searchSourceId': spec['id'], 'directSourceIds': ids,
                            'policyEquivalenceVerified': False})
    return sorted(matches, key=lambda row: row['searchSourceId'])


def inspect_index(spec, url, host, fetch=fetch_exact):
    result = {'sourceId': spec['id'], 'entryPathHint': route_hint(url),
              'publicationAuthorized': False, 'articleDetailsFetched': 0}
    started = time.monotonic()
    stage = 'fetch-index'
    try:
        body = fetch(url)
        stage = 'parse-index'
        result['bodySha256'] = hashlib.sha256(body.encode()).hexdigest()
        parser = generic.PageParser()
        parser.feed(body)
        language = generic.detect_language(url, body, str(spec.get('sourceLanguage') or ''))
        keywords = generic.localize_keywords(spec.get('keywords', []), language)
        links = generic.discover_candidates(url, body, keywords, limit=28)
        feeds = generic.discover_feeds(url, body)
        embedded = robust.embedded_candidates(url, body, generic)
        def same_host(values):
            return len({value for value in values if endpoint_host({'url': value}) == host})
        result.update(status='checked', rawHtmlLinks=len(parser.links),
                      selectedHtmlLinks=len(links), sameHostSelectedLinks=same_host(links),
                      discoveredFeedLinks=len(feeds), sameHostFeedLinks=same_host(feeds),
                      embeddedCandidates=len(embedded), sameHostEmbeddedCandidates=same_host(embedded))
        for name, (_, index_url) in SOURCES.items():
            if url == index_url:
                parsed = newsroom_index(name, body)
                result['reviewedNewsroomTemplate'] = parsed.saw_news_list
                result['reviewedNewsroomDetailLinks'] = len(parsed.links)
    except Exception as exc:
        receipt = failure_receipt(exc)
        # Classify only fixed local guard messages; never serialize exception
        # text (which may include a private URL, query or response content).
        if stage == 'fetch-index' and isinstance(exc, ValueError):
            guards = {
                'unexpected evidence-document redirect': 'redirect-outside-exact-document',
                'unexpected final document URL': 'redirect-outside-exact-document',
                'response exceeds diagnostic byte budget': 'wire-byte-budget',
                'expanded response exceeds diagnostic byte budget': 'expanded-byte-budget',
                'gzip response lacks gzip signature': 'encoding-mismatch',
                'undeclared gzip response': 'encoding-mismatch',
                'unsupported response content encoding': 'unsupported-encoding',
            }
            receipt['failureCategory'] = guards.get(str(exc), receipt['failureCategory'])
        result.update(status='error', failureStage=stage, **receipt)
    result['elapsedSeconds'] = round(time.monotonic() - started, 3)
    return result


def run(specs, selected, fetch=fetch_exact):
    routes = direct_routes(specs)
    if not 1 <= len(selected) <= 7 or len(set(selected)) != len(selected) or set(selected) - routes.keys():
        raise ValueError('select one to seven distinct configured direct HTTPS HTML sources')
    # At most two concurrent index requests; no detail/sitemap/search fetches.
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda sid: inspect_index(*routes[sid], fetch=fetch), selected))
    return {'scope': 'single-configured-index-document-only', 'publicationAuthorized': False,
            'directRouteCount': len(routes), 'reuseMatches': reuse_candidates(specs),
            'results': results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-id', action='append', required=True)
    p.add_argument('--expected-plan-sha256', required=True)
    args = p.parse_args()
    result = {}
    def execute():
        specs, plan = plan_feed_sources(crawler.load_config())
        if plan['planSha256'] != args.expected_plan_sha256:
            raise ValueError('configured feed plan changed')
        result.update(run(specs, args.source_id), planSha256=plan['planSha256'])
        return 0
    with patch.object(crawler, 'main', side_effect=execute):
        entry.main()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(any(row['status'] != 'checked' for row in result['results']))


if __name__ == '__main__':
    raise SystemExit(main())
