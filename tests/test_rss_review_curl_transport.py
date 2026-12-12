"""Synthetic transport regression; never reads credentials or contacts the cloud."""
import contextlib
import http.server
import io
import json
import subprocess
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools.social.contracts import ContractError
from tools.social.rss_review_snapshot import MAX_BYTES, build_snapshot, canonical
from tools.social.rss_review_sync_preview import sync_preview
from tools.social.rss_review_sync_sender import (
    HOST, PATH, MAX_RECEIPT, curl_transport, run, selected_transport, send_snapshot,
    transport,
)
from tests.test_rss_review_snapshot import fixtures, TIME


def completed(body=b"{}", *, status=200, content_type=b"application/json", code=0):
    tail = (b"\nVCIQ_RESPONSE_META:" + str(status).encode() + b"\t" + content_type
            + b"\t0.12\t0.24\t0.4\t0.5\t123\n")
    return subprocess.CompletedProcess([], code, body + tail)


class CurlTransportTests(unittest.TestCase):
    def test_private_config_stays_off_argv_and_environment(self):
        raw = canonical({"text": "synthetic private excerpt"})
        runner = Mock(return_value=completed())
        self.assertEqual(curl_transport(raw, "synthetic-id", "synthetic-secret", runner=runner),
                         (200, b"{}"))
        runner.assert_called_once()
        args, options = runner.call_args.args[0], runner.call_args.kwargs
        self.assertEqual(args[:2], ["/usr/bin/curl", "-q"])
        self.assertEqual(args[-1], "https://" + HOST + PATH)
        self.assertEqual(args[args.index("--config") + 1], "-")
        self.assertEqual(args[args.index("--proto") + 1], "=https")
        self.assertEqual(args[args.index("--max-filesize") + 1], str(MAX_RECEIPT))
        self.assertIn("--ipv4", args)
        for forbidden in ("--location", "--retry", "--insecure", "--verbose", "--trace"):
            self.assertNotIn(forbidden, args)
        for private in ("synthetic-id", "synthetic-secret", "synthetic private excerpt"):
            self.assertNotIn(private, str(args))
            self.assertIn(private.encode(), options["input"])
        self.assertEqual(options["env"], {})
        self.assertIs(options["stderr"], subprocess.DEVNULL)
        self.assertEqual(options["timeout"], 95)

    def test_invalid_body_and_header_injection_never_start_curl(self):
        for raw in (b"@private-file", b"<html>", b"{\xff}", b'{"x":"\0"}',
                    b"{" + b"x" * MAX_BYTES + b"}", "{}"):
            runner = Mock()
            with self.assertRaises(ContractError):
                curl_transport(raw, "id", "secret", runner=runner)
            runner.assert_not_called()
        for bad in ("id\nurl=https://invalid.example", "bad\rheader", "", "x" * 513, "中文"):
            runner = Mock()
            with self.assertRaises(ContractError):
                curl_transport(b"{}", bad, "secret", runner=runner)
            runner.assert_not_called()

    def test_unknown_outcome_for_interrupted_or_unverifiable_responses(self):
        envelope = build_snapshot(*fixtures(), generated_at=TIME)
        p = sync_preview(envelope)
        receipt = {"outcome": "initialize", "contentSha256": p["contentSha256"],
                   "payloadSha256": p["payloadSha256"], "observedOrder": p["generatedOrder"],
                   "counts": p["counts"], "publish": False}
        valid = completed(canonical(receipt))
        bad_receipt = {**receipt, "contentSha256": "f" * 64}
        failures = [
            completed(canonical(bad_receipt)),
            completed(b"private response", content_type=b"text/html"),
            completed(b"private response", content_type=b"application/jsonp"),
            completed(b"x" * (MAX_RECEIPT + 1)),
            completed(status=0), completed(status=600),
            subprocess.CompletedProcess([], 0, b"private response without metadata"),
            subprocess.CompletedProcess([], 28, valid.stdout),
            subprocess.CompletedProcess([], 63, valid.stdout),
            subprocess.TimeoutExpired("private command", 50, output=b"private response"),
            OSError("private failure details"),
        ]
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                runner = Mock(side_effect=failure) if isinstance(failure, Exception) else Mock(return_value=failure)
                result = send_snapshot(envelope, "id", "secret",
                    send=lambda *args: curl_transport(*args, runner=runner))
                self.assertFalse(result["ok"])
                self.assertTrue(result["outcomeUnknown"])
                self.assertEqual(result["requestAttempts"], 1)
                self.assertNotIn("private", str(result))
                runner.assert_called_once()
        runner = Mock(return_value=valid)
        result = send_snapshot(envelope, "id", "secret",
            send=lambda *args: curl_transport(*args, runner=runner))
        self.assertTrue(result["ok"])
        self.assertTrue(result["cloudWriteConfirmed"])
        self.assertFalse(result["publish"])

    def test_http_rejection_is_not_followed_or_retried(self):
        for status in (302, 401, 403, 409, 503):
            runner = Mock(return_value=completed(b"private rejection", status=status))
            self.assertEqual(curl_transport(b"{}", "id", "secret", runner=runner),
                             (status, b""))
            runner.assert_called_once()

    def test_timeout_diagnostics_are_numeric_and_never_echo_private_content(self):
        envelope = build_snapshot(*fixtures(), generated_at=TIME)
        for code, kind in ((28, "timeout"), (60, "tls_certificate_error"),
                           (63, "response_too_large"), (92, "http_protocol_error")):
            runner = Mock(return_value=completed(b'{"error":"private secret and article"}',
                                                 status=503, code=code))
            result = send_snapshot(envelope, "id", "secret",
                send=lambda *args: curl_transport(*args, runner=runner))
            self.assertEqual(result["failureKind"], kind)
            self.assertEqual(result["curlExitCode"], code)
            self.assertEqual(result["httpStatus"], 503)
            self.assertEqual(result["uploadedBytes"], 123)
            self.assertEqual(result["connectSeconds"], 0.12)
            self.assertEqual(result["tlsSeconds"], 0.24)
            self.assertEqual(result["firstByteSeconds"], 0.4)
            self.assertEqual(result["totalSeconds"], 0.5)
            self.assertNotIn("responseError", result)
            self.assertNotIn("private", str(result))
            self.assertTrue(result["outcomeUnknown"])
            runner.assert_called_once()

    def test_http_failure_exposes_only_allowlisted_server_error(self):
        envelope = build_snapshot(*fixtures(), generated_at=TIME)
        for error in ("sync_disabled", "access_denied", "snapshot_unavailable",
                      "private secret and article"):
            runner = Mock(return_value=completed(canonical({"error": error,
                                                             "details": "private response"}),
                                                 status=503))
            result = send_snapshot(envelope, "id", "secret",
                send=lambda *args: curl_transport(*args, runner=runner))
            self.assertFalse(result["ok"])
            self.assertEqual(result["httpStatus"], 503)
            self.assertTrue(result["outcomeUnknown"])
            if error.startswith("private"):
                self.assertNotIn("responseError", result)
            else:
                self.assertEqual(result["responseError"], error)
            self.assertNotIn("private", str(result))
            runner.assert_called_once()

    def test_transport_selection_fails_before_keychain(self):
        self.assertEqual(selected_transport({}), ("python", transport))
        self.assertEqual(selected_transport({"VCIQ_RSS_SYNC_TRANSPORT": "curl"}),
                         ("curl", curl_transport))
        with patch.dict("os.environ", {"VCIQ_RSS_SYNC_TRANSPORT": "unsupported"}, clear=True), \
             patch("tools.social.rss_review_sync_sender.credentials") as credentials, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(run(Path("unused-state")), 2)
        credentials.assert_not_called()
        value = json.loads(output.getvalue())
        self.assertEqual(value["error"], "rss_sync_transport_unavailable")
        self.assertEqual(value["requestAttempts"], 0)

    @unittest.skipUnless(Path("/usr/bin/curl").is_file(), "requires the platform curl binary")
    def test_real_curl_preserves_config_bytes_and_two_mib_boundary_on_loopback(self):
        received = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                received.append((self.path, self.rfile.read(length),
                                 self.headers["CF-Access-Client-Id"],
                                 self.headers["CF-Access-Client-Secret"]))
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        # The only network activity is this synthetic test's loopback server.
        with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever,
                                      kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            calls = []

            def loopback_runner(command, **options):
                self.assertEqual(command[-1], "https://" + HOST + PATH)
                local = list(command)
                local[local.index("--proto") + 1] = "=http"
                local[-1] = "http://127.0.0.1:" + str(server.server_port) + PATH
                calls.append(local)
                return subprocess.run(local, **options)

            client_id, secret = 'synthetic-"id\\x', 'synthetic-"secret\\n'
            samples = [
                canonical({"text": '中文与emoji🚀 "quote" \\literal\\n\n\r\t\0',
                           "injection": '\r\nurl = "https://invalid.example"\n@private-file'}),
                canonical({"text": "x" * (MAX_BYTES - len(canonical({"text": ""})))}),
            ]
            self.assertEqual(len(samples[1]), MAX_BYTES)
            try:
                for raw in samples:
                    self.assertEqual(curl_transport(raw, client_id, secret, runner=loopback_runner),
                                     (200, b"{}"))
            finally:
                server.shutdown()
                thread.join(timeout=5)
            self.assertEqual(received, [(PATH, raw, client_id, secret) for raw in samples])
            self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
