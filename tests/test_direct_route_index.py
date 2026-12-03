import unittest

from tools import audit_direct_route_index as probe


class DirectRouteIndexTests(unittest.TestCase):
    def specs(self):
        return [
            {'id': 'team', 'name': 'Example', 'adapter': 'generic_web',
             'url': 'https://example.com/people', 'keywords': ['AI']},
            {'id': 'search', 'url': 'https://www.bing.com/search', 'allowedHosts': ['example.com']},
            {'id': 'other', 'url': 'https://www.bing.com/search', 'allowedHosts': ['other.example']},
        ]

    def test_only_configured_index_is_fetched(self):
        calls = []
        def fetch(url):
            calls.append(url)
            return '<html><a href="/news/2026/12/ai">AI technology news</a><a href="https://other.example/news">AI news</a></html>'
        result = probe.run(self.specs(), ['team'], fetch)
        self.assertEqual(calls, ['https://example.com/people'])
        row = result['results'][0]
        self.assertEqual(row['entryPathHint'], 'team-or-profile-path')
        self.assertEqual(row['status'], 'checked')
        self.assertEqual(row['rawHtmlLinks'], 2)
        self.assertEqual(row['articleDetailsFetched'], 0)
        self.assertEqual(row['sameHostSelectedLinks'], 1)
        self.assertFalse(result['publicationAuthorized'])
        self.assertNotIn('https://', str(result))

    def test_reuse_is_only_host_overlap(self):
        result = probe.reuse_candidates(self.specs())
        self.assertEqual(result, [{'searchSourceId': 'search', 'directSourceIds': ['team'],
                                   'policyEquivalenceVerified': False}])

    def test_error_is_not_successful_empty_index(self):
        def fetch(_):
            raise TimeoutError('private details')
        result = probe.run(self.specs(), ['team'], fetch)['results'][0]
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['failureCategory'], 'timeout')
        self.assertEqual(result['failureStage'], 'fetch-index')
        self.assertNotIn('rawHtmlLinks', result)
        self.assertNotIn('private details', str(result))

    def test_exact_redirect_guard_has_specific_sanitized_category(self):
        def fetch(_):
            raise ValueError('unexpected evidence-document redirect')
        result = probe.run(self.specs(), ['team'], fetch)['results'][0]
        self.assertEqual(result['failureCategory'], 'redirect-outside-exact-document')
        self.assertEqual(result['failureStage'], 'fetch-index')
        self.assertNotIn('rawHtmlLinks', result)

    def test_refuse_unconfigured_or_duplicate_selection(self):
        for ids in (['search'], ['team', 'team'], []):
            with self.assertRaises(ValueError):
                probe.run(self.specs(), ids, lambda _: self.fail('unexpected fetch'))

    def test_validate_effective_endpoint_not_only_declared_url(self):
        specs = self.specs()
        specs[0]['sourceUrl'] = 'https://user@example.com/people'
        self.assertEqual(probe.direct_routes(specs), {})
