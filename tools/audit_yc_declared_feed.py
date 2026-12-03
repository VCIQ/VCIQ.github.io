#!/usr/bin/env python3
"""Bounded YC publisher-declared RSS shadow; no registry or snapshot writes."""
import argparse
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

from . import article_candidate_ledger as audit
from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from . import generic_web_sources as generic
from .audit_article_retention_live import compare_batch, plan_feed_sources
from .audit_native_route_reuse import replay_details
from .audit_site_bounded_recall import fetch_exact

INDEX_ID = 'user-source-source-auto-institution-team-y-combinator'
INDEX_URL = 'https://www.ycombinator.com/people'
FEED_URL = 'https://www.ycombinator.com/blog/feed'
POLICY_IDS = ('user-source-source-y-combinator', 'user-source-source-y-combinator-blog')
EXCLUDED_ADAPTER = 'professional-media-y-combinator-blog'


def capture(specs, baseline, ledger, fetch=fetch_exact):
    by_id = {spec['id']: spec for spec in specs}
    index = by_id.get(INDEX_ID, {})
    if (index.get('adapter') != 'generic_web'
            or (index.get('sourceUrl') or index.get('url')) != INDEX_URL):
        raise ValueError('reviewed YC index configuration changed')
    for sid in POLICY_IDS:
        spec = by_id.get(sid, {})
        if spec.get('adapter') != 'rss' or spec.get('allowedHosts') != ['ycombinator.com']:
            raise ValueError('reviewed YC RSS policy configuration changed')
    index_body = fetch(INDEX_URL)
    if FEED_URL not in generic.discover_feeds(INDEX_URL, index_body):
        raise ValueError('reviewed feed no longer declared by publisher')
    body = fetch(FEED_URL)
    root = ET.fromstring(body)
    if crawler._xml_local(root.tag) not in {'rss', 'feed', 'rdf'}:
        raise ValueError('not an RSS/Atom document')
    baseline_urls = {crawler.normalize_url(row.get('source', {}).get('url', '')) for row in baseline}
    incoming, statuses, policies = [], [], []
    all_urls = set()
    for sid in POLICY_IDS:
        spec = by_id[sid]
        counts, _, rows, raw = replay_details(body, spec, spec['allowedHosts'])
        eligible = [row for row in rows if urlsplit(row['source']['url']).path.startswith('/blog/')
                    and urlsplit(row['source']['url']).path.rstrip('/') != '/blog/feed']
        if any(row.get('sourceId') != sid for row in eligible) or len(eligible) > int(spec.get('maxItems', 12)):
            raise ValueError('YC candidate identity or cap violation')
        urls = {crawler.normalize_url(row['source']['url']) for row in eligible}
        all_urls.update(urls)
        ledger.raw_candidates.extend(raw.raw_candidates)
        ledger.adapter_decisions.extend(raw.adapter_decisions)
        incoming.extend(eligible)
        status = crawler._status(sid, spec['name'], 'ok' if eligible else 'empty',
                                 len(raw.raw_candidates), len(eligible), platform=spec.get('platform', spec['name']))
        status.update(adapter='yc-declared-rss-shadow', attempted=True)
        statuses.append(status)
        policies.append({'sourceId': sid, **counts, 'blogEligibleOccurrences': len(eligible),
                         'blogEligibleUniqueUrls': len(urls), 'outsideBaseline': len(urls - baseline_urls)})
    return {'indexBodySha256': hashlib.sha256(index_body.encode()).hexdigest(),
            'feedBodySha256': hashlib.sha256(body.encode()).hexdigest(),
            'rawEntries': sum(crawler._xml_local(n.tag) in {'item', 'entry'} for n in root.iter()),
            'policies': policies, 'uniqueEligibleUrls': len(all_urls),
            'outsideBaseline': len(all_urls - baseline_urls)}, incoming, statuses


def run(specs, payload, observed_at, ledger_path, fetch=fetch_exact):
    ledger_path = audit.private_ledger_path(ledger_path)
    ledger = audit.CandidateLedger(observed_at)
    report, incoming, statuses = capture(specs, payload['articles'], ledger, fetch)
    result = {'scope': 'yc-declared-rss-retention-shadow', 'publicationAuthorized': False,
              'syntheticSourceStatuses': True, 'nonRssAdapterExcluded': EXCLUDED_ADAPTER,
              'observedAt': observed_at, 'capture': report}
    with patch.dict(os.environ, {'VCIQ_CANDIDATE_LEDGER': str(ledger_path)}):
        if not incoming:
            ledger.finish([], 'yc-declared-rss-no-accepted-candidates')
            return {**result, 'passed': False, 'blocker': 'no eligible candidates'}
        comparison, final = compare_batch(payload, incoming, statuses, observed_at, ledger)
        stored = json.loads(ledger_path.read_text())
        audit.reconcile_snapshot(stored, final, stage='yc-declared-rss-shadow-postprocessing')
        audit.write_private_ledger(ledger_path, stored)
    roll = comparison['rolling']
    raw = stored['rawParserIdentityCoverage']
    result.update(comparison=comparison, rawParserIdentityCoverage=raw,
                  reconciliation=stored['snapshotReconciliation'],
                  passed=bool(roll['crawlerQualityPassed'] and roll['finalQualityPassed']
                              and roll['uniqueArticleIds'] and not roll['retentionErrors']
                              and not raw['unmatchedRawParserIdentities']
                              and not stored['snapshotReconciliation']['unmatchedArticleCount']))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected-plan-sha256', required=True)
    p.add_argument('--ledger', required=True, type=Path)
    args = p.parse_args()
    result = {}
    def execute():
        specs, plan = plan_feed_sources(crawler.load_config())
        if plan['planSha256'] != args.expected_plan_sha256:
            raise ValueError('configured feed plan changed')
        result.update(run(specs, crawler.load_existing_payload(), datetime.now(UTC).isoformat(), args.ledger),
                      planSha256=plan['planSha256'])
        return 0
    with patch.object(crawler, 'main', side_effect=execute):
        entry.main()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not result.get('passed'))


if __name__ == '__main__':
    raise SystemExit(main())
