import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.archive_candidate_ledger import archive_ledger
from tools.article_candidate_ledger import write_private_ledger
from tools.inspect_candidate_ledger_archive import inspect_archive


class ArchiveLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.directory = self.root / 'archive'
        self.directory.mkdir(mode=0o700)
        self.source = self.root / 'input.json'
        write_private_ledger(self.source, {'schemaVersion': 2, 'candidates': [], 'rawCandidates': []})

    def test_archive_and_idempotent_retry(self):
        data = self.source.read_bytes()
        first = archive_ledger(self.source, self.directory)
        second = archive_ledger(self.source, self.directory)
        self.assertEqual(first['outcome'], 'archived')
        self.assertEqual(second['outcome'], 'already-present')
        digest = hashlib.sha256(data).hexdigest()
        target = self.directory / (digest + '.json')
        self.assertEqual(target.read_bytes(), data)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(list(self.directory.iterdir())), 1)
        self.assertEqual(inspect_archive(self.directory)['unreconciledFiles'], 1)
        self.assertFalse(first['productionStorageVerified'])
        self.assertFalse(first['publicationAuthorized'])

    def test_preserves_multiple_distinct_generations(self):
        a = archive_ledger(self.source, self.directory)
        write_private_ledger(self.source, {'schemaVersion': 2, 'candidates': [], 'rawCandidates': [],
                                          'snapshotStatus': 'second-run'})
        b = archive_ledger(self.source, self.directory)
        self.assertNotEqual(a['sha256'], b['sha256'])
        self.assertEqual(inspect_archive(self.directory)['validFiles'], 2)

    def test_conflicting_existing_digest_is_never_replaced(self):
        target = self.directory / (hashlib.sha256(self.source.read_bytes()).hexdigest() + '.json')
        write_private_ledger(target, {'schemaVersion': 2, 'candidates': [{}], 'rawCandidates': []})
        original = target.read_bytes()
        with self.assertRaisesRegex(ValueError, 'digest-name conflict'):
            archive_ledger(self.source, self.directory)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(list(self.directory.iterdir()), [target])

    def test_unsafe_permissions_and_symlink_rejected(self):
        self.source.chmod(0o644)
        with self.assertRaises(ValueError):
            archive_ledger(self.source, self.directory)
        self.source.chmod(0o600)
        self.directory.chmod(0o755)
        with self.assertRaises(ValueError):
            archive_ledger(self.source, self.directory)
        self.directory.chmod(0o700)
        alias = self.root / 'alias'
        alias.symlink_to(self.directory, target_is_directory=True)
        with self.assertRaises(ValueError):
            archive_ledger(self.source, alias)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_invalid_ledger_is_not_archived(self):
        write_private_ledger(self.source, {'schemaVersion': 1})
        with self.assertRaisesRegex(ValueError, 'invalid ledger'):
            archive_ledger(self.source, self.directory)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_write_failure_cleans_only_staging_file(self):
        existing = archive_ledger(self.source, self.directory)
        write_private_ledger(self.source, {'schemaVersion': 2, 'candidates': [{}], 'rawCandidates': []})
        with patch('tools.archive_candidate_ledger.os.link', side_effect=OSError('simulated disk failure')):
            with self.assertRaises(OSError):
                archive_ledger(self.source, self.directory)
        self.assertEqual([p.name for p in self.directory.iterdir()], [existing['sha256'] + '.json'])

    def test_existing_archive_symlink_or_hardlink_is_rejected(self):
        target = self.directory / (hashlib.sha256(self.source.read_bytes()).hexdigest() + '.json')
        target.symlink_to(self.source)
        with self.assertRaises(ValueError):
            archive_ledger(self.source, self.directory)
        self.assertTrue(target.is_symlink())
        target.unlink()
        os.link(self.source, target)
        with self.assertRaises(ValueError):
            archive_ledger(self.source, self.directory)
