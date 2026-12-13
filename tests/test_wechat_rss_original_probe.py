"""Offline probe tests: real quota/stop journals and PublicTransport, fake sockets."""
import copy
import hashlib
import io
import json
import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from tools.social import wechat_rss_original_probe as probe
from tools.social.adapters.wechat_transport import FetchError, PublicTransport
from tools.social.batch import write_private
from tools.social.contracts import ContractError, PLATFORMS
from tools.social.scheduler_state import SchedulerStore, read_state
from tools.social.shadow_state import load, run_lock, save

NOW = datetime(2026, 12, 6, 3, 0, tzinfo=UTC)
BIZ = "Mzk0OTYwNzc3NQ=="
TITLE = "DeepSeek 开源生产级昇腾推理代码"
PUBLISHED = "2026-12-01T12:22:00+00:00"


def sample(number=1, *, http=False):
    return {"id": f"{number:024x}", "sourceId": "wechat-rss-deepseek", "title": TITLE,
            "url": f"{'http' if http else 'https'}://mp.weixin.qq.com/s?__biz={BIZ}&mid={2247485900+number}&idx=1&sn=private-share-hash"
                   + ("&chksm=retained-private#rd" if http else ""),
            "expectedAccountNames": ["DeepSeek"], "publishedAt": PUBLISHED,
            "observedBiz": BIZ, "originalVerified": False, "factVerified": False}


def page(*, biz=True, title=TITLE, account="DeepSeek", published=PUBLISHED):
    return ('<!doctype html><html><head><meta property="og:title" content="' + title
            + '"><meta property="article:published_time" content="' + published
            + '"></head><body><h1 id="activity-name">' + title
            + '</h1><a id="js_name">' + account + '</a><div id="js_content"><p>独立原文正文。</p></div>'
            + ('<script>var biz = "' + BIZ + '";</script>' if biz else "") + '</body></html>')


class FakeReply:
    def __init__(self, status=200, body="", headers=None):
        self.status = status
        self.headers = headers or {}
        self.data = io.BytesIO(body.encode())

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read(self, length):
        return self.data.read(length)


class FakeNetwork:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.closed = 0

    def connection(self, host, **kwargs):
        if not self.replies:
            raise AssertionError("unexpected HTTP attempt")
        reply = self.replies.pop(0)
        network = self

        class Connection:
            sock = None

            def request(self, method, path, headers):
                network.calls.append((host, method, path))

            def getresponse(self):
                return reply

            def close(self):
                network.closed += 1
        return Connection()

    def transport(self, **kwargs):
        return PublicTransport(**kwargs, connection_factory=self.connection)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        (self.repo / "tools").mkdir()
        self.root = Path(self.temp.name) / "state"
        self.root.mkdir(mode=0o700)
        self.runtime_file = self.root / "runtime.json"
        self.samples_file = self.root / "samples.json"
        self.grant_file = self.root / "grant.json"
        self.runtime = {"schemaVersion": 1, "kind": "runtime_config", "enabled": False, "mode": "shadow",
                        "publish": False, "platforms": {name: {"enabled": False} for name in PLATFORMS},
                        "stateDir": str(self.root), "profileRoot": str(self.root / "profiles"),
                        "mediacrawlerDir": None, "interactiveAuthAllowed": False}
        self.grant = {"windowStart": "2026-12-06T02:00:00+00:00", "windowEnd": "2026-12-06T04:00:00+00:00",
                      "combinedMaxRequests": 8, "productionReservedRequests": 0}
        self.put(self.runtime_file, self.runtime)
        self.put(self.samples_file, [sample()])
        self.put(self.grant_file, self.grant)
        self.put(self.root / "shadow.stop", b'{"stop":true}\n')
        self.mono = 10.0
        self.patches = [
            patch.object(probe, "ROOT", self.repo),
            patch("socket.getaddrinfo", side_effect=AssertionError("offline test: DNS forbidden")),
            patch("socket.create_connection", side_effect=AssertionError("offline test: network forbidden")),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def put(self, path, value):
        if not isinstance(value, bytes):
            value = (json.dumps(value, ensure_ascii=False) + "\n").encode()
        path.write_bytes(value)
        path.chmod(0o600)

    def sleep(self, delay):
        self.mono += delay

    def run_probe(self, *, live=False, replies=()):
        network = FakeNetwork(replies)
        result = probe.run_once(state_dir=self.root, runtime_file=self.runtime_file,
                                samples_file=self.samples_file, grant_file=self.grant_file, live=live,
                                clock=lambda: NOW + timedelta(seconds=self.mono - 10),
                                monotonic=lambda: self.mono, sleep=self.sleep,
                                transport_factory=network.transport)
        return result, network

    def assert_baseline(self):
        self.assertEqual((self.root / "shadow.stop").read_bytes(), b'{"stop":true}\n')
        self.assertEqual(json.loads(self.runtime_file.read_text()), self.runtime)

    def test_default_preview_is_read_only_and_keeps_http_candidate_distinct(self):
        rows = [sample(http=True)]
        self.put(self.samples_file, rows)
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        result, network = self.run_probe()
        self.assertEqual(result["status"], "preview")
        self.assertFalse(result["writesPerformed"])
        self.assertEqual(network.calls, [])
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
        self.assertEqual(rows, json.loads(self.samples_file.read_text()))
        item = result["samples"][0]
        self.assertEqual(item["inputScheme"], "http")
        self.assertEqual(item["probeTargetDerivation"],
                         ["independent-https-target", "fragment-omitted-from-probe-target"])
        self.assertTrue(item["canonicalUrl"].startswith("https://mp.weixin.qq.com/s?"))
        self.assertNotIn("sn=", json.dumps(result))

    def test_independent_page_fields_are_all_required_and_facts_stay_false(self):
        expected, _ = probe.prepare_samples([sample()])[0]
        good = probe.inspect_original(page(), expected, NOW)
        self.assertTrue(good["originalVerified"])
        self.assertFalse(good["factVerified"])
        for body, missing in ((page(biz=False), "biz"), (page(title="另一个标题"), "title"),
                              (page(account="芯东西"), "account"),
                              (page(published="2026-11-01T12:22:00+00:00"), "publishedDay")):
            with self.subTest(missing=missing):
                result = probe.inspect_original(body, expected, NOW)
                self.assertFalse(result["originalVerified"])
                self.assertFalse(result["matches"][missing])
                self.assertFalse(result["factVerified"])
        conflicting = page().replace("</body>", '<script>var biz="OtherBiz==";</script></body>')
        self.assertFalse(probe.inspect_original(conflicting, expected, NOW)["matches"]["biz"])

    def test_live_read_produces_immutable_private_journals_and_no_rss_mutation(self):
        self.put(self.samples_file, [sample(), sample(2, http=True)])
        original = self.samples_file.read_bytes()
        result, network = self.run_probe(live=True, replies=[FakeReply(body=page()), FakeReply(body=page())])
        self.assertTrue(result["ok"])
        self.assertEqual(result["requests"], 2)
        self.assertEqual(result["quotaDebits"], 2)
        self.assertEqual(result["originalVerified"], 2)
        self.assertFalse(result["factVerified"])
        self.assertFalse(result["rssObservationsChanged"])
        self.assertEqual(len(network.calls), 2)
        self.assertTrue(all(host == "mp.weixin.qq.com" for host, _, _ in network.calls))
        self.assertEqual(self.samples_file.read_bytes(), original)
        folder = self.root / Path(result["receiptPath"]).parent
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual(folder.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual((folder / "input.json").read_bytes(), original)
        self.assertEqual(result["inputSha256"], hashlib.sha256(original).hexdigest())
        for name in ("intent.json", "receipt.json"):
            saved = (folder / name).read_text()
            self.assertNotIn("private-share-hash", saved)
            self.assertNotIn("sn=", saved)
            self.assertNotIn("chksm=", saved)
            self.assertEqual(os.stat(folder / name).st_mode & 0o777, 0o600)
        with self.assertRaisesRegex(ContractError, "original_probe_already_recorded"):
            self.run_probe(live=True, replies=[FakeReply(body=page())])
        # Harmless input formatting does not create a replay token.
        self.put(self.samples_file, json.dumps(json.loads(original), indent=2).encode())
        with self.assertRaisesRegex(ContractError, "original_probe_already_recorded"):
            self.run_probe()
        self.assert_baseline()

    def test_allowed_redirect_has_exactly_one_request_and_no_second_debit(self):
        location = sample(9)["url"]
        result, network = self.run_probe(live=True, replies=[FakeReply(302, headers={"Location": location})])
        self.assertEqual(result["samples"][0]["errorCode"], "ORIGINAL_REDIRECT_NOT_REQUESTED")
        self.assertFalse(result["samples"][0]["redirectFollowed"])
        self.assertEqual(result["requests"], 1)
        self.assertEqual(result["quotaDebits"], 1)
        self.assertEqual(len(network.calls), 1)
        self.assert_baseline()

    def test_unsafe_redirect_stops_whole_probe_without_requesting_destination(self):
        cases = (
            ("http://mp.weixin.qq.com/s?token=secret-location", "SCHEME"),
            ("https://outside.invalid/path?token=secret-location", "HOST"),
            ("https://mp.weixin.qq.com/mp/restricted?token=secret-location", "PATH"),
            ("https://mp.weixin.qq.com:443/s?token=secret-location", "AUTHORITY"),
            ("https://[broken?token=secret-location", "FORMAT"),
        )
        for index, (location, category) in enumerate(cases):
            with self.subTest(category=category):
                self.put(self.samples_file, [sample(index * 2 + 1), sample(index * 2 + 2)])
                result, network = self.run_probe(live=True, replies=[
                    FakeReply(302, headers={"Location": location})])
                self.assertEqual(result["status"], "stopped")
                self.assertEqual(result["stopReason"], "UNSAFE_DESTINATION")
                self.assertEqual(result["samples"][1]["status"], "not_requested")
                self.assertEqual(result["samples"][1]["requests"], 0)
                self.assertEqual(result["requests"], 1)
                self.assertEqual(result["quotaDebits"], 1)
                self.assertEqual(len(network.calls), 1)
                self.assertFalse(result["samples"][0]["redirectFollowed"])
                self.assertEqual(result["samples"][0]["destinationFailureClass"], category)
                self.assertEqual(result["samples"][0]["destinationFailureStage"], "redirect")
                receipt = (self.root / result["receiptPath"]).read_text()
                self.assertNotIn("secret-location", receipt)
                self.assertNotIn(location, receipt)
                self.assertNotIn("token=", receipt)
                with self.assertRaisesRegex(ContractError, "original_probe_already_recorded"):
                    self.run_probe(live=True)
                self.assert_baseline()

    def test_rejected_input_has_diagnostic_without_network_or_quota(self):
        network = FakeNetwork([])
        debits = []
        transport = network.transport(before_request=lambda: debits.append(1),
                                      deadline=100, monotonic=lambda: 10,
                                      sleep=lambda _: None)
        with self.assertRaises(FetchError) as caught:
            transport.get("https://outside.invalid/path?token=secret-input")
        self.assertEqual(caught.exception.code, "UNSAFE_DESTINATION")
        self.assertEqual(caught.exception.destination_class, "HOST")
        self.assertEqual(caught.exception.destination_stage, "input")
        self.assertNotIn("secret-input", str(caught.exception))
        self.assertEqual(network.calls, [])
        self.assertEqual(transport.requests, 0)
        self.assertEqual(debits, [])

    def test_diagnostic_constructor_discards_non_enum_values_and_unrelated_errors(self):
        for value in ("https://outside.invalid/?token=secret", {"token": "secret"}, ["secret"]):
            error = FetchError("schema_error", "UNSAFE_DESTINATION",
                               destination_class=value, destination_stage=value)
            self.assertIsNone(error.destination_class)
            self.assertIsNone(error.destination_stage)
            self.assertEqual(str(error), "UNSAFE_DESTINATION")
        error = FetchError("network_error", "NETWORK_ERROR",
                           destination_class="HOST", destination_stage="redirect")
        self.assertIsNone(error.destination_class)
        self.assertIsNone(error.destination_stage)

    def test_captcha_persists_verification_pause_and_stops_all_remaining_samples(self):
        self.put(self.samples_file, [sample(), sample(2)])
        result, network = self.run_probe(live=True, replies=[FakeReply(body="当前环境存在异常，请输入验证码")])
        self.assertEqual(result["stopReason"], "ORIGINAL_VERIFICATION_REQUIRED")
        self.assertEqual(result["samples"][1]["status"], "not_requested")
        self.assertEqual(len(network.calls), 1)
        pause = read_state(self.root, repo_roots=(self.repo,))["platforms"]["wechat"]
        self.assertEqual(pause["pauseReason"], "verification")
        self.assertIsNone(pause["pauseUntil"])
        self.put(self.samples_file, [sample(3)])
        with self.assertRaisesRegex(ContractError, "original_probe_platform_paused"):
            self.run_probe(live=True)
        self.assert_baseline()

    def test_http_rate_limit_preserves_retry_after_and_ends_probe(self):
        self.put(self.samples_file, [sample(), sample(2)])
        result, network = self.run_probe(live=True, replies=[FakeReply(429, headers={"Retry-After": "1200"})])
        self.assertEqual(result["stopReason"], "HTTP_RATE_LIMIT")
        self.assertEqual(len(network.calls), 1)
        pause = read_state(self.root, repo_roots=(self.repo,))["platforms"]["wechat"]
        self.assertEqual(pause["pauseReason"], "rate_limit")
        self.assertEqual(datetime.fromisoformat(pause["pauseUntil"]), NOW + timedelta(seconds=1200))
        self.assert_baseline()

    def test_auth_response_is_an_indefinite_pause(self):
        result, network = self.run_probe(live=True, replies=[FakeReply(401)])
        self.assertEqual(result["stopReason"], "HTTP_AUTH_REQUIRED")
        self.assertEqual(len(network.calls), 1)
        pause = read_state(self.root, repo_roots=(self.repo,))["platforms"]["wechat"]
        self.assertEqual(pause["pauseReason"], "auth")
        self.assertIsNone(pause["pauseUntil"])
        self.assert_baseline()

    def test_existing_lease_blocks_before_any_new_intent_or_network(self):
        with SchedulerStore(self.root, repo_roots=(self.repo,)) as store:
            store.db.execute("INSERT INTO social_platform_state VALUES(?,?,?,?,?)",
                             ("wechat", "existing-attempt", (NOW + timedelta(minutes=10)).isoformat(), None, None))
        with self.assertRaisesRegex(ContractError, "original_probe_active_lease"):
            self.run_probe(live=True)
        self.assertFalse((self.root / "wechat-rss-original-probes").exists())
        self.assert_baseline()

    def test_exhausted_shared_quota_never_opens_connection(self):
        self.grant["combinedMaxRequests"] = 1
        self.put(self.grant_file, self.grant)
        with SchedulerStore(self.root, repo_roots=(self.repo,)) as store:
            store.consume_request(self.grant, "earlier-search-attempt", NOW)
        result, network = self.run_probe(live=True)
        self.assertEqual(result["stopReason"], "REQUEST_BUDGET_EXHAUSTED")
        self.assertEqual(result["requests"], 0)
        self.assertEqual(result["quotaDebits"], 0)
        self.assertEqual(network.calls, [])
        self.assert_baseline()

    def test_stop_and_runtime_baselines_and_run_lock_are_mandatory(self):
        self.runtime["platforms"]["wechat"]["enabled"] = True
        self.put(self.runtime_file, self.runtime)
        with self.assertRaisesRegex(ContractError, "original_probe_disabled_runtime_required"):
            self.run_probe(live=True)
        self.runtime["platforms"]["wechat"]["enabled"] = False
        self.put(self.runtime_file, self.runtime)
        with run_lock(self.root, (self.repo,)):
            with self.assertRaisesRegex(ContractError, "shadow_run_busy"):
                self.run_probe(live=True)
        self.assert_baseline()
        self.put(self.root / "shadow.stop", b'{"stop":false}\n')
        with self.assertRaisesRegex(ContractError, "bounded_stop_marker_required"):
            self.run_probe()

    def test_max_eight_unique_safe_samples(self):
        self.assertEqual(len(probe.prepare_samples([sample(n) for n in range(1, 9)])), 8)
        with self.assertRaisesRegex(ContractError, "sample_count"):
            probe.prepare_samples([sample(n) for n in range(1, 10)])
        with self.assertRaisesRegex(ContractError, "duplicate_target"):
            probe.prepare_samples([sample(), sample()])
        for url in ("https://outside.invalid/s", sample()["url"] + "#other",
                    sample()["url"].replace("mp.weixin.qq.com", "mp.weixin.qq.com:443")):
            row = sample()
            row["url"] = url
            with self.assertRaisesRegex(ContractError, "original_probe_url"):
                probe.prepare_samples([row])

    def test_external_pause_only_extends_and_never_changes_lease(self):
        with SchedulerStore(self.root, repo_roots=(self.repo,)) as store:
            lease = (NOW + timedelta(minutes=5)).isoformat()
            store.db.execute("INSERT INTO social_platform_state VALUES(?,?,?,?,?)",
                             ("wechat", "do-not-touch", lease, None, None))
            store.note_external_pause("wechat", "rate_limit", NOW, retry_after=900)
            first = store.snapshot()["platforms"]["wechat"]
            store.note_external_pause("wechat", "rate_limit", NOW, retry_after=60)
            self.assertEqual(store.snapshot()["platforms"]["wechat"], first)
            store.note_external_pause("wechat", "rate_limit", NOW, retry_after=1800)
            second = store.snapshot()["platforms"]["wechat"]
            self.assertGreater(second["pauseUntil"], first["pauseUntil"])
            store.note_external_pause("wechat", "verification", NOW)
            store.note_external_pause("wechat", "rate_limit", NOW, retry_after=9999)
            final = store.snapshot()["platforms"]["wechat"]
            self.assertEqual(final["pauseReason"], "verification")
            self.assertIsNone(final["pauseUntil"])
            self.assertEqual(final["leaseAttemptId"], "do-not-touch")
            self.assertEqual(final["leaseUntil"], lease)
            for reason, retry in (("network", 0), ("rate_limit", -1), ("auth", True)):
                with self.assertRaisesRegex(ContractError, "invalid_external_pause"):
                    store.note_external_pause("wechat", reason, NOW, retry_after=retry)
            self.assertEqual(store.snapshot()["platforms"]["wechat"], final)


if __name__ == "__main__":
    unittest.main()
