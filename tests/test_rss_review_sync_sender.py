import unittest
import subprocess
import ssl
from pathlib import Path
from unittest.mock import Mock, patch

from tools.social.contracts import ContractError
from tools.social.rss_review_snapshot import build_snapshot, canonical
from tools.social.rss_review_sync_preview import sync_preview
from tools.social.rss_review_sync_sender import (
    credentials, keychain_credentials, send_snapshot, transport, HOST, PATH,
    MAX_RECEIPT, KEYCHAIN_SERVICE, KEYCHAIN_AUTH_TIMEOUT, verified_tls_context,
)
from tests.test_rss_review_snapshot import fixtures, TIME


class SyncSenderTests(unittest.TestCase):
    def setUp(self):
        self.envelope = build_snapshot(*fixtures(), generated_at=TIME)
        self.preview = sync_preview(self.envelope)

    def receipt(self, outcome="initialize"):
        p = self.preview
        return {"outcome": outcome, "contentSha256": p["contentSha256"],
                "payloadSha256": p["payloadSha256"], "observedOrder": p["generatedOrder"],
                "counts": p["counts"], "publish": False}

    def test_explicit_opt_in_and_hidden_prompts(self):
        prompt = Mock(side_effect=["synthetic-id", "synthetic-secret"])
        with self.assertRaises(ContractError): credentials({}, interactive=True, prompt=prompt)
        prompt.assert_not_called()
        self.assertEqual(credentials({"VCIQ_RSS_SYNC_LIVE": "confirmed"}, interactive=True, prompt=prompt),
                         ("synthetic-id", "synthetic-secret"))
        with self.assertRaises(ContractError):
            credentials({"VCIQ_RSS_SYNC_LIVE": "confirmed", "VCIQ_RSS_SYNC_CLIENT_ID": "id\n", "VCIQ_RSS_SYNC_CLIENT_SECRET": "secret"})

    def test_noninteractive_missing_credentials_fail_closed(self):
        with self.assertRaises(ContractError): credentials({"VCIQ_RSS_SYNC_LIVE": "confirmed"})

    def test_tls_requires_certificate_and_hostname_verification(self):
        ctx = verified_tls_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_keychain_only_with_explicit_live_and_storage_opt_in(self):
        keychain = Mock(return_value=("synthetic-id", "synthetic-secret"))
        with self.assertRaises(ContractError):
            credentials({"VCIQ_RSS_SYNC_KEYCHAIN": "confirmed"}, keychain=keychain)
        keychain.assert_not_called()
        flags = {"VCIQ_RSS_SYNC_LIVE": "confirmed", "VCIQ_RSS_SYNC_KEYCHAIN": "confirmed"}
        self.assertEqual(credentials(flags, keychain=keychain), ("synthetic-id", "synthetic-secret"))
        keychain.assert_called_once()
        for key in ("VCIQ_RSS_SYNC_CLIENT_ID", "VCIQ_RSS_SYNC_CLIENT_SECRET"):
            with self.assertRaises(ContractError):
                credentials({**flags, key: "mixed"}, keychain=keychain)
        self.assertEqual(keychain.call_count, 1)

    def test_keychain_uses_fixed_items_and_captures_output(self):
        runner = Mock(side_effect=[
            subprocess.CompletedProcess([], 0, b"synthetic-id\n"),
            subprocess.CompletedProcess([], 0, b"synthetic-secret\n"),
        ])
        self.assertEqual(keychain_credentials(runner=runner, platform="darwin"),
                         ("synthetic-id", "synthetic-secret"))
        for call, account in zip(runner.call_args_list, ("client-id", "client-secret")):
            self.assertEqual(call.args[0], ["/usr/bin/security", "find-generic-password",
                                          "-s", KEYCHAIN_SERVICE, "-a", account, "-w",
                                          str(Path.home() / "Library" / "Keychains" / "login.keychain-db")])
            self.assertEqual(call.kwargs["stdout"], subprocess.PIPE)
            self.assertEqual(call.kwargs["stderr"], subprocess.DEVNULL)
            self.assertEqual(call.kwargs["timeout"], KEYCHAIN_AUTH_TIMEOUT)
            self.assertNotIn("synthetic-secret", str(call))

    def test_keychain_errors_are_closed_and_redacted(self):
        for output in (b"", b"bad\nvalue", b"\xff", b"x" * 515):
            runner = Mock(return_value=subprocess.CompletedProcess([], 0, output))
            with self.assertRaises(ContractError) as exc:
                keychain_credentials(runner=runner, platform="darwin")
            self.assertEqual(exc.exception.code, "rss_sync_keychain_unavailable")
            self.assertEqual(runner.call_count, 1)
        runner = Mock(side_effect=subprocess.TimeoutExpired("private", KEYCHAIN_AUTH_TIMEOUT, output=b"secret"))
        with self.assertRaises(ContractError) as exc:
            keychain_credentials(runner=runner, platform="darwin")
        self.assertEqual(exc.exception.code, "rss_sync_keychain_unavailable")
        runner.reset_mock()
        with self.assertRaises(ContractError):
            keychain_credentials(runner=runner, platform="linux")
        runner.assert_not_called()

    def test_one_post_and_verified_receipt_only(self):
        sender = Mock(return_value=(200, canonical(self.receipt())))
        result = send_snapshot(self.envelope, "synthetic-id", "synthetic-secret", send=sender)
        sender.assert_called_once_with(canonical(self.envelope), "synthetic-id", "synthetic-secret")
        self.assertTrue(result["ok"])
        self.assertFalse(result["publish"])
        self.assertNotIn("synthetic-secret", str(result))

    def test_unchanged_material_may_retain_previous_payload_digest(self):
        receipt = self.receipt("advance_watermark"); receipt["payloadSha256"] = "f" * 64
        self.assertTrue(send_snapshot(self.envelope, "id", "secret", send=lambda *_: (200, canonical(receipt)))["ok"])

    def test_false_success_receipts_rejected(self):
        for key, value in [("contentSha256", "f"*64), ("publish", True),
                           ("counts", {}), ("observedOrder", "2000-01-01T00:00:00.000000000Z"),
                           ("payloadSha256", "f"*64), ("outcome", "stale")]:
            receipt = self.receipt(); receipt[key] = value
            result = send_snapshot(self.envelope, "id", "secret", send=lambda *_: (200, canonical(receipt)))
            self.assertFalse(result["ok"]); self.assertTrue(result["outcomeUnknown"])

    def test_http_failures_and_ambiguous_connection_never_retry_or_log_body(self):
        for status in [302, 401, 403, 409, 503]:
            sender = Mock(return_value=(status, b"private response"))
            result = send_snapshot(self.envelope, "id", "secret", send=sender)
            self.assertFalse(result["ok"]); self.assertEqual(result["httpStatus"], status)
            self.assertNotIn("private response", str(result)); self.assertEqual(sender.call_count, 1)
        sender = Mock(side_effect=OSError("secret message"))
        result = send_snapshot(self.envelope, "id", "secret", send=sender)
        self.assertTrue(result["outcomeUnknown"]); self.assertNotIn("secret message", str(result))
        self.assertEqual(sender.call_count, 1)

    @patch("tools.social.rss_review_sync_sender.http.client.HTTPSConnection")
    def test_fixed_https_endpoint_no_redirect_following(self, factory):
        connection = factory.return_value
        connection.getresponse.return_value.status = 302
        self.assertEqual(transport(b"{}", "id", "secret"), (302, b""))
        self.assertEqual(factory.call_args.args[:2], (HOST, 443))
        self.assertEqual(connection.request.call_args.args, ("POST", PATH))
        self.assertEqual(connection.request.call_count, 1)
        connection.close.assert_called_once()

    @patch("tools.social.rss_review_sync_sender.http.client.HTTPSConnection")
    def test_receipt_size_and_content_type(self, factory):
        response = factory.return_value.getresponse.return_value
        response.status = 200; response.getheader.return_value = "text/html"
        with self.assertRaises(ContractError): transport(b"{}", "id", "secret")
        response.getheader.return_value = "application/json"; response.read.return_value = b"x"*(MAX_RECEIPT+1)
        with self.assertRaises(ContractError): transport(b"{}", "id", "secret")


if __name__ == "__main__": unittest.main()
