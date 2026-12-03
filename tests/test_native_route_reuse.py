import copy
import unittest

from tools import audit_native_route_reuse as reuse


class NativeRouteReuseTests(unittest.TestCase):
    def specs(self):
        common = {'name': 'Example', 'maxItems': 10, 'sector': 'AI / AGI',
                  'region': '美国', 'sourceLevel': '媒体报道'}
        return [dict(common, id='native', url='https://example.com/rss', keywords=['AI']),
                dict(common, id='same', url='https://www.bing.com/search', allowedHosts=['example.com'], keywords=['AI']),
                dict(common, id='extra', url='https://www.bing.com/search', allowedHosts=['example.com'], keywords=['battery']),
                dict(common, id='none', url='https://www.bing.com/search', allowedHosts=['example.com'], keywords=['unmatched'])]

    def test_same_document_replay_without_policy_mutation(self):
        specs = self.specs()
        original = copy.deepcopy(specs)
        def item(title, url):
            return f'<item><title>{title}</title><link>{url}</link><pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate></item>'
        body = '<rss><channel>' + item('AI launch', 'https://example.com/ai') + item('battery news', 'https://example.com/battery') + item('battery news', 'https://other.example/battery') + '</channel></rss>'
        calls = []
        def fetch(url):
            calls.append(url)
            return body
        report = reuse.compare(specs, ['native'], set(), fetch)
        receipts = {r['searchSourceId']: r for r in report['nativeReports'][0]['policies']}
        self.assertEqual(calls, ['https://example.com/rss'])
        self.assertEqual(specs, original)
        self.assertEqual(receipts['same']['sampleOutcome'], 'covered-in-this-sample')
        self.assertEqual(receipts['extra']['outsideNativeAndBaseline'], 1)
        self.assertEqual(receipts['none']['sampleOutcome'], 'no-eligible-url')
        self.assertEqual(report['positiveSearchSources'], 2)
        self.assertEqual(report['distinctExtraUrlsOutsideNativeAndBaseline'], 1)
        self.assertFalse(report['publicationAuthorized'])
        self.assertNotIn('https://', str(report))

    def test_fetch_failure_does_not_credit_any_policy(self):
        def fetch(_):
            raise TimeoutError('private')
        report = reuse.compare(self.specs(), ['native'], set(), fetch)
        self.assertEqual(report['checkedSearchSources'], 0)
        self.assertEqual(report['uncheckedSearchSources'], 3)
        self.assertEqual(report['nativeReports'][0]['status'], 'error')
        self.assertNotIn('private', str(report))

    def test_reject_unregistered_native_id_before_fetch(self):
        with self.assertRaises(ValueError):
            reuse.compare(self.specs(), ['same'], set(), lambda _: self.fail())

    def test_xml_error_is_not_an_http_status(self):
        report = reuse.compare(self.specs(), ['native'], set(), lambda _: '<rss><invalid&>')
        failed = report['nativeReports'][0]
        self.assertEqual(failed['errorType'], 'ParseError')
        self.assertIsNone(failed['httpStatus'])
        self.assertIsInstance(failed['xmlParseCode'], int)
        self.assertEqual(len(failed['bodySha256']), 64)
