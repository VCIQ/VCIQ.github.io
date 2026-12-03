import unittest

from tools import audit_native_route_inventory as audit


class NativeRouteInventoryTests(unittest.TestCase):
    def test_match_preserves_distinct_source_policies(self):
        rows = [
            {'id': 'direct', 'adapter': 'rss', 'url': 'https://news.example.com/feed'},
            {'id': 'search-a', 'url': 'https://www.bing.com/search', 'allowedHosts': ['example.com']},
            {'id': 'search-b', 'url': 'https://news.google.com/rss/search', 'allowedHosts': ['news.example.com']},
            {'id': 'search-c', 'url': 'https://www.bing.com/search', 'allowedHosts': ['other.example.com']},
        ]
        result = audit.inventory(rows)
        self.assertEqual(result['matchedSearchSourceCount'], 2)
        self.assertEqual(result['unmatchedSearchSourceIds'], ['search-c'])
        self.assertEqual([r['candidateNativeSourceIds'] for r in result['matches']], [['direct'], ['direct']])
        self.assertTrue(all(not r['policyEquivalenceVerified'] for r in result['matches']))
        self.assertFalse(result['automaticPolicyMergeAuthorized'])
        self.assertFalse(result['publicationAuthorized'])

    def test_disallow_malformed_insecure_and_disabled_native_routes(self):
        urls = ['http://example.com/rss', 'https://u@example.com/rss',
                'https://example.com:444/rss', 'https://example.com:invalid/rss']
        rows = [{'id': str(i), 'url': url} for i, url in enumerate(urls)]
        rows += [{'id': 'disabled', 'url': 'https://example.com/rss', 'enabled': False},
                 {'id': 'html', 'url': 'https://example.com/', 'adapter': 'generic_web'},
                 {'id': 'search', 'url': 'https://www.bing.com/search'}]
        self.assertEqual(audit.inventory(rows)['nativeRoutes'], [])

    def test_domain_boundary_is_required(self):
        self.assertFalse(audit.host_matches('example.com.evil.test', ['example.com']))
        self.assertFalse(audit.host_matches('notexample.com', ['example.com']))
        self.assertTrue(audit.host_matches('news.example.com', ['example.com']))
