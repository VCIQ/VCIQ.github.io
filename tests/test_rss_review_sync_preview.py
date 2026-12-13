import copy
import hashlib
import unittest

from tools.social.contracts import ContractError
from tools.social.rss_review_snapshot import build_snapshot, canonical
from tools.social.rss_review_sync_preview import sync_preview
from tests.test_rss_review_snapshot import fixtures, TIME


def seal(envelope):
    envelope['payloadSha256'] = hashlib.sha256(canonical(envelope['payload'])).hexdigest()
    return envelope


class SyncPreviewTests(unittest.TestCase):
    def test_export_clock_and_article_order_are_not_new_material(self):
        first = build_snapshot(*fixtures(), generated_at=TIME)
        second = copy.deepcopy(first)
        second['payload']['generatedAt'] = '2026-12-06T08:00:00.000001Z'
        second['payload']['articles'].reverse()
        seal(second)
        a, b = sync_preview(first), sync_preview(second)
        self.assertNotEqual(a['payloadSha256'], b['payloadSha256'])
        self.assertEqual(a['contentSha256'], b['contentSha256'])
        self.assertLess(a['generatedOrder'], b['generatedOrder'])
        self.assertEqual(a['networkRequests'], 0)
        self.assertFalse(a['writesPerformed'])
        self.assertFalse(a['publish'])

    def test_material_changes_have_new_identity(self):
        first = build_snapshot(*fixtures(), generated_at=TIME)
        second = copy.deepcopy(first)
        second['payload']['articles'][0]['title'] += '更新'
        self.assertNotEqual(sync_preview(first)['contentSha256'], sync_preview(seal(second))['contentSha256'])

    def test_tampered_or_published_envelope_fails(self):
        first = build_snapshot(*fixtures(), generated_at=TIME)
        first['payload']['articles'][0]['title'] += '篡改'
        with self.assertRaises(ContractError): sync_preview(first)
        first['payload']['publish'] = True
        with self.assertRaises(ContractError): sync_preview(seal(first))


if __name__ == '__main__': unittest.main()
