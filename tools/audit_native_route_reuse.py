#!/usr/bin/env python3
"""Same-document RSS parser replay under distinct configured source policies.

No source is merged, switched or published. This deliberately does not
simulate a complete search/professional-media adapter or publisher recall.
"""
import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from urllib.error import HTTPError
from unittest.mock import patch

from . import article_candidate_ledger as audit
from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from .audit_article_retention_live import plan_feed_sources
from .audit_native_route_inventory import inventory
from .audit_site_bounded_recall import allowed_article, fetch_exact


def replay_details(body, spec, hosts):
    ledger = audit.CandidateLedger('native-reuse-shadow')
    token = audit.RAW_ACTIVE.set(ledger)
    try:
        rows = crawler.parse_feed_items(body, spec)
    finally:
        audit.RAW_ACTIVE.reset(token)
    eligible = [row for row in rows
                if any(allowed_article(row['source']['url'], host) for host in hosts)]
    urls = {crawler.normalize_url(row['source']['url']) for row in eligible}
    return {'parserAccepted': len(rows), 'eligibleUniqueUrls': len(urls),
            'rawDecisions': dict(Counter(r['parserDecision'] for r in ledger.raw_candidates)),
            'adapterDecisions': dict(Counter(r['decision'] for r in ledger.adapter_decisions))}, urls, eligible, ledger


def replay(body, spec, hosts):
    counts, urls, _, _ = replay_details(body, spec, hosts)
    return counts, urls


def compare(specs, selected, baseline_urls, fetch=fetch_exact, *, on_replay=None):
    mapping = inventory(specs)
    by_id = {row['id']: row for row in specs}
    natives = {row['id']: row for row in mapping['nativeRoutes']}
    if not selected or len(selected) > 9 or len(set(selected)) != len(selected) or set(selected) - natives.keys():
        raise ValueError('select one to nine distinct configured native RSS IDs')
    reports = []
    checked = set()
    positive = set()
    extras = set()
    for sid in sorted(selected):
        native = by_id[sid]
        targets = [m['searchSourceId'] for m in mapping['matches'] if sid in m['candidateNativeSourceIds']]
        report = {'nativeSourceId': sid, 'matchedSearchSources': len(targets), 'policies': []}
        reports.append(report)
        try:
            body = fetch(native['url'])
            report['bodySha256'] = hashlib.sha256(body.encode()).hexdigest()
            root = ET.fromstring(body)
            if crawler._xml_local(root.tag) not in {'rss', 'atom', 'feed', 'rdf'}:
                raise ValueError('not an RSS/Atom document')
            report.update(rawEntries=sum(crawler._xml_local(x.tag) in {'item', 'entry'} for x in root.iter()))
            original, original_urls, rows, raw = replay_details(
                body, native, native.get('allowedHosts') or [natives[sid]['host']])
            report.update(status='checked', nativePolicy=original)
        except Exception as exc:
            report.update(status='error', errorType=type(exc).__name__,
                          httpStatus=exc.code if isinstance(exc, HTTPError) else None)
            if isinstance(exc, ET.ParseError):
                report['xmlParseCode'] = exc.code
            continue
        if on_replay is not None:
            on_replay(sid, native, rows, raw)
        for target in targets:
            spec = by_id[target]
            receipt = {'searchSourceId': target, 'adapter': spec.get('adapter', 'rss')}
            report['policies'].append(receipt)
            try:
                counts, urls, rows, raw = replay_details(body, spec, spec['allowedHosts'])
            except Exception as exc:
                receipt.update(status='error', errorType=type(exc).__name__)
                continue
            if on_replay is not None:
                on_replay(sid, spec, rows, raw)
            added = urls - original_urls
            checked.add(target)
            if urls:
                positive.add(target)
            extras.update(added - baseline_urls)
            receipt.update(status='checked', **counts, sharedWithNative=len(urls & original_urls),
                           outsideNativePolicy=len(added), outsideNativeAndBaseline=len(added - baseline_urls),
                           sampleOutcome=('no-eligible-url' if not urls else 'adds-sample-urls' if added
                                          else 'covered-in-this-sample'))
    matched = {m['searchSourceId'] for m in mapping['matches']}
    return {'scope': 'same-document-parser-replay-only', 'publicationAuthorized': False,
            'automaticPolicyMergeAuthorized': False, 'matchedSearchSources': len(matched),
            'checkedSearchSources': len(checked), 'positiveSearchSources': len(positive),
            'uncheckedSearchSources': len(matched - checked),
            'distinctExtraUrlsOutsideNativeAndBaseline': len(extras), 'nativeReports': reports}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--native-source-id', action='append', required=True)
    p.add_argument('--expected-plan-sha256', required=True)
    args = p.parse_args()
    result = {}
    def run():
        specs, plan = plan_feed_sources(crawler.load_config())
        if plan['planSha256'] != args.expected_plan_sha256:
            raise ValueError('configured feed plan changed')
        baseline = {crawler.normalize_url(row.get('source', {}).get('url', ''))
                    for row in crawler.load_existing_payload().get('articles', [])}
        result.update(compare(specs, args.native_source_id, baseline), planSha256=plan['planSha256'])
        return 0
    with patch.object(crawler, 'main', side_effect=run):
        entry.main()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(any(row['status'] != 'checked' or any(p['status'] != 'checked' for p in row['policies'])
                   for row in result['nativeReports']))


if __name__ == '__main__':
    raise SystemExit(main())
