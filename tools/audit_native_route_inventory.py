#!/usr/bin/env python3
"""Inventory existing direct RSS routes and possible search-route reuse.

This is a configuration-only review. Host overlap is not policy equivalence,
publisher validation, authorization to merge IDs, or publication approval.
"""
import json
from urllib.parse import urlsplit
from unittest.mock import patch

from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from .audit_article_retention_live import plan_feed_sources


SEARCH_HOSTS = {'bing.com', 'www.bing.com', 'news.google.com', 'www.google.com', 'google.com'}


def endpoint_host(spec):
    try:
        parts = urlsplit(spec.get('url') or '')
        if (parts.scheme != 'https' or not parts.hostname or parts.username or parts.password
                or parts.port not in (None, 443)):
            return None
        return parts.hostname.lower()
    except ValueError:
        return None


def host_matches(host, allowed):
    return any(host == h or host.endswith('.' + h) for h in allowed
               if isinstance(h, str) and h)


def inventory(specs):
    native = []
    search = []
    for spec in specs:
        if not spec.get('enabled', True):
            continue
        host = endpoint_host(spec)
        if not host:
            continue
        if host in SEARCH_HOSTS and spec.get('allowedHosts'):
            search.append(spec)
        elif host not in SEARCH_HOSTS and spec.get('adapter', 'rss') == 'rss':
            native.append({'id': spec['id'], 'name': spec.get('name'), 'host': host})
    native.sort(key=lambda row: row['id'])
    matches = []
    unmatched = []
    for spec in sorted(search, key=lambda row: row['id']):
        candidates = [row['id'] for row in native if host_matches(row['host'], spec['allowedHosts'])]
        if candidates:
            matches.append({'searchSourceId': spec['id'], 'candidateNativeSourceIds': candidates,
                            'policyEquivalenceVerified': False})
        else:
            unmatched.append(spec['id'])
    return {'scope': 'configured-https-rss-endpoints-and-search-host-overlap',
            'nativeRoutes': native, 'searchRoutesWithHostScope': len(search),
            'matchedSearchSourceCount': len(matches), 'unmatchedSearchSourceCount': len(unmatched),
            'matches': matches, 'unmatchedSearchSourceIds': unmatched,
            'publicationAuthorized': False, 'automaticPolicyMergeAuthorized': False}


def main():
    result = {}
    def run():
        specs, plan = plan_feed_sources(crawler.load_config())
        result.update(inventory(specs), planSha256=plan['planSha256'],
                      configuredSources=plan['plannedSources'])
        return 0
    with patch.object(crawler, 'main', side_effect=run):
        entry.main()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
