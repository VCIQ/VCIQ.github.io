"""Exact-request replay acceptance; all identities and transports are synthetic."""
import contextlib
import copy
import io
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools.social.contracts import ContractError
from tools.social.rss_review_snapshot import build_snapshot, canonical
from tools.social.rss_review_sync_preview import sync_preview
from tools.social import rss_review_sync_sender as sender
from tools.wechat_rss_validation_run import main as cli_main, ROOT
from tests.test_rss_review_snapshot import fixtures, TIME


class SyncRepeatTests(unittest.TestCase):
    def setUp(self):
        self.envelope = build_snapshot(*fixtures(), generated_at=TIME)
        self.preview = sync_preview(self.envelope)

    def receipt(self, outcome="initialize", **changes):
        return {
            "outcome": outcome, "contentSha256": self.preview["contentSha256"],
            "payloadSha256": self.preview["payloadSha256"],
            "observedOrder": self.preview["generatedOrder"],
            "counts": copy.deepcopy(self.preview["counts"]), "publish": False,
            **changes,
        }

    def test_exact_bytes_are_frozen_once_and_all_legal_first_outcomes_work(self):
        for first_outcome in ("initialize", "replace", "advance_watermark", "unchanged"):
            with self.subTest(first_outcome=first_outcome):
                envelope = copy.deepcopy(self.envelope)
                first = self.receipt(first_outcome)
                if first_outcome in {"advance_watermark", "unchanged"}:
                    first["payloadSha256"] = "f" * 64  # Cloud may retain an older stored payload.
                replay = {**first, "outcome": "unchanged"}
                observed = []

                def send(raw, client_id, secret):
                    observed.append(raw)
                    envelope["payload"]["counts"].clear()
                    envelope["payload"]["generatedAt"] = "changed after preparation"
                    return 200, canonical(first if len(observed) == 1 else replay)

                with patch.object(sender, "prepare_snapshot", wraps=sender.prepare_snapshot) as prepare, \
                     patch.object(sender, "sync_preview", wraps=sender.sync_preview) as preview:
                    result = sender.repeat_snapshot(envelope, "synthetic-id", "synthetic-secret", send=send)
                prepare.assert_called_once()
                preview.assert_called_once()
                self.assertEqual(len(observed), 2)
                self.assertIs(observed[0], observed[1])
                self.assertEqual(observed[0], canonical(self.envelope))
                self.assertTrue(result["ok"])
                self.assertTrue(result["firstWriteConfirmed"])
                self.assertTrue(result["replayVerified"])
                self.assertEqual(result["replayAttempt"]["outcome"], "unchanged")
                self.assertEqual(result["requestAttempts"], 2)
                self.assertFalse(result["publish"])
                self.assertFalse(result["firstOutcomeUnknown"])
                self.assertFalse(result["replayOutcomeUnknown"])
                self.assertNotIn("synthetic-secret", json.dumps(result))

    def test_first_failure_never_sends_a_second_request(self):
        cases = [(status, b"private rejected response") for status in (302, 401, 403, 409, 503)]
        cases += [(200, b"malformed private receipt"),
                  (200, canonical(self.receipt(publish=True))),
                  (200, canonical(self.receipt(contentSha256="f" * 64)))]
        for response in cases:
            with self.subTest(response_status=response[0]):
                send = Mock(return_value=response)
                result = sender.repeat_snapshot(self.envelope, "id", "secret", send=send)
                send.assert_called_once()
                self.assertFalse(result["ok"])
                self.assertFalse(result["firstWriteConfirmed"])
                self.assertFalse(result["replayAttempted"])
                self.assertFalse(result["replayVerified"])
                self.assertFalse(result["replayOutcomeUnknown"])
                self.assertEqual(result["requestAttempts"], 1)
                self.assertNotIn("private", json.dumps(result))
        for failure in (OSError("private connection detail"),
                        sender.CurlTransferError({"failureKind": "timeout", "httpStatus": None})):
            send = Mock(side_effect=failure)
            result = sender.repeat_snapshot(self.envelope, "id", "secret", send=send)
            self.assertEqual(send.call_count, 1)
            self.assertTrue(result["firstOutcomeUnknown"])
            self.assertFalse(result["replayAttempted"])
            self.assertNotIn("private", json.dumps(result))

    def test_replay_failure_preserves_confirmed_first_write(self):
        for response, unknown in [
            ((409, b"private rejected response"), False),
            ((503, b"private server response"), True),
            ((200, b"private malformed receipt"), True),
            (OSError("private connection detail"), True),
        ]:
            send = Mock(side_effect=[(200, canonical(self.receipt())), response])
            result = sender.repeat_snapshot(self.envelope, "id", "secret", send=send)
            self.assertEqual(send.call_count, 2)
            self.assertFalse(result["ok"])
            self.assertTrue(result["cloudWriteConfirmed"])
            self.assertTrue(result["firstWriteConfirmed"])
            self.assertFalse(result["firstOutcomeUnknown"])
            self.assertTrue(result["replayAttempted"])
            self.assertFalse(result["replayVerified"])
            self.assertEqual(result["replayOutcomeUnknown"], unknown)
            self.assertEqual(result["requestAttempts"], 2)
            self.assertNotIn("private", json.dumps(result))

    def test_second_receipt_must_be_unchanged_and_match_all_stored_fields(self):
        later = "2099-01-01T00:00:00.000000000Z"
        for replay in [
            self.receipt("initialize"), self.receipt("replace"),
            self.receipt("advance_watermark"),
            self.receipt("unchanged", payloadSha256="f" * 64),
            self.receipt("unchanged", observedOrder=later),
            self.receipt("unchanged", contentSha256="f" * 64),
            self.receipt("unchanged", counts={}),
            self.receipt("unchanged", publish=True),
        ]:
            send = Mock(side_effect=[(200, canonical(self.receipt())), (200, canonical(replay))])
            result = sender.repeat_snapshot(self.envelope, "id", "secret", send=send)
            self.assertEqual(send.call_count, 2)
            self.assertFalse(result["ok"])
            self.assertTrue(result["firstWriteConfirmed"])
            self.assertFalse(result["replayVerified"])

    def test_user_run_resolves_proxy_reads_credentials_and_exports_only_once(self):
        keychain = Mock(return_value=("synthetic-id", "synthetic-secret"))
        responses = [(200, canonical(self.receipt())), (200, canonical(self.receipt("unchanged")))]
        original_credentials = sender.credentials

        def credentials(environ, *, interactive):
            return original_credentials(environ, interactive=False, keychain=keychain)

        flags = {"VCIQ_RSS_SYNC_LIVE": "confirmed", "VCIQ_RSS_SYNC_KEYCHAIN": "confirmed",
                 "VCIQ_RSS_SYNC_TRANSPORT": "curl", "VCIQ_RSS_SYNC_PROXY": "system"}
        with patch.dict("os.environ", flags, clear=True), \
             patch.object(sender, "resolve_proxy", return_value=("system", "http://127.0.0.1:7890")) as proxy, \
             patch.object(sender, "credentials", side_effect=credentials) as read_credentials, \
             patch.object(sender, "settings", return_value=(Path("synthetic-state"), [])), \
             patch.object(sender, "export_snapshot", return_value=self.envelope) as export, \
             patch.object(sender, "curl_transport", side_effect=responses) as send, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(sender.run(Path("synthetic-state"), repeat_check=True), 0)
        proxy.assert_called_once()
        read_credentials.assert_called_once()
        keychain.assert_called_once()
        export.assert_called_once()
        self.assertEqual(send.call_count, 2)
        self.assertIs(send.call_args_list[0].args[0], send.call_args_list[1].args[0])
        result = json.loads(output.getvalue())
        self.assertTrue(result["replayVerified"])
        self.assertEqual(result["proxyMode"], "system")
        self.assertEqual(result["transport"], "curl")
        self.assertNotIn("synthetic-secret", output.getvalue())

    def test_preparation_error_stops_before_credentials_and_network(self):
        with patch.object(sender, "selected_transport", side_effect=ContractError("rss_sync_proxy_mode_unavailable")), \
             patch.object(sender, "credentials") as credentials, \
             patch.object(sender, "export_snapshot") as export, \
             patch.object(sender, "transport") as send, \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(sender.run(Path("synthetic-state"), repeat_check=True), 2)
        credentials.assert_not_called()
        export.assert_not_called()
        send.assert_not_called()
        result = json.loads(output.getvalue())
        self.assertEqual(result["requestAttempts"], 0)
        self.assertFalse(result["firstWriteConfirmed"])
        self.assertFalse(result["replayAttempted"])
        self.assertFalse(result["replayOutcomeUnknown"])

    def test_cli_exposes_explicit_repeat_action_without_path_or_other_overrides(self):
        with patch.object(sender, "run", return_value=0) as run:
            self.assertEqual(cli_main(["review-sync-repeat-check"]), 0)
        run.assert_called_once_with(ROOT.parent / "social-shadow-v1", repeat_check=True)
        for options in (["--port", "8767"], ["--limit", "1"], ["--run-id", "other"],
                        ["--rss-batch", "other"], ["--budget-name", "other.json"]):
            with patch.object(sender, "run") as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    cli_main(["review-sync-repeat-check", *options])
                self.assertEqual(error.exception.code, 2)
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
