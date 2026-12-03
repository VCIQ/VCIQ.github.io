"""Regression tests for opt-in subprocess isolation."""
import json
import subprocess
import unittest
from unittest.mock import patch

from tools import audit_retention_isolated_sources as iso
from tools.audit_article_retention_live import capture_exit_code
from tools import article_candidate_ledger as audit


class IsolatedSourceTests(unittest.TestCase):
    def result(self, sid):
        return {"sourceId": sid, "articles": [{"id": "one"}],
                "status": {"id": sid, "status": "ok", "accepted": 1, "failed": 0},
                "rawCandidates": [{"sourceId": sid, "parserDecision": "parser-accepted"}],
                "adapterDecisions": []}

    def test_timeout_does_not_discard_completed_other_worker(self):
        specs = [{"id": "slow"}, {"id": "fast"}]
        calls = []
        def run(*args, **kwargs):
            sid = json.loads(kwargs["input"])["spec"]["id"]
            calls.append(sid)
            self.assertEqual(kwargs["timeout"], 5)
            self.assertNotIn("VCIQ_CANDIDATE_LEDGER", kwargs["env"])
            if sid == "slow":
                raise subprocess.TimeoutExpired(args[0], 5, output="incomplete data")
            return subprocess.CompletedProcess(args[0], 0, json.dumps(self.result(sid)))
        ledger = audit.CandidateLedger("2026-12-03T03:00:00Z")
        with patch.object(iso.subprocess, "run", side_effect=run):
            articles, statuses, errors = iso.collect_isolated(specs, "agent", ledger, 5)
        self.assertCountEqual(calls, ["slow", "fast"])
        self.assertEqual(articles, [{"id": "one"}])
        self.assertEqual(ledger.raw_candidates, self.result("fast")["rawCandidates"])
        self.assertEqual(errors, ["slow: source-deadline-exceeded"])
        self.assertEqual(statuses[1]["shadowIsolationFailure"], "source-deadline-exceeded")
        self.assertEqual(statuses[1]["status"], "error")
        self.assertEqual(statuses[0]["accepted"], 1)

    def test_wrong_identity_and_bad_counts_are_rejected(self):
        spec = {"id": "one"}
        wrong = self.result("other")
        bad_count = self.result("one")
        bad_count["status"]["accepted"] = 2
        for result in (wrong, bad_count):
            with patch.object(iso.subprocess, "run", return_value=subprocess.CompletedProcess(
                    [], 0, json.dumps(result))):
                actual = iso.collect_one(spec, "agent", "2026-12-03T03:00:00Z", 5)
            self.assertEqual(actual["articles"], [])
            self.assertEqual(actual["status"]["shadowIsolationFailure"], "invalid-worker-result")

    def test_worker_refuses_config_drift_before_collecting(self):
        selected = {"id": "a", "url": "https://example.com/"}
        request = {"spec": selected, "userAgent": "test", "observedAt": "2026-12-03T03:00:00Z"}
        with patch.object(iso.entry, "main", side_effect=lambda: iso.crawler.main()), \
             patch.object(iso.crawler, "load_config", return_value={
                 "feeds": [{**selected, "url": "https://example.com/changed"}]}), \
             patch.object(iso.crawler, "_crawl_config_source") as collect:
            with self.assertRaisesRegex(ValueError, "specification changed"):
                iso.worker_capture(request)
            collect.assert_not_called()

    def test_worker_uses_runtime_adapter_and_returns_raw_audit(self):
        spec = {"id": "a", "url": "https://example.com/"}
        request = {"spec": spec, "userAgent": "test", "observedAt": "2026-12-03T03:00:00Z"}
        def collect(selected, user_agent):
            self.assertEqual(selected, spec)
            self.assertEqual(user_agent, "test")
            audit.RAW_ACTIVE.get().raw("a", 1, "title", "https://example.com/a", "keyword-mismatch")
            return [], {"id": "a", "status": "empty", "accepted": 0}
        with patch.object(iso.entry, "main", side_effect=lambda: iso.crawler.main()), \
             patch.object(iso.crawler, "load_config", return_value={"feeds": [spec]}), \
             patch.object(iso.crawler, "_crawl_config_source", side_effect=collect):
            actual = iso.worker_capture(request)
        self.assertTrue(iso.valid_result(actual, "a"))
        self.assertEqual(len(actual["rawCandidates"]), 1)
        self.assertEqual(actual["rawCandidates"][0]["parserDecision"], "keyword-mismatch")
        self.assertIsNone(audit.RAW_ACTIVE.get())

    def test_invalid_deadline_is_rejected(self):
        for value in (0, -1, True, 181, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                iso.validate_deadline(value)

    def test_incomplete_isolated_capture_has_nonzero_exit(self):
        self.assertEqual(capture_exit_code({"passed": True}), 0)
        self.assertEqual(capture_exit_code({"passed": True, "sourceIsolation": {"complete": False}}), 1)
        self.assertEqual(capture_exit_code({"passed": False, "sourceIsolation": {"complete": True}}), 1)

    def test_isolated_capture_source_limit(self):
        with self.assertRaisesRegex(ValueError, "42-source"):
            iso.collect_isolated([{"id": str(i)} for i in range(43)], "agent",
                                 audit.CandidateLedger("2026-12-03T03:00:00Z"), 5)
