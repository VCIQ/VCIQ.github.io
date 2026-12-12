"""Focused snapshot-export checks with synthetic evidence only."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.social.contracts import ContractError
from tools.social.rss_review_snapshot import build_snapshot, canonical, _pages, _url

RUN = '11111111-1111-4111-8111-111111111111'
TIME = '2026-12-06T08:00:00+00:00'


def fixtures():
    first = {'signalId': 'wechat:article:' + '1' * 64, 'contentHash': '2' * 64,
             'title': '合成技术材料', 'canonicalUrl': 'https://mp.weixin.qq.com/s?__biz=TEST&mid=1&idx=1',
             'publishedAt': TIME, 'platform': 'wechat', 'trackRefs': ['wechat-rss-subscriptions'],
             'author': {'displayName': '合成来源'}, 'runId': RUN, 'accessStatus': 'unverified'}
    def row(lead):
        return {'active': True, 'snapshot': {'observation': copy.deepcopy(first), 'entityConfirmed': False, 'factVerified': False},
                'item': {'leadType': lead, 'status': 'pending', 'subject': {'companyId': None},
                         'evidence': [{k: first[k] for k in ('signalId', 'contentHash', 'canonicalUrl', 'publishedAt')}]}}
    main = {'ok': True, 'publish': False, 'total': 2, 'queueVersion': 'a' * 64, 'items': [row('product'), row('technology')]}
    topic = {**first, 'signalId': 'wechat:article:' + '3' * 64, 'contentHash': '4' * 64,
             'canonicalUrl': 'https://mp.weixin.qq.com/s?__biz=TEST&mid=2&idx=1',
             'kind': 'rss_topic_review_item', 'companyId': None, 'status': 'pending-attribution',
             'sourceName': '另一个合成来源', 'selectedSourceRunId': RUN, 'category': 'recent-topic',
             'originalVerified': False, 'factVerified': False, 'entityConfirmed': False, 'publish': False}
    topics = {'ok': True, 'publish': False, 'total': 1, 'topicVersion': 'b' * 64, 'items': [topic]}
    excerpt = '仅用于测试的模型🤖摘录，不能当作真实新闻。'
    body = {'kind': 'rss_body_auxiliary_item', 'status': 'auxiliary-only', 'contentOrigin': 'rss-aggregator',
            'linkageScope': 'article-identity', 'companyId': None, 'signalId': topic['signalId'],
            'contentHash': topic['contentHash'], 'canonicalUrl': topic['canonicalUrl'], 'sourceRunId': RUN,
            'originalVerified': False, 'factVerified': False, 'entityConfirmed': False, 'publish': False,
            'fullBodyRetained': False, 'fullBodyReplayable': False, 'excerpt': excerpt,
            'excerptSha256': hashlib.sha256(excerpt.encode()).hexdigest(), 'bodyObservedAt': TIME,
            'receiptId': 'rss-body-receipt:' + '5' * 64, 'sourceId': 'synthetic-source'}
    bodies = {'ok': True, 'publish': False, 'total': 1, 'bodyVersion': 'c' * 64, 'items': [body]}
    return main, topics, bodies


class RssReviewSnapshotTests(unittest.TestCase):
    def test_deduplicates_review_angles_keeps_all_topics_and_excerpt(self):
        views = fixtures(); old = copy.deepcopy(views)
        result = build_snapshot(*views, generated_at=TIME)
        self.assertEqual(result['payload']['counts'], {'mainQueueItems': 2, 'rssReviewItems': 2, 'rssReviewArticles': 1, 'topicArticles': 1, 'rssArticles': 2, 'excerpts': 1})
        self.assertEqual(views, old)
        self.assertEqual(result['payloadSha256'], hashlib.sha256(canonical(result['payload'])).hexdigest())
        self.assertEqual(result['payload']['articles'][1]['excerpt']['text'], views[2]['items'][0]['excerpt'])

    def test_omits_arbitrary_private_fields_and_uses_frozen_title(self):
        views = fixtures()
        views[0]['items'][0]['snapshot']['privatePath'] = '/private/should-not-export'
        views[2]['items'][0]['rawBody'] = 'private-body-should-not-export'
        value = canonical(build_snapshot(*views, generated_at=TIME)).decode()
        self.assertNotIn('should-not-export', value)
        self.assertNotIn('privatePath', value)

    def test_other_platform_rows_not_exported_or_miscounted(self):
        views = fixtures()
        other = copy.deepcopy(views[0]['items'][0]); other['snapshot']['observation']['platform'] = 'wb'
        views[0]['items'].append(other); views[0]['total'] = 3
        counts = build_snapshot(*views, generated_at=TIME)['payload']['counts']
        self.assertEqual(counts['mainQueueItems'], 3); self.assertEqual(counts['rssArticles'], 2)

    def test_conflicting_review_states_or_duplicate_angles_rejected(self):
        for field, value in [('status', 'accepted'), ('leadType', 'product')]:
            with self.subTest(field=field):
                views = fixtures(); views[0]['items'][1]['item'][field] = value
                with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)

    def test_company_assignment_or_verified_claim_rejected(self):
        views = fixtures(); views[0]['items'][0]['item']['subject']['companyId'] = 'company'
        with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)
        views = fixtures(); views[1]['items'][0]['factVerified'] = True
        with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)

    def test_orphan_duplicate_and_tampered_excerpt_rejected(self):
        for change in ['orphan', 'duplicate', 'digest', 'run']:
            with self.subTest(change=change):
                views = fixtures(); body = views[2]['items'][0]
                if change == 'orphan': body['contentHash'] = '9' * 64
                if change == 'duplicate': views[2]['items'].append(copy.deepcopy(body)); views[2]['total'] = 2
                if change == 'digest': body['excerpt'] += '改'
                if change == 'run': body['sourceRunId'] = '22222222-2222-4222-8222-222222222222'
                with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)

    def test_full_body_or_long_excerpt_never_exported(self):
        for key, value in [('fullBodyRetained', True), ('excerpt', '字' * 241)]:
            views = fixtures(); views[2]['items'][0][key] = value
            with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)

    def test_unsafe_or_duplicate_query_urls_rejected(self):
        for url in ['http://mp.weixin.qq.com/s/a', 'https://name@mp.weixin.qq.com/s/a',
                    'https://mp.weixin.qq.com:443/s/a', 'https://mp.weixin.qq.com/s/a#part',
                    'https://mp.weixin.qq.com/s?mid=1&mid=2', 'https://mp.weixin.qq.com/s?token=x',
                    'https://mp.weixin.qq.com/s?%6did=1', 'https://127.0.0.1/s/a']:
            with self.subTest(url=url), self.assertRaises(ContractError): _url(url)

    def test_website_canonical_url_parity(self):
        base = 'https://mp.weixin.qq.com'
        for path in ['/s/Ab_c-123', '/s?__biz=MzA%2B%2F%3D&mid=100&idx=1', '/s?__biz=a%7E*&mid=1&idx=1']:
            with self.subTest(path=path): self.assertEqual(_url(base + path), base + path)
        for path in ['/s', '/s?', '/s/abc?', '/s/abc#', '/s/abc?mid=1', '/s?__biz=a&mid=1', '/s?mid=1&__biz=a&idx=1', '/s?__biz=a&mid=word&idx=1', '/s?__biz=a&mid=1&idx=1#', '/s?__biz=a%2b&mid=1&idx=1', '/s?__biz=a~&mid=1&idx=1', '/s?__biz=%FF&mid=1&idx=1']:
            with self.subTest(path=path), self.assertRaises(ContractError): _url(base + path)

    def test_same_signal_conflicting_revision_and_hidden_control_fail(self):
        views = fixtures(); views[1]['items'][0]['signalId'] = views[0]['items'][0]['snapshot']['observation']['signalId']
        with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)
        views = fixtures(); views[1]['items'][0]['title'] += '\u0085'
        with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)

    def test_date_precision_not_invented_or_invalid_calendar_allowed(self):
        views = fixtures(); views[1]['items'][0]['publishedAt'] = None
        result = build_snapshot(*views, generated_at=TIME)
        self.assertIsNone(result['payload']['articles'][1]['publishedAt'])
        views[1]['items'][0]['publishedAt'] = '2026-02-30T08:00:00Z'
        with self.assertRaises(ContractError): build_snapshot(*views, generated_at=TIME)

    def test_paging_detects_version_change_and_no_progress(self):
        def page(offset, limit):
            return {'ok': True, 'total': 101, 'items': [None] * (100 if offset == 0 else 1),
                    'queueVersion': ('a' if offset == 0 else 'b') * 64,
                    'nextOffset': 100 if offset == 0 else None, 'publish': False}
        with self.assertRaises(ContractError): _pages(page, 'queueVersion')
        with self.assertRaises(ContractError): _pages(lambda **_: {'ok': True, 'total': 1, 'items': [], 'queueVersion': 'a'*64, 'nextOffset': 0}, 'queueVersion')

    def test_export_route_keeps_same_origin_and_readonly_checks(self):
        from tools.social.review_web import response
        value = build_snapshot(*fixtures(), generated_at=TIME)
        with patch('tools.social.rss_review_snapshot.export_snapshot', return_value=value) as exporter:
            kwargs = {'root': Path('/private'), 'roots': (), 'port': 8767}
            good = response('GET', '/api/rss-review-export', {'Host': '127.0.0.1:8767'}, **kwargs)
            self.assertEqual(good[0], 200); self.assertEqual(json.loads(good[2]), value)
            self.assertEqual(response('POST', '/api/rss-review-export', {'Host': '127.0.0.1:8767'}, **kwargs)[0], 405)
            self.assertEqual(response('GET', '/api/rss-review-export', {'Host': '127.0.0.1:8767', 'Origin': 'https://outside.invalid'}, **kwargs)[0], 403)
            self.assertEqual(response('GET', '/api/rss-review-export?path=x', {'Host': '127.0.0.1:8767'}, **kwargs)[0], 404)
            self.assertEqual(exporter.call_count, 1)


if __name__ == '__main__': unittest.main()
