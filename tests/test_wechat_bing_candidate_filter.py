"""Offline routing regressions: no external traffic or extra request budget."""
from datetime import UTC, datetime
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

from tools.social.adapters import wechat
from tools.social.adapters.wechat_transport import Response
from tools.social.contracts import digest, query_id

NOW = datetime(2026, 12, 6, 3, 0, tzinfo=UTC)
SEARCH = "https://www.bing.com/search?format=rss"
ORIGINAL = "https://mp.weixin.qq.com/s/good"
SECOND = "https://mp.weixin.qq.com/s/second"


def inputs(provider="bing-rss"):
    job = {
        "schemaVersion": 1, "kind": "crawl_job", "platform": "wechat",
        "engine": "wechat-public", "provider": provider, "operation": "search", "mode": "shadow",
        "runId": "00000000-0000-4000-8000-000000000001",
        "attemptId": "00000000-0000-4000-8000-000000000002",
        "query": {"text": "DeepSeek", "scope": "track", "targetId": None,
                  "termRefs": ["test-term"], "providerFilters": {}},
        "trackRefs": ["ai"], "window": {"from": None, "to": None, "filterMode": "none"},
        "limits": {"maxRecords": 1, "maxSearchPages": 1, "maxWallSeconds": 120},
        "vciqCommit": "a" * 40, "configHash": "b" * 64, "upstreamCommit": None,
        "policyVersion": "test-bounded",
    }
    job["queryId"] = query_id(job)
    job["jobId"] = digest({"queryId": job["queryId"], "operation": "search"})
    return job, {"queryId": job["queryId"], "query": job["query"]}


class OfflineTransport:
    def __init__(self, urls):
        self.urls = urls
        self.calls = []
        self.requests = 0

    def get(self, url):
        self.calls.append(url)
        self.requests += 1
        if url == SEARCH:
            items = "".join("<item><title>Search result</title><link>" + escape(value)
                            + "</link></item>" for value in self.urls)
            return Response(url, "<rss><channel>" + items + "</channel></rss>")
        if url == ORIGINAL:
            return Response(url, "fixture original")
        raise AssertionError("unexpected request")


class BingCandidateFilteringTests(unittest.TestCase):
    def execute(self, urls, provider="bing-rss"):
        job, context = inputs(provider)
        transport = OfflineTransport(urls)
        with patch.object(wechat, "search_url", return_value=SEARCH):
            with patch.object(wechat, "_blocked"):
                with patch.object(wechat, "_normalize_original",
                                  return_value={"signalId": "wechat:article:fixture"}) as normalize:
                    if provider == "bing-rss":
                        result = wechat.run_job(job, context, transport, now=lambda: NOW, monotonic=lambda: 0)
                    else:
                        rows = [{"url": url, "title": "Search result"} for url in urls]
                        with patch.object(wechat, "_search_page", return_value=(rows, None)):
                            result = wechat.run_job(job, context, transport, now=lambda: NOW, monotonic=lambda: 0)
        return result, transport, normalize

    def test_offsite_first_does_not_consume_original_limit_or_get_requested(self):
        result, transport, normalize = self.execute(["https://deepseek.com/", ORIGINAL, SECOND])
        counts = result["receipt"]["counts"]
        self.assertEqual(transport.calls, [SEARCH, ORIGINAL])
        self.assertEqual(counts["searchItems"], 3)
        self.assertEqual(counts["rawRows"], 1)
        self.assertEqual(counts["emittedRows"], 1)
        self.assertEqual(counts["detailFailures"], 0)
        self.assertEqual(result["diagnostics"]["nonWechatSearchItems"], 1)
        self.assertEqual(result["diagnostics"]["detailsNotRequested"], 1)
        self.assertEqual(result["receipt"]["status"], "ok")
        self.assertEqual(result["receipt"]["stopReason"], "item_limit")
        normalize.assert_called_once()

    def test_all_offsite_is_zero_originals_not_a_schema_failure(self):
        urls = ["https://deepseek.com/"] + [f"https://example.org/result/{n}" for n in range(8)]
        result, transport, normalize = self.execute(urls)
        self.assertEqual(transport.calls, [SEARCH])
        self.assertEqual(result["receipt"]["counts"]["searchItems"], 9)
        self.assertEqual(result["receipt"]["counts"]["rawRows"], 0)
        self.assertEqual(result["receipt"]["counts"]["emittedRows"], 0)
        self.assertEqual(result["diagnostics"]["nonWechatSearchItems"], 9)
        self.assertIsNone(result["receipt"]["errorCode"])
        self.assertEqual(result["receipt"]["status"], "ok")
        self.assertEqual(result["receipt"]["completeness"], "bounded")
        self.assertEqual(result["observations"], [])
        normalize.assert_not_called()

    def test_invalid_wechat_url_keeps_hard_failure_and_record_limit(self):
        result, transport, normalize = self.execute(["http://mp.weixin.qq.com/s/bad", ORIGINAL])
        self.assertEqual(transport.calls, [SEARCH])
        self.assertEqual(result["receipt"]["counts"]["rawRows"], 1)
        self.assertEqual(result["receipt"]["counts"]["rejectedRows"], 1)
        self.assertEqual(result["receipt"]["errorCode"], "WECHAT_RESULT_URL_SCHEME")
        self.assertEqual(result["receipt"]["status"], "schema_error")
        self.assertEqual(result["diagnostics"]["nonWechatSearchItems"], 0)
        normalize.assert_not_called()

    def test_sogou_offsite_result_still_fails_closed(self):
        result, transport, normalize = self.execute(["https://deepseek.com/"], "sogou-weixin")
        self.assertEqual(transport.calls, [SEARCH])
        self.assertEqual(result["receipt"]["counts"]["rawRows"], 1)
        self.assertEqual(result["receipt"]["errorCode"], "WECHAT_RESULT_URL_HOST")
        self.assertEqual(result["receipt"]["status"], "schema_error")
        self.assertNotIn("nonWechatSearchItems", result["diagnostics"])
        normalize.assert_not_called()

    def test_only_exact_original_host_can_reach_bing_detail_fetch(self):
        result, transport, normalize = self.execute([
            "https://mp.weixin.qq.com.example.org/s/fake",
            "https://weixin.sogou.com/link",
            ORIGINAL,
        ])
        self.assertEqual(transport.calls, [SEARCH, ORIGINAL])
        self.assertEqual(result["diagnostics"]["nonWechatSearchItems"], 2)
        self.assertEqual(result["receipt"]["counts"]["rawRows"], 1)
        normalize.assert_called_once()


if __name__ == "__main__":
    unittest.main()
