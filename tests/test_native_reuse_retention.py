import unittest
from unittest.mock import patch

from tools import article_candidate_ledger as audit
from tools import audit_native_reuse_retention as shadow


class NativeReuseRetentionTests(unittest.TestCase):
    def test_observer_preserves_gate_and_explains_only_rolling_holds(self):
        from tools import article_publication_gate as gate
        base = {'sourceId': 'search', 'publishedAt': '2026-12-02', 'company': '科技产业',
                'title': 'Industry news', 'type': '公司动态', 'qualityScore': 41,
                'source': {'url': 'https://example.com/news', 'sourceRole': 'discovery'}}
        row = dict(base, id='held')
        ledger = audit.CandidateLedger('test')
        receipts = {}
        original = gate.filter_publishable_articles
        observer = shadow.observe_publication_gate(original, ledger, receipts)
        self.assertEqual(observer([row]), original([row]))
        self.assertEqual(receipts, {})
        token = audit.ACTIVE.set(ledger)
        try:
            self.assertEqual(observer([row]), original([row]))
        finally:
            audit.ACTIVE.reset(token)
        self.assertEqual(receipts[audit.identity(row)][0]['reasonCodes'],
                         ['missing-concrete-entity', 'missing-explicit-event'])

    def test_weak_relevance_reason_requires_actual_missing_corroboration(self):
        article = {'id': 'held', 'sourceId': 'search', 'company': 'Example',
                   'title': 'Product update', 'type': '产品发布', 'qualityScore': 31,
                   'publishedAt': '2026-12-02',
                   'source': {'url': 'https://example.com/a', 'sourceRole': 'discovery'}}
        self.assertEqual(shadow.gate_rejection_reasons(article, []),
                         ['insufficient-relevance-or-corroboration'])
        primary = dict(article, sourceId='official', source={'url': 'https://other.example/news',
                       'sourceRole': 'primary'})
        self.assertEqual(shadow.gate_rejection_reasons(article, [primary]), [])

    def specs(self):
        common = {'name': 'Example', 'maxItems': 10, 'sector': 'AI / AGI',
                  'region': '美国', 'sourceLevel': '媒体报道'}
        return [dict(common, id='native', url='https://example.com/rss', keywords=['AI']),
                dict(common, id='search', url='https://www.bing.com/search', allowedHosts=['example.com'], keywords=['battery']),
                dict(common, id='professional', url='https://www.bing.com/search', adapter='professional_media',
                     allowedHosts=['example.com'], keywords=['battery'])]

    def test_shared_capture_keeps_rss_policies_separate(self):
        def item(title, path):
            return f'<item><title>{title}</title><link>https://example.com/{path}</link><pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate></item>'
        body = '<rss><channel>' + item('AI launch', 'ai') + item('battery news', 'battery') + '</channel></rss>'
        calls = []
        def fetch(url):
            calls.append(url)
            return body
        ledger = audit.CandidateLedger('test')
        receipt, rows, statuses, extras, skipped = shadow.capture(self.specs(), ['native'], [], ledger, fetch)
        self.assertEqual(calls, ['https://example.com/rss'])
        self.assertEqual({row['sourceId'] for row in rows}, {'native', 'search'})
        self.assertEqual(len(extras), 1)
        self.assertEqual(skipped, ['professional'])
        self.assertEqual({row['id'] for row in statuses}, {'native', 'search'})
        self.assertEqual(receipt['checkedSearchSources'], 2)
        self.assertFalse(receipt['publicationAuthorized'])
        self.assertTrue(ledger.raw_candidates)
        self.assertEqual({row['nativeSourceId'] for row in ledger.raw_candidates}, {'native'})

    def test_multiple_native_matches_rejected_before_network(self):
        specs = self.specs()
        specs.append(dict(specs[0], id='native2', url='https://example.com/second-rss'))
        with self.assertRaisesRegex(ValueError, 'ambiguous multi-native RSS policy'):
            shadow.capture(specs, ['native', 'native2'], [], audit.CandidateLedger('test'),
                           lambda _: self.fail('network request before ambiguity check'))

    def test_invalid_candidate_cap_fails_closed(self):
        specs = self.specs()
        specs[0]['maxItems'] = 0
        body = '<rss><channel/></rss>'
        with self.assertRaisesRegex(ValueError, 'candidate cap exceeded'):
            shadow.capture(specs, ['native'], [], audit.CandidateLedger('test'), lambda _: body)

    def test_extra_outcome_requires_ledger_coverage(self):
        row = {'id': 'a', 'sourceId': 'search', 'source': {'url': 'https://example.com/a'}}
        key = audit.identity(row)
        with self.assertRaises(ValueError):
            shadow.extra_outcomes([row], {key}, {'candidates': []}, {'articles': []})
        stored = {'candidates': [{'articleId': key[0], 'sourceId': key[1], 'urlSha256': key[2],
                                 'origin': 'crawl-accepted', 'snapshotOutcome': 'deduplicated'}]}
        outcome = shadow.extra_outcomes([row], {key}, stored, {'articles': []})
        self.assertEqual(outcome[0]['outcome'], 'deduplicated-representative-retained')
        self.assertNotIn('https://', str(outcome))

    def test_baseline_url_not_counted_as_extra(self):
        body = '<rss><channel><item><title>battery news</title><link>https://example.com/battery</link><pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        _, _, _, extras, _ = shadow.capture(self.specs(), ['native'], [{'source': {'url': 'https://example.com/battery'}}],
                                            audit.CandidateLedger('test'), lambda _: body)
        self.assertEqual(extras, set())
