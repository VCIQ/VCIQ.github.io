import copy
import hashlib
import io
import json
import unittest

from tools import private_candidate_object_archive as archive
from tests.test_private_candidate_archive_store import ledger_bytes


class ProviderError(Exception):
    def __init__(self, status, code):
        super().__init__('private-provider-message')
        self.response = {'ResponseMetadata': {'HTTPStatusCode': status}, 'Error': {'Code': code}}


class FakeS3:
    def __init__(self, events):
        self.events = events
        self.objects = {}
        self.create_error = None
        self.get_changes = {}
        self.bodies = []

    def put_object(self, **kwargs):
        self.events.append('put')
        assert kwargs['Bucket'] == 'private-test-bucket'
        assert kwargs['IfNoneMatch'] == '*'
        assert kwargs['ContentType'] == 'application/gzip'
        assert 'ACL' not in kwargs and 'ContentEncoding' not in kwargs
        key = kwargs['Key']
        if self.create_error is not None:
            raise self.create_error
        if key in self.objects:
            raise ProviderError(412, 'PreconditionFailed')
        self.objects[key] = kwargs['Body']
        return {'ResponseMetadata': {'HTTPStatusCode': 200}}

    def get_object(self, **kwargs):
        self.events.append('get')
        assert kwargs['Bucket'] == 'private-test-bucket'
        data = self.objects[kwargs['Key']]
        body = io.BytesIO(data)
        self.bodies.append(body)
        return {'Body': body, 'ContentLength': len(data),
                'ResponseMetadata': {'HTTPStatusCode': 200}, **self.get_changes}


class FakeIndex:
    def __init__(self, events):
        self.events = events
        self.rows = {}
        self.fail_create = False

    def create(self, manifest):
        self.events.append('index-create')
        if self.fail_create:
            raise RuntimeError('private-index-message')
        self.rows.setdefault(manifest['raw_sha256'], copy.deepcopy(manifest))

    def read(self, digest):
        self.events.append('index-read')
        return copy.deepcopy(self.rows[digest])


class ObjectArchiveTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.s3 = FakeS3(self.events)
        self.index = FakeIndex(self.events)
        self.store = archive.S3ArchiveStore(self.s3, 'private-test-bucket')
        self.raw = ledger_bytes()
        self.manifest, self.compressed = archive.prepare_object_archive(self.raw)

    def save(self):
        return archive.archive_object(self.raw, store=self.store, index=self.index)

    def test_exact_restore_and_legacy_codec_metadata(self):
        self.assertEqual(archive.restore_object_archive(self.manifest, self.compressed), self.raw)
        self.assertEqual(self.manifest['raw_sha256'], hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(self.manifest['compressed_sha256'], hashlib.sha256(self.compressed).hexdigest())
        self.assertNotIn('gzip_base64', self.manifest)

    def test_readback_precedes_index_and_receipt_is_not_production_acceptance(self):
        result = self.save()
        self.assertEqual(self.events, ['put', 'get', 'index-create', 'index-read'])
        self.assertTrue(result['exactBytesVerified'])
        self.assertTrue(result['indexReadbackVerified'])
        for flag in ('publicationVerified', 'productionConfigured', 'bucketLockVerified', 'independentBackupVerified'):
            self.assertFalse(result[flag])
        self.assertTrue(all(body.closed for body in self.s3.bodies))

    def test_retry_existing_object_rechecks_every_byte(self):
        first = self.save()
        second = self.save()
        self.assertEqual(first['manifest'], second['manifest'])
        self.assertEqual(second['objectOutcome'], 'already-present')
        self.assertEqual(len(self.s3.objects), 1)
        self.assertEqual(len(self.index.rows), 1)
        self.assertEqual(self.events.count('get'), 2)

    def test_locked_existing_object_can_be_verified_but_does_not_prove_bucket_policy(self):
        self.s3.objects[self.manifest['object_key']] = self.compressed
        self.s3.create_error = ProviderError(409, 'ObjectLockedByBucketPolicy')
        result = self.save()
        self.assertEqual(result['objectOutcome'], 'already-present')
        self.assertFalse(result['bucketLockVerified'])

    def test_unknown_or_ambiguous_create_failure_cannot_generate_index(self):
        for error in (ProviderError(409, 'Conflict'), ProviderError(403, 'AccessDenied'),
                      TimeoutError('private-timeout')):
            with self.subTest(kind=type(error).__name__):
                self.s3.create_error = error
                with self.assertRaises(archive.ObjectArchiveError) as raised:
                    self.save()
                self.assertNotIn('private-', str(raised.exception))
                self.assertEqual(self.index.rows, {})
        self.assertNotIn('get', self.events)

    def test_corrupt_existing_object_fails_before_index(self):
        self.s3.objects[self.manifest['object_key']] = b'x' + self.compressed[1:]
        with self.assertRaises(archive.ObjectArchiveError):
            self.save()
        self.assertEqual(self.events, ['put', 'get'])
        self.assertEqual(self.index.rows, {})

    def test_short_extra_and_encoded_readbacks_fail_closed(self):
        for mode in ('short', 'extra', 'encoding', 'boolean-size'):
            with self.subTest(mode=mode):
                self.s3.objects[self.manifest['object_key']] = self.compressed
                self.s3.get_changes = {}
                if mode == 'short': self.s3.get_changes['Body'] = io.BytesIO(self.compressed[:-1])
                if mode == 'extra': self.s3.get_changes['Body'] = io.BytesIO(self.compressed + b'x')
                if mode == 'encoding': self.s3.get_changes['ContentEncoding'] = 'gzip'
                if mode == 'boolean-size': self.s3.get_changes['ContentLength'] = True
                with self.assertRaises(archive.ObjectArchiveError):
                    self.save()
                self.assertEqual(self.index.rows, {})

    def test_manifest_tampering_is_rejected(self):
        for changes in ({'format_version': True}, {'article_count': True},
                        {'raw_size_bytes': 1}, {'compressed_sha256': '0' * 64},
                        {'object_key': '../unexpected'}, {'additional_field': 'bad'}):
            with self.subTest(changes=list(changes)):
                with self.assertRaises(archive.ObjectArchiveError):
                    archive.restore_object_archive({**self.manifest, **changes}, self.compressed)

    def test_nested_binding_type_tampering_is_rejected(self):
        for field, value in (('schemaVersion', True), ('schemaVersion', 1.0),
                             ('rawParserCoverageComplete', 1),
                             ('rawParserCoverageComplete', 1.0)):
            with self.subTest(field=field, value_type=type(value).__name__):
                altered = copy.deepcopy(self.manifest)
                altered['publication_binding'][field] = value
                with self.assertRaisesRegex(archive.ObjectArchiveError, 'integrity validation failed'):
                    archive.restore_object_archive(altered, self.compressed)

    def test_index_failure_leaves_verified_object_for_safe_retry(self):
        self.index.fail_create = True
        with self.assertRaises(archive.ObjectArchiveError):
            self.save()
        self.assertEqual(len(self.s3.objects), 1)
        self.assertEqual(self.index.rows, {})
        self.index.fail_create = False
        self.assertEqual(self.save()['objectOutcome'], 'already-present')
        self.assertEqual(len(self.index.rows), 1)

    def test_conflicting_index_is_not_overwritten_or_accepted(self):
        altered = {**self.manifest, 'article_count': True}
        self.index.rows[self.manifest['raw_sha256']] = altered
        with self.assertRaisesRegex(archive.ObjectArchiveError, 'index differs'):
            self.save()
        self.assertIs(self.index.rows[self.manifest['raw_sha256']]['article_count'], True)

    def test_multi_mib_synthetic_archive_roundtrip(self):
        data = json.loads(self.raw)
        data['rawCandidates'] = [{'sourceId': 'synthetic', 'ordinal': i,
            'urlSha256': hashlib.sha256(f'url:{i}'.encode()).hexdigest(),
            'titleSha256': hashlib.sha256(f'title:{i}'.encode()).hexdigest()}
            for i in range(30000)]
        raw = json.dumps(data, sort_keys=True).encode()
        result = archive.archive_object(raw, store=self.store, index=self.index)
        self.assertGreater(result['manifest']['compressed_size_bytes'], 2 * 1024 * 1024)
        self.assertTrue(result['exactBytesVerified'])
        self.assertEqual(len(self.s3.objects), 1)


if __name__ == '__main__':
    unittest.main()
