"""Local proxy selection and CONNECT isolation; synthetic credentials only."""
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
from tools.social.rss_review_proxy import (
    parse_system_proxy, system_proxy_url, resolve_proxy, curl_proxy_arguments,
)
from tools.social.rss_review_snapshot import build_snapshot
from tools.social.rss_review_sync_sender import curl_transport, run, send_snapshot, HOST
from tests.test_rss_review_snapshot import fixtures, TIME


def config(host="127.0.0.1", port="7890", enabled="1", extra=""):
    return ("<dictionary> {\n  HTTPSEnable : " + enabled + "\n  HTTPSProxy : "
            + host + "\n  HTTPSPort : " + port + "\n" + extra + "}\n").encode()


class ProxyTests(unittest.TestCase):
    def test_system_https_proxy_accepts_only_numeric_loopback(self):
        for host, expected in (("127.0.0.1", "127.0.0.1"), ("localhost", "127.0.0.1"),
                               ("::1", "[::1]")):
            self.assertEqual(parse_system_proxy(config(host)), "http://" + expected + ":7890")

    def test_nested_settings_do_not_override_top_level(self):
        nested = ("  __SCOPED__ : <dictionary> {\n    en0 : <dictionary> {\n"
                  "      HTTPSEnable : 1\n      HTTPSProxy : external.invalid\n"
                  "      HTTPSPort : 8888\n    }\n  }\n")
        self.assertEqual(parse_system_proxy(config(extra=nested)), "http://127.0.0.1:7890")
        with self.assertRaises(ContractError):
            parse_system_proxy(config(enabled="0", extra=nested))

    def test_no_http_only_fallback_pac_or_ambiguous_values(self):
        cases = [
            b"<dictionary> {\n  HTTPEnable : 1\n  HTTPProxy : 127.0.0.1\n  HTTPPort : 7890\n}\n",
            config(extra="  HTTPSPort : 7891\n"),
            config(extra="  ProxyAutoConfigURLString : https://private.invalid/pac\n", enabled="0"),
            config()[:-2], b"", b"x" * 32769, b"<dictionary> {\n\xff\n}\n",
        ]
        for raw in cases:
            with self.assertRaises(ContractError):
                parse_system_proxy(raw)

    def test_remote_proxy_credentials_and_invalid_ports_are_rejected(self):
        for host in ("192.168.1.1", "external.invalid", "127.0.0.1.evil", "user:secret@127.0.0.1"):
            with self.assertRaises(ContractError):
                parse_system_proxy(config(host))
        for port in ("0", "65536", "-1", "80/path", "7890\n  HTTPSPort : 7891"):
            with self.assertRaises(ContractError):
                parse_system_proxy(config(port=port))
        for url in ("https://127.0.0.1:7890", "http://user:secret@127.0.0.1:7890",
                    "http://127.0.0.1:7890/path", "http://external.invalid:7890"):
            with self.assertRaises(ContractError):
                curl_proxy_arguments(url)

    def test_native_query_is_read_only_bounded_and_redacted(self):
        runner = Mock(return_value=subprocess.CompletedProcess([], 0, config()))
        self.assertEqual(system_proxy_url(runner=runner, platform="darwin"), "http://127.0.0.1:7890")
        self.assertEqual(runner.call_args.args[0], ["/usr/sbin/scutil", "--proxy"])
        self.assertEqual(runner.call_args.kwargs["timeout"], 5)
        self.assertEqual(runner.call_args.kwargs["env"], {})
        for failure in (OSError("private settings"), subprocess.TimeoutExpired("private", 5)):
            with self.assertRaises(ContractError) as error:
                system_proxy_url(runner=Mock(side_effect=failure), platform="darwin")
            self.assertNotIn("private", str(error.exception))

    def test_opt_in_does_not_use_environment_proxy_urls(self):
        reader = Mock(return_value="http://127.0.0.1:7890")
        self.assertEqual(resolve_proxy({"https_proxy": "http://external.invalid"}, reader=reader),
                         ("direct", None))
        reader.assert_not_called()
        self.assertEqual(resolve_proxy({"VCIQ_RSS_SYNC_PROXY": "system"}, reader=reader),
                         ("system", "http://127.0.0.1:7890"))
        reader.assert_called_once()
        with self.assertRaises(ContractError):
            resolve_proxy({"VCIQ_RSS_SYNC_PROXY": "http://external.invalid"}, reader=reader)
        self.assertEqual(curl_proxy_arguments(None), ["--ipv4", "--noproxy", "*"])
        args = curl_proxy_arguments("http://[::1]:7890")
        self.assertNotIn("--ipv4", args)
        self.assertEqual(args[args.index("--noproxy") + 1], "")
        self.assertIn("--proxytunnel", args)

    def test_python_proxy_request_fails_before_keychain_access(self):
        with patch.dict("os.environ", {"VCIQ_RSS_SYNC_TRANSPORT": "python",
                                      "VCIQ_RSS_SYNC_PROXY": "system"}, clear=True), \
             patch("tools.social.rss_review_sync_sender.resolve_proxy",
                   return_value=("system", "http://127.0.0.1:7890")), \
             patch("tools.social.rss_review_sync_sender.credentials") as credentials, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(run(Path("unused-state")), 2)
        credentials.assert_not_called()
        self.assertEqual(json.loads(output.getvalue())["error"], "rss_sync_proxy_requires_curl")

    @unittest.skipUnless(Path("/usr/bin/curl").is_file(), "requires platform curl")
    def test_rejected_local_connect_never_sees_origin_credentials_or_article_body(self):
        observed = []

        class Proxy(http.server.BaseHTTPRequestHandler):
            def do_CONNECT(self):
                observed.append({"target": self.path, "headers": dict(self.headers)})
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        with http.server.HTTPServer(("127.0.0.1", 0), Proxy) as server:
            thread = threading.Thread(target=server.serve_forever,
                                      kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            endpoint = "http://127.0.0.1:" + str(server.server_port)
            try:
                result = send_snapshot(build_snapshot(*fixtures(), generated_at=TIME),
                    "synthetic-private-id", "synthetic-private-secret",
                    send=lambda *args: curl_transport(*args, proxy_url=endpoint))
            finally:
                server.shutdown()
                thread.join(timeout=5)
        self.assertFalse(result["ok"])
        self.assertEqual(result["requestAttempts"], 1)
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0]["target"], HOST + ":443")
        self.assertNotIn("synthetic-private", json.dumps(observed))
        self.assertNotIn("CF-Access", json.dumps(observed))
        self.assertNotIn("Content-Length", observed[0]["headers"])
        self.assertNotIn("Transfer-Encoding", observed[0]["headers"])


if __name__ == "__main__":
    unittest.main()
