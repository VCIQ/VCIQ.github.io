"""Offline evidence for actual WeChat and whitelisted publisher HTML parsers."""
import copy
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import unittest
from contextlib import contextmanager, redirect_stderr
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from tools import article_candidate_ledger as audit
from tools import crawl_articles as crawler
from tools import wechat_public_sources


TODAY = datetime.now(UTC).date().isoformat()
DIRECT = "https://mp.weixin.qq.com/s/synthetic-raw-evidence"
OFFICIAL = "https://publisher.example.test/article/synthetic"


def fresh_module(name):
    path = Path(wechat_public_sources.__file__).with_name(name + ".py")
    spec = importlib.util.spec_from_file_location("tools._raw_test_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def source(identifier="user-track-wechat-qbitai-ai", **overrides):
    return {"id": identifier, "name": "合成媒体", "publisherEntity": "合成媒体",
            "url": "https://search.example.test/feed", "adapter": "wechat_search",
            "sector": "AI / AGI", "region": "中国", "keywords": ["推理模型", "机器人"],
            "trackedCompanies": ["OpenAI"], "trackedPeople": [], "maxItems": 1,
            "sourceLevel": "媒体报道", "expectedAccounts": ["合成媒体"],
            "officialCrosspostHosts": ["publisher.example.test"], "maxArticleAgeDays": 45,
            **overrides}


def page(*, account="合成媒体", title="OpenAI发布合成测试推理模型", date=TODAY):
    return (f'<html><head><meta property="og:title" content="{title}">'
            f'<meta property="article:published_time" content="{date}"></head>'
            f'<body><a id="js_name">{account}</a><div id="js_content">'
            'OpenAI发布合成测试推理模型与机器人研究结果，仅供离线测试。'
            '</div></body></html>')


def feed(urls):
    from xml.sax.saxutils import escape
    return '<rss><channel>' + ''.join(
        '<item><title>合成发现记录</title><link>' + escape(url) + '</link></item>'
        for url in urls) + '</channel></rss>'


@contextmanager
def capture():
    ledger = audit.CandidateLedger("synthetic-offline-observation")
    token = audit.RAW_ACTIVE.set(ledger)
    try:
        yield ledger
    finally:
        audit.RAW_ACTIVE.reset(token)


class WeChatRawEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.wechat = fresh_module("wechat_public_sources")
        self.registry = fresh_module("wechat_registry_bridge")

    def assert_exact_identities(self, articles, ledger):
        actual = {(row["acceptedIdentity"]["articleId"],
                   row["acceptedIdentity"]["sourceId"],
                   row["acceptedIdentity"]["urlSha256"])
                  for row in ledger.raw_candidates if "acceptedIdentity" in row}
        self.assertEqual(actual, {audit.identity(article) for article in articles})

    def crawl_direct(self, spec, urls=None, bodies=None):
        urls = [DIRECT] if urls is None else urls
        bodies = {DIRECT: page()} if bodies is None else bodies
        def fetch(url):
            value = bodies[url]
            if isinstance(value, Exception):
                raise value
            return value
        with patch.object(crawler, "fetch_text", return_value=feed(urls)), \
                patch.object(self.wechat, "fetch_public_wechat_page", side_effect=fetch), \
                patch.object(self.wechat.time, "sleep"):
            return self.wechat.crawl_wechat_source(spec, "offline-test", crawler)

    def crawl_official(self, spec, *, body=None):
        spec = {**spec, "publicIndexUrls": ["https://publisher.example.test/profile"]}
        rows = [{"url": OFFICIAL, "kind": "official", "title": "合成索引提示"}]
        with patch.object(crawler, "fetch_text", return_value=feed([])), \
                patch.object(self.registry, "_fallback_index_rows", return_value=(rows, 0)), \
                patch.object(self.registry, "_fetch_cached", return_value=page() if body is None else body):
            return self.wechat.crawl_wechat_source(spec, "offline-test", crawler)

    def test_original_html_crawl_records_the_actual_returned_identity(self):
        expected, _ = self.crawl_direct(source())
        self.assertEqual(len(expected), 1)
        with capture() as ledger:
            actual, _ = self.crawl_direct(source())
        self.assertEqual(actual, expected)
        self.assertEqual(len(ledger.raw_candidates), 1)
        self.assert_exact_identities(actual, ledger)

    def test_registry_official_html_fallback_records_real_parser_identity(self):
        self.registry.install(self.wechat)
        expected, _ = self.crawl_official(source())
        self.assertEqual(len(expected), 1)
        self.assertEqual(expected[0]["sourceKind"], "official-website")
        with capture() as ledger:
            actual, _ = self.crawl_official(source())
        self.assertEqual(actual, expected)
        self.assertEqual(len(ledger.raw_candidates), 1)
        self.assert_exact_identities(actual, ledger)


    def test_signed_original_url_is_bound_after_the_parser_restores_it(self):
        signed = "https://mp.weixin.qq.com/s?__biz=fixture&mid=1&sn=synthetic&timestamp=123"
        expected = self.wechat.parse_wechat_article(source(), signed, page(), crawler)
        with capture() as ledger:
            actual = self.wechat.parse_wechat_article(source(), signed, page(), crawler)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["source"]["url"], signed)
        self.assert_exact_identities([actual], ledger)
        self.assertEqual(ledger.raw_candidates[0]["acceptedIdentity"]["urlSha256"],
                         hashlib.sha256(signed.encode()).hexdigest())
        encoded = json.dumps(ledger.raw_candidates, ensure_ascii=False)
        self.assertNotIn(signed, encoded)
        self.assertNotIn(actual["title"], encoded)
        self.assertNotIn(actual["summary"], encoded)

    def test_registry_rejects_account_block_and_discovery_date_without_acceptance(self):
        self.registry.install(self.wechat)
        cases = [(page(account="无关媒体"), {}, "original-account-mismatch"),
                 (page(account=""), {}, "original-account-missing"),
                 ("当前环境存在异常", {}, "original-block-page"),
                 (page(date=""), {"fallback_date": TODAY}, "invalid-or-missing-date")]
        for body, kwargs, reason in cases:
            with self.subTest(reason=reason), capture() as ledger:
                actual = self.wechat.parse_wechat_article(source(), DIRECT, body, crawler, **kwargs)
            self.assertIsNone(actual)
            self.assertEqual(len(ledger.raw_candidates), 1)
            self.assertEqual(ledger.raw_candidates[0]["parserDecision"], reason)
            self.assertNotIn("acceptedIdentity", ledger.raw_candidates[0])

    def test_registry_post_parse_date_rejection_remains_a_separate_adapter_decision(self):
        self.registry.install(self.wechat)
        with capture() as ledger:
            actual = self.wechat.parse_wechat_article(source(), DIRECT, page(date="2000-01-01"), crawler)
        self.assertIsNone(actual)
        # The HTML really parsed, then the registry rejected it. This evidence
        # must not be confused with a returned crawl-accepted candidate.
        self.assertEqual(ledger.raw_candidates[0]["parserDecision"], "parser-accepted")
        self.assertEqual(ledger.adapter_decisions[0]["decision"], "original-date-missing-or-stale")
        self.assertEqual(ledger.rows, [])

    def test_original_url_guard_does_not_create_evidence_from_proxy_or_index_rows(self):
        self.registry.install(self.wechat)
        guard = fresh_module("wechat_original_redirect_bridge")
        guard.install(self.wechat, self.registry)
        fallback = fresh_module("wechat_index_record_fallback")
        with capture() as ledger:
            self.assertIsNone(self.wechat.parse_wechat_article(
                source(), "https://index.example.test/proxy", page(), crawler))
            self.assertIsNone(fallback._build_index_article(
                {"url": DIRECT, "title": "合成配置种子", "date": TODAY}, source(), crawler, self.wechat))
        self.assertEqual(ledger.raw_candidates, [])
        self.assertEqual(ledger.adapter_decisions[0]["decision"], "original-url-not-allowed")

    def test_original_parser_empty_missing_fields_and_irrelevance_are_observed(self):
        irrelevant = page(title="城市生活方式观察").replace(
            "OpenAI发布合成测试推理模型与机器人研究结果，仅供离线测试。", "周末旅游与城市生活观察。")
        for body, reason in [("", "empty-response"), (page(title=""), "missing-title"),
                             (page(date="invalid"), "invalid-or-missing-date"),
                             (irrelevant, "relevance-mismatch")]:
            with self.subTest(reason=reason), capture() as ledger:
                self.assertIsNone(self.wechat.parse_wechat_article(source(), DIRECT, body, crawler))
            self.assertEqual(ledger.raw_candidates[0]["parserDecision"], reason)
            self.assertNotIn("acceptedIdentity", ledger.raw_candidates[0])

    def test_discovery_rejections_duplicates_and_cap_preserve_scanning_and_requests(self):
        urls = ["https://unrelated.example.test/story", DIRECT, DIRECT, DIRECT + "-second", DIRECT + "-cap"]
        bodies = {DIRECT: page(), DIRECT + "-second": page()}
        spec = source(maxItems=2)
        expected = self.crawl_direct(spec, urls, bodies)
        with capture() as ledger:
            actual = self.crawl_direct(source(maxItems=2), urls, bodies)
        self.assertEqual(actual, expected)
        self.assertEqual(actual[1]["scanned"], 2)
        self.assertEqual([row["ordinal"] for row in ledger.raw_candidates], [2, 4])
        self.assert_exact_identities(actual[0], ledger)
        self.assertEqual([row["decision"] for row in ledger.adapter_decisions], [
            "host-not-allowed", "original-parser-accepted", "duplicate-url",
            "original-parser-accepted", "source-item-cap-not-evaluated"])

    def test_fetch_failure_cannot_fabricate_html_parser_evidence(self):
        with redirect_stderr(io.StringIO()):
            expected = self.crawl_direct(source(), bodies={DIRECT: OSError("offline fixture")})
            with capture() as ledger:
                actual = self.crawl_direct(source(), bodies={DIRECT: OSError("offline fixture")})
        self.assertEqual(actual, expected)
        self.assertEqual(actual[0], [])
        self.assertEqual(ledger.raw_candidates, [])
        self.assertEqual(ledger.adapter_decisions[0]["decision"], "original-fetch-or-parse-error")


    def test_official_fallback_needs_a_real_allowed_dated_article(self):
        self.registry.install(self.wechat)
        for spec, body, reason in [
            (source(officialCrosspostHosts=[]), page(), "publisher-host-not-allowed"),
            (source(), page(date="2000-01-01"), "invalid-or-stale-date"),
            (source(), "<html></html>", "missing-summary"),
        ]:
            with self.subTest(reason=reason), capture() as ledger:
                articles, status = self.crawl_official(spec, body=body)
            self.assertEqual(articles, [])
            self.assertEqual(status["status"], "error")
            self.assertEqual(ledger.raw_candidates[0]["parserDecision"], reason)
            self.assertNotIn("acceptedIdentity", ledger.raw_candidates[0])

    def test_twelve_real_source_ids_keep_separate_synthetic_parser_identities(self):
        self.registry.install(self.wechat)
        suffixes = ("aitopics-ai", "aitopics-robotics", "chipmaster-semiconductor",
                    "deeptechchina-ai", "deeptechchina-biotech", "deeptechchina-materials",
                    "deeptechchina-quantum", "gg-robot-robotics", "icsmart-semiconductor",
                    "qbitai-ai", "qbitai-robotics", "zhidx-semiconductor")
        articles = []
        with capture() as ledger:
            for suffix in suffixes:
                spec = source("user-track-wechat-" + suffix)
                articles.extend(self.crawl_direct(copy.deepcopy(spec))[0])
                articles.extend(self.crawl_official(copy.deepcopy(spec))[0])
        self.assertEqual(len(articles), 24)
        self.assertEqual(len(ledger.raw_candidates), 24)
        self.assert_exact_identities(articles, ledger)
        self.assertEqual(len({row["sourceId"] for row in ledger.raw_candidates}), 12)

    def test_runtime_thread_context_reaches_the_actual_wechat_parser(self):
        specs = [source("user-track-wechat-qbitai-ai"), source("user-track-wechat-qbitai-robotics")]
        def route(spec, user_agent):
            return self.wechat.crawl_wechat_source(spec, user_agent, crawler)
        before = audit.RAW_ACTIVE.get()
        with patch.object(crawler, "_crawl_config_source", side_effect=route), \
                patch.object(crawler, "fetch_text", return_value=feed([DIRECT])), \
                patch.object(self.wechat, "fetch_public_wechat_page", return_value=page()), \
                patch.object(self.wechat.time, "sleep"), capture() as ledger:
            articles, statuses, errors = crawler._crawl_config_group(specs, "offline-test")
        self.assertEqual(errors, [])
        self.assertEqual(len(statuses), 2)
        self.assertEqual(len(ledger.raw_candidates), 2)
        self.assert_exact_identities(articles, ledger)
        self.assertIs(audit.RAW_ACTIVE.get(), before)

    def test_sogou_discovery_propagates_original_row_ordinal_to_html_parser(self):
        self.registry.install(self.wechat)
        sogou = fresh_module("wechat_sogou_bridge")
        sogou.install(self.wechat)
        rows = [{"title": "unresolved synthetic hint"},
                {"directUrl": DIRECT, "account": "合成媒体", "publishedAt": TODAY}]
        with patch.object(sogou.wechat_sogou_index, "discover", return_value=(rows, {"scanned": 2})), \
                patch.object(self.wechat, "fetch_public_wechat_page", return_value=page()):
            expected = self.wechat.crawl_wechat_source(source(), "offline-test", crawler)
            with capture() as ledger:
                actual = self.wechat.crawl_wechat_source(source(), "offline-test", crawler)
        self.assertEqual(actual, expected)
        self.assertEqual(len(ledger.raw_candidates), 1)
        self.assertEqual(ledger.raw_candidates[0]["ordinal"], 2)
        self.assert_exact_identities(actual[0], ledger)
        self.assertEqual(ledger.adapter_decisions[0]["decision"], "unresolved-original-url")

    def test_unresolved_sogou_fallback_has_no_synthetic_acceptance(self):
        sogou = fresh_module("wechat_sogou_bridge")
        sogou.install(self.wechat)
        rows = [{"title": "合成配置标题", "publishedAt": TODAY, "summary": "合成配置摘要"}]
        with patch.object(sogou.wechat_sogou_index, "discover", return_value=(rows, {"scanned": 1})), \
                patch.object(crawler, "fetch_text", return_value=feed([])), \
                patch.object(self.wechat, "fetch_public_wechat_page") as original_http, capture() as ledger:
            articles, status = self.wechat.crawl_wechat_source(source(), "offline-test", crawler)
        self.assertEqual(articles, [])
        self.assertEqual(status["status"], "error")
        original_http.assert_not_called()
        self.assertEqual(ledger.raw_candidates, [])

    def test_direct_script_imports_share_the_crawler_raw_context(self):
        script = '''
import sys
sys.path.insert(0, sys.argv[1])
import crawl_articles as c
import wechat_public_sources as w
import wechat_registry_bridge as r
import wechat_sogou_bridge as s
import wechat_original_redirect_bridge as o
assert all(m.article_candidate_ledger is c.article_candidate_ledger for m in (w,r,s,o))
ledger=c.article_candidate_ledger.CandidateLedger('isolated-test')
token=c.article_candidate_ledger.RAW_ACTIVE.set(ledger)
try:
    spec={'id':'user-track-wechat-script-test','name':'Fixture','trackedCompanies':['OpenAI']}
    body='<meta property="og:title" content="OpenAI synthetic release"><meta property="article:published_time" content="2026-12-01"><div id="js_content">OpenAI synthetic release</div>'
    article=w.parse_wechat_article(spec,'https://mp.weixin.qq.com/s/fixture',body,c)
    assert article is not None and len(ledger.raw_candidates)==1
    assert ledger.raw_candidates[0]['acceptedIdentity']['articleId']==article['id']
finally:
    c.article_candidate_ledger.RAW_ACTIVE.reset(token)
'''
        result = subprocess.run([sys.executable, "-I", "-c", script,
                                 str(Path(wechat_public_sources.__file__).parent)],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_generic_fallback_only_metadata_does_not_claim_original_html_identity(self):
        kwargs = {"fallback_title": "OpenAI合成索引标题发布", "fallback_summary": "OpenAI合成索引摘要",
                  "fallback_date": TODAY}
        spec = source(expectedAccounts=[])
        expected = self.wechat.parse_wechat_article(spec, DIRECT, "<html></html>", crawler, **kwargs)
        self.assertIsNotNone(expected)
        with capture() as ledger:
            actual = self.wechat.parse_wechat_article(spec, DIRECT, "<html></html>", crawler, **kwargs)
        self.assertEqual(actual, expected)
        self.assertEqual(ledger.raw_candidates[0]["parserDecision"], "fallback-only-metadata")
        self.assertNotIn("acceptedIdentity", ledger.raw_candidates[0])
        self.assertEqual(ledger.adapter_decisions[0]["decision"], "accepted-without-original-content")

    def test_official_metadata_only_fallback_does_not_claim_article_html_identity(self):
        self.registry.install(self.wechat)
        row = {"url": OFFICIAL, "title": "OpenAI合成索引标题发布", "summary": "OpenAI合成索引摘要"}
        body = f'<meta property="article:published_time" content="{TODAY}">'
        expected = self.registry._parse_official_crosspost(source(), row, body, crawler)
        self.assertIsNotNone(expected)
        with capture() as ledger:
            actual = self.registry._parse_official_crosspost(source(), row, body, crawler)
        self.assertEqual(actual, expected)
        self.assertEqual(ledger.raw_candidates[0]["parserDecision"], "fallback-only-metadata")
        self.assertNotIn("acceptedIdentity", ledger.raw_candidates[0])
        self.assertEqual(ledger.adapter_decisions[0]["decision"], "accepted-without-original-content")


if __name__ == "__main__":
    unittest.main()
