import json
import unittest
from unittest.mock import patch

from tools.prelisting_article_evidence import (
    extract_article_evidence,
    is_safe_public_http_url,
)


class PrelistingArticleEvidenceTests(unittest.TestCase):
    def test_extracts_article_metadata_and_jsonld_body(self):
        html = """<!doctype html><html><head>
        <title>杉数科技完成D轮融资</title>
        <link rel="canonical" href="https://news.example.com/article/1">
        <meta property="og:site_name" content="示例财经">
        <meta property="og:description" content="杉数科技宣布完成D轮融资">
        <meta property="article:published_time" content="2026-11-22T08:00:00+08:00">
        <script type="application/ld+json">
        {"@type":"NewsArticle","articleBody":"杉数科技完成D轮融资，红杉中国领投。","datePublished":"2026-11-22T08:00:00+08:00","author":{"name":"记者甲"},"publisher":{"name":"示例财经"}}
        </script></head><body><p>正文摘要</p></body></html>"""
        result = extract_article_evidence(html)
        self.assertEqual(result["htmlTitle"], "杉数科技完成D轮融资")
        self.assertEqual(result["publishedTime"], "2026-11-22T08:00:00+08:00")
        self.assertEqual(result["canonicalUrl"], "https://news.example.com/article/1")
        self.assertEqual(result["publisherName"], "示例财经")
        self.assertEqual(result["authorNames"], ["记者甲"])
        self.assertIn("红杉中国领投", result["articleBody"])
        self.assertEqual(result["bodyExtractionMethod"], "jsonld_articleBody")

    def test_falls_back_to_visible_text_without_scripts(self):
        result = extract_article_evidence("<html><body><p>公开新闻正文内容</p></body></html>")
        self.assertIn("公开新闻正文内容", result["articleBody"])
        self.assertEqual(result["bodyExtractionMethod"], "visible_text_fallback")

    def test_prefers_article_semantic_text_and_excludes_navigation_chrome(self):
        html = """<html><body>
        <nav>首页 资讯 快讯 活动 研究 关于</nav>
        <header>网站品牌 登录 注册 EN</header>
        <main><article>
          <h1>凌川科技完成10亿元B轮融资</h1>
          <p>本轮由亦庄国投屹唐盛和基金、启明创投、朝晖资本联合领投。</p>
        </article></main>
        <footer>联系我们 版权声明</footer>
        </body></html>"""
        result = extract_article_evidence(html)
        self.assertEqual(result["bodyExtractionMethod"], "semantic_article_text")
        self.assertIn("亦庄国投屹唐盛和基金", result["articleBody"])
        self.assertNotIn("首页", result["articleBody"])
        self.assertNotIn("登录", result["articleBody"])
        self.assertNotIn("联系我们", result["articleBody"])

    def test_falls_back_to_visible_text_when_no_semantic_container_exists(self):
        html = "<html><body><nav>首页</nav><div>独立新闻正文内容足够长。</div></body></html>"
        result = extract_article_evidence(html)
        self.assertEqual(result["bodyExtractionMethod"], "visible_text_fallback")
        self.assertIn("独立新闻正文内容", result["articleBody"])
        self.assertNotIn("首页", result["articleBody"])

    def test_block_boundaries_separate_chrome_from_financing_paragraph(self):
        html = (
            "<div>" + "首页 资讯 财经 新闻 " * 30 + "</div>"
            "<h1>杉数科技完成数亿元D轮融资</h1>"
            "<p>11月23日，杉数科技宣布近日完成数亿元人民币D轮融资，"
            "投资方包括国家绿色发展基金、上海集成电路产业投资基金、普陀资本等。</p>"
        )
        result = extract_article_evidence(html)
        lines = result["articleBody"].splitlines()
        self.assertEqual(len(lines), 3)
        self.assertGreater(len(lines[0]), 240)
        self.assertEqual(lines[1], "杉数科技完成数亿元D轮融资")
        self.assertTrue(lines[2].startswith("11月23日，杉数科技"))
        self.assertLess(len(lines[2]), 240)

    def test_inline_markup_keeps_investor_name_and_clause_intact(self):
        html = (
            "<article><h1>本轮融资</h1>"
            "<p>本轮由<span>中国移动</span><strong>链长基金</strong>领投，"
            "<a href='/fund'>Lavender Hill Capital Partners</a>参与投资。</p>"
            "<p>资金用于研发。<br>继续扩大生产。</p></article>"
        )
        body = extract_article_evidence(html)["articleBody"]
        self.assertEqual(body.splitlines(), [
            "本轮融资",
            "本轮由中国移动链长基金领投，Lavender Hill Capital Partners参与投资。",
            "资金用于研发。",
            "继续扩大生产。",
        ])

    def test_flags_observed_security_challenge_and_preserves_evidence(self):
        page_text = (
            "火山引擎 正在进行安全检测... 为保障您的访问安全，"
            "系统正在检测当前网络环境，该过程通常需要几秒钟，请耐心等待"
        )
        result = extract_article_evidence(f"<main><div>{page_text}</div></main>")
        self.assertEqual(result["articleBody"], page_text)
        self.assertEqual(result["bodyExtractionMethod"], "semantic_article_text")
        self.assertEqual(result["bodyAvailability"], "unavailable")
        self.assertEqual(result["bodyUnavailableReason"], "security_challenge")
        self.assertIn("系统正在检测当前网络环境", result["bodyAvailabilityEvidence"])

    def test_security_news_and_quoted_challenge_are_not_interstitials(self):
        bodies = [
            "公司正在进行安全检测，检测结果预计明日发布。",
            "安全检测团队升级系统，系统正在检测当前网络环境，请耐心等待测试结果。",
            "报道：用户看到“火山引擎 正在进行安全检测... 为保障您的访问安全，"
            "系统正在检测当前网络环境，该过程通常需要几秒钟，请耐心等待”的页面。",
        ]
        for body in bodies:
            with self.subTest(body=body):
                result = extract_article_evidence(f"<article><p>{body}</p></article>")
                self.assertEqual(result["bodyAvailability"], "available")
                self.assertIsNone(result["bodyUnavailableReason"])

    def test_jsonld_article_body_is_not_reclassified_as_challenge(self):
        body = (
            "火山引擎 正在进行安全检测... 为保障您的访问安全，"
            "系统正在检测当前网络环境，该过程通常需要几秒钟，请耐心等待"
        )
        payload = json.dumps({"@type": "NewsArticle", "articleBody": body}, ensure_ascii=False)
        html = f'<script type="application/ld+json">{payload}</script><p>请等待</p>'
        result = extract_article_evidence(html)
        self.assertEqual(result["articleBody"], body)
        self.assertEqual(result["bodyExtractionMethod"], "jsonld_articleBody")
        self.assertEqual(result["bodyAvailability"], "available")

    def test_metadata_only_page_has_no_available_body(self):
        result = extract_article_evidence("<head><title>新闻标题</title></head>")
        self.assertEqual(result["articleBody"], "")
        self.assertEqual(result["bodyAvailability"], "unavailable")
        self.assertEqual(result["bodyUnavailableReason"], "empty_body")

    @patch("tools.prelisting_article_evidence.socket.getaddrinfo")
    def test_rejects_public_hostname_resolving_to_private_ip(self, getaddrinfo):
        getaddrinfo.return_value = [(None, None, None, None, ("10.0.0.8", 443))]
        self.assertFalse(is_safe_public_http_url("https://news.example.com/article"))

    @patch("tools.prelisting_article_evidence.socket.getaddrinfo")
    def test_accepts_public_hostname_resolving_to_public_ip(self, getaddrinfo):
        getaddrinfo.return_value = [(None, None, None, None, ("93.184.216.34", 443))]
        self.assertTrue(is_safe_public_http_url("https://93.184.216.34/article"))

    @patch("tools.prelisting_article_evidence.socket.getaddrinfo", side_effect=OSError("DNS unavailable"))
    def test_fails_closed_when_dns_resolution_fails(self, getaddrinfo):
        self.assertFalse(is_safe_public_http_url("https://unresolvable.example/article"))

    def test_rejects_non_http_and_private_urls(self):
        self.assertFalse(is_safe_public_http_url("file:///etc/passwd"))
        self.assertFalse(is_safe_public_http_url("http://127.0.0.1/admin"))
        self.assertFalse(is_safe_public_http_url("http://localhost/"))
        self.assertTrue(is_safe_public_http_url("https://93.184.216.34/article"))


if __name__ == "__main__":
    unittest.main()
