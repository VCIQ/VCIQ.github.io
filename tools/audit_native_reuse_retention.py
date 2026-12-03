#!/usr/bin/env python3
"""Replay shared RSS documents through separate RSS policies and retention.

Synthetic shadow statuses must never be written to the production snapshot.
Non-RSS adapters receive parser diagnostics only, not retention credit.
"""
import argparse
import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from . import article_candidate_ledger as audit
from . import article_publication_gate as publication_gate
from . import audit_native_route_reuse as reuse
from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from .audit_article_retention_live import compare_batch, plan_feed_sources
from .audit_native_route_inventory import inventory
from .audit_site_bounded_recall import fetch_exact
from .snapshot_retention import canonical_article_url


def gate_rejection_reasons(article, stronger):
    """Explain the existing gate's conditions; never make publication decisions."""
    gate = publication_gate
    if gate.wechat_link_policy.is_non_durable_wechat_article_url(str(gate._source(article).get('url', ''))):
        return ['non-durable-wechat-link']
    if gate._role(article) != 'discovery':
        return []
    if gate._prelisting_search(article) and not gate._prelisting_event_candidate(article):
        return ['prelisting-event-screen']
    reasons = []
    if not gate._entity_keys(article):
        reasons.append('missing-concrete-entity')
    if not gate._explicit_event(article):
        reasons.append('missing-explicit-event')
    if not reasons and not gate._strong_relevance(article) and not gate._corroborated(article, stronger):
        reasons.append('insufficient-relevance-or-corroboration')
    return reasons


def observe_publication_gate(original, ledger, receipts):
    def observed(articles):
        published, report = original(articles)
        if audit.ACTIVE.get() is not ledger:
            return published, report
        counts = Counter(audit.identity(row) for row in articles)
        output_counts = Counter(audit.identity(row) for row in published)
        stronger = [row for row in articles if publication_gate._role(row) != 'discovery'
                    and not publication_gate.wechat_link_policy.is_non_durable_wechat_article_url(
                        str(publication_gate._source(row).get('url', '')))]
        for article in articles:
            key = audit.identity(article)
            # Exact unique identity and no surviving occurrence required.
            if counts[key] != 1 or output_counts[key]:
                continue
            reasons = gate_rejection_reasons(article, stronger)
            receipts.setdefault(key, []).append({'sourceRole': publication_gate._role(article),
                'reasonCodes': reasons or ['unexplained-held-identity']})
        return published, report
    return observed


def capture(specs, selected, baseline, ledger, fetch=fetch_exact):
    # Each configured RSS policy has one candidate cap, not one cap per
    # matched native document. Until a cross-document ranking contract is
    # reviewed, ambiguous multi-document assignments are diagnostic-only.
    by_id = {spec['id']: spec for spec in specs}
    selected_ids = set(selected)
    for match in inventory(specs)['matches']:
        sid = match['searchSourceId']
        if (by_id[sid].get('adapter', 'rss') == 'rss'
                and len(selected_ids.intersection(match['candidateNativeSourceIds'])) > 1):
            raise ValueError('ambiguous multi-native RSS policy: ' + sid)
    baseline_urls = {crawler.normalize_url(row.get('source', {}).get('url', '')) for row in baseline}
    rows_by_source = defaultdict(dict)
    raw_counts = Counter()
    source_specs = {}
    native_urls = {}
    extra_keys = set()
    skipped = set()

    def on_replay(native_id, spec, rows, raw):
        sid = spec['id']
        if spec.get('adapter', 'rss') != 'rss':
            skipped.add(sid)
            return
        # Preserve source identities and policies. Do not let a changed
        # parser/adapter identity enter the synthetic RSS status batch.
        if any(row.get('sourceId') != sid for row in rows):
            raise ValueError('replayed RSS source identity changed')
        if sid in source_specs:
            raise ValueError('RSS policy replayed more than once: ' + sid)
        limit = int(spec.get('maxItems', 12))
        if limit < 1 or len(rows) > limit:
            raise ValueError('RSS policy candidate cap exceeded: ' + sid)
        source_specs[sid] = spec
        bucket = rows_by_source[sid]
        raw_counts[sid] += len(raw.raw_candidates)
        ledger.raw_candidates.extend({**row, 'nativeSourceId': native_id} for row in raw.raw_candidates)
        ledger.adapter_decisions.extend({**row, 'nativeSourceId': native_id} for row in raw.adapter_decisions)
        urls = {crawler.normalize_url(row['source']['url']) for row in rows}
        if sid == native_id:
            native_urls[native_id] = urls
        for row in rows:
            key = audit.identity(row)
            if key in bucket and bucket[key] != row:
                raise ValueError('conflicting RSS candidate identity')
            bucket.setdefault(key, row)
            if sid != native_id and crawler.normalize_url(row['source']['url']) not in (native_urls[native_id] | baseline_urls):
                extra_keys.add(key)

    receipt = reuse.compare(specs, selected, baseline_urls, fetch, on_replay=on_replay)
    incoming = [row for sid in sorted(rows_by_source) for row in rows_by_source[sid].values()]
    statuses = []
    for sid in sorted(source_specs):
        spec = source_specs[sid]
        accepted = len(rows_by_source[sid])
        status = crawler._status(sid, spec['name'], 'ok' if accepted else 'empty',
                                 raw_counts[sid], accepted, platform=spec.get('platform', spec['name']))
        status.update(adapter='native-rss-reuse-shadow', attempted=True, rssRawEntries=raw_counts[sid])
        statuses.append(status)
    return receipt, incoming, statuses, extra_keys, sorted(skipped)


def extra_outcomes(incoming, extra_keys, stored, final, publication_receipts=None):
    by_key = {audit.identity(row): row for row in incoming if audit.identity(row) in extra_keys}
    final_urls = {canonical_article_url(row) for row in final['articles']}
    grouped = defaultdict(list)
    for row in stored['candidates']:
        key = (row['articleId'], row['sourceId'], row['urlSha256'])
        if row['origin'] == 'crawl-accepted' and key in by_key:
            grouped[canonical_article_url(by_key[key])].append(row)
    expected = {canonical_article_url(row) for row in by_key.values()}
    if set(grouped) != expected or sum(len(v) for v in grouped.values()) != len(by_key):
        raise ValueError('extra candidate ledger coverage mismatch')
    outcomes = []
    for url, rows in sorted(grouped.items()):
        decisions = Counter(row['snapshotOutcome'] for row in rows)
        outcome = ('url-retained' if url in final_urls else
                   'deduplicated-representative-retained' if decisions['deduplicated'] else 'not-retained')
        gate_details = []
        for row in rows:
            if row.get('removedAt') != 'article-publication-gate':
                continue
            key = (row['articleId'], row['sourceId'], row['urlSha256'])
            gate_details.append({'sourceId': row['sourceId'], 'evaluations':
                                 (publication_receipts or {}).get(key, [])})
        outcomes.append({'canonicalUrlSha256': hashlib.sha256(url.encode()).hexdigest(),
                         'outcome': outcome, 'policyOccurrences': len(rows),
                         'snapshotOutcomes': dict(decisions),
                         'removedAtCounts': dict(Counter(row['removedAt'] for row in rows if row.get('removedAt'))),
                         'qualityEvaluations': [q for row in rows for q in row.get('trackingQualityEvaluations', [])],
                         'publicationGateEvaluations': gate_details})
    return outcomes


def run(specs, selected, payload, observed_at, ledger_path, fetch=fetch_exact):
    ledger_path = audit.private_ledger_path(ledger_path)
    ledger = audit.CandidateLedger(observed_at)
    receipt, incoming, statuses, extra_keys, skipped = capture(specs, selected, payload['articles'], ledger, fetch)
    complete = all(r['status'] == 'checked' and all(p['status'] == 'checked' for p in r['policies'])
                   for r in receipt['nativeReports'])
    result = {'scope': 'shared-native-rss-retention-shadow', 'publicationAuthorized': False,
              'manualReviewRequired': True, 'syntheticSourceStatuses': True,
              'captureCompleteForSelectedRoutes': complete, 'reuseReceipt': receipt,
              'nonRssAdaptersExcluded': skipped, 'observedAt': observed_at,
              'sourceCount': len(statuses), 'sources': [{'id': r['id'], 'status': r['status'],
                  'accepted': r['accepted']} for r in statuses]}
    with patch.dict(os.environ, {'VCIQ_CANDIDATE_LEDGER': str(ledger_path)}):
        if not incoming:
            ledger.finish([], 'native-reuse-no-accepted-candidates')
            return {**result, 'passed': False, 'blocker': 'no eligible RSS candidates'}
        publication_receipts = {}
        original_gate = publication_gate.filter_publishable_articles
        with patch.object(publication_gate, 'filter_publishable_articles',
                          observe_publication_gate(original_gate, ledger, publication_receipts)):
            comparison, final = compare_batch(payload, incoming, statuses, observed_at, ledger)
        stored = json.loads(ledger_path.read_text())
        audit.reconcile_snapshot(stored, final, stage='native-reuse-shadow-postprocessing')
        outcomes = extra_outcomes(incoming, extra_keys, stored, final, publication_receipts)
        stored['nativeReuseExtraOutcomes'] = outcomes
        audit.write_private_ledger(ledger_path, stored)
    roll = comparison['rolling']
    raw = stored['rawParserIdentityCoverage']
    result.update(comparison=comparison, reconciliation=stored['snapshotReconciliation'],
                  rawParserIdentityCoverage=raw, extraCandidateOutcomes=outcomes,
                  extraOutcomeCounts=dict(Counter(row['outcome'] for row in outcomes)),
                  passed=bool(complete and roll['crawlerQualityPassed'] and roll['finalQualityPassed']
                      and roll['uniqueArticleIds'] and not roll['retentionErrors']
                      and not raw['unmatchedRawParserIdentities']
                      and not stored['snapshotReconciliation']['unmatchedArticleCount']))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--native-source-id', action='append', required=True)
    p.add_argument('--expected-plan-sha256', required=True)
    p.add_argument('--ledger', required=True, type=Path)
    args = p.parse_args()
    result = {}
    def execute():
        specs, plan = plan_feed_sources(crawler.load_config())
        if plan['planSha256'] != args.expected_plan_sha256:
            raise ValueError('configured feed plan changed')
        result.update(run(specs, args.native_source_id, crawler.load_existing_payload(),
                          datetime.now(UTC).isoformat(), args.ledger), planSha256=plan['planSha256'])
        return 0
    with patch.object(crawler, 'main', side_effect=execute):
        entry.main()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not result.get('passed'))


if __name__ == '__main__':
    raise SystemExit(main())
