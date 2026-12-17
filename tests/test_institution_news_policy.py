import copy
import json
import subprocess
import sys
import textwrap
import unittest
from datetime import date
from pathlib import Path

from tools import article_candidate_ledger as audit
from tools import audit_institution_news_policy as policy
from tools import audit_institution_story_routes as routes


def news_fixture(title, summary, published='2026-11-19'):
    md = 'https://www.lsvp.com/stories/example.md'
    kp = 'https://www.kleinerperkins.com/perspectives/example/'
    specs = [{'id': sid, 'name': name, 'keywords': ['Partner'], 'region': '全球'}
             for name, (sid, _) in routes.ROUTES.items()]
    def fetch(url):
        if url == routes.ROUTES['lightspeed'][1]:
            return f'- [{title}]({md}) — {published}'
        if url == md:
            return ('← [All stories](https://www.lsvp.com/stories.md)\n\n# ' + title +
                    '\n\n- **Published:** ' + published + '\n\n---\n\n' + summary)
        if url == routes.ROUTES['kleiner'][1]:
            return f'<a href="{kp}">Example</a>'
        if url == kp:
            return (f'<meta property="og:url" content="{kp}">'
                    f'<link rel="canonical" href="{kp}">'
                    '<meta property="og:type" content="article">'
                    f'<meta property="og:title" content="{title}">'
                    f'<meta property="article:published_time" content="{published}T12:00:00Z">'
                    '<article><p>' + summary + '</p></article>')
        raise AssertionError('unexpected request: ' + url)
    return specs, fetch


class InstitutionNewsPolicyTests(unittest.TestCase):
    def test_queue_distinguishes_events_relationships_and_team_updates(self):
        self.assertEqual(policy.news_review_queue('Why We Invested in Example',
            'We are leading the company’s seed round.'), 'investment-event-review')
        self.assertEqual(policy.news_review_queue('Why We Invested in Example',
            'Our longstanding relationship began many years ago.'), 'investment-relationship-review')
        self.assertEqual(policy.news_review_queue('Welcoming a new partner',
            'We discuss investing in the future.'), 'team-review')
        self.assertEqual(policy.news_review_queue('Example launches a new platform',
            'The company provides new services.'), 'company-news-review')
        self.assertEqual(policy.news_review_queue('The future of enterprise AI',
            'A discussion of long-term industry trends.'), 'commentary-review')

    def test_shadow_policy_does_not_inherit_source_identity_or_authority(self):
        original = {'id': 'team', 'name': 'Example · 核心团队页', 'sourceLevel': '原始材料',
                    'keywords': ['Partner'], 'company': 'Example', 'sourceRole': 'primary'}
        before = copy.deepcopy(original)
        result = policy.shadow_spec('kleiner', original)
        self.assertEqual(original, before)
        self.assertNotEqual(result['id'], original['id'])
        self.assertEqual(result['sourceLevel'], '待交叉验证')
        self.assertNotIn('sourceRole', result)
        self.assertNotIn('company', result)

    def test_speculation_and_negation_do_not_enter_event_queue(self):
        for summary in ('We are considering leading the company’s seed round.',
                        'We are not leading the company’s seed round.',
                        'We are leading a debt financing round.'):
            with self.subTest(summary=summary):
                self.assertNotEqual(policy.news_review_queue('Investment notes', summary),
                                    'investment-event-review')

    def test_markdown_event_candidate_is_held_without_canonical_html(self):
        specs, fetch = news_fixture('Example raises $20 million in seed funding',
                                    'We are leading the company’s seed round. ' * 5)
        ledger = audit.CandidateLedger('test')
        reports, incoming, statuses = policy.capture(specs, [], ledger, date(2026, 12, 3), fetch=fetch)
        self.assertEqual(reports[0]['reviewOutcomeCounts'], {'canonical-html-unverified': 1})
        self.assertEqual(len(incoming), 1)
        self.assertEqual(len(statuses), 1)
        self.assertEqual(incoming[0]['sourceRole'], 'discovery')
        self.assertEqual(incoming[0]['source']['level'], '待交叉验证')
        self.assertEqual(incoming[0]['sourceId'], 'user-source-shadow-institution-news-policy-kleiner')
        self.assertFalse(reports[0]['publicationAuthorized'])

    def test_uncertain_financing_cannot_reenter_as_company_news(self):
        examples = [
            ('Example reportedly raises $20 million in seed funding',
             'This report describes a possible future transaction, which is awaiting confirmation. '),
            ('Example announces plans to raise funding',
             'The fundraising target has not been met and no transaction has been completed. '),
            ('Example raises $20 million in seed funding',
             'We are not leading the company’s seed round. The earlier headline is incorrect. '),
            ('Example announces new financing',
             'The company has arranged a credit facility through a lender for working capital. '),
        ]
        for title, summary in examples:
            with self.subTest(title=title, summary=summary):
                specs, fetch = news_fixture(title, summary * 2)
                ledger = audit.CandidateLedger('test')
                reports, incoming, statuses = policy.capture(specs, [], ledger, date(2026, 12, 3), fetch=fetch)
                self.assertEqual(incoming, [])
                self.assertEqual(statuses, [])
                self.assertEqual([r['metadataVerified'] for r in reports], [1, 1])
                self.assertTrue(all(r['reviewQueueCounts'] == {'uncertain-or-non-equity-review': 1}
                                    for r in reports))
                self.assertFalse(any(r.get('acceptedIdentity') for r in ledger.raw_candidates))

    def test_synthetic_product_candidate_reconciles_through_full_runtime(self):
        # Isolate the entrypoint's runtime wrappers from the remaining tests.
        # All publisher responses are fixtures; this is not a real news event.
        script = textwrap.dedent('''
            import json
            import os
            import tempfile
            from datetime import UTC, datetime, timedelta
            from pathlib import Path
            from unittest.mock import patch
            from tests.test_institution_news_policy import news_fixture
            from tools import audit_institution_news_policy as policy
            from tools import article_candidate_ledger as audit
            from tools import crawl_articles as crawler
            from tools import crawl_with_innovation_listing_watchlist as entry
            from tools.audit_article_retention_live import plan_feed_sources
            from tools.snapshot_retention import canonical_article_url

            result = {}
            now = datetime.now(UTC)
            with tempfile.TemporaryDirectory() as directory:
                def execute():
                    specs, _ = plan_feed_sources(crawler.load_config())
                    payload = crawler.load_existing_payload()
                    compare = policy.compare_batch
                    control_ledger = audit.CandidateLedger(now.isoformat())
                    with patch.dict(os.environ, {'VCIQ_CANDIDATE_LEDGER':
                            str(Path(directory) / 'control.json')}):
                        _, control_final = compare(payload, [], [], now.isoformat(), control_ledger)
                    baseline_urls = {canonical_article_url(row) for row in payload['articles']}
                    # The one retained new URL below consumes one slot. The control
                    # is already ordered newest-first, including importance/id ties.
                    # Require the exact surviving prefix, never an arbitrary loss.
                    expected_rows = control_final['articles'][:crawler.MAX_ARTICLES - 1]
                    eligible_urls = baseline_urls & {
                        canonical_article_url(row) for row in expected_rows}
                    captured_final = {}
                    def capture_final(*args, **kwargs):
                        comparison, final = compare(*args, **kwargs)
                        captured_final.update(final)
                        return comparison, final
                    _, fetch = news_fixture(
                        'OpenAI launches Quill AI enterprise platform',
                        'OpenAI launches Quill, a new AI enterprise platform with improved '
                        'inference performance, commercial availability and enterprise deployment '
                        'capabilities. The company announced the product and published technical '
                        'documentation for the new platform.',
                        published=(now.date() - timedelta(days=1)).isoformat())
                    with patch.object(policy, 'compare_batch', side_effect=capture_final):
                        result.update(policy.run(specs, payload, now.isoformat(),
                            Path(directory) / 'synthetic-policy.json', fetch=fetch))
                    retained_urls = baseline_urls & {
                        canonical_article_url(row) for row in captured_final['articles']}
                    result['baselineControl'] = {
                        'eligibleUrls': len(eligible_urls),
                        'missingEligibleUrls': len(eligible_urls - retained_urls),
                        'unexpectedBaselineUrls': len(retained_urls - eligible_urls),
                    }
                    return 0
                with patch.object(crawler, 'main', side_effect=execute):
                    entry.main()
            print('POLICY_RESULT=' + json.dumps(result))
        ''')
        # The full 1,200-article fixture can exceed 60 seconds on shared CI runners.
        completed = subprocess.run([sys.executable, '-c', script],
            cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True, timeout=180)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(next(line.removeprefix('POLICY_RESULT=')
            for line in completed.stdout.splitlines() if line.startswith('POLICY_RESULT=')))
        self.assertFalse(report['publicationAuthorized'])
        self.assertTrue(report['captureComplete'])
        self.assertTrue(report['comparisonPassed'], report)
        comparison = report['comparison']
        self.assertEqual(comparison['newObservedUniqueUrls'], 1)
        self.assertEqual(comparison['rolling']['newObservedUrlsRetained'], 1)
        self.assertGreater(report['baselineControl']['eligibleUrls'], 0)
        self.assertEqual(comparison['rolling']['finalRows'],
                         report['baselineControl']['eligibleUrls'] + 1)
        self.assertEqual(report['baselineControl']['missingEligibleUrls'], 0)
        self.assertEqual(report['baselineControl']['unexpectedBaselineUrls'], 0)
        self.assertEqual(comparison['rolling']['baselineUrlsRetained'],
                         report['baselineControl']['eligibleUrls'])
        self.assertEqual(report['rawParserIdentityCoverage'], {
            'uniqueCrawlAcceptedIdentities': 1, 'matchedRawParserIdentities': 1,
            'unmatchedRawParserIdentities': 0})
        reconciliation = report['reconciliation']
        self.assertEqual(reconciliation['matchedArticleCount'], reconciliation['articleCount'])
        self.assertEqual(reconciliation['unmatchedArticleCount'], 0)
