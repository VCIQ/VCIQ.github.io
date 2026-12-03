#!/usr/bin/env python3
"""Bounded paired Bing query diagnostic; no candidate publication or URL decoding."""
import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from urllib.parse import parse_qs, urlencode, urlsplit
from unittest.mock import patch

from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from .audit_article_retention_live import plan_feed_sources
from .audit_site_bounded_recall import fetch_exact, rss_observation


def query_variants(spec):
    parts = urlsplit(spec['url'])
    query = parse_qs(parts.query)
    hosts = spec.get('allowedHosts') or []
    if (parts.scheme != 'https' or parts.netloc != 'www.bing.com'
            or parts.path != '/search' or query.get('format') != ['rss']
            or len(query.get('q', [])) != 1 or len(hosts) != 1
            or not hosts[0] or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789.-' for c in hosts[0])):
        raise ValueError('expected a single-host configured Bing RSS route')
    site = 'site:' + hosts[0]
    if not query['q'][0].startswith(site + ' '):
        raise ValueError('configured site expression does not match allowlist')
    return {'configured': spec['url'], 'siteOnly': 'https://www.bing.com/search?' +
            urlencode({'format': 'rss', 'q': site})}


def link_class(url, allowed):
    try:
        p = urlsplit(url)
        host = (p.hostname or '').lower()
        if p.scheme not in {'https', 'http'} or not host or p.username or p.password:
            return 'invalid-or-missing'
        if p.port not in (None, 80 if p.scheme == 'http' else 443):
            return 'invalid-or-missing'
    except ValueError:
        return 'invalid-or-missing'
    if any(host == h or host.endswith('.' + h) for h in allowed):
        return 'publisher-host'
    if host in {'bing.com', 'www.bing.com'} and p.path.lower() in {'/news/apiclick.aspx', '/ck/a'}:
        return 'bing-wrapper'
    if host == 'news.google.com' and any(p.path.startswith(prefix) for prefix in
                                          ('/rss/articles/', '/articles/', '/read/')):
        return 'google-news-wrapper'
    return 'other-host'


def inspect_body(body, spec):
    root = ET.fromstring(body)
    if crawler._xml_local(root.tag) not in {'rss', 'feed', 'rdf'}:
        raise ValueError('not a feed document')
    links = [crawler._xml_link(node) for node in root.iter()
             if crawler._xml_local(node.tag) in {'item', 'entry'}]
    hashes = sorted(hashlib.sha256(url.encode()).hexdigest() for url in links)
    counts = Counter(link_class(url, spec['allowedHosts']) for url in links)
    report, _ = rss_observation(body, spec, spec['allowedHosts'][0])
    report['linkClasses'] = dict(counts)
    report['rawLinkMultisetSha256'] = hashlib.sha256(json.dumps(hashes, separators=(',', ':')).encode()).hexdigest()
    return report


def compare(spec, fetch=fetch_exact):
    variants = query_variants(spec)
    result = {'sourceId': spec['id'], 'name': spec['name'],
              'publicationAuthorized': False, 'variants': {}}
    for name, url in variants.items():
        try:
            result['variants'][name] = {'status': 'checked', **inspect_body(fetch(url), spec)}
        except Exception as exc:
            result['variants'][name] = {'status': 'error', 'errorType': type(exc).__name__,
                                        'httpStatus': getattr(exc, 'code', None)}
    a, b = (result['variants'][name] for name in ('configured', 'siteOnly'))
    if a['status'] == b['status'] == 'checked':
        result['sameRawLinks'] = a['rawLinkMultisetSha256'] == b['rawLinkMultisetSha256']
        result['acceptedDelta'] = b['parserAccepted'] - a['parserAccepted']
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-id', action='append', required=True)
    args = p.parse_args()
    if not 1 <= len(args.source_id) <= 6 or len(set(args.source_id)) != len(args.source_id):
        p.error('select one to six distinct configured sources')
    results = []
    def run():
        specs, _ = plan_feed_sources(crawler.load_config(), args.source_id)
        for spec in specs:
            query_variants(spec)
        for spec in specs:
            results.append(compare(spec))
        return 0
    with patch.object(crawler, 'main', side_effect=run):
        entry.main()
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return int(any(v['status'] != 'checked' for row in results for v in row['variants'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
