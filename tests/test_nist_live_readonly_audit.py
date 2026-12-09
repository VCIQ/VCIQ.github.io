"""Network-free acceptance tests for the manually invoked NIST RSS audit."""
import json
import unittest
from subprocess import CompletedProcess
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from tools.nist_live_readonly_audit import (
    ROBOTS_URL, EvidenceResponse, collect_nist_readonly_evidence,
    fetch_official_endpoint, fetch_official_endpoint_curl,
)
from tools.nist_official_rss_shadow import FEEDS

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
BATCH = "test-batch-dec-09"
ARTICLE = "https://www.nist.gov/news-events/news/2026/12/test-chip-announcement"
FEED_URLS = list(FEEDS)


def rss(title="NIST chip announcement", url=ARTICLE,
        published="Tue, 08 Dec 2026 12:00:00 +0000"):
    return (
        "<rss version='2.0'><channel>"
        "<item><title>" + escape(title) + "</title>"
        "<link>" + escape(url) + "</link>"
        "<pubDate>" + escape(published) + "</pubDate>"
        "<description>Do not include the description in output</description>"
        "</item></channel></rss>"
    ).encode("utf-8")


class FakeFetch:
    def __init__(self, responses=None):
        default = {
            ROBOTS_URL: EvidenceResponse(
                200, "text/plain; charset=UTF-8",
                b"User-agent: *\nDisallow: /admin/\n",
            ),
            FEED_URLS[0]: EvidenceResponse(200, "application/rss+xml; charset=utf-8", rss()),
            FEED_URLS[1]: EvidenceResponse(200, "application/rss+xml; charset=utf-8", rss()),
        }
        if responses:
            default.update(responses)
        self.responses = default
        self.calls = []

    def __call__(self, url, limit):
        self.calls.append((url, limit))
        return self.responses[url]


class NistLiveAuditTests(unittest.TestCase):
    def run_audit(self, fetch):
        return collect_nist_readonly_evidence(fetch=fetch, now=NOW, batch_id=BATCH)

    def test_strictly_ordered_single_batch_shadow_evidence(self):
        transport = FakeFetch()
        report = self.run_audit(transport)
        self.assertEqual([x[0] for x in transport.calls],
                         [ROBOTS_URL, *FEED_URLS])
        self.assertEqual(report["crawlBatchId"], BATCH)
        self.assertEqual(len(report["feedEvidence"]), 2)
        self.assertEqual(len(report["observations"]), 1)
        for item in report["feedEvidence"]:
            self.assertEqual(item["crawlBatchId"], BATCH)
            self.assertEqual(item["httpStatus"], 200)
            self.assertEqual(len(item["sha256"]), 64)
            self.assertEqual(item["candidateCount"], 1)
            self.assertFalse(item["publicationAllowed"])
        item = report["observations"][0]
        self.assertEqual(item["collection_endpoints"], sorted(FEEDS.values()))
        self.assertEqual(item["crawlBatchId"], BATCH)
        self.assertFalse(item["publishedAtVerified"])
        self.assertFalse(item["bodyVerified"])
        self.assertFalse(item["publicationAllowed"])
        self.assertFalse(report["productionSourceStatusUpdated"])
        self.assertFalse(report["originalSourceRecovered"])
        self.assertNotIn("description", json.dumps(report))
        self.assertNotIn("Do not include the description in output", json.dumps(report))

    def test_robots_403_stops_before_accessing_feeds(self):
        transport = FakeFetch({
            ROBOTS_URL: EvidenceResponse(403, "text/plain", b"blocked"),
        })
        with self.assertRaisesRegex(ValueError, "robots policy unavailable"):
            self.run_audit(transport)
        self.assertEqual([x[0] for x in transport.calls], [ROBOTS_URL])

    def test_robots_restriction_stops_before_accessing_feeds(self):
        transport = FakeFetch({
            ROBOTS_URL: EvidenceResponse(
                200, "text/plain", b"User-agent: *\nDisallow: /news-events/\n",
            ),
        })
        with self.assertRaisesRegex(ValueError, "robots disallows"):
            self.run_audit(transport)
        self.assertEqual([x[0] for x in transport.calls], [ROBOTS_URL])

    def test_unknown_robots_policy_fails_closed(self):
        for data in (b"", b"# missing user agent\n", b"<html>Challenge</html>", b"# User-agent: *\n", b"User-agent: OtherBot\nDisallow: /admin/\n"):
            with self.subTest(data=data):
                transport = FakeFetch({
                    ROBOTS_URL: EvidenceResponse(200, "text/plain", data),
                })
                with self.assertRaises(ValueError):
                    self.run_audit(transport)

    def test_denied_or_challenged_feed_fails_entire_batch(self):
        for value in (
            EvidenceResponse(403, "text/html", b"Forbidden"),
            EvidenceResponse(429, "application/rss+xml", b"<rss/>"),
            EvidenceResponse(200, "text/html", b"<html>WAF challenge</html>"),
            EvidenceResponse(200, "application/rss+xml", b"<html>WAF challenge</html>"),
            EvidenceResponse(200, "application/rss+xml", b""),
        ):
            with self.subTest(value=value):
                transport = FakeFetch({FEED_URLS[0]: value})
                with self.assertRaises(ValueError):
                    self.run_audit(transport)
                self.assertEqual([x[0] for x in transport.calls],
                                 [ROBOTS_URL, FEED_URLS[0]])

    def test_event_and_future_news_are_filtered_not_published(self):
        events = rss(
            title="Future workshop",
            url="https://www.nist.gov/news-events/events/2027/02/workshop",
            published="Wed, 24 Feb 2027 00:00:00 -0500",
        )
        future = rss(
            title="Unreleased news",
            url="https://www.nist.gov/news-events/news/2026/12/future",
            published="Thu, 10 Dec 2026 12:00:00 +0000",
        )
        transport = FakeFetch({
            FEED_URLS[0]: EvidenceResponse(200, "application/rss+xml", events),
            FEED_URLS[1]: EvidenceResponse(200, "application/rss+xml", future),
        })
        report = self.run_audit(transport)
        self.assertEqual(report["observations"], [])
        self.assertEqual(report["feedEvidence"][0]["classificationCounts"],
                         {"event_not_news": 1})
        self.assertEqual(report["feedEvidence"][1]["classificationCounts"],
                         {"future_feed_date": 1})
        self.assertFalse(report["publicationAllowed"])

    def test_invalid_context_and_external_endpoint_denied(self):
        with self.assertRaises(ValueError):
            collect_nist_readonly_evidence(
                fetch=FakeFetch(), now=NOW.replace(tzinfo=None), batch_id=BATCH
            )
        with self.assertRaises(ValueError):
            collect_nist_readonly_evidence(
                fetch=FakeFetch(), now=NOW, batch_id=""
            )
        with self.assertRaises(ValueError):
            fetch_official_endpoint("https://example.org/rss.xml", 1000)


    def test_system_curl_trust_mode_uses_strict_flags_and_bound(self):
        commands = []
        def runner(command, **kwargs):
            commands.append((command, kwargs))
            return CompletedProcess(
                command, 0, stdout=b"User-agent: *\nDisallow: /admin/\n",
                stderr=b"\nVCIQ_HTTP_CODE=200\nVCIQ_CONTENT_TYPE=text/plain; charset=UTF-8\n",
            )
        value = fetch_official_endpoint_curl(ROBOTS_URL, 1000, runner=runner)
        self.assertEqual(value.status, 200)
        self.assertEqual(value.content_type, "text/plain; charset=UTF-8")
        command, kwargs = commands[0]
        self.assertEqual(command[:2], ["/usr/bin/curl", "--disable"])
        for flag in ("--fail", "--max-redirs", "--max-filesize", "--proto"):
            self.assertIn(flag, command)
        for forbidden in ("--insecure", "-k", "--location", "-L", "--retry-all-errors"):
            self.assertNotIn(forbidden, command)
        self.assertEqual(kwargs, {"capture_output": True, "timeout": 20, "check": False})

    def test_system_curl_mode_fails_closed_on_redirect_block_or_bad_metadata(self):
        for result in (
            CompletedProcess([], 0, b"redirect", b"VCIQ_HTTP_CODE=302\nVCIQ_CONTENT_TYPE=text/html\n"),
            CompletedProcess([], 22, b"blocked", b"VCIQ_HTTP_CODE=403\nVCIQ_CONTENT_TYPE=text/html\n"),
            CompletedProcess([], 0, b"ok", b"bad metadata"),
            CompletedProcess([], 0, b"12345", b"VCIQ_HTTP_CODE=200\nVCIQ_CONTENT_TYPE=text/plain\n"),
        ):
            with self.subTest(result=result):
                with self.assertRaises(ValueError):
                    fetch_official_endpoint_curl(
                        ROBOTS_URL, 4,
                        runner=lambda command, **kwargs: result,
                    )
        with self.assertRaises(ValueError):
            fetch_official_endpoint_curl(
                "https://example.org/rss.xml", 1000,
                runner=lambda command, **kwargs: None,
            )



if __name__ == "__main__":
    unittest.main()
