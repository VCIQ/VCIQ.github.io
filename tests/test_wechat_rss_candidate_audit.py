"""Offline safety and parsing regressions for the staged WeChat RSS audit.

Every transport call is mocked. Fixtures exercise observable candidate and
health outcomes; no test requests a feed or a WeChat original.
"""
from __future__ import annotations

import copy
import gzip
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch
from xml.sax.saxutils import escape

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import wechat_rss_candidate_audit as audit  # noqa: E402

NOW = datetime(2026, 12, 6, 3, 0, tzinfo=UTC)
FEED = "https://wechat2rss.xlab.app/feed/" + "a" * 40 + ".xml"
LONG = "https://mp.weixin.qq.com/s?__biz=MzExample%3D%3D&mid=12345&idx=1&sn=valid"
SHORT = "https://mp.weixin.qq.com/s/Ab_cd-1234"
SPEC = {"id": "wechat-rss-example", "name": "示例公众号", "url": FEED, "enabled": False}


def rss(items, title="示例公众号"):
    nodes = []
    for entry in items:
        values = {
            "title": "可核验的科研新闻标题",
            "link": LONG,
            "pubDate": "Fri, 04 Dec 2026 08:00:00 +0800",
            **entry,
        }
        children = []
        for key, value in values.items():
            if value is not None:
                children.append("<" + key + ">" + escape(value) + "</" + key + ">")
        nodes.append("<item>" + "".join(children) + "</item>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">'
        "<channel><title>" + escape(title) + "</title>" + "".join(nodes) +
        "</channel></rss>"
    ).encode()


class FakeCurl:
    """Local pipes model bounded subprocess output; no executable or network."""
    def __init__(self, body=b"<rss/>", *, stderr=b"", returncode=0, linger=False):
        stdout_read, stdout_write = os.pipe()
        stderr_read, stderr_write = os.pipe()
        self.stdout = os.fdopen(stdout_read, "rb", buffering=0)
        self.stderr = os.fdopen(stderr_read, "rb", buffering=0)
        self.returncode = None
        self.killed = False
        self.bytes_written = 0
        self._stop = threading.Event()
        self._done = threading.Event()

        def write(fd, value, count=False):
            os.set_blocking(fd, False)
            offset = 0
            while offset < len(value) and not self._stop.is_set():
                try:
                    written = os.write(fd, value[offset:offset + 16 * 1024])
                    offset += written
                    if count:
                        self.bytes_written += written
                except BlockingIOError:
                    self._stop.wait(0.001)

        def worker():
            try:
                write(stdout_write, body, count=True)
                write(stderr_write, stderr)
                if linger:
                    self._stop.wait(5)
            except (BrokenPipeError, OSError):
                pass
            finally:
                os.close(stdout_write)
                os.close(stderr_write)
                self.returncode = -9 if self.killed else returncode
                self._done.set()

        self.thread = threading.Thread(target=worker, daemon=True)
        self.thread.start()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if not self._done.wait(timeout):
            raise subprocess.TimeoutExpired("fake-curl", timeout)
        self.thread.join(timeout=1)
        return self.returncode

    def kill(self):
        self.killed = True
        self._stop.set()


def completed(code=200, body=b"<rss/>", returncode=0, content_type="application/rss+xml", **meta):
    details = {"http_code": code, "content_type": content_type,
               "time_namelookup": 0.1, "time_connect": 0.3,
               "time_appconnect": 0.6, "time_pretransfer": 0.61,
               "time_starttransfer": 0.8, "time_total": 1.8,
               "size_download": len(body), **meta}
    return FakeCurl(body, returncode=returncode,
                    stderr=audit.MARKER + json.dumps(details).encode() + b"\n")


class FeedTransportTests(unittest.TestCase):
    def test_manifest_all_23_original_urls_pass_without_mutation(self):
        manifest = TOOLS.parent / "config" / "wechat_rss_candidates.json"
        config = json.loads(manifest.read_text(encoding="utf-8"))
        before = copy.deepcopy(config)
        self.assertEqual(len(config["feeds"]), 23)
        self.assertTrue(all(audit.approved_feed(s["url"]) for s in config["feeds"]))
        google = next(s for s in config["feeds"] if s["id"] == "wechat-rss-google-developers")
        self.assertEqual(len(google["originalConfiguredUrl"].rsplit("/", 1)[1][:-4]), 39)
        self.assertEqual(len(google["url"].rsplit("/", 1)[1][:-4]), 40)
        self.assertTrue(audit.approved_feed(google["originalConfiguredUrl"]))
        self.assertIn("ginobefun/BestBlogs", google["correctionEvidence"])
        self.assertEqual(config, before)

    def test_unapproved_endpoints_never_invoke_transport(self):
        bad = [
            FEED.replace("https:", "http:"),
            FEED.replace("xlab.app", "xlab.app.evil.example"),
            FEED.replace("https://", "https://user:pass@"),
            FEED.replace("xlab.app/", "xlab.app:444/"),
            FEED + "?token=secret", FEED + "#fragment",
            "https://127.0.0.1/feed/" + "a" * 40 + ".xml",
            "https://wechat2rss.xlab.app/feed/../private.xml",
            "https://raw.githubusercontent.com/other/private/main/feed.xml",
            "https://wechat2rss.xlab.app/feed/" + "a" * 65 + ".xml",
        ]
        with patch.object(audit.subprocess, "Popen") as run:
            for url in bad:
                with self.subTest(url=url):
                    body, health = audit.fetch_feed(url)
                    self.assertEqual(body, b"")
                    self.assertEqual(health["status"], "blocked-url")
                    self.assertEqual(health["requests"], 0)
            run.assert_not_called()

    def test_single_request_retains_tls_and_rejects_redirects(self):
        with patch.object(audit.subprocess, "Popen", return_value=completed()) as run:
            body, health = audit.fetch_feed(FEED)
        run.assert_called_once()
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ["curl", "--disable"])
        self.assertEqual(command[command.index("--retry") + 1], "0")
        self.assertEqual(command[command.index("--max-redirs") + 1], "0")
        self.assertEqual(command[command.index("--proto") + 1], "=https")
        self.assertFalse(set(command) & {"--insecure", "-k", "--location", "-L"})
        self.assertEqual(command[-1], FEED)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(body, b"<rss/>")

    def test_http_failures_are_distinct_and_never_return_candidate_bytes(self):
        for code, expected in [(301, "redirect-blocked"), (302, "redirect-blocked"),
                               (429, "rate-limited"), (500, "http-error")]:
            with self.subTest(code=code):
                with patch.object(audit.subprocess, "Popen", return_value=completed(code)) as run:
                    body, health = audit.fetch_feed(FEED)
                run.assert_called_once()
                self.assertEqual(body, b"")
                self.assertEqual(health["status"], expected)
                self.assertEqual(health["httpStatus"], code)

    def test_tls_timeout_size_dns_failures_do_not_retry(self):
        for code, expected in [(60, "tls-verification-failed"), (28, "timeout"),
                               (63, "response-too-large"), (6, "dns-error")]:
            with self.subTest(code=code):
                with patch.object(audit.subprocess, "Popen",
                                  return_value=completed(0, returncode=code)) as run:
                    body, health = audit.fetch_feed(FEED)
                run.assert_called_once()
                self.assertEqual(body, b"")
                self.assertEqual(health["status"], expected)

    def test_subprocess_timeout_is_caught_without_second_request(self):
        with patch.object(audit.subprocess, "Popen",
                          side_effect=subprocess.TimeoutExpired("curl", 25)) as run:
            body, health = audit.fetch_feed(FEED)
        run.assert_called_once()
        self.assertEqual(body, b"")
        self.assertEqual(health["status"], "transport-error")
        self.assertEqual(health["errorType"], "TimeoutExpired")

    def test_oversize_decompressed_body_is_rejected(self):
        with patch.object(audit.subprocess, "Popen",
                          return_value=completed(body=b"x" * (audit.MAX_BYTES + 1))):
            body, health = audit.fetch_feed(FEED)
        self.assertEqual(body, b"")
        self.assertEqual(health["status"], "response-too-large")

    def test_missing_http_metadata_is_explicit(self):
        response = FakeCurl(b"<rss/>")
        with patch.object(audit.subprocess, "Popen", return_value=response):
            body, health = audit.fetch_feed(FEED)
        self.assertEqual(body, b"")
        self.assertEqual(health["status"], "missing-http-metadata")


class CandidateParsingTests(unittest.TestCase):
    def test_content_encoded_is_used_and_body_is_not_retained(self):
        article_body = "<p>" + "正文资料" * 100 + "</p><script>PRIVATE_SCRIPT</script>"
        result = audit.parse_feed(rss([{"description": "短摘要", "content:encoded": article_body}]), SPEC, NOW)
        row = result["candidates"][0]
        self.assertEqual(row["bodyField"], "content")
        self.assertGreater(row["bodyTextChars"], 200)
        self.assertEqual(result["counts"]["substantiveBodyItems"], 1)
        self.assertEqual(len(row["contentSha256"]), 64)
        serialized = json.dumps(result, ensure_ascii=False)
        self.assertNotIn("PRIVATE_SCRIPT", serialized)
        self.assertNotIn("正文资料", serialized)
        self.assertFalse(row["originalVerified"])
        self.assertFalse(row["factVerified"])

    def test_article_identity_deduplicates_tracking_variants(self):
        result = audit.parse_feed(rss([
            {"link": LONG + "&from=singlemessage"},
            {"link": LONG + "&from=timeline"},
            {"link": LONG.replace("idx=1", "idx=2")},
        ]), SPEC, NOW)
        self.assertEqual(result["rawItems"], 3)
        self.assertEqual(result["uniqueArticleKeys"], 2)
        self.assertEqual(result["counts"]["duplicateArticleItems"], 1)
        self.assertEqual(len(result["candidates"]), 2)

    def test_short_share_links_are_valid_and_deduplicated(self):
        result = audit.parse_feed(rss([{"link": SHORT}, {"link": SHORT + "?from=timeline"}]), SPEC, NOW)
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["articleKey"], "wechat-short:Ab_cd-1234")
        self.assertEqual(result["candidates"][0]["candidateState"], "discovery-candidate")

    def test_duplicate_identity_parameters_are_not_stable_keys(self):
        for suffix in ["&mid=12345", "&idx=2", "&__biz=other", "&sn=another"]:
            with self.subTest(suffix=suffix):
                url = LONG + suffix
                self.assertIsNone(audit.article_key(url))
                result = audit.parse_feed(rss([{"link": url}]), SPEC, NOW)
                row = result["candidates"][0]
                self.assertEqual(row["candidateState"], "review-required")
                self.assertIn("non-durable-or-proxy-link", row["holdReasons"])

    def test_temporary_signed_and_proxy_links_remain_unverified(self):
        links = [
            LONG + "&timestamp=1234&signature=temporary",
            SHORT + "?signature=temporary",
            "https://weixin.sogou.com/link?url=temporary",
        ]
        result = audit.parse_feed(rss([{"link": link} for link in links]), SPEC, NOW)
        self.assertEqual(result["uniqueArticleKeys"], 0)
        self.assertEqual(len(result["candidates"]), 3)
        for row in result["candidates"]:
            self.assertIsNone(row["articleKey"])
            self.assertFalse(row["originalVerified"])
            self.assertEqual(row["candidateState"], "review-required")

    def test_missing_or_timezone_ambiguous_date_is_held(self):
        for value in [None, "not-a-date", "2026-12-04T08:00:00"]:
            with self.subTest(value=value):
                result = audit.parse_feed(rss([{"pubDate": value}]), SPEC, NOW)
                row = result["candidates"][0]
                self.assertIsNone(row["publishedAt"])
                self.assertIn("date-review", row["holdReasons"])
                self.assertEqual(result["freshnessStatus"], "unknown")

    def test_old_publication_is_not_a_transport_failure(self):
        fetch = Mock(return_value=(rss([{"pubDate": "Tue, 01 Sep 2026 08:00:00 +0800"}]),
                                   {"status": "ok", "requests": 1}))
        result = list(audit.run_audit([SPEC], NOW, fetch=fetch))[0]
        self.assertEqual(result["status"], "parsed")
        self.assertEqual(result["transport"]["status"], "ok")
        self.assertEqual(result["feed"]["freshnessStatus"], "older-than-30-days")
        self.assertEqual(result["feed"]["candidates"][0]["candidateState"], "discovery-candidate")

    def test_future_publication_is_held_without_inventing_current_date(self):
        result = audit.parse_feed(rss([{"pubDate": "Tue, 08 Dec 2026 08:00:00 +0800"}]), SPEC, NOW)
        self.assertEqual(result["freshnessStatus"], "future-date")
        self.assertIn("future-date", result["candidates"][0]["holdReasons"])

    def test_atom_prefers_published_over_earlier_updated_node(self):
        raw = (
            '<feed xmlns="http://www.w3.org/2005/Atom"><title>示例公众号</title>'
            '<entry><title>Atom 新闻标题</title>'
            '<updated>2026-12-05T12:00:00Z</updated>'
            '<published>2026-11-01T12:00:00Z</published>'
            '<link rel="self" href="https://example.invalid/feed-entry"/>'
            '<link rel="alternate" href="' + escape(SHORT) + '"/>'
            '<content type="html">&lt;p&gt;公开内容&lt;/p&gt;</content>'
            '</entry></feed>'
        ).encode()
        result = audit.parse_feed(raw, SPEC, NOW)
        row = result["candidates"][0]
        self.assertEqual(result["format"], "feed")
        self.assertEqual(row["url"], SHORT)
        self.assertEqual(row["publishedAt"], "2026-11-01T12:00:00+00:00")
        self.assertEqual(result["freshnessStatus"], "older-than-30-days")

    def test_feed_identity_mismatch_holds_all_rows(self):
        result = audit.parse_feed(rss([{}], title="另一公众号"), SPEC, NOW)
        self.assertEqual(result["identityStatus"], "name-review")
        self.assertIn("feed-name-review", result["candidates"][0]["holdReasons"])

    def test_empty_feed_is_distinct_from_network_error(self):
        fetch = Mock(return_value=(rss([]), {"status": "ok", "requests": 1}))
        result = list(audit.run_audit([SPEC], NOW, fetch=fetch))[0]
        self.assertEqual(result["status"], "empty-feed")
        self.assertEqual(result["feed"]["rawItems"], 0)

    def test_doctype_and_unsupported_html_are_rejected(self):
        for raw in [
            b'<!DOCTYPE rss [<!ENTITY x "value">]><rss><channel/></rss>',
            b"<html><body>login required</body></html>",
        ]:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    audit.parse_feed(raw, SPEC, NOW)

    def test_item_inspection_cap_is_reported(self):
        result = audit.parse_feed(rss([{}] * (audit.MAX_ITEMS + 1)), SPEC, NOW)
        self.assertEqual(result["rawItems"], audit.MAX_ITEMS + 1)
        self.assertEqual(result["inspectedItems"], audit.MAX_ITEMS)
        self.assertEqual(result["truncatedItems"], 1)


class AuditBoundaryTests(unittest.TestCase):
    def test_each_feed_requested_once_and_source_specs_not_mutated(self):
        specs = [copy.deepcopy(SPEC), {**SPEC, "id": "wechat-rss-second"}]
        before = copy.deepcopy(specs)
        fetch = Mock(return_value=(rss([{}]), {"status": "ok", "requests": 1}))
        reports = list(audit.run_audit(specs, NOW, fetch=fetch))
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(len(reports), 2)
        self.assertEqual(specs, before)
        self.assertTrue(all(not r["productionEnabled"] for r in reports))
        self.assertTrue(all(not r["feed"]["candidates"][0]["originalVerified"] for r in reports))

    def test_cli_preflight_has_no_network_and_leaves_manifest_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "candidates.json"
            original = json.dumps({"feeds": [SPEC]})
            config.write_text(original, encoding="utf-8")
            with patch.object(sys, "argv", ["audit", "--config", str(config)]):
                with patch.object(audit.subprocess, "Popen") as run:
                    out = io.StringIO()
                    with redirect_stdout(out):
                        result = audit.main()
            run.assert_not_called()
            self.assertEqual(result, 0)
            self.assertEqual(json.loads(out.getvalue())["networkRequests"], 0)
            self.assertEqual(config.read_text(encoding="utf-8"), original)

    def test_cli_refuses_live_audit_of_enabled_production_spec(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "candidates.json"
            config.write_text(json.dumps({"feeds": [{**SPEC, "enabled": True}]}), encoding="utf-8")
            with patch.object(sys, "argv", ["audit", "--config", str(config), "--live"]):
                with patch.object(audit.subprocess, "Popen") as run:
                    with self.assertRaisesRegex(ValueError, "disabled"):
                        audit.main()
            run.assert_not_called()


class BoundedStreamingTests(unittest.TestCase):
    def test_small_compressed_transfer_cannot_bypass_decoded_hard_limit(self):
        decoded = b"x" * 100_000
        self.assertLess(len(gzip.compress(decoded)), 2048)
        process = completed(body=decoded, size_download=len(gzip.compress(decoded)))
        admitted = []
        with patch.object(audit, "MAX_BYTES", 2048):
            with patch.object(audit, "READ_CHUNK_BYTES", 1024):
                with patch.object(audit.subprocess, "Popen", return_value=process) as launch:
                    health = audit._stream_curl(FEED, lambda chunk: admitted.append(len(chunk)))
        launch.assert_called_once()
        self.assertEqual(health["status"], "response-too-large")
        self.assertEqual(health["bytes"], 2049)
        self.assertLessEqual(sum(admitted), 2048)
        self.assertEqual(health["decompressedBytesAccepted"], sum(admitted))
        self.assertTrue(process.killed)
        self.assertFalse(process.thread.is_alive())

    def test_large_tencent_sized_feed_is_metadata_only_on_default_live_path(self):
        raw = rss([{"content:encoded": "x" * 4_370_000}])
        self.assertGreater(len(raw), 4_000_000)
        self.assertLess(len(raw), audit.MAX_BYTES)
        process = completed(body=raw, size_download=20_000)
        with patch.object(audit.subprocess, "Popen", return_value=process) as launch:
            with patch.object(audit, "fetch_feed", side_effect=AssertionError("whole response buffered")):
                with patch.object(audit, "parse_feed", side_effect=AssertionError("whole response buffered")):
                    result = list(audit.run_audit([SPEC], NOW))[0]
        launch.assert_called_once()
        self.assertEqual(result["status"], "parsed")
        self.assertEqual(result["feed"]["candidates"][0]["bodyTextChars"], 4_370_000)
        self.assertEqual(result["transport"]["wireBytes"], 20_000)
        self.assertLess(len(json.dumps(result)), 4000)

    def test_item_tree_is_released_between_network_chunks(self):
        parser = audit.StreamingFeedParser(SPEC, NOW)
        parser.feed(b"<rss><channel><title>" + SPEC["name"].encode() + b"</title>")
        item = b"<item><title>news</title><description>" + b"x" * 500_000 + b"</description></item>"
        parser.feed(item)
        self.assertIsNone(parser.target.builder)
        self.assertIsNone(parser.target.item_depth)
        self.assertEqual(len(parser.target.audit.rows), 1)
        self.assertLess(len(json.dumps(parser.target.audit.rows)), 1000)
        parser.feed(item)
        self.assertIsNone(parser.target.builder)
        parser.feed(b"</channel></rss>")
        result = parser.close()
        self.assertEqual(result["rawItems"], 2)

    def test_watchdog_kills_hanging_process_without_retry(self):
        process = FakeCurl(body=b"", linger=True)
        started = time.monotonic()
        with patch.object(audit.subprocess, "Popen", return_value=process) as launch:
            raw, health = audit.fetch_feed(FEED, timeout_seconds=0.05)
        elapsed = time.monotonic() - started
        launch.assert_called_once()
        self.assertEqual(raw, b"")
        self.assertEqual(health["status"], "timeout")
        self.assertEqual(health["timings"]["availability"], "watchdog-only")
        self.assertTrue(process.killed)
        self.assertFalse(process.thread.is_alive())
        self.assertLess(elapsed, 0.5)

    def test_curl_phase_timings_are_distinct(self):
        with patch.object(audit.subprocess, "Popen", return_value=completed()):
            _, health = audit.fetch_feed(FEED)
        timings = health["timings"]
        self.assertEqual(timings["dnsSeconds"], 0.1)
        self.assertEqual(timings["connectSeconds"], 0.2)
        self.assertEqual(timings["tlsSeconds"], 0.3)
        self.assertEqual(timings["firstByteWaitSeconds"], 0.19)
        self.assertEqual(timings["transferSeconds"], 1.0)
        self.assertEqual(timings["curlTotalSeconds"], 1.8)

    def test_curl_timeout_preserves_phase_instead_of_retrying(self):
        cases = [
            ({"time_namelookup": 0, "time_connect": 0, "time_appconnect": 0,
              "time_starttransfer": 0}, "dns-or-connect"),
            ({"time_connect": 0, "time_appconnect": 0, "time_starttransfer": 0}, "connect"),
            ({"time_appconnect": 0, "time_starttransfer": 0}, "tls"),
            ({"time_starttransfer": 0}, "first-byte"),
            ({}, "transfer"),
        ]
        for values, expected in cases:
            with self.subTest(phase=expected):
                process = completed(code=0, returncode=28, time_total=44.75, **values)
                with patch.object(audit.subprocess, "Popen", return_value=process) as launch:
                    raw, health = audit.fetch_feed(FEED)
                launch.assert_called_once()
                self.assertEqual(raw, b"")
                self.assertEqual(health["status"], "timeout")
                self.assertEqual(health["timeoutPhase"], expected)
                self.assertEqual(health["timings"]["curlTotalSeconds"], 44.75)

    def test_oversized_response_does_not_release_already_parsed_candidates(self):
        raw = rss([{}]) + b" " * 100_000
        process = completed(body=raw)
        with patch.object(audit, "MAX_BYTES", 2048):
            with patch.object(audit.subprocess, "Popen", return_value=process):
                result = list(audit.run_audit([SPEC], NOW))[0]
        self.assertEqual(result["status"], "response-too-large")
        self.assertNotIn("feed", result)

    def test_http_error_takes_precedence_over_html_parser_failure(self):
        process = completed(code=503, body=b"<html>service unavailable</html>")
        with patch.object(audit.subprocess, "Popen", return_value=process):
            result = list(audit.run_audit([SPEC], NOW))[0]
        self.assertEqual(result["status"], "http-error")
        self.assertEqual(result["transport"]["httpStatus"], 503)
        self.assertNotIn("feed", result)

    def test_incomplete_xml_discards_previously_parsed_item(self):
        process = completed(body=rss([{}])[:-8])
        with patch.object(audit.subprocess, "Popen", return_value=process):
            result = list(audit.run_audit([SPEC], NOW))[0]
        self.assertEqual(result["status"], "parse-error")
        self.assertNotIn("feed", result)

    def test_body_cannot_spoof_separate_stderr_metadata(self):
        forged = b"<rss/>" + audit.MARKER + b'{"http_code":200}'
        process = completed(code=429, body=forged)
        with patch.object(audit.subprocess, "Popen", return_value=process):
            raw, health = audit.fetch_feed(FEED)
        self.assertEqual(raw, b"")
        self.assertEqual(health["status"], "rate-limited")

    def test_long_stderr_is_drained_without_retaining_or_emitting_it(self):
        diagnostics = b"PRIVATE_DIAGNOSTIC" * 20_000
        diagnostics += audit.MARKER + b'{"http_code":200,"content_type":"application/rss+xml"}'
        process = FakeCurl(body=b"<rss/>", stderr=diagnostics)
        with patch.object(audit.subprocess, "Popen", return_value=process):
            raw, health = audit.fetch_feed(FEED)
        self.assertEqual(raw, b"<rss/>")
        self.assertEqual(health["status"], "ok")
        self.assertNotIn("PRIVATE_DIAGNOSTIC", json.dumps(health))

    def test_split_and_utf16_dtd_are_rejected_by_the_xml_parser(self):
        declaration = '<!DOCTYPE rss [<!ENTITY x "secret">]><rss><channel><title>&x;</title></channel></rss>'
        for encoded in [declaration.encode(), declaration.encode("utf-16")]:
            with self.subTest(utf16=encoded.startswith(b"\xff\xfe")):
                parser = audit.StreamingFeedParser(SPEC, NOW)
                with self.assertRaisesRegex(ValueError, "declaration"):
                    for byte in encoded:
                        parser.feed(bytes([byte]))
                    parser.close()

    def test_xml_depth_and_item_element_limits_bound_tree_overhead(self):
        deep = b"<rss><channel><item>" + b"<x>" * audit.MAX_XML_DEPTH
        many = b"<rss><channel><item>" + b"<x/>" * audit.MAX_ITEM_ELEMENTS
        for raw, expected in [(deep, "nesting"), (many, "element")]:
            with self.subTest(limit=expected):
                with self.assertRaisesRegex(ValueError, expected):
                    audit.parse_feed(raw, SPEC, NOW)

    def test_stream_parser_rejects_oversize_before_accepting_chunk(self):
        parser = audit.StreamingFeedParser(SPEC, NOW)
        with patch.object(audit, "MAX_BYTES", 8):
            with self.assertRaisesRegex(ValueError, "size"):
                parser.feed(b"x" * 9)
        self.assertEqual(parser.bytes_accepted, 0)

    def test_feed_title_after_items_still_controls_identity(self):
        raw = b"<rss><channel><item><title>news</title></item><title>" + SPEC["name"].encode() + b"</title></channel></rss>"
        result = audit.parse_feed(raw, SPEC, NOW)
        self.assertEqual(result["identityStatus"], "name-matched")
        self.assertNotIn("feed-name-review", result["candidates"][0]["holdReasons"])

    def test_overlong_feed_title_is_rejected_instead_of_silently_matched(self):
        raw = rss([], title=SPEC["name"] + " " * audit.MAX_FEED_TITLE_CHARS + "wrong source")
        with self.assertRaisesRegex(ValueError, "title limit"):
            audit.parse_feed(raw, SPEC, NOW)

    def test_invalid_deadlines_never_launch_network_process(self):
        with patch.object(audit.subprocess, "Popen") as launch:
            for value in [0, -1, 61, float("inf"), float("nan")]:
                with self.subTest(timeout=value):
                    with self.assertRaises(ValueError):
                        audit.fetch_feed(FEED, timeout_seconds=value)
        launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
