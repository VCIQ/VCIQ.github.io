"""Real detail-request outcomes, exercised offline without changing producers."""
import io
import unittest
from contextlib import contextmanager, nullcontext, redirect_stderr
from unittest.mock import patch
from urllib.error import URLError

from tools import article_candidate_ledger as audit
from tools import crawl_articles as crawler
from tools.full_refresh_candidate_audit import PassiveLedger
from tools.prelisting_collection_report import build_report
from tools.prelisting_company_scope import companies_for
from tests.test_prelisting_collection_report import fixtures


NOW = "2026-12-05T06:00:00Z"
INDEX = "https://example.test/news/"
SOURCE = crawler.NewsSource("native-test", "Example", INDEX, "DeepSeek", "deepseek",
                            "中国", "AI / AGI", ("/news/",))


def listing(count):
    return "".join(f'<a href="{INDEX}{number}">item</a>' for number in range(1, count + 1))


def detail():
    return ('<meta property="og:title" content="DeepSeek 发布测试更新">'
            '<meta property="article:published_time" content="2026-12-04">')


@contextmanager
def capture(mode="raw"):
    config, registry, *_ = fixtures()
    context = audit.RAW_ACTIVE if mode == "raw" else audit.PASSIVE_ACTIVE
    ledger = audit.CandidateLedger(NOW) if mode == "raw" else PassiveLedger(NOW)
    token = context.set(ledger)
    try:
        with patch.object(audit, "configured_companies",
                          return_value=tuple(companies_for(config, registry))):
            yield ledger
    finally:
        context.reset(token)


def current_run(raw):
    config, registry, _, data, ledger = fixtures()
    ledger["rawCandidates"] = raw
    return build_report(config, registry, data, ledger=ledger)["companies"][0]["currentRun"]


class NativeDetailFetchEvidenceTests(unittest.TestCase):
    def test_request_order_cap_output_and_status_match_with_raw_or_passive_observation(self):
        original_parser = crawler.parse_news_article
        bodies = {INDEX: listing(5), INDEX + "1": detail(), INDEX + "2": "invalid article",
                  INDEX + "3": URLError("offline failure"), INDEX + "4": "parser-error"}
        outputs = []
        for mode in (None, "raw", "passive"):
            calls = []
            def fetch(url, _user_agent):
                calls.append(url)
                body = bodies[url]
                if isinstance(body, Exception):
                    raise body
                return body
            def parse(source, url, body):
                if body == "parser-error":
                    raise ValueError("offline parser error")
                return original_parser(source, url, body)
            with self.subTest(mode=mode), capture(mode) if mode else nullcontext() as ledger, \
                    patch.object(crawler, "fetch_text", side_effect=fetch), \
                    patch.object(crawler, "parse_news_article", side_effect=parse), \
                    patch.object(crawler, "MAX_NEWS_PER_SOURCE", 4), redirect_stderr(io.StringIO()):
                articles, status = crawler.crawl_news_source(SOURCE, "offline")
            outputs.append((articles, status))
            self.assertEqual(calls, [INDEX] + [INDEX + str(n) for n in range(1, 5)])
            self.assertEqual([row["source"]["url"] for row in articles], [INDEX + "1"])
            self.assertEqual(status, {"id": "native-test", "name": "Example", "status": "partial",
                                     "scanned": 4, "accepted": 1, "failed": 2, "platform": "官方网站"})
            if ledger is not None:
                self.assertEqual([row["detailFetchSucceeded"] for row in ledger.raw_candidates],
                                 [True, True, False, True])
                self.assertTrue(all(row["detailFetchAttempted"] for row in ledger.raw_candidates))
                self.assertEqual([row["parserDecision"] for row in ledger.raw_candidates],
                                 ["parser-accepted", "detail-parse-rejected",
                                  "detail-fetch-error", "detail-parse-error"])
                self.assertEqual(sum("acceptedIdentity" in row for row in ledger.raw_candidates), 1)
                self.assertEqual([row["decision"] for row in ledger.adapter_decisions],
                                 ["detail-fetch-or-parse-error"] * 2)
        self.assertEqual(outputs, [outputs[0]] * 3)

    def test_rejected_body_is_successful_fetch_without_changing_ok_status(self):
        with capture() as ledger, redirect_stderr(io.StringIO()), \
                patch.object(crawler, "fetch_text", side_effect=[listing(2), detail(), "no metadata"]):
            articles, status = crawler.crawl_news_source(SOURCE, "offline")
        self.assertEqual((len(articles), status["status"], status["failed"]), (1, "ok", 0))
        self.assertTrue(ledger.raw_candidates[1]["detailFetchSucceeded"])
        self.assertNotIn("acceptedIdentity", ledger.raw_candidates[1])

    def test_handled_fetch_or_parse_failure_preserves_no_article_exception(self):
        for fetch_error, parse_error in ((URLError("offline"), None), (None, ValueError("parser"))):
            with self.subTest(fetch_error=bool(fetch_error)), capture() as ledger, \
                    patch.object(crawler, "fetch_text", side_effect=[listing(1), fetch_error or detail()]) as fetch, \
                    patch.object(crawler, "parse_news_article", side_effect=parse_error) as parse, \
                    self.assertRaisesRegex(RuntimeError, "no dated articles parsed from 1 discovered links"):
                crawler.crawl_news_source(SOURCE, "offline")
            self.assertEqual([call.args[0] for call in fetch.call_args_list], [INDEX, INDEX + "1"])
            self.assertEqual(parse.call_count, 0 if fetch_error else 1)
            self.assertEqual(ledger.raw_candidates[0]["detailFetchSucceeded"], fetch_error is None)
            self.assertTrue(ledger.raw_candidates[0]["detailFetchAttempted"])

    def test_uncaught_producer_error_is_not_swallowed_or_followed_by_more_requests(self):
        for failure_in in ("fetch", "parse"):
            error = RuntimeError("original producer error")
            with self.subTest(failure_in=failure_in), capture() as ledger, \
                    patch.object(crawler, "fetch_text", side_effect=[listing(2), error if failure_in == "fetch" else detail()]) as fetch, \
                    patch.object(crawler, "parse_news_article", side_effect=error) as parse, \
                    self.assertRaises(RuntimeError) as raised:
                crawler.crawl_news_source(SOURCE, "offline")
            self.assertIs(raised.exception, error)
            self.assertEqual([call.args[0] for call in fetch.call_args_list], [INDEX, INDEX + "1"])
            self.assertEqual(parse.call_count, int(failure_in == "parse"))
            self.assertEqual(ledger.raw_candidates, [])

    def test_empty_or_failed_index_creates_no_detail_record_or_exact_zero(self):
        for body in ("<html></html>", URLError("index failed")):
            with self.subTest(failed=isinstance(body, Exception)), capture() as ledger, \
                    patch.object(crawler, "fetch_text", side_effect=[body]) as fetch, \
                    self.assertRaises(URLError if isinstance(body, Exception) else RuntimeError):
                crawler.crawl_news_source(SOURCE, "offline")
            self.assertEqual([call.args[0] for call in fetch.call_args_list], [INDEX])
            self.assertEqual(ledger.raw_candidates, [])
            self.assertIsNone(current_run(ledger.raw_candidates)["fetchSucceededCount"])

    def test_passive_recording_failure_keeps_request_and_article_result(self):
        with redirect_stderr(io.StringIO()), \
                patch.object(crawler, "fetch_text", side_effect=[listing(1), detail()]):
            expected = crawler.crawl_news_source(SOURCE, "offline")
        with capture("passive") as ledger, redirect_stderr(io.StringIO()), \
                patch.object(crawler, "fetch_text", side_effect=[listing(1), detail()]) as fetch, \
                patch.object(audit.CandidateLedger, "raw", side_effect=ValueError("recording unavailable")):
            actual = crawler.crawl_news_source(SOURCE, "offline")
        self.assertEqual(actual, expected)
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [INDEX, INDEX + "1"])
        self.assertTrue(ledger.failed)

    def test_rss_parser_does_not_request_details_or_claim_success(self):
        xml = "<rss><channel>" + "".join(
            f"<item><title>DeepSeek 测试更新 {n}</title><link>{INDEX}{n}</link>"
            "<pubDate>2026-12-04</pubDate><description>Feed summary</description></item>"
            for n in range(1, 3)) + "</channel></rss>"
        spec = {"id": "feed-test", "name": "Example", "maxItems": 1}
        with patch.object(crawler, "fetch_text", side_effect=AssertionError("no detail request")) as fetch:
            expected = crawler.parse_feed_items(xml, spec)
            with capture("passive") as ledger:
                actual = crawler.parse_feed_items(xml, spec)
        self.assertEqual(actual, expected)
        fetch.assert_not_called()
        self.assertEqual(len(actual), 1)
        self.assertEqual(len(ledger.raw_candidates), 1)
        raw = ledger.raw_candidates[0]
        self.assertFalse(raw["detailFetchAttempted"])
        self.assertNotIn("detailFetchSucceeded", raw)
        counts = current_run(ledger.raw_candidates)
        self.assertIsNone(counts["fetchSucceededCount"])
        self.assertEqual(counts["observedSuccessfulFetchCountLowerBound"], 0)


class RawDetailFetchStateTests(unittest.TestCase):
    def test_optional_attempt_and_result_fields_keep_unknown_distinct_from_failure(self):
        cases = [({}, {}),
                 ({"detail_fetch_attempted": False}, {"detailFetchAttempted": False}),
                 ({"detail_fetch_attempted": True}, {"detailFetchAttempted": True}),
                 ({"detail_fetch_succeeded": True},
                  {"detailFetchAttempted": True, "detailFetchSucceeded": True}),
                 ({"detail_fetch_succeeded": False},
                  {"detailFetchAttempted": True, "detailFetchSucceeded": False})]
        for kwargs, expected in cases:
            with self.subTest(kwargs=kwargs), capture() as ledger:
                audit.record_raw("s", 1, "DeepSeek 更新", INDEX + "1", "test", **kwargs)
            fields = {key: value for key, value in ledger.raw_candidates[0].items()
                      if key.startswith("detailFetch")}
            self.assertEqual(fields, expected)

    def test_result_cannot_be_recorded_as_not_attempted(self):
        for succeeded in (True, False):
            with self.subTest(succeeded=succeeded), capture() as ledger, \
                    self.assertRaisesRegex(ValueError, "detail-fetch-result-without-attempt"):
                audit.record_raw("s", 1, "DeepSeek 更新", INDEX + "1", "test",
                                 detail_fetch_attempted=False, detail_fetch_succeeded=succeeded)
            self.assertEqual(ledger.raw_candidates, [])

    def test_mixed_rss_and_success_retains_lower_bound_without_changing_exact_count(self):
        with capture() as ledger:
            audit.record_raw("feed", 1, "DeepSeek 更新", INDEX + "1", "parser-accepted",
                             detail_fetch_attempted=False)
            audit.record_raw("detail", 1, "DeepSeek 更新", INDEX + "2", "parser-accepted",
                             detail_fetch_succeeded=True)
        counts = current_run(ledger.raw_candidates)
        self.assertIsNone(counts["fetchSucceededCount"])
        self.assertEqual(counts["observedSuccessfulFetchCountLowerBound"], 1)


if __name__ == "__main__":
    unittest.main()
