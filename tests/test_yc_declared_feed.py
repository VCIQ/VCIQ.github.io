import unittest

from tools import article_candidate_ledger as audit
from tools import audit_yc_declared_feed as probe


class YCDeclaredFeedTests(unittest.TestCase):
    def specs(self):
        common = {'name': 'YC', 'adapter': 'rss', 'allowedHosts': ['ycombinator.com'],
                  'maxItems': 10, 'keywords': ['AI'], 'sector': 'AI / AGI', 'region': '全球',
                  'sourceLevel': '媒体报道'}
        return [{'id': probe.INDEX_ID, 'adapter': 'generic_web', 'sourceUrl': probe.INDEX_URL},
                *[dict(common, id=sid) for sid in probe.POLICY_IDS]]

    def test_single_declared_feed_independent_policies(self):
        calls = []
        def item(url):
            return f'<item><title>AI launch</title><link>{url}</link><pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate></item>'
        body = '<rss><channel>' + item('https://www.ycombinator.com/blog/news') + item('https://www.ycombinator.com/people/person') + '</channel></rss>'
        def fetch(url):
            calls.append(url)
            return f'<html><link rel="alternate" type="application/rss+xml" href="{probe.FEED_URL}"></html>' if url == probe.INDEX_URL else body
        ledger = audit.CandidateLedger('test')
        report, rows, statuses = probe.capture(self.specs(), [], ledger, fetch)
        self.assertEqual(calls, [probe.INDEX_URL, probe.FEED_URL])
        self.assertEqual(report['uniqueEligibleUrls'], 1)
        self.assertEqual({r['sourceId'] for r in rows}, set(probe.POLICY_IDS))
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(statuses), 2)
        self.assertEqual(report['rawEntries'], 2)

    def test_do_not_fetch_undeclared_or_changed_feed(self):
        calls = []
        def fetch(url):
            calls.append(url)
            return '<html><link rel="alternate" type="application/rss+xml" href="https://other.example/feed"></html>'
        with self.assertRaisesRegex(ValueError, 'no longer declared'):
            probe.capture(self.specs(), [], audit.CandidateLedger('test'), fetch)
        self.assertEqual(calls, [probe.INDEX_URL])

    def test_policy_drift_fails_before_network(self):
        specs = self.specs()
        specs[1]['allowedHosts'] = ['other.example']
        with self.assertRaises(ValueError):
            probe.capture(specs, [], audit.CandidateLedger('test'), lambda _: self.fail('network request'))
