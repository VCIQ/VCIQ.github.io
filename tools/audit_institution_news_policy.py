#!/usr/bin/env python3
"""Proposed institutional-news review queues, separate from team-source policy.

No financing fact or new source registration is approved by this pilot.
Only verified HTML article identities may enter the strict retention shadow.
Markdown discovery evidence remains held pending canonical-link review.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from . import article_candidate_ledger as audit
from . import article_publication_gate as gate
from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry
from . import audit_institution_story_routes as routes
from .audit_article_retention_live import compare_batch, plan_feed_sources
from .audit_site_bounded_recall import fetch_exact
from .snapshot_retention import canonical_article_url

ROUND = r'\b(?:pre[- ]seed|seed\s+round|series\s+[a-z]|funding\s+round|financing\s+round|investment\s+round)\b'
INVESTOR_ACTION = r'\b(?:we|lightspeed|kleiner perkins)\b.{0,100}\b(?:invested in|investing in|led|leading|co[- ]led|co[- ]leading|participated in|participating in)\b'
INVEST_TITLE = r'\b(?:why we invested in|our investment in|why we are investing in|why we\W+re investing in)\b'
TEAM_TITLE = r'\b(?:welcom(?:e|ing)|appoint(?:s|ed|ing|ment)|joins?|promot(?:es|ed|ion))\b.{0,100}\b(?:partner|team|principal|venture partner)\b|\b(?:new|general|managing|venture) partner\b'
COMPANY_TITLE = r'\b(?:launch(?:es|ed|ing)|acquir(?:es|ed|ing)|announce(?:s|d|ment)|unveil(?:s|ed)|wins?|secures?|raises?)\b'
COMMENTARY_TITLE = r'\b(?:perspectives?|thesis|outlook|the future of|lessons|what we learned|why|how)\b'
UNCERTAIN_INVESTMENT = r'\b(?:reportedly|rumou?red|considering|plans? to|planning to|may|might|could|not|never|without|den(?:y|ies|ied))\b.{0,40}\b(?:lead(?:ing)?|invest(?:ing|ed)?|fund(?:ing|ed)?|clos(?:e|ing|ed)|rais(?:e|es|ed|ing)|participat(?:e|ing|ed))\b|\b(?:debt financing|credit facility|loan financing|margin financing|fundraising target)\b'


def news_review_queue(title, summary):
    """Conservative screening hints, not a factual event classifier."""
    text = f'{title} {summary}'
    if re.search(TEAM_TITLE, title, re.I):
        return 'team-review'
    # Hold these before the company-news fallback: a speculative "raises"
    # headline must not re-enter retention under a different queue label.
    if re.search(UNCERTAIN_INVESTMENT, text, re.I):
        return 'uncertain-or-non-equity-review'
    if (gate.financing_event_supported(title, summary)
            or (re.search(INVESTOR_ACTION, text, re.I) and re.search(ROUND, text, re.I))):
        return 'investment-event-review'
    if re.search(INVEST_TITLE, title, re.I) or re.search(INVESTOR_ACTION, text, re.I):
        return 'investment-relationship-review'
    if re.search(COMPANY_TITLE, title, re.I):
        return 'company-news-review'
    if re.search(COMMENTARY_TITLE, title, re.I):
        return 'commentary-review'
    return 'unclassified-editorial-review'


def shadow_spec(source, original):
    # Separate namespace; do not inherit primary source authority or override
    # any configured team source's existing policy/health/replacement state.
    return {'id': 'user-source-shadow-institution-news-policy-' + source,
            'name': original['name'].split(' · ')[0] + ' · 新闻专项影子',
            'sector': '风险投资', 'region': original.get('region', '全球'),
            'sourceLevel': '待交叉验证', 'sourceCategory': 'institution',
            'adapter': 'institution-news-policy-shadow', 'maxItems': routes.MAX_DETAILS}


def capture(specs, baseline, ledger, as_of, fetch=fetch_exact):
    by_id = {s['id']: s for s in specs}
    baseline_urls = {canonical_article_url(row) for row in baseline}
    incoming, statuses, reports = [], [], []
    for source, limit in (('lightspeed', 5), ('kleiner', 6)):
        original = by_id[routes.ROUTES[source][0]]
        spec = shadow_spec(source, original)
        if spec['id'] in by_id:
            raise ValueError('shadow source ID already registered')
        accepted, counts = [], Counter()
        queues = Counter()
        def on_verified(kind, row, value, old_decision):
            title, published, summary = value
            queue = news_review_queue(title, summary)
            queues[queue] += 1
            url = row['url']
            # Commentary, team and relationship-only hints remain private
            # review work; never manufacture a completed financing event.
            if queue not in {'investment-event-review', 'company-news-review'}:
                outcome = 'editorial-review-only'
                article = None
            elif kind != 'kleiner':
                outcome = 'canonical-html-unverified'
                article = None
            else:
                outcome = 'strict-retention-candidate'
                article = crawler._external_article(spec, title=title, summary=summary,
                    url=crawler.normalize_url(url), published_at=published,
                    source_level='待交叉验证', source_name=spec['name'], platform=spec['name'])
                article['sourceRole'] = 'discovery'
                article['sourceCategory'] = 'institution'
                accepted.append(article)
            counts[outcome] += 1
            ledger.raw(spec['id'], sum(counts.values()), title, url, outcome, article,
                       parser='institution-news-policy-shadow')
            return {'queue': queue, 'outcome': outcome, 'oldPolicyMatched': old_decision == 'policy-match'}
        report = routes.observe(source, original, limit, as_of, fetch=fetch, on_verified=on_verified)
        report.update(reviewQueueCounts=dict(queues), reviewOutcomeCounts=dict(counts),
                      retentionCandidates=len(accepted), outsideBaseline=sum(canonical_article_url(r) not in baseline_urls for r in accepted))
        reports.append(report)
        incoming.extend(accepted)
        # No synthetic replacement status for a route with no candidates.
        if accepted:
            status = crawler._status(spec['id'], spec['name'], 'ok' if report['captureComplete'] else 'partial',
                report['attempted'], len(accepted), platform=spec['name'])
            status.update(adapter=spec['adapter'], attempted=True)
            statuses.append(status)
    return reports, incoming, statuses


def run(specs, payload, observed_at, ledger_path, fetch=fetch_exact):
    ledger_path = audit.private_ledger_path(ledger_path)
    ledger = audit.CandidateLedger(observed_at)
    reports, incoming, statuses = capture(specs, payload['articles'], ledger,
                                          datetime.fromisoformat(observed_at).date(), fetch)
    result = {'scope': 'proposed-institution-news-policy-shadow', 'publicationAuthorized': False,
              'manualReviewRequired': True, 'syntheticSourceStatuses': True,
              'observedAt': observed_at, 'reports': reports,
              'captureComplete': all(r.get('captureComplete') for r in reports)}
    with patch.dict(os.environ, {'VCIQ_CANDIDATE_LEDGER': str(ledger_path)}):
        if not incoming:
            ledger.finish([], 'institution-news-policy-no-retention-candidates')
            return {**result, 'comparisonPassed': False, 'blocker': 'no canonical event candidates'}
        comparison, final = compare_batch(payload, incoming, statuses, observed_at, ledger)
        stored = json.loads(ledger_path.read_text())
        audit.reconcile_snapshot(stored, final, stage='institution-news-policy-shadow-postprocessing')
        audit.write_private_ledger(ledger_path, stored)
    roll = comparison['rolling']
    raw = stored['rawParserIdentityCoverage']
    result.update(comparison=comparison, rawParserIdentityCoverage=raw,
                  reconciliation=stored['snapshotReconciliation'],
                  comparisonPassed=bool(roll['crawlerQualityPassed'] and roll['finalQualityPassed']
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
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(not (result.get('captureComplete') and result.get('comparisonPassed')))


if __name__ == '__main__':
    raise SystemExit(main())
