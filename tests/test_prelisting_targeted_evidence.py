"""End-to-end evidence accounting without publisher network requests."""
from email.message import Message
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path
from urllib.error import HTTPError
import unittest
from unittest.mock import MagicMock, patch

from tools.audit_prelisting_targeted import (
    export_limit,
    fetch_public_article,
    resolve_google_news_url_with_retry,
    summarize_article_evidence,
    summarize_resolution_attempts,
)


class TargetedArticleEvidenceTests(unittest.TestCase):
    def test_candidate_export_limits_match_reviewed_policy(self):
        self.assertEqual(export_limit("普通企业样例"), 30)
        self.assertEqual(export_limit("DeepSeek"), 50)
        self.assertEqual(export_limit("蓝点触控"), 60)

    def test_google_news_429_honors_retry_after_then_recovers(self):
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests",
            {"Retry-After": "3"}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=[rate_limit, {"resolved": True, "url": "https://publisher.example/a"}],
        ) as resolver, patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            result = resolve_google_news_url_with_retry("https://news.google.com/example")
        self.assertTrue(result["resolved"])
        self.assertEqual(resolver.call_count, 2)
        sleep.assert_called_once_with(3.0)

    def test_google_news_429_honors_http_date_retry_after(self):
        retry_at = datetime.now(timezone.utc) + timedelta(seconds=5)
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests",
            {"Retry-After": format_datetime(retry_at, usegmt=True)}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=[rate_limit, {"resolved": True, "url": "https://publisher.example/a"}],
        ) as resolver, patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            result = resolve_google_news_url_with_retry("https://news.google.com/example")
        self.assertTrue(result["resolved"])
        self.assertEqual(resolver.call_count, 2)
        delay = sleep.call_args.args[0]
        self.assertGreater(delay, 0)
        self.assertLessEqual(delay, 5.0)

    def test_google_news_429_stops_after_bounded_retries(self):
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests",
            {}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=rate_limit,
        ) as resolver, patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                resolve_google_news_url_with_retry(
                    "https://news.google.com/example", base_delay=20.0, max_delay=30.0
                )
        self.assertEqual(resolver.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [20.0, 30.0])

    def test_google_news_does_not_retry_before_long_server_retry_after(self):
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests",
            {"Retry-After": "120"}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=rate_limit,
        ) as resolver, patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                resolve_google_news_url_with_retry("https://news.google.com/example")
        resolver.assert_called_once()
        sleep.assert_not_called()

    def test_google_news_rejects_zero_retry_attempt_budget(self):
        with self.assertRaises(ValueError):
            resolve_google_news_url_with_retry("https://news.google.com/example", max_attempts=0)

    def test_non_429_resolver_error_is_not_retried(self):
        failure = HTTPError(
            "https://news.google.com/example", 503, "Service Unavailable", {}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=failure,
        ) as resolver, patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                resolve_google_news_url_with_retry("https://news.google.com/example")
        resolver.assert_called_once()
        sleep.assert_not_called()

    def test_retry_telemetry_retains_two_429s_before_one_recovery(self):
        attempts = []
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests",
            {"Retry-After": "2"}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=[rate_limit, rate_limit, {
                "resolved": True, "url": "https://publisher.example/a",
                "method": "google-news-rpc",
            }],
        ), patch("tools.audit_prelisting_targeted.time.sleep"):
            resolution = resolve_google_news_url_with_retry(
                "https://news.google.com/example", attempt_log=attempts,
            )
        self.assertEqual([item["outcome"] for item in attempts], [
            "rate_limited", "rate_limited", "resolved",
        ])
        self.assertEqual([item["attempt"] for item in attempts], [1, 2, 3])
        self.assertEqual(attempts[0]["retryAfter"], "2")
        self.assertEqual(attempts[0]["retryDelaySeconds"], 2.0)
        self.assertEqual(attempts[0]["httpStatus"], 429)
        summary = summarize_resolution_attempts({
            "https://news.google.com/example": {**resolution, "attempts": attempts},
        })
        self.assertEqual(summary["publisherUrlResolverAttemptCount"], 3)
        self.assertEqual(summary["publisherUrlRetryAttemptCount"], 2)
        self.assertEqual(summary["publisherUrlObserved429ResponseCount"], 2)
        self.assertEqual(summary["publisherUrlRateLimitedWrapperCount"], 1)
        self.assertEqual(summary["publisherUrlRecoveredAfter429Count"], 1)
        self.assertEqual(summary["publisherUrlUnresolvedAfter429Count"], 0)
        self.assertEqual(len(summary["publisherUrlResolutionAttemptLog"]), 1)

    def test_retry_telemetry_does_not_call_unresolved_return_a_recovery(self):
        attempts = []
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests", {}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=[rate_limit, {
                "resolved": False, "url": "https://news.google.com/example",
                "method": "signature-missing",
            }],
        ), patch("tools.audit_prelisting_targeted.time.sleep"):
            resolution = resolve_google_news_url_with_retry(
                "https://news.google.com/example", attempt_log=attempts,
            )
        summary = summarize_resolution_attempts({
            "https://news.google.com/example": {**resolution, "attempts": attempts},
        })
        self.assertEqual(attempts[-1]["outcome"], "unresolved")
        self.assertEqual(summary["publisherUrlObserved429ResponseCount"], 1)
        self.assertEqual(summary["publisherUrlRecoveredAfter429Count"], 0)
        self.assertEqual(summary["publisherUrlUnresolvedAfter429Count"], 1)

    def test_retry_telemetry_preserves_429_before_a_non_429_failure(self):
        attempts = []
        failures = [
            HTTPError("https://news.google.com/example", 429, "Too Many Requests", {}, None),
            HTTPError("https://news.google.com/example", 503, "Service Unavailable", {}, None),
        ]
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=failures,
        ) as resolver, patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            with self.assertRaises(HTTPError) as raised:
                resolve_google_news_url_with_retry(
                    "https://news.google.com/example", attempt_log=attempts,
                )
        self.assertEqual(raised.exception.code, 503)
        self.assertEqual(resolver.call_count, 2)
        sleep.assert_called_once_with(2.0)
        self.assertEqual(attempts[-1]["outcome"], "error")
        self.assertEqual(attempts[-1]["stopReason"], "non-429-error")
        summary = summarize_resolution_attempts({
            "https://news.google.com/example": {
                "resolved": False, "method": "resolver-error", "attempts": attempts,
            },
        })
        self.assertEqual(summary["publisherUrlObserved429ResponseCount"], 1)
        self.assertEqual(summary["publisherUrlRecoveredAfter429Count"], 0)
        self.assertEqual(summary["publisherUrlUnresolvedAfter429Count"], 1)

    def test_retry_telemetry_records_wait_budget_stop_without_early_retry(self):
        attempts = []
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests",
            {"Retry-After": "120"}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=rate_limit,
        ) as resolver, patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            with self.assertRaises(HTTPError):
                resolve_google_news_url_with_retry(
                    "https://news.google.com/example", attempt_log=attempts,
                )
        resolver.assert_called_once()
        sleep.assert_not_called()
        self.assertEqual(attempts, [{
            "attempt": 1, "outcome": "rate_limited", "httpStatus": 429,
            "errorType": "HTTPError", "retryAfter": "120",
            "stopReason": "retry-after-exceeds-wait-budget",
        }])

    def test_retry_telemetry_retains_all_terminal_429_attempts(self):
        attempts = []
        rate_limit = HTTPError(
            "https://news.google.com/example", 429, "Too Many Requests", {}, None,
        )
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            side_effect=rate_limit,
        ), patch("tools.audit_prelisting_targeted.time.sleep"):
            with self.assertRaises(HTTPError):
                resolve_google_news_url_with_retry(
                    "https://news.google.com/example", attempt_log=attempts,
                )
        self.assertEqual(attempts[-1]["stopReason"], "attempt-budget-exhausted")
        summary = summarize_resolution_attempts({
            "https://news.google.com/example": {
                "resolved": False, "method": "resolver-rate-limited", "attempts": attempts,
            },
        })
        self.assertEqual(summary["publisherUrlResolverAttemptCount"], 3)
        self.assertEqual(summary["publisherUrlObserved429ResponseCount"], 3)
        self.assertEqual(summary["publisherUrlRateLimitedWrapperCount"], 1)
        self.assertEqual(summary["publisherUrlRecoveredAfter429Count"], 0)

    def test_retry_telemetry_success_without_429_is_not_a_recovery(self):
        attempts = []
        with patch(
            "tools.audit_prelisting_targeted.resolve_google_news_url",
            return_value={"resolved": True, "url": "https://publisher.example/a"},
        ), patch("tools.audit_prelisting_targeted.time.sleep") as sleep:
            resolution = resolve_google_news_url_with_retry(
                "https://news.google.com/example", attempt_log=attempts,
            )
        sleep.assert_not_called()
        summary = summarize_resolution_attempts({
            "https://news.google.com/example": {**resolution, "attempts": attempts},
        })
        self.assertEqual(summary["publisherUrlResolverAttemptCount"], 1)
        self.assertEqual(summary["publisherUrlRetryAttemptCount"], 0)
        self.assertEqual(summary["publisherUrlObserved429ResponseCount"], 0)
        self.assertEqual(summary["publisherUrlRateLimitedWrapperCount"], 0)
        self.assertEqual(summary["publisherUrlRecoveredAfter429Count"], 0)

    def fetch_html(self, html, **kwargs):
        return self.fetch_payload(html.encode("utf-8"), "text/html; charset=utf-8", **kwargs)

    def fetch_payload(self, payload, content_type="text/html", **kwargs):
        response = MagicMock()
        response.__enter__.return_value = response
        response.geturl.return_value = "https://publisher.example/article"
        response.headers = Message()
        response.headers["Content-Type"] = content_type
        response.read.return_value = payload
        with patch("tools.audit_prelisting_targeted.is_safe_public_http_url", return_value=True), \
                patch("tools.audit_prelisting_targeted.build_opener") as opener:
            opener.return_value.open.return_value = response
            return fetch_public_article("https://publisher.example/article", **kwargs)

    def test_gbk_http_charset_preserves_body_and_investors(self):
        html = (
            '<head><meta charset="utf-8"></head><article><h1>凌川科技完成B轮融资</h1>'
            '<p>本轮融资由启明创投领投。</p></article>'
        )
        page = self.fetch_payload(
            html.encode("gbk"), "text/html; charset=GBK", event_round="B轮",
        )
        self.assertEqual(page["fetchStatus"], "fetched")
        self.assertEqual(page["bodyAvailability"], "available")
        self.assertIn("启明创投", page["articleBody"])
        self.assertEqual(page["investorsExtractedFromBody"], ["启明创投"])
        self.assertEqual(page["decoding"]["charsetSource"], "http-header")
        self.assertEqual(page["decoding"]["effectiveCharset"], "gb18030")
        self.assertEqual(page["decoding"]["bodyReplacementCharacterCount"], 0)

    def test_html_meta_charset_is_used_without_http_charset(self):
        for meta in (
            '<meta charset="GBK">',
            '<meta http-equiv="Content-Type" content="text/html; charset=gb2312">',
            '<meta content="text/html; charset=gbk" http-equiv="CONTENT-TYPE">',
        ):
            with self.subTest(meta=meta):
                html = (
                    "<head>" + meta + "</head><article>"
                    "泰尔股份新增对外投资，被投资公司为诺瓦聚变。"
                    "</article>"
                )
                page = self.fetch_payload(html.encode("gbk"))
                self.assertEqual(page["fetchStatus"], "fetched")
                self.assertIn("诺瓦聚变", page["articleBody"])
                self.assertNotIn("\ufffd", page["articleBody"])
                self.assertEqual(page["decoding"]["charsetSource"], "html-meta")
                self.assertEqual(page["decoding"]["effectiveCharset"], "gb18030")

    def test_utf8_body_decodes_with_header_default_or_bom(self):
        payload = "<article>开源中国公布产品进展。</article>".encode("utf-8")
        for body, content_type, source in (
            (payload, "text/html; charset=utf-8", "http-header"),
            (payload, "text/html", "default-utf-8"),
            (b"\xef\xbb\xbf" + payload, "text/html; charset=gbk", "bom"),
        ):
            with self.subTest(source=source):
                page = self.fetch_payload(body, content_type)
                self.assertEqual(page["fetchStatus"], "fetched")
                self.assertEqual(page["bodyAvailability"], "available")
                self.assertIn("开源中国", page["articleBody"])
                self.assertEqual(page["decoding"]["charsetSource"], source)
                self.assertEqual(page["decoding"]["payloadByteCount"], len(body))
                self.assertEqual(len(page["decoding"]["payloadSha256"]), 64)

    def test_unknown_charset_and_invalid_bytes_are_unavailable_not_zero_mentions(self):
        for payload, content_type, reason in (
            (b'<meta charset="utf-8"><article>text</article>', "text/html; charset=made-up-charset", "unknown_charset"),
            (b"<article>bad \xff bytes</article>", "text/html", "invalid_bytes"),
            (b"<article>bad \x81</article>", "text/html; charset=GBK", "invalid_bytes"),
        ):
            with self.subTest(content_type=content_type):
                page = self.fetch_payload(payload, content_type)
                self.assertEqual(page["fetchStatus"], "decode_error")
                self.assertEqual(page["bodyAvailability"], "unavailable")
                self.assertEqual(page["bodyUnavailableReason"], "character_decoding_error")
                self.assertEqual(page["decoding"]["status"], reason)
                self.assertEqual(page["investorMentionsFromBody"], [])
                summary = summarize_article_evidence([{"candidates": [{"articleEvidence": page}]}])
                self.assertEqual(summary["publisherUsableBodyCount"], 0)
                self.assertEqual(summary["publisherUsableBodyZeroMentionCount"], 0)
                self.assertEqual(summary["publisherUnavailableBodyCount"], 1)

    def test_already_replaced_body_is_not_treated_as_readable(self):
        page = self.fetch_html("<article>公司完\ufffd融资，投资方\ufffd。</article>")
        self.assertEqual(page["fetchStatus"], "decode_error")
        self.assertEqual(page["bodyAvailability"], "unavailable")
        self.assertEqual(page["decoding"]["status"], "replacement_characters_in_body")
        self.assertEqual(page["decoding"]["bodyReplacementCharacterCount"], 2)
        self.assertEqual(page["investorsExtractedFromBody"], [])

    def test_byte_limit_is_checked_before_strict_decoding(self):
        payload = b"x" * 1_000_000 + b"\x81"
        page = self.fetch_payload(payload, "text/html; charset=gbk")
        self.assertEqual(page["fetchStatus"], "skipped_too_large")
        self.assertEqual(page["payloadBytesRead"], 1_000_001)
        self.assertEqual(page["payloadByteLimit"], 1_000_000)
        self.assertNotIn("decoding", page)

    def test_fetch_passes_target_round_and_preserves_historical_body(self):
        page = self.fetch_html(
            "<article><h1>凌川科技完成10亿元B轮融资</h1>"
            "<p>本轮融资由亦庄国投屹唐盛和基金、启明创投、朝晖资本联合领投。</p>"
            "<p>今年6月，公司宣布完成数亿元A+轮融资，由啟赋资本领投。</p></article>",
            event_round="B轮",
        )
        self.assertEqual(page["fetchStatus"], "fetched")
        self.assertEqual(page["investorExtractionEventRound"], "B轮")
        self.assertEqual(set(page["investorsExtractedFromBody"]), {
            "亦庄国投屹唐盛和基金", "启明创投", "朝晖资本",
        })
        self.assertEqual({item["role"] for item in page["investorMentionsFromBody"]}, {"co_lead"})
        self.assertIn("啟赋资本", page["articleBody"])

    def test_security_challenge_is_unavailable_not_a_zero_mention_article(self):
        page = self.fetch_html(
            "<main>火山引擎 正在进行安全检测... 为保障您的访问安全，"
            "系统正在检测当前网络环境，该过程通常需要几秒钟，请耐心等待</main>"
        )
        self.assertEqual(page["fetchStatus"], "blocked_challenge")
        self.assertEqual(page["bodyAvailability"], "unavailable")
        self.assertIn("系统正在检测当前网络环境", page["articleBody"])
        self.assertEqual(page["investorMentionsFromBody"], [])
        summary = summarize_article_evidence([{"candidates": [{"articleEvidence": page}]}])
        self.assertEqual(summary["publisherArticleFetchCounts"], {"blocked_challenge": 1})
        self.assertEqual(summary["publisherBodyExtractionMethods"], {"semantic_article_text": 1})
        self.assertEqual(summary["publisherUsableBodyCount"], 0)
        self.assertEqual(summary["publisherUsableBodyZeroMentionCount"], 0)
        self.assertEqual(summary["publisherUnavailableBodyCount"], 1)

    def test_real_shell_pages_do_not_enter_usable_or_zero_mention_denominators(self):
        fixture = json.loads((Path(__file__).parent / "fixtures" /
            "prelisting_unavailable_shells_20261130.json").read_text(encoding="utf-8"))
        pages = []
        for observed in fixture["pages"]:
            with self.subTest(page=observed["key"]):
                title = "<title>" + escape(observed["htmlTitle"]) + "</title>" if observed["htmlTitle"] else ""
                html = title + "<div>" + "".join(
                    "<p>" + escape(line) + "</p>" for line in observed["articleBody"].splitlines()
                ) + "</div>"
                with patch("tools.audit_prelisting_targeted.extract_investor_mentions") as extract:
                    page = self.fetch_html(html, event_round="B轮")
                extract.assert_not_called()
                self.assertEqual(page["fetchStatus"], observed["expectedFetchStatus"])
                self.assertEqual(page["bodyAvailability"], "unavailable")
                self.assertEqual(page["bodyUnavailableReason"], observed["expectedUnavailableReason"])
                self.assertEqual(page["articleBody"], observed["articleBody"])
                self.assertEqual(page["investorsExtractedFromBody"], [])
                self.assertEqual(page["investorMentionsFromBody"], [])
                self.assertEqual(page["decoding"]["status"], "decoded")
                pages.append(page)
        pages.extend([
            self.fetch_html("<article>企业发布新产品，未披露融资信息。</article>"),
            self.fetch_html("<article>本轮融资由启明创投领投。</article>", event_round="B轮"),
            {"fetchStatus": "fetch_error"},
        ])
        summary = summarize_article_evidence([{
            "candidates": [{"articleEvidence": page} for page in pages],
        }])
        self.assertEqual(summary["publisherArticleFetchCounts"], {
            "fetch_error": 1, "fetched": 2, "unavailable_article_shell": 1, "unrendered_template": 1,
        })
        self.assertEqual(summary["publisherParsedPageCount"], 4)
        self.assertEqual(summary["publisherUsableBodyCount"], 2)
        self.assertEqual(summary["publisherUnavailableBodyCount"], 2)
        self.assertEqual(summary["publisherUsableBodyZeroMentionCount"], 1)
        self.assertEqual(summary["publisherBodyInvestorExtractionCount"], 1)
        self.assertEqual(summary["publisherInvestorRoleMentionCount"], 1)

    def test_financing_article_with_app_button_keeps_body_and_investors(self):
        page = self.fetch_html(
            "<title>东方财富资讯</title><article><h1>企业完成B轮融资</h1>"
            "<p>本轮融资由启明创投领投。</p><p>前往东方财富APP阅读全文</p>"
            "<p>打开APP 读海量资讯</p></article>", event_round="B轮",
        )
        self.assertEqual(page["fetchStatus"], "fetched")
        self.assertEqual(page["bodyAvailability"], "available")
        self.assertEqual(page["investorsExtractedFromBody"], ["启明创投"])

    def test_block_boundaries_allow_financing_clause_after_long_navigation(self):
        page = self.fetch_html(
            "<div>" + "首页 资讯 财经 新闻 " * 30 + "</div>"
            "<h1>杉数科技完成数亿元D轮融资</h1>"
            "<p>杉数科技宣布完成D轮融资，投资方包括国家绿色发展基金、"
            "上海集成电路产业投资基金、普陀资本等。</p>",
            event_round="D轮",
        )
        self.assertEqual(set(page["investorsExtractedFromBody"]), {
            "国家绿色发展基金", "上海集成电路产业投资基金", "普陀资本",
        })

    def test_all_observed_methods_and_statuses_reconcile(self):
        usable = self.fetch_html("<article><p>产品发布，无投资方披露。</p></article>")
        empty = self.fetch_html("<head><title>标题</title></head>")
        future_method = {
            **usable, "bodyExtractionMethod": "publisher_specific_parser_v2",
        }
        pages = [
            usable, empty, future_method,
            {"fetchStatus": "skipped_unsafe_redirect"},
            {"fetchStatus": "not_attempted_unresolved_url"},
        ]
        summary = summarize_article_evidence([{
            "candidates": [{"articleEvidence": page} for page in pages],
        }])
        self.assertEqual(sum(summary["publisherArticleFetchCounts"].values()), len(pages))
        self.assertEqual(summary["publisherBodyExtractionMethods"], {
            "metadata_only": 1, "publisher_specific_parser_v2": 1, "semantic_article_text": 1,
        })
        self.assertEqual(summary["publisherParsedPageCount"], 3)
        self.assertEqual(summary["publisherUsableBodyCount"], 2)
        self.assertEqual(summary["publisherUnavailableBodyCount"], 1)
        self.assertEqual(summary["publisherUsableBodyZeroMentionCount"], 2)
        self.assertEqual(summary["publisherBodyInvestorExtractionCount"], 0)


if __name__ == "__main__":
    unittest.main()
