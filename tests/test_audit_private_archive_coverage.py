import copy
import hashlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import audit_private_archive_coverage as audit
from tools import private_candidate_archive_store as store
from tests.test_private_candidate_archive_store import ledger_bytes


def key(name, url=None, source='synthetic-source'):
    return {'articleId': name, 'sourceId': source,
            'urlSha256': hashlib.sha256((url or name).encode()).hexdigest()}


def sample():
    parser = key('private-parser')
    changed = key('private-changed')
    intermediate = key('private-intermediate')
    same_url = key('private-new-id', 'private-parser')
    adapter_only = key('private-adapter-only')
    absent = key('private-absent', source='second-source')
    return {'schemaVersion': 2,
            'candidates': [{**k, 'origin': 'crawl-accepted'} for k in
                           (parser, changed, same_url, adapter_only, absent, absent)] +
                          [{**key('baseline'), 'origin': 'baseline'}],
            'rawCandidates': [{'acceptedIdentity': parser}, {'acceptedIdentity': parser},
                              {'parserDecision': 'rejected'}],
            'adapterDecisions': [
                {'inputIdentity': parser, 'representativeIdentity': intermediate},
                {'inputIdentity': intermediate, 'representativeIdentity': changed},
                {'inputIdentity': changed, 'representativeIdentity': intermediate},
                {'inputIdentity': adapter_only},
                {'inputIdentity': {**absent, 'articleId': ''}},
            ],
            'rawParserIdentityCoverage': {'uniqueCrawlAcceptedIdentities': 5,
                                         'matchedRawParserIdentities': 1,
                                         'unmatchedRawParserIdentities': 4}}


class PrivateArchiveCoverageTests(unittest.TestCase):
    def test_four_disjoint_gap_classes_and_no_private_identifiers(self):
        result = audit.summarize(sample())
        self.assertEqual(result['gapKinds'], dict.fromkeys(audit.GAP_KINDS, 1))
        self.assertFalse(result['exactParserCoverageComplete'])
        self.assertEqual(result['gapSourceCount'], 2)
        self.assertEqual(sum(x['missingExactParserMatch'] for x in result['gapSources']), 4)
        output = json.dumps(result)
        for text in ('private-parser', 'private-changed', 'private-absent', 'synthetic-source', 'second-source'):
            self.assertNotIn(text, output)
        self.assertFalse(result['archiveModified'])
        self.assertFalse(result['publicationVerified'])

    def test_reverse_adapter_links_do_not_establish_parser_path(self):
        ledger = sample()
        ledger['adapterDecisions'] = [{'inputIdentity': key('private-changed'),
                                       'representativeIdentity': key('private-parser')}]
        result = audit.summarize(ledger)
        self.assertEqual(result['gapKinds'][audit.GAP_KINDS[0]], 0)
        self.assertEqual(result['gapKinds'][audit.GAP_KINDS[2]], 1)

    def test_rejects_inconsistent_counts_and_binding_and_malformed_adapter(self):
        for field in ('coverage', 'binding', 'adapter'):
            ledger = sample()
            if field == 'coverage': ledger['rawParserIdentityCoverage']['matchedRawParserIdentities'] = True
            elif field == 'binding': ledger['publicationBinding'] = {'rawParserCoverageComplete': True}
            else: ledger['adapterDecisions'][0]['inputIdentity']['urlSha256'] = 'bad'
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit.summarize(ledger)

    def test_remote_read_only_and_exact_byte_binding(self):
        value = json.loads(ledger_bytes())
        value.update(sample())
        value['publicationBinding']['rawParserCoverageComplete'] = False
        value['snapshotReconciliation']['candidateOutcomes'] = {'retained': len(value['candidates'])}
        payload = store.prepare_archive_payload(json.dumps(value).encode())
        class Client:
            calls = []
            def read(self, digest):
                self.calls.append(digest)
                return copy.deepcopy(payload)
        client = Client()
        result = audit.read_archived(payload['raw_sha256'], client=client)
        self.assertTrue(result['archiveExactBytesVerified'])
        self.assertEqual(client.calls, [payload['raw_sha256']])
        self.assertFalse(result['exactParserCoverageComplete'])
        with self.assertRaises(ValueError):
            audit.read_archived('0' * 64, client=client)
        with self.assertRaises(ValueError):
            audit.read_archived('invalid', client=client)

    def test_cli_does_not_print_raw_exception(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(audit, 'read_archived', side_effect=ValueError('secret-marker')), \
                patch('sys.stdout', out), patch('sys.stderr', err):
            self.assertEqual(audit.main(['--archive-sha256', 'a' * 64]), 1)
        self.assertNotIn('secret-marker', err.getvalue())
        self.assertEqual(out.getvalue(), '')

    def cli_report(self, complete, *, require_complete):
        value = sample()
        if complete:
            value['candidates'] = [{**key('private-parser'), 'origin': 'crawl-accepted'}]
            value['rawParserIdentityCoverage'] = {
                'uniqueCrawlAcceptedIdentities': 1,
                'matchedRawParserIdentities': 1,
                'unmatchedRawParserIdentities': 0,
            }
        report = audit.summarize(value)
        args = ['--archive-sha256', 'a' * 64]
        if require_complete:
            args.append('--require-complete')
        out, err = io.StringIO(), io.StringIO()
        with patch.object(audit, 'read_archived', return_value=report), \
                patch('sys.stdout', out), patch('sys.stderr', err):
            status = audit.main(args)
        self.assertEqual(err.getvalue(), '')
        self.assertNotIn('private-parser', out.getvalue())
        self.assertEqual(json.loads(out.getvalue()), report)
        return status, report

    def test_cli_default_incomplete_is_a_successful_historical_diagnostic(self):
        status, report = self.cli_report(False, require_complete=False)
        self.assertEqual(status, 0)
        self.assertFalse(report['exactParserCoverageComplete'])
        self.assertEqual(report['coverage']['unmatchedRawParserIdentities'], 4)

    def test_cli_required_incomplete_prints_safe_report_and_fails(self):
        status, report = self.cli_report(False, require_complete=True)
        self.assertEqual(status, 1)
        self.assertFalse(report['exactParserCoverageComplete'])
        self.assertFalse(report['archiveModified'])

    def test_cli_required_complete_passes_only_exact_parser_matches(self):
        status, report = self.cli_report(True, require_complete=True)
        self.assertEqual(status, 0)
        self.assertTrue(report['exactParserCoverageComplete'])
        self.assertEqual(report['coverage']['matchedRawParserIdentities'], 1)
        self.assertEqual(report['coverage']['unmatchedRawParserIdentities'], 0)

    def test_workflow_is_manual_main_only_and_nonpublishing(self):
        workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/audit-private-archive-coverage.yml').read_text()
        for required in ('workflow_dispatch:', "github.ref == 'refs/heads/main'", 'contents: read',
                         'name: candidate-ledger-production', 'deployment: false',
                         'persist-credentials: false', 'tools.audit_private_archive_coverage'):
            self.assertIn(required, workflow)
        for forbidden in ('schedule:', 'pull_request:', 'contents: write', 'actions: write',
                          'upload-artifact', 'git push', 'deploy-pages', 'VCIQ_ROLLING_RETENTION_ENABLED'):
            self.assertNotIn(forbidden, workflow)
