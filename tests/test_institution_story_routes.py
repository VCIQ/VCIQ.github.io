import unittest
from datetime import date
from unittest.mock import patch

from tools import audit_institution_story_routes as routes


AS_OF = date(2026, 12, 3)
LS_URL = 'https://www.lsvp.com/stories/example.md'
KP_URL = 'https://www.kleinerperkins.com/perspectives/example/'


def index_line(title='Investment update', url=LS_URL, published='2026-11-19'):
    return f'- [{title}]({url}) — {published}'


def markdown_detail(title='Investment update', published='2026-11-19'):
    return ('← [All stories](https://www.lsvp.com/stories.md)\n\n# ' + title +
            '\n\n- **Published:** ' + published + '\n\n---\n\n' +
            'We describe the investment and its strategic background in this article. ' * 4)


class StoryRoutesTests(unittest.TestCase):
    def test_index_rejects_future_foreign_conflicting_and_invalid_rows(self):
        body = '\n'.join([index_line(), index_line(),
                          index_line('Conflict', LS_URL.replace('example', 'conflict')),
                          index_line('Other', LS_URL.replace('example', 'conflict')),
                          index_line(url='https://www.lsvp.com.evil.test/stories/example.md'),
                          index_line(url=LS_URL.replace('example', 'future'), published='2027-01-01'),
                          index_line(url=LS_URL.replace('example', 'invalid'), published='2026-02-30')])
        rows, counts = routes.lightspeed_index(body, AS_OF)
        self.assertEqual([row['url'] for row in rows], [LS_URL])
        self.assertEqual(counts['duplicateRow'], 2)
        self.assertEqual(counts['conflictingUrls'], 1)
        self.assertEqual(counts['outOfScope'], 1)
        self.assertEqual(counts['invalidOrFutureDate'], 2)

    def test_markdown_detail_requires_matching_explicit_metadata(self):
        row = {'url': LS_URL, 'title': 'Investment update', 'date': '2026-11-19'}
        value, reason = routes.lightspeed_detail(row, markdown_detail(), AS_OF)
        self.assertIsNone(reason)
        self.assertEqual(value[:2], ('Investment update', '2026-11-19'))
        self.assertEqual(routes.lightspeed_detail(row, markdown_detail(published='2026-11-18'), AS_OF)[1],
                         'index-detail-date-mismatch')
        self.assertEqual(routes.lightspeed_detail(row, markdown_detail(title='Other title'), AS_OF)[1],
                         'index-detail-title-mismatch')

    def test_markdown_does_not_use_body_date(self):
        row = {'url': LS_URL, 'title': 'Investment update', 'date': '2026-11-19'}
        body = markdown_detail().replace('- **Published:** 2026-11-19', 'Updated 2026-11-19')
        self.assertEqual(routes.lightspeed_detail(row, body, AS_OF)[1], 'missing-or-ambiguous-title-date')

    def test_html_canonical_and_publication_metadata(self):
        body = ('<meta property="og:url" content="' + KP_URL + '">'
                '<link rel="canonical" href="' + KP_URL + '">'
                '<meta property="og:type" content="article">'
                '<meta property="og:title" content="Investment update">'
                '<meta property="article:published_time" content="2026-11-17T18:24:20+00:00">')
        with patch.object(routes, 'article_body_summary', return_value='Investment news. ' * 10):
            value, reason = routes.kleiner_detail({'url': KP_URL}, body, AS_OF)
            self.assertIsNone(reason)
            self.assertEqual(value[:2], ('Investment update', '2026-11-17'))
            self.assertEqual(routes.kleiner_detail({'url': KP_URL.replace('example', 'other')}, body, AS_OF)[1],
                             'canonical-url-mismatch')
            self.assertEqual(routes.kleiner_detail({'url': KP_URL}, body.replace('2026-11-17', '2027-01-01'), AS_OF)[1],
                             'invalid-or-future-date')
            conflicting = body + '<meta property="article:published_time" content="2026-11-18T18:24:20Z">'
            self.assertEqual(routes.kleiner_detail({'url': KP_URL}, conflicting, AS_OF)[1],
                             'missing-or-ambiguous-title-date')

    def test_html_rejects_missing_ambiguous_or_contradictory_canonical(self):
        body = (f'<meta property="og:url" content="{KP_URL}">'
                '<meta property="og:type" content="article">'
                '<meta property="og:title" content="Investment update">'
                '<meta property="article:published_time" content="2026-11-17T18:24:20Z">')
        with patch.object(routes, 'article_body_summary', return_value='Investment news. ' * 10):
            for links in ['', '<link rel="canonical" href="https://other.example/story">',
                          f'<link rel="canonical" href="{KP_URL}"><link rel="canonical" href="{KP_URL}other/">']:
                with self.subTest(links=links):
                    self.assertEqual(routes.kleiner_detail({'url': KP_URL}, body + links, AS_OF)[1],
                                     'missing-or-invalid-canonical-link')
            contradictory = '<link rel="canonical" href="' + KP_URL.replace('example', 'other') + '">'
            self.assertEqual(routes.kleiner_detail({'url': KP_URL}, body + contradictory, AS_OF)[1],
                             'canonical-url-mismatch')

    def test_observe_fetches_only_selected_same_host_details(self):
        calls = []
        def fetch(url):
            calls.append(url)
            if url == routes.ROUTES['lightspeed'][1]:
                return '\n'.join([index_line(), index_line(url=LS_URL.replace('example', 'older'), published='2026-10-01'),
                                  index_line(url='https://elsewhere.example/stories/other.md')])
            return markdown_detail()
        result = routes.observe('lightspeed', {'id': routes.ROUTES['lightspeed'][0], 'keywords': ['investment']},
                                1, AS_OF, fetch=fetch)
        self.assertEqual(calls, [routes.ROUTES['lightspeed'][1], LS_URL])
        self.assertEqual(result['metadataVerified'], 1)
        self.assertEqual(result['policyMatches'], 1)
        self.assertEqual(result['notAttemptedByLimit'], 1)
        self.assertFalse(result['details'][0]['canonicalHtmlVerified'])
        self.assertNotIn(LS_URL, str(result))

    def test_failed_detail_and_soft_budget_are_not_complete(self):
        spec = {'id': routes.ROUTES['lightspeed'][0]}
        def fetch(url):
            if url == routes.ROUTES['lightspeed'][1]:
                return index_line()
            raise TimeoutError('sensitive url')
        report = routes.observe('lightspeed', spec, 1, AS_OF, fetch=fetch)
        self.assertFalse(report['captureComplete'])
        self.assertEqual(report['details'][0]['failureCategory'], 'timeout')
        self.assertNotIn('sensitive url', str(report))
        times = iter([0, 31, 31])
        report = routes.observe('lightspeed', spec, 1, AS_OF, fetch=fetch, clock=lambda: next(times))
        self.assertFalse(report['captureComplete'])
        self.assertEqual(report['notAttemptedByTime'], 1)

    def test_route_scope_rejects_wrappers_and_non_story_paths(self):
        for url in ['http://www.lsvp.com/stories/example.md',
                    'https://www.lsvp.com/stories/example.md?key=1',
                    'https://user@www.lsvp.com/stories/example.md',
                    'https://www.lsvp.com/team/example.md']:
            self.assertFalse(routes.valid_story_url('lightspeed', url))

    def test_policy_preserves_title_only_and_required_terms(self):
        self.assertEqual(routes.policy_match({'keywords': ['investment'], 'strictTitleKeywords': True},
                                              'News', 'Investment news'), 'keyword-mismatch')
        self.assertEqual(routes.policy_match({'keywords': ['investment'], 'requiredKeywords': ['robotics']},
                                              'Investment news', 'AI news'), 'required-keyword-mismatch')
