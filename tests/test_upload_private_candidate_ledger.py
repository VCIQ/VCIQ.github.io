import copy
import hashlib
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import private_candidate_archive_store as store
from tools import upload_private_candidate_ledger as upload

# Synthetic bytes, never a real database credential or CA certificate.
PASSWORD = "synthetic-password-marker"
CERTIFICATE = b"-----BEGIN CERTIFICATE-----\nSYNTHETIC_TEST_ONLY\n-----END CERTIFICATE-----\n"


def prepared_ledger(note="synthetic private candidate marker"):
    return (json.dumps({
        "schemaVersion": 2, "snapshotStatus": "live-shadow-not-published",
        "candidates": [{"snapshotOutcome": "retained"}], "rawCandidates": [],
        "rawParserIdentityCoverage": {
            "uniqueCrawlAcceptedIdentities": 0, "matchedRawParserIdentities": 0,
            "unmatchedRawParserIdentities": 0,
        },
        "snapshotReconciliation": {
            "articleCount": 1, "matchedArticleCount": 1, "unmatchedArticleCount": 0,
            "unmatchedIdentities": [], "candidateOutcomes": {"retained": 1},
        },
        "publicationBinding": {
            "schemaVersion": 1, "state": "prepared", "commitSha": "a" * 40,
            "treeSha": "b" * 40, "snapshotPath": "public/data/articles.json",
            "snapshotGitBlobOid": "c" * 40, "snapshotBytesSha256": "d" * 64,
            "inputLedgerBytesSha256": "e" * 64, "rawParserCoverageComplete": True,
        },
        "note": note,
    }, ensure_ascii=False, indent=3) + "\n").encode()


def good_checks():
    return {key: True for key in upload.PREFLIGHT_KEYS}


def storage_row(database_bytes=200_000_000):
    return {
        "measuredAt": "2026-01-03T12:34:56.123456+00:00",
        "databaseBytes": database_bytes,
        "archiveRows": 4,
        "archiveCompressedBytes": 5000,
        "archiveRawBytes": 20000,
        "archiveTableBytes": 32768,
        "archiveIndexBytes": 16384,
        "oldestArchiveAt": "2026-01-01T00:00:00+00:00",
        "newestArchiveAt": "2026-01-03T10:00:00+00:00",
    }


class FakePsql:
    """psql transport fake: each response belongs to a distinct process."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, argv, **kwargs):
        cert = Path(kwargs["env"]["PGSSLROOTCERT"])
        self.calls.append({
            "argv": argv, **kwargs, "ca_bytes": cert.read_bytes(),
            "ca_mode": stat.S_IMODE(cert.stat().st_mode),
        })
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        code = 0
        if isinstance(response, tuple):
            if len(response) == 3:
                code, response, diagnostics = response
                if kwargs["stderr"] != subprocess.DEVNULL:
                    kwargs["stderr"].write(diagnostics)
                    kwargs["stderr"].flush()
            else:
                code, response = response
        if not isinstance(response, bytes):
            response = json.dumps(response).encode() + b"\n"
        kwargs["stdout"].write(response)
        kwargs["stdout"].flush()
        return SimpleNamespace(returncode=code)


class UploadPrivateCandidateLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.cert = self.directory / "ca.pem"
        self.cert.write_bytes(CERTIFICATE)
        self.cert.chmod(0o600)
        self.env = {
            upload.DATABASE_URL_ENV: (
                f"postgresql://{upload.EXPECTED_ROLE}.{upload.PROJECT_REF}:"
                f"{PASSWORD}@aws-0-us-east-1.pooler.supabase.com:5432/postgres"
            ),
            upload.ROOT_CERT_ENV: str(self.cert),
            "PATH": "/usr/bin:/bin",
        }
        self.raw = prepared_ledger()
        self.payload = store.prepare_archive_payload(self.raw)
        self.ledger = self.directory / "prepared.json"
        self.ledger.write_bytes(self.raw)
        self.ledger.chmod(0o600)
        self.restore_dir = self.directory / "restore"
        self.restore_dir.mkdir(mode=0o700)
        self.receipt = self.directory / "receipt.json"

    def client(self, responses):
        runner = FakePsql(responses)
        with patch.object(upload.shutil, "which", return_value="/usr/bin/psql"):
            client = upload.PsqlArchiveClient(self.env, runner=runner)
        return client, runner

    def perform(self, responses):
        client, runner = self.client(responses)
        result = upload.upload_ledger(
            self.ledger, self.restore_dir, self.receipt, client=client,
        )
        return result, runner

    def test_success_requires_separate_readback_and_exact_private_restore(self):
        result, runner = self.perform([good_checks(), {"inserted": 1}, self.payload])
        self.assertEqual(len(runner.calls), 3)
        self.assertIn(b"ON CONFLICT (raw_sha256) DO NOTHING", runner.calls[1]["input"])
        self.assertIn(b"SELECT row_to_json(archived)", runner.calls[2]["input"])
        self.assertNotIn(b"WITH inserted", runner.calls[2]["input"])
        for call in runner.calls[1:]:
            self.assertTrue(call["input"].lstrip().startswith(b"DO $vciq_archive_guard$"))
        restored = self.restore_dir / (hashlib.sha256(self.raw).hexdigest() + ".json")
        self.assertEqual(restored.read_bytes(), self.raw)
        self.assertEqual(stat.S_IMODE(restored.stat().st_mode), 0o600)
        self.assertEqual(json.loads(self.receipt.read_bytes()), result)
        self.assertEqual(stat.S_IMODE(self.receipt.stat().st_mode), 0o600)
        self.assertTrue(result["remoteReadbackVerified"])
        self.assertTrue(result["exactBytesVerified"])
        self.assertFalse(result["publicationVerified"])
        self.assertNotIn("synthetic private candidate marker", self.receipt.read_text())
        self.assertEqual(result["publicationBinding"]["commitSha"], "a" * 40)

    def test_existing_database_row_still_requires_readback_and_is_idempotent(self):
        first, _ = self.perform([good_checks(), {"inserted": 1}, self.payload])
        before = self.receipt.read_bytes()
        second, runner = self.perform([good_checks(), {"inserted": 0}, self.payload])
        self.assertEqual(first, second)
        self.assertEqual(self.receipt.read_bytes(), before)
        self.assertEqual(len(runner.calls), 3)
        self.assertEqual(len(list(self.restore_dir.iterdir())), 1)

    def test_subprocess_never_receives_secrets_or_payload_in_argv(self):
        _, runner = self.perform([good_checks(), {"inserted": 1}, self.payload])
        for index, call in enumerate(runner.calls):
            rendered = " ".join(call["argv"])
            self.assertNotIn(PASSWORD, rendered)
            self.assertNotIn(self.payload["gzip_base64"], rendered)
            self.assertNotIn("postgresql://", rendered)
            self.assertNotIn("--command", rendered)
            self.assertIn("--no-psqlrc", call["argv"])
            self.assertIn("--no-password", call["argv"])
            self.assertIn("--set=ECHO=none", call["argv"])
            self.assertIs(call["shell"], False)
            self.assertIs(call["check"], False)
            self.assertEqual(call["timeout"], upload.PROCESS_TIMEOUT_SECONDS)
            if index == 0:
                self.assertNotEqual(call["stderr"], subprocess.PIPE)
                self.assertNotEqual(call["stderr"], subprocess.DEVNULL)
                self.assertTrue(call["stderr"].closed)
            else:
                self.assertEqual(call["stderr"], subprocess.DEVNULL)
            self.assertNotEqual(call["stdout"], subprocess.PIPE)
            self.assertEqual(call["env"]["PGSSLMODE"], "verify-full")
            self.assertEqual(call["env"]["PGGSSENCMODE"], "disable")
            self.assertEqual(call["env"]["PGCONNECT_TIMEOUT"], "8")
            self.assertIn("-c statement_timeout=15000", call["env"]["PGOPTIONS"])
            self.assertEqual(call["ca_bytes"], CERTIFICATE)
            self.assertEqual(call["ca_mode"], 0o600)
            self.assertFalse(Path(call["env"]["PGSSLROOTCERT"]).exists())

    def test_environment_drops_inherited_connection_and_loader_overrides(self):
        malicious = {
            **self.env, "PGSSLMODE": "disable", "PGHOST": "evil.example",
            "PGSERVICE": "evil", "PGOPTIONS": "-c role=postgres",
            "OPENSSL_CONF": "/evil", "LD_PRELOAD": "/evil",
            "SSLKEYLOGFILE": "/evil", "UNRELATED_SECRET": "hidden",
        }
        clean = upload.connection_environment(malicious)
        self.assertEqual(clean["PGSSLMODE"], "verify-full")
        self.assertEqual(clean["PGUSER"], f"{upload.EXPECTED_ROLE}.{upload.PROJECT_REF}")
        self.assertNotIn("role=postgres", clean["PGOPTIONS"])
        for key in ("PGSERVICE", "OPENSSL_CONF", "LD_PRELOAD", "SSLKEYLOGFILE", "UNRELATED_SECRET"):
            self.assertNotIn(key, clean)

    def test_direct_connection_and_percent_encoded_password_are_supported(self):
        env = {**self.env, upload.DATABASE_URL_ENV: (
            f"postgres://{upload.EXPECTED_ROLE}:encoded%40%3A%2F%20password"
            f"@db.{upload.PROJECT_REF}.supabase.co/postgres?sslmode=verify-full"
        )}
        parsed = upload.connection_environment(env)
        self.assertEqual(parsed["PGUSER"], upload.EXPECTED_ROLE)
        self.assertEqual(parsed["PGPASSWORD"], "encoded@:/ password")

    def test_connection_rejects_role_host_database_port_and_option_overrides(self):
        base = self.env[upload.DATABASE_URL_ENV]
        invalid = [
            "", base + "?sslmode=require", base + "?sslmode=disable",
            base + "?sslmode=verify-ca", base + "?options=-c%20role%3Dpostgres",
            base + "?user=postgres", base + "?host=evil.example",
            base + "?service=production", base + "?sslrootcert=/tmp/evil",
            base + "?sslmode=verify-full&sslmode=verify-full", base + "#fragment",
            base.replace("vciq_archive_writer", "postgres"),
            base.replace(upload.PROJECT_REF, "otherproject"),
            base.replace("aws-0-us-east-1.pooler.supabase.com", "127.0.0.1"),
            base.replace("aws-0-us-east-1.pooler.supabase.com", "pooler.supabase.com.evil.test"),
            base.replace(":5432/", ":6543/"), base.replace(":5432/", ":0/"),
            base.replace("/postgres", "/otherdb"),
            base.replace(PASSWORD, ""), base.replace(PASSWORD, "bad%00value"),
            base.replace(PASSWORD, "bad%0avalue"), base.replace(PASSWORD, "bad%ZZvalue"),
            base.replace(PASSWORD, "bad@value"), base.replace(PASSWORD, "bad value"),
        ]
        for uri in invalid:
            with self.subTest(case=invalid.index(uri)):
                with self.assertRaises(upload.ArchiveUploadError) as raised:
                    upload.connection_environment({**self.env, upload.DATABASE_URL_ENV: uri})
                self.assertNotIn(PASSWORD, str(raised.exception))

    def test_ca_must_be_trusted_regular_file_and_is_snapshotted(self):
        client, runner = self.client([good_checks()])
        self.cert.write_bytes(b"replaced after client setup")
        client.preflight()
        self.assertEqual(runner.calls[0]["ca_bytes"], CERTIFICATE)
        self.cert.write_bytes(CERTIFICATE)
        for mode in (0o622, 0o666):
            with self.subTest(mode=mode):
                self.cert.chmod(mode)
                with self.assertRaises(upload.ArchiveUploadError):
                    self.client([])
        self.cert.chmod(0o600)
        link = self.directory / "ca-link.pem"
        link.symlink_to(self.cert)
        with self.assertRaises(upload.ArchiveUploadError):
            upload._read_root_certificate({upload.ROOT_CERT_ENV: str(link)})
        with self.assertRaises(upload.ArchiveUploadError):
            upload._read_root_certificate({upload.ROOT_CERT_ENV: "relative.pem"})
        self.cert.write_bytes(CERTIFICATE + b"-----BEGIN PRIVATE KEY-----")
        with self.assertRaises(upload.ArchiveUploadError):
            self.client([])

    def test_each_failed_authorization_check_prevents_insert_and_receipt(self):
        bad_checks = []
        for key in upload.PREFLIGHT_KEYS:
            checks = good_checks()
            checks[key] = False
            bad_checks.append(checks)
        bad_checks.extend([{}, {**good_checks(), "identity": 1}, {**good_checks(), "extra": True}])
        for index, checks in enumerate(bad_checks):
            with self.subTest(case=index):
                client, runner = self.client([checks])
                with self.assertRaises(upload.ArchiveUploadError):
                    upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
                self.assertEqual(len(runner.calls), 1)
                self.assertFalse(self.receipt.exists())
                self.assertEqual(list(self.restore_dir.iterdir()), [])

    def test_different_valid_row_cannot_supply_its_own_expected_hash(self):
        different = store.prepare_archive_payload(prepared_ledger("different valid ledger"))
        client, _ = self.client([good_checks(), {"inserted": 1}, different])
        with self.assertRaisesRegex(upload.ArchiveUploadError, "differs from the original"):
            upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
        self.assertFalse(self.receipt.exists())
        self.assertEqual(list(self.restore_dir.iterdir()), [])

    def test_tampered_readback_or_missing_row_never_produces_receipt(self):
        invalid = copy.deepcopy(self.payload)
        invalid["compressed_sha256"] = "0" * 64
        for response in (invalid, b"", b"null\n"):
            with self.subTest(kind=type(response).__name__):
                client, _ = self.client([good_checks(), {"inserted": 1}, response])
                with self.assertRaises(ValueError):
                    upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
                self.assertFalse(self.receipt.exists())
                self.assertEqual(list(self.restore_dir.iterdir()), [])

    def test_database_failures_are_sanitized_and_do_not_create_receipt(self):
        private_failure = (PASSWORD + " " + self.payload["gzip_base64"]).encode()
        for stage in range(3):
            with self.subTest(stage=stage):
                responses = [good_checks(), {"inserted": 1}, self.payload][:stage]
                responses.append((1, private_failure))
                client, runner = self.client(responses)
                with self.assertRaises(upload.ArchiveUploadError) as raised:
                    upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
                self.assertEqual(str(raised.exception), "archive database command failed")
                self.assertEqual(len(runner.calls), stage + 1)
                self.assertFalse(self.receipt.exists())

    def test_preflight_classifies_only_fixed_labels_without_private_text(self):
        examples = [
            (b"FATAL: password authentication failed for user ", "authentication"),
            (b"FATAL: Tenant or user not found ", "pooler-identity"),
            (b"FATAL: unsupported startup parameter: options ", "startup-parameter"),
            (b"SSL error: certificate verify failed ", "certificate-or-tls"),
            (b"connection refused ", "network"),
            (b"ERROR: permission denied ", "database-permission"),
            (b"password authentication failed; SSL error ", "ambiguous-diagnostic"),
        ]
        for message, category in examples:
            with self.subTest(category=category):
                client, runner = self.client([(2, b"", message + PASSWORD.encode())])
                with self.assertRaises(upload.ArchiveUploadError) as raised:
                    client.preflight()
                self.assertEqual(str(raised.exception),
                                 "archive database command failed (" + category + ")")
                self.assertNotIn(PASSWORD, str(raised.exception))
                self.assertEqual(len(runner.calls), 1)
                self.assertTrue(runner.calls[0]["stderr"].closed)
        self.assertEqual(upload.classify_preflight_failure(b"x" * (upload.MAX_PREFLIGHT_DIAGNOSTIC_BYTES + 1), 2),
                         "archive database command failed (diagnostic-size-limit)")
        self.assertEqual(upload.classify_preflight_failure(b"unknown " + PASSWORD.encode(), 3),
                         "archive database command failed (database-query-rejected)")
        self.assertEqual(upload.classify_preflight_failure(b"", 2), "archive database command failed")

    def test_payload_errors_still_discard_stderr_and_never_write_receipt(self):
        client, runner = self.client([good_checks(), (3, b"", b"permission denied " + self.raw)])
        with self.assertRaises(upload.ArchiveUploadError) as raised:
            upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
        self.assertEqual(str(raised.exception), "archive database command failed")
        self.assertEqual(runner.calls[-1]["stderr"], subprocess.DEVNULL)
        self.assertFalse(self.receipt.exists())

    def test_read_only_diagnostic_workflow_does_not_enable_or_publish(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" /
                    "validate-private-archive-connection.yml").read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("if: github.ref == 'refs/heads/main'", workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("name: candidate-ledger-production", workflow)
        self.assertIn("deployment: false", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("ref: ${{ github.sha }}", workflow)
        self.assertIn("python -m tools.upload_private_candidate_ledger --check-connection", workflow)
        for forbidden in ("contents: write", "actions: write", "pull_request:", "schedule:",
                          "VCIQ_ROLLING_RETENTION_ENABLED", "git push", "--ledger ",
                          "upload-artifact", "deploy-pages", "tools/crawl"):
            self.assertNotIn(forbidden, workflow)

    def test_process_timeout_and_oserror_cannot_leak_exception_details(self):
        for error, expected in [
            (subprocess.TimeoutExpired([PASSWORD], 25, output=self.raw), "timed out"),
            (OSError(PASSWORD), "could not run"),
        ]:
            with self.subTest(kind=type(error).__name__):
                client, _ = self.client([error])
                with self.assertRaises(upload.ArchiveUploadError) as raised:
                    client.preflight()
                self.assertIn(expected, str(raised.exception))
                self.assertNotIn(PASSWORD, str(raised.exception))

    def test_decoder_rejects_duplicate_multiple_non_object_and_oversized_rows(self):
        for data in (b'{"x":1,"x":2}', b"{}\n{}", b"[]", b"null", b'{"n":NaN}',
                     b'{"n":Infinity}', b"\xff", b" "):
            with self.subTest(data=data):
                with self.assertRaises(upload.ArchiveUploadError):
                    upload.decode_database_row(data)
        with patch.object(upload, "MAX_RESULT_BYTES", 20):
            with self.assertRaises(upload.ArchiveUploadError):
                upload.decode_database_row(b'{"long":"' + b"x" * 30 + b'"}')
            client, _ = self.client([b"x" * 21])
            with self.assertRaisesRegex(upload.ArchiveUploadError, "exceeds the limit"):
                client.preflight()

    def test_invalid_insert_acknowledgement_stops_before_readback(self):
        for acknowledgement in ({"inserted": True}, {"inserted": 2}, {}, {"inserted": 1, "extra": 1}):
            with self.subTest(acknowledgement=acknowledgement):
                client, runner = self.client([good_checks(), acknowledgement])
                with self.assertRaises(upload.ArchiveUploadError):
                    upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
                self.assertEqual(len(runner.calls), 2)
                self.assertFalse(self.receipt.exists())

    def test_existing_receipt_conflict_is_preserved(self):
        previous = b'{"existing":"other evidence"}\n'
        self.receipt.write_bytes(previous)
        self.receipt.chmod(0o600)
        with self.assertRaisesRegex(upload.ArchiveUploadError, "conflicts"):
            self.perform([good_checks(), {"inserted": 1}, self.payload])
        self.assertEqual(self.receipt.read_bytes(), previous)
        self.assertEqual(list(self.directory.glob(".upload-receipt-*")), [])

    def test_unsafe_local_permissions_fail_before_database_calls(self):
        client, runner = self.client([])
        self.ledger.chmod(0o644)
        with self.assertRaises(ValueError):
            upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
        self.ledger.chmod(0o600)
        self.restore_dir.chmod(0o755)
        with self.assertRaises(ValueError):
            upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
        self.assertEqual(runner.calls, [])

    def test_cli_emits_only_safe_status_and_private_input_errors_are_redacted(self):
        client, _ = self.client([good_checks(), {"inserted": 1}, self.payload])
        out, err = io.StringIO(), io.StringIO()
        with patch.object(upload, "PsqlArchiveClient", return_value=client), \
                patch("sys.stdout", out), patch("sys.stderr", err):
            result = upload.main(["--ledger", str(self.ledger),
                                  "--restore-dir", str(self.restore_dir),
                                  "--receipt", str(self.receipt)])
        self.assertEqual(result, 0)
        status = json.loads(out.getvalue())
        self.assertTrue(status["remoteReadbackVerified"])
        self.assertNotIn(self.payload["raw_sha256"], out.getvalue())
        self.assertNotIn(str(self.directory), out.getvalue())
        self.assertEqual(err.getvalue(), "")
        out, err = io.StringIO(), io.StringIO()
        with patch.object(upload, "PsqlArchiveClient", return_value=client), \
                patch.object(upload, "upload_ledger", side_effect=ValueError(PASSWORD)), \
                patch("sys.stdout", out), patch("sys.stderr", err):
            result = upload.main(["--ledger", str(self.ledger),
                                  "--restore-dir", str(self.restore_dir),
                                  "--receipt", str(self.receipt)])
        self.assertEqual(result, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn(PASSWORD, err.getvalue())

    def test_connection_only_mode_does_not_claim_upload_or_publication(self):
        client, runner = self.client([good_checks()])
        out = io.StringIO()
        with patch.object(upload, "PsqlArchiveClient", return_value=client), patch("sys.stdout", out):
            self.assertEqual(upload.main(["--check-connection"]), 0)
        status = json.loads(out.getvalue())
        self.assertTrue(status["preflightPassed"])
        self.assertFalse(status["remoteReadbackVerified"])
        self.assertFalse(status["exactBytesVerified"])
        self.assertFalse(status["publicationVerified"])
        self.assertEqual(len(runner.calls), 1)
        self.assertFalse(self.receipt.exists())

    def test_capacity_measurement_is_offline_and_does_not_need_credentials(self):
        out = io.StringIO()
        with patch.object(upload, "PsqlArchiveClient", side_effect=AssertionError("database contacted")), \
                patch("sys.stdout", out):
            self.assertEqual(upload.main(["--ledger", str(self.ledger), "--measure-capacity"]), 0)
        receipt = json.loads(out.getvalue())
        self.assertTrue(receipt["fitsCompressedBudget"])
        self.assertFalse(receipt["databaseContacted"])
        self.assertFalse(receipt["publicationVerified"])
        self.assertNotIn(PASSWORD, out.getvalue())

    def test_capacity_rejection_distinguishes_size_from_invalid_evidence(self):
        client, runner = self.client([])
        with patch.object(store, "MAX_COMPRESSED_BYTES", 10):
            with self.assertRaisesRegex(upload.ArchiveUploadError, "compressed capacity exceeded"):
                upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
        self.assertEqual(runner.calls, [])
        self.assertFalse(self.receipt.exists())
        self.ledger.write_bytes(b"not a prepared ledger")
        with self.assertRaisesRegex(upload.ArchiveUploadError, "prepared ledger validation failed"):
            upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
        self.assertEqual(runner.calls, [])

    def test_capacity_preflight_rejects_unmigrated_database(self):
        checks = good_checks()
        checks['capacity_constraint'] = False
        client, runner = self.client([checks])
        with self.assertRaisesRegex(upload.ArchiveUploadError, 'capacity constraint does not match'):
            client.preflight()
        self.assertEqual(len(runner.calls), 1)
        self.assertIn(b'compressed_size_bytes<=8388608', runner.calls[0]['input'])
        self.assertFalse(self.receipt.exists())

    def test_pilot_headroom_rejection_stops_before_archive_write(self):
        checks = good_checks()
        checks['storage_headroom'] = False
        client, runner = self.client([checks])
        with self.assertRaisesRegex(upload.ArchiveUploadError, 'pilot storage headroom insufficient'):
            upload.upload_ledger(self.ledger, self.restore_dir, self.receipt, client=client)
        self.assertEqual(len(runner.calls), 1)
        self.assertIn(b'pg_database_size', runner.calls[0]['input'])
        self.assertFalse(self.receipt.exists())

    def test_archive_insert_rechecks_budget_under_transaction_lock(self):
        _, runner = self.perform([good_checks(), {'inserted': 1}, self.payload])
        insert = runner.calls[1]['input']
        self.assertLess(insert.index(b'BEGIN;'), insert.index(b'pg_advisory_xact_lock'))
        self.assertLess(insert.index(b'pg_advisory_xact_lock'), insert.index(b'pg_database_size'))
        self.assertLess(insert.index(b'pg_database_size'), insert.index(b'WITH inserted AS'))
        self.assertTrue(insert.rstrip().endswith(b'COMMIT;'))
        # Readback retains the security/capacity checks, not the write budget.
        readback = runner.calls[2]['input']
        self.assertIn(b'capacity_constraint', readback)
        self.assertNotIn(b'pg_database_size', readback)
        self.assertNotIn(b'pg_advisory_xact_lock', readback)

    def test_conservative_pilot_budget_leaves_reserved_capacity(self):
        self.assertEqual(upload.PILOT_DATABASE_CEILING_BYTES, 400_000_000)
        self.assertGreaterEqual(upload.PILOT_WRITE_RESERVE_BYTES,
                                2 * store.MAX_COMPRESSED_BYTES)
        self.assertIn('storage_headroom', upload.PREFLIGHT_KEYS)
        self.assertNotIn('storage_headroom', upload.AUTH_PREFLIGHT_SELECT)

    def test_production_scale_payload_fits_transport_and_restores_exactly(self):
        # Deterministic high-entropy hashes exercise a multi-MiB compressed
        # payload without collecting or exposing any real candidate data.
        ledger = json.loads(self.raw)
        ledger['rawCandidates'] = [
            {'sourceId': 'synthetic', 'ordinal': i,
             'urlSha256': hashlib.sha256(f'url:{i}'.encode()).hexdigest(),
             'titleSha256': hashlib.sha256(f'title:{i}'.encode()).hexdigest()}
            for i in range(50000)
        ]
        raw = json.dumps(ledger, sort_keys=True).encode()
        payload = store.prepare_archive_payload(raw)
        self.assertGreater(payload['compressed_size_bytes'], 2 * 1024 * 1024)
        self.assertLessEqual(payload['compressed_size_bytes'], store.MAX_COMPRESSED_BYTES)
        self.ledger.write_bytes(raw)
        result, runner = self.perform([good_checks(), {'inserted': 1}, payload])
        self.assertTrue(result['exactBytesVerified'])
        self.assertEqual(result['sizeBytes'], len(raw))
        self.assertLessEqual(len(runner.calls[1]['input']), upload.MAX_SQL_BYTES)
        self.assertLessEqual(len(json.dumps(payload).encode()) + 1, upload.MAX_RESULT_BYTES)
        self.assertEqual((self.restore_dir / (hashlib.sha256(raw).hexdigest() + '.json')).read_bytes(), raw)

    def test_transport_budgets_cover_base64_at_reviewed_limit(self):
        self.assertEqual(store.MAX_COMPRESSED_BYTES, 8 * 1024 * 1024)
        self.assertGreaterEqual(upload.MAX_SQL_BYTES, store.MAX_BASE64_BYTES + 65536)
        self.assertGreaterEqual(upload.MAX_RESULT_BYTES, store.MAX_BASE64_BYTES + 16384)

    def test_storage_status_works_below_at_and_above_the_write_guard(self):
        boundary = upload.PILOT_DATABASE_CEILING_BYTES - upload.PILOT_WRITE_RESERVE_BYTES
        for database_bytes, remaining, deficit, sufficient in [
            (boundary - 1, 1, 0, True), (boundary, 0, 0, True),
            (boundary + 1, 0, 1, False),
            (upload.PILOT_DATABASE_CEILING_BYTES + 1000,
             0, upload.PILOT_WRITE_RESERVE_BYTES + 1000, False),
        ]:
            with self.subTest(database_bytes=database_bytes):
                client, runner = self.client([storage_row(database_bytes)])
                with patch.object(client, "preflight", side_effect=AssertionError("write preflight")), \
                        patch.object(client, "insert", side_effect=AssertionError("write")), \
                        patch.object(client, "read", side_effect=AssertionError("payload read")):
                    result = client.storage_status()
                self.assertEqual(result["remainingBeforeWriteGuardBytes"], remaining)
                self.assertEqual(result["writeGuardDeficitBytes"], deficit)
                self.assertIs(result["writeHeadroomSufficient"], sufficient)
                self.assertEqual(result["archiveTotalBytes"], 49152)
                self.assertEqual(result["archiveCompressedBytes"], 5000)
                self.assertEqual(result["archiveRawBytes"], 20000)
                self.assertTrue(result["readOnly"])
                self.assertTrue(result["authorizationPassed"])
                self.assertFalse(result["publicationVerified"])
                self.assertEqual(len(runner.calls), 1)
                self.assertFalse(self.receipt.exists())
                self.assertEqual(list(self.restore_dir.iterdir()), [])

    def test_storage_status_checks_authorization_inside_a_read_only_transaction(self):
        client, runner = self.client([storage_row()])
        client.storage_status()
        sql = runner.calls[0]["input"].decode()
        self.assertTrue(sql.startswith("BEGIN READ ONLY;"))
        self.assertTrue(sql.rstrip().endswith("COMMIT;"))
        self.assertLess(sql.index("BEGIN READ ONLY;"), sql.index("DO $vciq_archive_guard$"))
        self.assertLess(sql.index("archive preflight rejected"), sql.index("'databaseBytes'"))
        self.assertIn(upload.AUTH_PREFLIGHT_SELECT, sql)
        self.assertIn("checked.checks - 'write_transaction'", sql)
        self.assertIn("current_setting('transaction_read_only') = 'on'", sql)
        self.assertIn("SET LOCAL TIME ZONE 'UTC'", sql)
        for forbidden in ("storage_headroom", "pg_advisory_xact_lock", "compressed_payload",
                          "publication_binding", "raw_sha256", "tracking_events"):
            self.assertNotIn(forbidden, sql)
        self.assertNotRegex(sql, r"(?im)^\s*(INSERT|UPDATE|DELETE|TRUNCATE|COPY|GRANT|REVOKE|ALTER|CREATE)\b")
        self.assertEqual(runner.calls[0]["stderr"], subprocess.DEVNULL)
        self.assertNotIn(PASSWORD, sql)
        self.assertEqual(runner.calls[0]["env"]["PGSSLMODE"], "verify-full")

    def test_storage_status_accepts_an_empty_archive_with_null_dates(self):
        row = storage_row()
        row.update(archiveRows=0, archiveCompressedBytes=0, archiveRawBytes=0,
                   oldestArchiveAt=None, newestArchiveAt=None)
        client, _ = self.client([row])
        result = client.storage_status()
        self.assertIsNone(result["oldestArchiveAt"])
        self.assertIsNone(result["newestArchiveAt"])
        self.assertEqual(result["archiveRows"], 0)
        # Empty tables can still occupy pages and indexes.
        self.assertEqual(result["archiveTotalBytes"], 49152)

    def test_storage_status_rejects_unexpected_fields_and_invalid_numeric_types(self):
        invalid_rows = [{}, {**storage_row(), "privatePayload": PASSWORD}]
        for key in upload.STORAGE_STATUS_INTEGER_KEYS:
            for value in (True, -1, 1.5, "123", None, 2**63):
                invalid_rows.append({**storage_row(), key: value})
        for row in invalid_rows:
            with self.subTest(keys=list(row)):
                client, _ = self.client([row])
                with self.assertRaisesRegex(upload.ArchiveUploadError,
                                            "^invalid archive storage status response$"):
                    client.storage_status()

    def test_storage_status_rejects_invalid_dates_and_inconsistent_empty_counts(self):
        invalid_rows = []
        for key in ("measuredAt", "oldestArchiveAt", "newestArchiveAt"):
            for value in (PASSWORD, None, "2026-02-30T00:00:00+00:00",
                          "2026-01-01T00:00:00", "2026-01-01T00:00:00-08:00"):
                invalid_rows.append({**storage_row(), key: value})
        invalid_rows.extend([
            {**storage_row(), "oldestArchiveAt": "2026-02-01T00:00:00+00:00"},
            {**storage_row(), "archiveRows": 0},
            {**storage_row(), "archiveRows": 0, "oldestArchiveAt": None, "newestArchiveAt": None},
            {**storage_row(), "archiveCompressedBytes": 0},
            {**storage_row(), "archiveRawBytes": 0},
        ])
        for row in invalid_rows:
            with self.subTest(row_keys=list(row)):
                client, _ = self.client([row])
                with self.assertRaisesRegex(upload.ArchiveUploadError,
                                            "^invalid archive storage status response$"):
                    client.storage_status()

    def test_storage_status_cli_outputs_aggregates_even_when_full(self):
        client, runner = self.client([storage_row(upload.PILOT_DATABASE_CEILING_BYTES)])
        out, err = io.StringIO(), io.StringIO()
        with patch.object(upload, "PsqlArchiveClient", return_value=client), \
                patch.object(upload, "upload_ledger", side_effect=AssertionError("upload")), \
                patch("sys.stdout", out), patch("sys.stderr", err):
            self.assertEqual(upload.main(["--storage-status"]), 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result["kind"], "private-candidate-archive-storage-status")
        self.assertFalse(result["writeHeadroomSufficient"])
        self.assertEqual(result["remainingBeforeWriteGuardBytes"], 0)
        self.assertEqual(result["writeGuardDeficitBytes"], upload.PILOT_WRITE_RESERVE_BYTES)
        self.assertTrue(result["databaseContacted"])
        self.assertTrue(result["readOnly"])
        self.assertEqual(result["archiveRows"], 4)
        self.assertEqual(result["newestArchiveAt"], storage_row()["newestArchiveAt"])
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(len(runner.calls), 1)
        for private in (PASSWORD, str(self.directory), self.payload["raw_sha256"],
                        self.payload["gzip_base64"], "postgresql://"):
            self.assertNotIn(private, out.getvalue())
        self.assertFalse(self.receipt.exists())

    def test_storage_status_rejects_upload_paths_and_other_modes_before_connecting(self):
        for extra in (["--ledger", str(self.ledger)], ["--restore-dir", str(self.restore_dir)],
                      ["--receipt", str(self.receipt)], ["--check-connection"],
                      ["--measure-capacity"]):
            with self.subTest(option=extra[0]), \
                    patch.object(upload, "PsqlArchiveClient", side_effect=AssertionError("connected")), \
                    patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as raised:
                upload.main(["--storage-status", *extra])
            self.assertEqual(raised.exception.code, 2)

    def test_storage_status_failure_never_prints_private_server_data(self):
        for response in (
            (3, b"", b"permission denied " + PASSWORD.encode()),
            {**storage_row(), "privatePayload": PASSWORD},
        ):
            client, runner = self.client([response])
            out, err = io.StringIO(), io.StringIO()
            with patch.object(upload, "PsqlArchiveClient", return_value=client), \
                    patch("sys.stdout", out), patch("sys.stderr", err):
                self.assertEqual(upload.main(["--storage-status"]), 1)
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn(PASSWORD, err.getvalue())
            self.assertEqual(runner.calls[0]["stderr"], subprocess.DEVNULL)
            self.assertFalse(self.receipt.exists())

    def test_missing_client_is_a_safe_configuration_failure(self):
        with patch.object(upload.shutil, "which", return_value=None):
            with self.assertRaisesRegex(upload.ArchiveUploadError, "psql client is required"):
                upload.PsqlArchiveClient(self.env)


if __name__ == "__main__":
    unittest.main()
