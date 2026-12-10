import json
import subprocess
import unittest

from tools.venture_media_transport import (
    DiscoveryTransportError, MOBILE_ORIGIN, PublicTransport, SEARCH_URL,
    USER_AGENT, search_chinaventure,
)


DETAIL = MOBILE_ORIGIN + "/news/114-20261105-393927.html"


class ScriptedRunner:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        if len(value) == 2:
            status, body = value
            content_type = "text/html"
        else:
            status, content_type, body = value
        body = body.encode("utf-8") if isinstance(body, str) else body
        metadata = f"\nVCIQ_CURL_META\t{status}\t{content_type}\t{args[-1]}".encode()
        return subprocess.CompletedProcess(args, 0, body + metadata, b"")


def search_response(items, total=None):
    total = len(items) if total is None else total
    return json.dumps({"code": 200, "data": {"list": items, "total": total,
        "page": {"currentPageNum": 1, "pageSize": 10, "totalPageNum": (total + 9) // 10}}})


class FakeSearchTransport:
    def __init__(self, response):
        self.response, self.calls = response, []

    def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.response


class PublicTransportTests(unittest.TestCase):
    def assertCode(self, code, call):
        with self.assertRaises(DiscoveryTransportError) as caught:
            call()
        self.assertEqual(caught.exception.code, code)

    def test_missing_robots_allows_detail_and_is_cached(self):
        runner = ScriptedRunner([(404, "custom error page"), (200, "<html>one</html>"), (200, "<html>two</html>")])
        transport = PublicTransport(runner=runner)
        self.assertIn("one", transport.request(DETAIL))
        self.assertIn("two", transport.request(DETAIL))
        self.assertEqual(transport.request_count, 3)
        self.assertEqual(runner.calls[0][0][-1], MOBILE_ORIGIN + "/robots.txt")

    def test_robots_allow_then_exact_path_disallow(self):
        robots = "User-agent: *\nDisallow: /news/114-\nAllow: /news/112-\n"
        runner = ScriptedRunner([(200, "text/plain; charset=UTF-8", robots)])
        transport = PublicTransport(runner=runner)
        self.assertCode("robots_disallowed", lambda: transport.request(DETAIL))
        self.assertEqual(len(runner.calls), 1)

    def test_bot_specific_robots_disallow(self):
        robots = "User-agent: VCIQPublicResearch\nDisallow: /news/\n\nUser-agent: *\nAllow: /\n"
        transport = PublicTransport(runner=ScriptedRunner([(200, "text/plain", robots)]))
        self.assertCode("robots_disallowed", lambda: transport.request(DETAIL))

    def test_robots_403_fails_closed_and_caches(self):
        runner = ScriptedRunner([(403, "Forbidden")])
        transport = PublicTransport(runner=runner)
        for _ in range(2):
            self.assertCode("robots_unavailable", lambda: transport.request(DETAIL))
        self.assertEqual(len(runner.calls), 1)

    def test_robots_html_or_redirect_not_treated_as_allow(self):
        for status in (200, 302):
            with self.subTest(status=status):
                transport = PublicTransport(runner=ScriptedRunner([(status, "text/html", "User-agent: *\nAllow: /")]))
                self.assertCode("robots_unavailable", lambda: transport.request(DETAIL))

    def test_robots_non_utf8_fails_closed(self):
        transport = PublicTransport(runner=ScriptedRunner([(200, "text/plain", b"\xff")]))
        self.assertCode("invalid_utf8", lambda: transport.request(DETAIL))

    def test_urls_rejected_before_network(self):
        urls = [
            DETAIL.replace("https:", "http:"), DETAIL.replace("m.", "m.evil."),
            DETAIL.replace("https://", "https://user:pass@"), DETAIL + "#fragment",
            DETAIL.replace(".cn/", ".cn:8443/"), DETAIL.replace("/news/", "/x/../news/"),
            DETAIL.replace("/news/", "/%6eews/"), DETAIL + "?tracking=1",
            DETAIL.replace("https://", "https:\\\\"), DETAIL + "\n", DETAIL + " ",
            "https://esdata.chinaventure.com.cn/private", "https://search.pedaily.cn/",
            MOBILE_ORIGIN + "/rank/210/list.html", MOBILE_ORIGIN + "/news/114-20260230-393927.html",
            "https://news.pedaily.cn/202613/123.shtml",
        ]
        runner = ScriptedRunner([])
        transport = PublicTransport(runner=runner)
        for url in urls:
            with self.subTest(url=url):
                self.assertCode("url_not_allowed", lambda: transport.request(url))
        self.assertEqual(transport.request_count, 0)

    def test_methods_and_payload_are_bounded(self):
        transport = PublicTransport(runner=ScriptedRunner([]))
        self.assertCode("method_not_allowed", lambda: transport.request(DETAIL, "PUT"))
        self.assertCode("method_not_allowed", lambda: transport.request(DETAIL, payload={}))
        self.assertCode("invalid_request_payload", lambda: transport.request(SEARCH_URL, "POST"))
        self.assertCode("url_not_allowed", lambda: transport.request(SEARCH_URL))

    def test_budget_includes_robots(self):
        runner = ScriptedRunner([(404, "")])
        transport = PublicTransport(max_requests=1, runner=runner)
        self.assertCode("request_budget_exhausted", lambda: transport.request(DETAIL))
        self.assertEqual(len(runner.calls), 1)

    def test_configuration_caps(self):
        for kwargs in ({"max_requests": 61}, {"timeout_seconds": 13}, {"max_response_bytes": 524289}, {"max_requests": True}, {"max_requests": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                PublicTransport(**kwargs)

    def test_redirect_and_http_failure_do_not_return_html(self):
        for status in (301, 302, 403, 500):
            transport = PublicTransport(runner=ScriptedRunner([(404, ""), (status, "<html>blocked</html>")]))
            self.assertCode("http_status", lambda: transport.request(DETAIL))

    def test_response_size_and_type_and_utf8(self):
        transport = PublicTransport(max_response_bytes=32, runner=ScriptedRunner([(404, ""), (200, "x" * 33)]))
        self.assertCode("response_too_large", lambda: transport.request(DETAIL))
        transport = PublicTransport(runner=ScriptedRunner([(404, ""), (200, "application/json", "{}")]))
        self.assertCode("unexpected_content_type", lambda: transport.request(DETAIL))
        transport = PublicTransport(runner=ScriptedRunner([(404, ""), (200, "text/html", b"\xff")]))
        self.assertCode("invalid_utf8", lambda: transport.request(DETAIL))

    def test_curl_error_timeout_and_effective_url(self):
        for result, code in (
            (subprocess.CompletedProcess([], 63, b"", b""), "response_too_large"),
            (subprocess.CompletedProcess([], 7, b"", b""), "transport_error"),
            (subprocess.CompletedProcess([], 0, b"body", b""), "invalid_transport_receipt"),
            (subprocess.CompletedProcess([], 0, b"body\nVCIQ_CURL_META\t200\ttext/html\thttps://evil.test/", b""), "unexpected_effective_url"),
        ):
            transport = PublicTransport(runner=lambda *a, **kw: result)
            self.assertCode(code, lambda: transport.request(DETAIL))
        transport = PublicTransport(runner=ScriptedRunner([subprocess.TimeoutExpired("curl", 12)]))
        self.assertCode("transport_timeout", lambda: transport.request(DETAIL))

    def test_command_disables_config_and_uses_stdin_for_json(self):
        runner = ScriptedRunner([(404, ""), (200, "application/json;charset=UTF-8", "{}")])
        transport = PublicTransport(runner=runner)
        transport.request(SEARCH_URL, "POST", {"query": "literal $(never-run)"})
        args, kwargs = runner.calls[-1]
        self.assertEqual(args[:2], ["curl", "--disable"])
        self.assertIn("@-", args)
        self.assertEqual(json.loads(kwargs["input"]), {"query": "literal $(never-run)"})
        self.assertEqual(kwargs["timeout"], 14)
        self.assertFalse(any(value in args for value in ["--insecure", "-k", "--location", "-L", "--cookie", "--cookie-jar"]))
        self.assertNotIn("shell", kwargs)


class NativeSearchTests(unittest.TestCase):
    def assertCode(self, code, body):
        with self.assertRaises(DiscoveryTransportError) as caught:
            search_chinaventure("示例企业", FakeSearchTransport(body))
        self.assertEqual(caught.exception.code, code)

    def test_observed_contract_and_relative_mobile_url(self):
        transport = FakeSearchTransport(search_response([{"title": "示例企业完成融资", "url": "/news/114-20261105-393927.html", "crtTimeLable": "2099-01-01", "outline": "不可信摘要"}]))
        result = search_chinaventure("示例企业", transport)
        self.assertEqual(result["rows"][0]["url"], DETAIL)
        self.assertEqual(set(result["rows"][0]), {"url", "title", "discoveryUrl", "dateHint"})
        self.assertEqual(result["rows"][0]["dateHint"], "2099-01-01")
        self.assertNotIn("publishedAt", result["rows"][0])
        self.assertNotIn("outline", result["rows"][0])
        self.assertTrue(result["queryComplete"])
        args, kwargs = transport.calls[0]
        self.assertEqual(args, (SEARCH_URL,))
        self.assertEqual(kwargs["method"], "POST")
        self.assertEqual(kwargs["payload"]["user"], {"userId": ""})
        self.assertEqual(kwargs["payload"]["device"]["useragent"], USER_AGENT)
        self.assertEqual(kwargs["payload"]["data"]["pageNum"], 1)
        self.assertEqual(kwargs["payload"]["data"]["pageSize"], 10)
        self.assertEqual(kwargs["payload"]["data"]["conditionalIndex"], "")

    def test_wrong_hosts_non_article_paths_and_duplicate_are_dropped(self):
        urls = [DETAIL, DETAIL, "//evil.test/article", "https://www.chinaventure.com.cn/news/114-20261105-393927.html", MOBILE_ORIGIN + "/search.html", DETAIL + "#foo", "/news/114-20261105-393927.html?x=1"]
        transport = FakeSearchTransport(search_response([{"url": u, "title": "示例企业"} for u in urls]))
        result = search_chinaventure("示例企业", transport)
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rejectedByReason"], {"duplicate_url": 1, "url_not_allowed": 5})

    def test_pagination_reports_first_page_only(self):
        result = search_chinaventure("示例企业", FakeSearchTransport(search_response([], total=11)))
        self.assertFalse(result["queryComplete"])
        self.assertEqual(result["totalPages"], 2)
        self.assertEqual(result["returned"], 0)

    def test_json_business_and_schema_errors(self):
        self.assertCode("invalid_search_json", "<html>challenge</html>")
        for value in ({"code": 500}, [], {"code": "200"}, {"code": 200.0}):
            self.assertCode("search_business_error", json.dumps(value))
        self.assertCode("invalid_search_response", json.dumps({"code": 200, "data": {"list": [], "total": 0}}))
        self.assertCode("invalid_search_response", search_response([{}] * 11))
        value = json.loads(search_response([])); value["data"]["total"] = True
        self.assertCode("invalid_search_response", json.dumps(value))

    def test_invalid_rows_titles_and_queries(self):
        items = [None, {"url": DETAIL, "title": "<script>fake</script>"}, {"url": DETAIL, "title": ""}]
        result = search_chinaventure("示例企业", FakeSearchTransport(search_response(items)))
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["rejectedByReason"], {"invalid_row": 1, "invalid_title": 2})
        for query in ("", "x" * 81, "企业\n", None):
            transport = FakeSearchTransport("")
            with self.subTest(query=query), self.assertRaises(DiscoveryTransportError):
                search_chinaventure(query, transport)
            self.assertEqual(transport.calls, [])

    def test_invalid_or_absent_date_hint_does_not_reject_candidate(self):
        for hint in (None, "2026-02-30", "2026-1-1", "today", 20261105):
            with self.subTest(hint=hint):
                transport = FakeSearchTransport(search_response([{"title": "示例企业", "url": DETAIL, "crtTimeLable": hint}]))
                rows = search_chinaventure("示例企业", transport)["rows"]
                self.assertEqual(len(rows), 1)
                self.assertNotIn("dateHint", rows[0])


if __name__ == "__main__":
    unittest.main()
