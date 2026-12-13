import unittest
import socket
import ssl
import subprocess
from unittest.mock import Mock

from tools.social.rss_review_auth_preflight import probe, curl_probe, PROBE_PATH


class AuthPreflightTests(unittest.TestCase):
    def test_curl_alternate_keeps_credentials_in_stdin_and_verifies_tls(self):
        runner = Mock(return_value=subprocess.CompletedProcess([], 0, b'{"error":"sync_disabled"}\nVCIQ_RESPONSE_META:503\tapplication/json\t0.1\t0.2\t0.3\t0.4\t2\t200\n'))
        result = curl_probe(("synthetic-id", "synthetic-secret"), runner=runner)
        self.assertTrue(result["authorized"])
        self.assertEqual(result["articleBytesSent"], 0)
        command = runner.call_args.args[0]
        self.assertEqual(command[:2], ["/usr/bin/curl", "-q"])
        self.assertIn("@-", command)
        self.assertIn("--ipv4", command)
        self.assertNotIn("--insecure", command)
        self.assertNotIn("--location", command)
        self.assertNotIn("synthetic-secret", str(command))
        self.assertIn(b"CF-Access-Client-Secret: synthetic-secret\n", runner.call_args.kwargs["input"])
        self.assertNotIn("synthetic-secret", str(result))
        self.assertIn("https://vciq-tracking-console.pages.dev" + PROBE_PATH, command)

    def test_curl_rejects_failed_transport_or_unsigned_empty_result(self):
        for status, body, authorized in [
            (0, b'{"error":"access_denied"}\nVCIQ_RESPONSE_META:503\tapplication/json\t0.1\t0.2\t0.3\t0.4\t2\t200\n', False),
            (28, b'{"error":"sync_disabled"}\nVCIQ_RESPONSE_META:503\tapplication/json\t0.1\t0.2\t0.3\t0.4\t2\t200\n', False),
            (0, b'{"error":"sync_disabled"}\nVCIQ_RESPONSE_META:503\tapplication/json\t0.1\t0.2\t0.3\t0.4\t2\t200\n', True),
        ]:
            runner = Mock(return_value=subprocess.CompletedProcess([], status, body))
            self.assertEqual(curl_probe(("id", "secret"), runner=runner)["authorized"], authorized)
            self.assertFalse(curl_probe(runner=runner)["authorized"])

    def test_curl_timeout_reports_only_numeric_connection_stages(self):
        raw = b'private proxy error text\nVCIQ_RESPONSE_META:000\t\t0.001\t0\t0\t30.002\t0\t200\n'
        runner = Mock(return_value=subprocess.CompletedProcess([], 28, raw))
        result = curl_probe(runner=runner, proxy_url="http://127.0.0.1:7890")
        self.assertEqual(result["proxyConnectStatus"], 200)
        self.assertEqual(result["connectSeconds"], 0.001)
        self.assertEqual(result["tlsSeconds"], 0)
        self.assertEqual(result["uploadedBytes"], 0)
        self.assertEqual(result["failureKind"], "timeout")
        self.assertFalse(result["authorized"])
        self.assertNotIn("private", str(result))
        self.assertNotIn("7890", str(result))

    def test_disabled_route_proves_auth_without_material(self):
        factory = Mock()
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = 503
        response.getheader.return_value = "application/json"
        response.read.return_value = b'{"error":"sync_disabled"}'
        result = probe(("synthetic-id", "synthetic-secret"), factory=factory)
        self.assertTrue(result["authorized"])
        self.assertEqual(result["articleBytesSent"], 0)
        self.assertEqual(conn.request.call_args.args, ("POST", PROBE_PATH))
        self.assertEqual(conn.request.call_args.kwargs["body"], b"{}")
        self.assertNotIn("synthetic-secret", str(result))
        conn.close.assert_called_once()

    def test_denial_and_unknown_response_not_authenticated(self):
        for status, body, expected in [
            (403, b'{"error":"access_denied"}', False),
            (503, b'{"error":"unknown"}', False),
            (400, b'{"error":"invalid_request"}', True),
            (200, b'{"unexpected":"response"}', False),
        ]:
            factory = Mock()
            response = factory.return_value.getresponse.return_value
            response.status = status
            response.getheader.return_value = "application/json"
            response.read.return_value = body
            self.assertEqual(probe(("id", "secret"), factory=factory)["authorized"], expected)
            self.assertFalse(probe(factory=factory)["authorized"])
            self.assertNotIn("CF-Access-Client-Secret",
                             factory.return_value.request.call_args.kwargs["headers"])

    def test_transport_failure_is_classified_without_private_details(self):
        for exc, expected in [(socket.gaierror("private"), "dns_error"),
                              (ssl.SSLError("private"), "tls_error"),
                              (TimeoutError("private"), "timeout")]:
            factory = Mock()
            factory.return_value.connect.side_effect = exc
            result = probe(("id", "secret"), factory=factory)
            self.assertEqual(result["failureStage"], "connect")
            self.assertEqual(result["failureKind"], expected)
            self.assertFalse(result["authorized"])
            self.assertNotIn("private", str(result))
            factory.return_value.close.assert_called_once()

    def test_response_body_failure_preserves_http_status(self):
        factory = Mock()
        response = factory.return_value.getresponse.return_value
        response.status = 403
        response.getheader.return_value = "application/json"
        response.read.side_effect = TimeoutError("private")
        result = probe(("id", "secret"), factory=factory)
        self.assertEqual(result["httpStatus"], 403)
        self.assertEqual(result["failureStage"], "response_body")
        self.assertEqual(result["failureKind"], "timeout")
        self.assertFalse(result["authorized"])


if __name__ == "__main__":
    unittest.main()
