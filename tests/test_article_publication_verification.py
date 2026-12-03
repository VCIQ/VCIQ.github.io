import hashlib
import json
import unittest

from tools import verify_article_publication as verify


COMMIT = 'a' * 40
STAMP = '2026-12-03T10:41:55+00:00'
URL_A = 'https://publisher.example/stories/a'
URL_B = 'https://publisher.example/stories/b'


def encoded(value):
    return json.dumps(value, sort_keys=True).encode()


def fixture():
    provenance = {
        'schemaVersion': 1, 'repository': 'VCIQ/VCIQ.github.io',
        'jobId': 'pages-deploy', 'sourceRef': 'refs/heads/main',
        'sourceSha': COMMIT, 'runId': 'gha:47094789552:1:pages-deploy',
        'generatedAt': STAMP, 'qualityGate': 'passed',
        'failurePolicy': 'retain-last-good',
    }
    payload = {'articleCount': 2, 'generatedAt': STAMP,
        'articles': [
            {'id': 'a', 'title': 'Unpublished fixture title A', 'source': {'url': URL_A}},
            {'id': 'b', 'title': 'Unpublished fixture title B', 'source': {'url': URL_B}},
        ], 'refreshAudit': {'lastNewsCrawlAt': STAMP, 'pipelineCompleted': True}}
    return provenance, payload


class PublicationVerificationTests(unittest.TestCase):
    def run_fixture(self, *, payload=None, before=None, after=None, html=None,
                    expected_digest=None, projection=None):
        default_provenance, default_payload = fixture()
        payload = default_payload if payload is None else payload
        before = default_provenance if before is None else before
        after = before if after is None else after
        raw = encoded(payload)
        html = (f'<p>滚动情报库 <strong>5</strong></p>'
                f'<a href="{URL_A}?utm_source=test">Read</a>'
                f'<a href="{URL_B}#section">Read</a>') if html is None else html
        calls = []
        provenance_calls = 0
        def fetch(url):
            nonlocal provenance_calls
            calls.append(url)
            if url == verify.PROVENANCE:
                provenance_calls += 1
                return encoded(before if provenance_calls == 1 else after)
            if url == verify.SNAPSHOT:
                return raw
            if url == verify.HOMEPAGE:
                return html.encode()
            if url == verify.PROJECTION:
                if isinstance(projection, Exception):
                    raise projection
                return encoded(projection if projection is not None else {
                    'schemaVersion': 1, 'source': 'google-alerts-rss',
                    'generatedAt': STAMP, 'items': [{}, {}, {}]})
            self.fail('unexpected public endpoint')
        result = verify.verify_publication(COMMIT,
            expected_digest or hashlib.sha256(raw).hexdigest(), 2, fetch=fetch)
        self.assertEqual(calls[0], verify.PROVENANCE)
        self.assertEqual(calls[-1], verify.PROVENANCE)
        return result

    def test_exact_snapshot_links_and_projection_display_gap_pass(self):
        result = self.run_fixture()
        self.assertTrue(result['passed'], result)
        self.assertTrue(result['canonicalSnapshotVerified'])
        self.assertTrue(result['stableDeploymentVerified'])
        self.assertEqual(result['homepage']['matchingSnapshotArticleLinks'], 2)
        self.assertEqual(result['homepage']['displayedCombinedArticleCount'], 5)
        self.assertFalse(result['homepage']['displayedCountComparedToCanonicalCount'])
        self.assertEqual(result['projection']['itemCount'], 3)
        self.assertFalse(result['browserInteractionTested'])
        self.assertFalse(result['rollingRetentionEnabledVerified'])
        self.assertFalse(result['publicationAuthorized'])
        serialized = json.dumps(result)
        self.assertNotIn(URL_A, serialized)
        self.assertNotIn('Unpublished fixture title', serialized)

    def test_deployment_run_changes_during_capture(self):
        before, _ = fixture()
        after = {**before, 'runId': 'gha:47094789553:1:pages-deploy'}
        result = self.run_fixture(before=before, after=after)
        self.assertFalse(result['passed'])
        self.assertFalse(result['stableDeploymentVerified'])
        self.assertIn('deployment-provenance-changed-during-capture', result['errors'])

    def test_provenance_content_drift_with_same_identity_is_rejected(self):
        before, _ = fixture()
        result = self.run_fixture(before=before, after={**before, 'extra': 1})
        self.assertFalse(result['passed'])
        self.assertIn('deployment-provenance-changed-during-capture', result['errors'])

    def test_wrong_commit_is_not_a_success_even_with_matching_bytes(self):
        before, _ = fixture()
        result = self.run_fixture(before={**before, 'sourceSha': 'b' * 40})
        self.assertFalse(result['passed'])
        self.assertIn('provenance-before:unexpected-deployed-commit', result['errors'])

    def test_same_article_count_does_not_hide_byte_changes(self):
        _, payload = fixture()
        expected_digest = hashlib.sha256(encoded(payload)).hexdigest()
        payload['articles'][0]['title'] = 'Changed text, unchanged count'
        result = self.run_fixture(payload=payload, expected_digest=expected_digest)
        self.assertFalse(result['passed'])
        self.assertFalse(result['canonicalSnapshotVerified'])
        self.assertIn('snapshot:snapshot-byte-hash-mismatch', result['errors'])

    def test_duplicate_id_is_rejected_even_when_expected_bytes_match(self):
        _, payload = fixture()
        payload['articles'][1]['id'] = payload['articles'][0]['id']
        result = self.run_fixture(payload=payload)
        self.assertFalse(result['passed'])
        self.assertIn('snapshot:duplicate-article-ids', result['errors'])

    def test_duplicate_canonical_url_is_rejected(self):
        _, payload = fixture()
        payload['articles'][1]['source']['url'] = URL_A + '?utm_campaign=duplicate#part'
        result = self.run_fixture(payload=payload)
        self.assertFalse(result['passed'])
        self.assertIn('snapshot:duplicate-canonical-urls', result['errors'])

    def test_empty_source_url_does_not_fall_back_to_article_id(self):
        _, payload = fixture()
        payload['articles'][0]['source']['url'] = ''
        result = self.run_fixture(payload=payload)
        self.assertFalse(result['passed'])
        self.assertIn('snapshot:empty-or-invalid-article-url', result['errors'])

    def test_empty_id_and_count_mismatch_are_rejected(self):
        for field in ('id', 'articleCount'):
            _, payload = fixture()
            if field == 'id':
                payload['articles'][0]['id'] = ' '
                code = 'empty-or-invalid-article-id'
            else:
                payload['articleCount'] = 3
                code = 'article-count-mismatch'
            with self.subTest(field=field):
                result = self.run_fixture(payload=payload)
                self.assertFalse(result['passed'])
                self.assertIn('snapshot:' + code, result['errors'])

    def test_json_script_links_are_not_counted_as_rendered_anchors(self):
        result = self.run_fixture(html=f'<script>const data="{URL_A}";</script><p>No rendered articles</p>')
        self.assertFalse(result['passed'])
        self.assertEqual(result['homepage']['matchingSnapshotArticleLinks'], 0)
        self.assertIn('homepage:no-matching-static-article-links', result['errors'])

    def test_optional_projection_failure_does_not_fail_canonical_snapshot(self):
        result = self.run_fixture(projection=RuntimeError('sensitive diagnostic text'))
        self.assertTrue(result['passed'], result)
        self.assertEqual(result['projection']['status'], 'unavailable-or-invalid')
        self.assertNotIn('sensitive diagnostic text', json.dumps(result))

    def test_invalid_expectations_fail_before_any_fetch(self):
        def never_fetch(url):
            self.fail('invalid expectations must not issue network requests')
        for commit, digest, count in [('main', 'a' * 64, 2), (COMMIT, 'x' * 64, 2),
                                     (COMMIT, 'a' * 64, 0), (COMMIT, 'a' * 64, True)]:
            with self.subTest(commit=commit, digest=digest, count=count):
                with self.assertRaises(verify.VerificationError):
                    verify.verify_publication(commit, digest, count, fetch=never_fetch)

    def test_oversized_or_non_byte_documents_fail_without_sensitive_details(self):
        for data in (b'a' * (verify.MAX_BYTES + 1), 'not bytes'):
            with self.subTest(data_type=type(data).__name__):
                result = verify.verify_publication(COMMIT, 'a' * 64, 2,
                                                   fetch=lambda url: data, include_projection=False)
                self.assertFalse(result['passed'])
                self.assertFalse(result['canonicalSnapshotVerified'])


if __name__ == '__main__':
    unittest.main()
