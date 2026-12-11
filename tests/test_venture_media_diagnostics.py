"""Production discovery diagnostics do not grant publication permission."""
import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from datetime import date
from unittest.mock import patch

from tools import venture_media_runtime as runtime
from tools import venture_media_sources as strict
from tools.venture_media_transport import PublicTransport
from test_venture_media_pedaily_sector import (
    SPEC, Crawler, FakeTransport, link, detail_html, HOME, ROOT, COMPANIES, DETAIL, TITLE,
)


class DiscoveryDiagnosticsTests(unittest.TestCase):
    def test_counts_existing_candidate_decisions_without_changing_audit(self):
        unrelated = HOME + "202612/580001.shtml"
        pages = {root: "<div>no more</div>" for root in strict.PEDAILY_SECTOR_ROOTS}
        pages.update({HOME: link(DETAIL, TITLE) + link(unrelated, "无关报道"),
                      ROOT: link(DETAIL, TITLE), DETAIL: detail_html()})
        audit = []
        rows, receipt = runtime.collect_verified_documents(
            SPEC, Crawler, COMPANIES, FakeTransport(pages), date(2026, 12, 10),
            audit=lambda *a, **k: audit.append(a[4]), clock=lambda: 0,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(receipt["candidateDecisions"], {
            "no-watchlist-title-mention": 1, "duplicate-url": 1, "parser-accepted": 1,
        })
        self.assertCountEqual(audit, list(receipt["candidateDecisions"]))
        self.assertEqual(receipt["detailAttempts"], 1)

    def test_robots_denial_is_distinct_from_an_empty_scan(self):
        def runner(args, **kwargs):
            url = args[-1]
            data = f"denied\nVCIQ_CURL_META\t403\ttext/html\t{url}".encode()
            return subprocess.CompletedProcess(args, 0, data, b"")
        transport = PublicTransport(runner=runner)
        rows, receipt = runtime.collect_verified_documents(
            SPEC, Crawler, COMPANIES, transport, date(2026, 12, 10),
            audit=lambda *a, **k: None, clock=lambda: 0,
        )
        diagnostic = runtime._discovery_diagnostic(SPEC, receipt, transport, "empty", 0, 0)
        self.assertEqual(rows, [])
        self.assertEqual(diagnostic["robotsHttpStatuses"], {"403": 1})
        self.assertEqual(diagnostic["pageHttpStatuses"], {})
        self.assertEqual(diagnostic["requestCount"], 1)
        self.assertEqual(diagnostic["errorKinds"], ["robots_unavailable"])

    def test_log_is_redacted_and_retains_original_status(self):
        class Receipts:
            receipts = [{"url": "https://example.invalid/?secret=private_marker",
                         "httpStatus": 200, "curlExit": 0}]
        receipt = {"discovered": 1, "detailAttempts": 1, "verified": 0,
                   "candidateDecisions": {"detail-parse-rejected": 1},
                   "errors": ["unrecognized private_marker", "transport_error: private_marker"]}
        base = {"status": "empty", "scanned": 0, "accepted": 0}
        stdout = io.StringIO()
        with patch.object(runtime, "configured_companies", return_value=COMPANIES), \
             patch.object(runtime, "PublicTransport", return_value=Receipts()), \
             patch.object(runtime, "collect_verified_documents", return_value=([], receipt)), \
             patch.object(runtime, "_record_final_selection"), redirect_stdout(stdout):
            rows, status = runtime.crawl_with_venture_media(SPEC, "bot", Crawler, lambda *a: ([], base))
        line = stdout.getvalue().strip()
        self.assertTrue(line.startswith("Venture media discovery: "))
        self.assertNotIn("private_marker", line)
        self.assertNotIn("https://", line)
        diagnostic = json.loads(line.split(": ", 1)[1])
        self.assertEqual(diagnostic["errorKinds"], ["other-error", "transport_error"])
        self.assertEqual(diagnostic["candidateDecisions"], {"detail-parse-rejected": 1})
        self.assertEqual(diagnostic["pageHttpStatuses"], {"200": 1})
        self.assertFalse(diagnostic["discoveryComplete"])
        self.assertEqual(rows, [])
        self.assertEqual(status["status"], "empty")
        self.assertEqual(status["accepted"], 0)
        self.assertEqual(status["ventureMediaDiscovery"], receipt)

    def test_missing_transport_is_unknown_not_zero(self):
        result = runtime._discovery_diagnostic(
            SPEC, {"errors": ["invalid-prelisting-company-count"]}, None, "error", 0, 0,
        )
        self.assertIsNone(result["requestCount"])
        self.assertIsNone(result["verified"])
        self.assertEqual(result["errorKinds"], ["invalid-prelisting-company-count"])


if __name__ == "__main__":
    unittest.main()
