import unittest
from urllib.parse import parse_qs, urlsplit

from tools import audit_search_query_recall as probe


class SearchQueryRecallTests(unittest.TestCase):
    def spec(self):
        return {'id': 'test', 'name': 'test', 'url': 'https://www.bing.com/search?format=rss&q=site%3Aexample.com+AI',
                'allowedHosts': ['example.com'], 'keywords': ['AI'], 'maxItems': 8,
                'sourceLevel': '媒体报道', 'sector': 'AI / AGI', 'region': '美国'}

    def test_link_class_does_not_credit_wrappers_or_unsafe_hosts(self):
        for url, category in [('https://example.com/a', 'publisher-host'),
                              ('https://sub.example.com/a', 'publisher-host'),
                              ('https://example.com.evil.test/a', 'other-host'),
                              ('https://www.bing.com/news/apiclick.aspx?url=example.com', 'bing-wrapper'),
                              ('https://news.google.com/rss/articles/one', 'google-news-wrapper'),
                              ('https://x@example.com/a', 'invalid-or-missing'),
                              ('https://example.com:444/a', 'invalid-or-missing')]:
            self.assertEqual(probe.link_class(url, ['example.com']), category)

    def test_query_variant_retains_scope_and_filters(self):
        spec = self.spec()
        original = dict(spec)
        variants = probe.query_variants(spec)
        self.assertEqual(parse_qs(urlsplit(variants['siteOnly']).query)['q'], ['site:example.com'])
        body = '<rss><channel><item><title>sports</title><link>https://example.com/a</link><pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        result = probe.compare(spec, lambda _: body)
        self.assertEqual(result['variants']['siteOnly']['linkClasses'], {'publisher-host': 1})
        self.assertEqual(result['variants']['siteOnly']['parserAccepted'], 0)
        self.assertTrue(result['sameRawLinks'])
        self.assertEqual(spec, original)
        self.assertFalse(result['publicationAuthorized'])

    def test_reject_config_scope_drift(self):
        spec = self.spec()
        spec['allowedHosts'] = ['other.example']
        with self.assertRaises(ValueError):
            probe.query_variants(spec)

    def test_failure_does_not_look_like_zero_recall(self):
        def fetch(_):
            raise TimeoutError('private exception text')
        report = probe.compare(self.spec(), fetch)
        self.assertEqual(report['variants']['configured']['status'], 'error')
        self.assertNotIn('acceptedDelta', report)
        self.assertNotIn('private exception text', str(report))
