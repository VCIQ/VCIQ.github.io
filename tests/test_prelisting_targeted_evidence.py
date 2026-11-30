"""End-to-end evidence accounting without publisher network requests."""
from email.message import Message
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone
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
        response = MagicMock()
        response.__enter__.return_value = response
        response.geturl.return_value = "https://publisher.example/article"
        response.headers = Message()
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        response.read.return_value = html.encode("utf-8")
        with patch("tools.audit_prelisting_targeted.is_safe_public_http_url", return_value=True), \
                patch("tools.audit_prelisting_targeted.build_opener") as opener:
            opener.return_value.open.return_value = response
            return fetch_public_article("https://publisher.example/article", **kwargs)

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
