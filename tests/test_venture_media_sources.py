from __future__ import annotations

import copy
import unittest
from datetime import date, datetime, timedelta

from tools import venture_media_sources as media


PEDAILY_URL = "https://news.pedaily.cn/202611/571246.shtml"
CHINAVENTURE_URL = "https://m.chinaventure.com.cn/news/114-20261105-393927.html"


def pedaily_html(*, title="墨芯人工智能完成近10亿C+轮融资", body=None,
                 stamp="2026-11-03T09:08:00+08:00"):
    if body is None:
        body = ("墨芯人工智能完成近10亿元人民币 <strong>C+轮融资</strong>，两轮累计融资近20亿元。"
                "本轮投资将用于产品研发、团队建设与市场拓展。公司介绍了芯片设计和推理系统的最新进展。"
                "这是一篇公司报道，保留原文日期和原文表述。")
    return (f'<meta property="article:published_time" content="{stamp}">'
            '<meta property="article:modified_time" content="2026-12-10T12:00:00+08:00">'
            f'<h1 id="newstitle">{title}</h1><div id="news-content">{body}</div>'
            '<div class="newsai">2023年C轮融资。另一家公司完成融资。</div>')


def chinaventure_html(*, title="聚时科技完成数亿元人民币股权融资", body=None,
                     stamp="2026-11-05 14:02:46", extra=""):
    if body is None:
        body = ("聚时科技完成数亿元C轮融资，财通资本、益华资本、日联科技、吉力创投。"
                "公司将持续推进工业智能技术的研发和应用，拓展相关产品服务。"
                "报道保留公司对产品研发、团队建设与发展计划的描述，不将历史轮次认定为本轮事件。")
    return ('<div class="article_content_mob">'
            f'<h1 class="maintitle_mob">{title}</h1>'
            f'<div class="article_resource">{stamp} 分钟 2 阅读需 351 字数</div>'
            f'<div class="article_container">{body}</div>{extra}</div>')


class CanonicalDetailTests(unittest.TestCase):
    def test_exact_hosts_and_shapes(self):
        self.assertEqual(media.canonical_detail_url(PEDAILY_URL, "pedaily"), PEDAILY_URL)
        self.assertEqual(media.canonical_detail_url(CHINAVENTURE_URL, "chinaventure"), CHINAVENTURE_URL)
        self.assertEqual(media.canonical_detail_url(PEDAILY_URL.replace("news.", "NEWS."), "pedaily"), PEDAILY_URL)

    def test_unsafe_and_non_detail_urls_rejected(self):
        urls = [
            PEDAILY_URL.replace("https:", "http:"),
            PEDAILY_URL.replace("news.pedaily.cn", "news.pedaily.cn.evil.test"),
            PEDAILY_URL.replace("news.pedaily.cn", "www.pedaily.cn"),
            PEDAILY_URL.replace("news.pedaily.cn", "news.pedaily.cn."),
            PEDAILY_URL.replace("https://", "https://user@"),
            PEDAILY_URL.replace("news.pedaily.cn", "news.pedaily.cn:443"),
            PEDAILY_URL.replace("/202611/", "/202613/"),
            PEDAILY_URL.replace("/202611/", "/202611/../202611/"),
            PEDAILY_URL.replace("/202611/", "//202611/"),
            PEDAILY_URL.replace("/202611/", "/%32%30%32%36%31%31/"),
            PEDAILY_URL.replace("/202611/", "/202611%2f"),
            PEDAILY_URL.replace("/202611/", "/202611\\"),
            PEDAILY_URL + "?utm_source=test", PEDAILY_URL + "?", PEDAILY_URL + "#",
            PEDAILY_URL + "/", " " + PEDAILY_URL, "\x00" + PEDAILY_URL,
            "https://news.pedaily.cn/202611/571246.shtml;other",
            "https://news.pedaily.cn/202611/571246.shtml%3fother",
            "https://news.pedaily.cn/202611/-1.shtml",
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(media.canonical_detail_url(url, "pedaily"), "")
        self.assertEqual(media.canonical_detail_url(CHINAVENTURE_URL.replace("20261105", "20260230"), "chinaventure"), "")
        self.assertEqual(media.canonical_detail_url(CHINAVENTURE_URL.replace("m.", "www."), "chinaventure"), "")
        self.assertEqual(media.canonical_detail_url("https://www.chinaventure.com.cn/rank/210/list.html", "chinaventure"), "")
        self.assertEqual(media.canonical_detail_url(PEDAILY_URL, "unknown"), "")


class DiscoveryTests(unittest.TestCase):
    def test_visible_links_only_and_no_hardcoded_fallback(self):
        index = "https://news.pedaily.cn/"
        markup = (f'<base href="https://evil.test/"><a href="{PEDAILY_URL}">墨芯人工智能融资</a>'
                  '<a href="/202611/571246.shtml">同一篇报道</a>'
                  '<a href="https://evil.test/202611/571246.shtml">其他网站</a>'
                  '<script><a href="/202611/571956.shtml">蓝点触控</a></script>'
                  '<div hidden><a href="/202611/571210.shtml">天链测控</a></div>'
                  '<div class="newsai"><a href="/202611/571956.shtml">AI 摘要</a></div>')
        rows = media.discover_detail_candidates(index, markup, "pedaily")
        self.assertEqual(rows, [{"url": PEDAILY_URL, "title": "墨芯人工智能融资", "discoveryUrl": index}])
        self.assertEqual(media.discover_detail_candidates(index, "<p>没有详情链接</p>", "pedaily"), [])

    def test_native_search_query_and_protocol_relative_links(self):
        index = "https://m.chinaventure.com.cn/searchword.html?word=%E8%81%9A%E6%97%B6"
        markup = f'<a href="//m.chinaventure.com.cn/news/114-20261105-393927.html">聚时科技</a>'
        self.assertEqual(media.discover_detail_candidates(index, markup, "chinaventure"), [
            {"url": CHINAVENTURE_URL, "title": "聚时科技", "discoveryUrl": index},
        ])

    def test_untrusted_index_base_path_tricks_and_duplicate_href(self):
        markup = f'<a href="{PEDAILY_URL}">墨芯人工智能</a>'
        for index in ("https://evil.test/", "http://news.pedaily.cn/", "https://u@news.pedaily.cn/",
                      "https://news.pedaily.cn:443/", "https://news.pedaily.cn/a/../"):
            self.assertEqual(media.discover_detail_candidates(index, markup, "pedaily"), [])
        markup = ('<base href="https://evil.test/">'
                  '<a href="/202611/571246.shtml" href="/202611/571956.shtml">双 href</a>'
                  '<a href="/202611/../202611/571246.shtml">绕过路径</a>'
                  '<a href="202611//571246.shtml">重复路径</a>'
                  '<a href="./202611/571246.shtml">当前路径</a>'
                  '<a href="/202611/571246.shtml#">空 fragment</a>')
        # urljoin must not be allowed to erase path traversal before validation.
        self.assertEqual(media.discover_detail_candidates("https://news.pedaily.cn/", markup, "pedaily"), [])


class DetailParserTests(unittest.TestCase):
    def test_pedaily_uses_published_time_and_scoped_visible_body(self):
        fields = media.parse_publisher_detail(PEDAILY_URL, pedaily_html())
        self.assertEqual(fields["publishedAt"], "2026-11-03")
        self.assertEqual(fields["publisher"], "pedaily")
        self.assertIn("C+轮融资", fields["title"])
        self.assertIn("C+轮融资", fields["body"])
        self.assertNotIn("2023年", fields["body"])
        self.assertNotIn("sourceRole", fields)
        self.assertNotIn("qualityScore", fields)
        self.assertNotIn("status", fields)

    def test_chinaventure_body_round_remains_body_only(self):
        fields = media.parse_publisher_detail(CHINAVENTURE_URL, chinaventure_html())
        self.assertEqual(fields["publishedAt"], "2026-11-05")
        self.assertIn("股权融资", fields["title"])
        self.assertIn("C轮融资", fields["body"])
        self.assertNotIn("round", fields)
        self.assertNotIn("amount", fields)
        self.assertNotIn("canonicalEventId", fields)

    def test_chinaventure_mobile_article_scope_excludes_related_and_comment_headings(self):
        markup = (chinaventure_html()
                  + '<aside class="articledetail_hotweek_mob clearfix" v-if="related.length">'
                  '<h1 class="inctitle">相关文章</h1><h1 v-text="item.title"></h1></aside>'
                  '<div class="comment_warpper_mob"><h1 class="inctitle">全部评论</h1>'
                  '<h1 class="common_nickname" v-text="comment.nickname"></h1>'
                  '<h1 class="common_nickname" v-text="reply.nickname"></h1></div>')
        fields = media.parse_publisher_detail(CHINAVENTURE_URL, markup)
        self.assertEqual(fields["title"], "聚时科技完成数亿元人民币股权融资")
        self.assertEqual(fields["publishedAt"], "2026-11-05")
        self.assertNotIn("全部评论", fields["body"])

    def test_chinaventure_only_observed_article_title_shape_is_accepted(self):
        cases = [
            (chinaventure_html().replace("article_content_mob", "other_wrapper"), "chinaventure_article_missing"),
            (chinaventure_html().replace("maintitle_mob", "other_title"), "chinaventure_headline_missing"),
            (chinaventure_html(extra='<h1>文章内部的其他标题</h1>'), "chinaventure_scoped_headline_ambiguous"),
            (chinaventure_html(extra='<h1></h1>'), "chinaventure_scoped_headline_ambiguous"),
            (chinaventure_html(extra='<h1 class="maintitle_mob">冲突的正式标题</h1>'), "chinaventure_headline_ambiguous"),
            (chinaventure_html() + chinaventure_html(), "chinaventure_article_ambiguous"),
        ]
        for markup, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                media.parse_publisher_detail(CHINAVENTURE_URL, markup)

    def test_chinaventure_date_and_body_must_be_inside_the_article_wrapper(self):
        for marker in ("article_resource", "article_container"):
            markup = chinaventure_html().replace(marker, "unrelated_field")
            outside = ('<div class="article_resource">2026-11-05 14:02:46</div>'
                       '<div class="article_container">聚时科技的站外正文</div>')
            reason = "chinaventure_date_missing" if marker == "article_resource" else "chinaventure_body_missing"
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, reason):
                media.parse_publisher_detail(CHINAVENTURE_URL, markup + outside)

    def test_missing_date_never_borrowed_from_modified_url_or_body(self):
        markup = pedaily_html().replace("article:published_time", "unrelated-date")
        with self.assertRaisesRegex(ValueError, "publication_time_missing"):
            media.parse_publisher_detail(PEDAILY_URL, markup)
        for stamp in ("2026-11-03", "2026-11-03T09:08:00", "2026-02-30T09:08:00+08:00",
                      "2026-11-03T25:08:00+08:00", "2026-11-03X09:08:00+08:00"):
            with self.subTest(stamp=stamp), self.assertRaisesRegex(ValueError, "publication_time_invalid"):
                media.parse_publisher_detail(PEDAILY_URL, pedaily_html(stamp=stamp))

    def test_duplicate_and_conflicting_dates_rejected(self):
        for extra in ("2026-11-03T09:08:00+08:00", "2026-11-04T09:08:00+08:00"):
            markup = pedaily_html() + f'<meta property="article:published_time" content="{extra}">'
            with self.assertRaisesRegex(ValueError, "publication_time_ambiguous"):
                media.parse_publisher_detail(PEDAILY_URL, markup)
        markup = chinaventure_html(stamp="2026-11-05 14:02:46 更新 2026-11-06 12:00:00")
        with self.assertRaisesRegex(ValueError, "publication_date_ambiguous"):
            media.parse_publisher_detail(CHINAVENTURE_URL, markup)
        markup = chinaventure_html() + '<meta property="article:published_time" content="2026-11-06T14:02:46+08:00">'
        with self.assertRaisesRegex(ValueError, "publication_date_conflict"):
            media.parse_publisher_detail(CHINAVENTURE_URL, markup)

    def test_duplicate_headline_body_and_date_container_even_identical_rejected(self):
        cases = [
            (PEDAILY_URL, pedaily_html() + '<h1>另一个标题</h1>', "headline_ambiguous"),
            (PEDAILY_URL, pedaily_html() + '<div id="news-content">另一篇正文</div>', "pedaily_body_ambiguous"),
            (PEDAILY_URL, pedaily_html() + '<div id="newstitle">另一个标题</div>', "publisher_headline_ambiguous"),
            (CHINAVENTURE_URL, chinaventure_html(extra='<div class="article_container">另一篇正文</div>'), "chinaventure_body_ambiguous"),
            (CHINAVENTURE_URL, chinaventure_html(extra='<div class="article_resource">2026-11-05 14:02:46</div>'), "chinaventure_date_ambiguous"),
        ]
        for url, markup, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                media.parse_publisher_detail(url, markup)

    def test_ignore_nonvisible_nodes_inside_and_outside_scoped_body(self):
        wrappers = [
            ("script", ""), ("style", ""), ("noscript", ""), ("template", ""),
            ("div", "hidden"), ("span", 'aria-hidden="true"'),
            ("div", 'style="DISPLAY: none !important"'),
            ("div", 'style="visibility: hidden"'), ("div", 'class="hidden"'),
            ("div", 'class="newsai"'),
        ]
        for tag, attrs in wrappers:
            polluted = f'<{tag} {attrs}>伪造公司伪造融资</{tag}>'
            markup = pedaily_html(body="墨芯人工智能的可见正文。" + polluted)
            # A hidden heading or metadata must not create a second field.
            if tag not in {"script", "style"}:
                markup += f'<{tag} {attrs}><h1>伪标题</h1><meta property="article:published_time" content="2099-01-01T00:00:00Z"></{tag}>'
            with self.subTest(tag=tag, attrs=attrs):
                fields = media.parse_publisher_detail(PEDAILY_URL, markup)
                self.assertEqual(fields["body"], "墨芯人工智能的可见正文。")
                self.assertEqual(fields["publishedAt"], "2026-11-03")

    def test_hidden_entire_body_and_unclosed_scope_rejected(self):
        markup = pedaily_html().replace('id="news-content"', 'id="news-content" hidden')
        with self.assertRaisesRegex(ValueError, "pedaily_body_missing"):
            media.parse_publisher_detail(PEDAILY_URL, markup)
        markup = '<body><meta property="article:published_time" content="2026-11-03T09:08:00+08:00"><h1 id="newstitle">墨芯人工智能融资</h1><div id="news-content">正文</body>'
        with self.assertRaisesRegex(ValueError, "pedaily_body_scope_unclosed"):
            media.parse_publisher_detail(PEDAILY_URL, markup)

    def test_duplicate_metadata_attributes_and_title_mismatch(self):
        markup = pedaily_html().replace('content="2026-11-03T09:08:00+08:00"',
                                        'content="2026-11-03T09:08:00+08:00" content="2026-11-04T09:08:00+08:00"')
        with self.assertRaisesRegex(ValueError, "ambiguous_publication_attributes"):
            media.parse_publisher_detail(PEDAILY_URL, markup)
        markup = pedaily_html() + '<meta property="article:published_time" property="other" content="2026-11-04T09:08:00+08:00">'
        with self.assertRaisesRegex(ValueError, "ambiguous_publication_attributes"):
            media.parse_publisher_detail(PEDAILY_URL, markup)
        markup = pedaily_html().replace('<h1 id="newstitle">', '<div id="newstitle">').replace('</h1>', '</div>')
        markup += '<h1>另一家公司的标题</h1>'
        with self.assertRaisesRegex(ValueError, "headline_mismatch"):
            media.parse_publisher_detail(PEDAILY_URL, markup)

    def test_body_historical_dates_are_not_publication_conflicts(self):
        fields = media.parse_publisher_detail(CHINAVENTURE_URL,
            chinaventure_html(body="聚时科技完成数亿元C轮融资。历史融资报道日期为2024-03-01。"))
        self.assertEqual(fields["publishedAt"], "2026-11-05")


class WatchlistEvaluatorTests(unittest.TestCase):
    def test_same_supplied_company_in_title_and_body_and_no_mutation(self):
        fields = media.parse_publisher_detail(PEDAILY_URL, pedaily_html())
        watchlist = [{"company": "墨芯人工智能", "trackSlug": "track-jq5v2n", "sector": "半导体"}]
        original = copy.deepcopy((fields, watchlist))
        result = media.evaluate_watchlist_candidate(fields, watchlist, date(2026, 12, 10))
        self.assertTrue(result["eligible"])
        self.assertEqual(result["ageDays"], 37)
        self.assertEqual(result["matches"], [{"company": "墨芯人工智能", "titleMatch": "墨芯人工智能",
                          "bodyMatch": "墨芯人工智能", "trackSlugs": ["track-jq5v2n"], "sector": "半导体"}])
        self.assertEqual((fields, watchlist), original)
        self.assertTrue(media.evaluate_watchlist_candidate(fields, ["墨芯人工智能"], date(2026, 12, 10))["eligible"])

    def test_window_today_and_45_inclusive_46_and_future_held(self):
        fields = media.parse_publisher_detail(PEDAILY_URL, pedaily_html())
        day = date(2026, 12, 10)
        for age, expected in [(0, True), (45, True), (46, False), (-1, False)]:
            candidate = {**fields, "publishedAt": (day - timedelta(days=age)).isoformat()}
            with self.subTest(age=age):
                self.assertEqual(media.evaluate_watchlist_candidate(candidate, ["墨芯人工智能"], day)["eligible"], expected)
        with self.assertRaisesRegex(ValueError, "45"):
            media.evaluate_watchlist_candidate(fields, ["墨芯人工智能"], day, window_days=46)
        with self.assertRaisesRegex(ValueError, "evaluation_day"):
            media.evaluate_watchlist_candidate(fields, ["墨芯人工智能"], datetime(2026, 12, 10))

    def test_aliases_must_be_explicitly_supplied_and_entity_cannot_cross_match(self):
        fields = media.parse_publisher_detail(PEDAILY_URL, pedaily_html(body="墨芯发布新产品。" + "产品技术与应用情况。" * 12))
        day = date(2026, 12, 10)
        self.assertFalse(media.evaluate_watchlist_candidate(fields, ["墨芯人工智能"], day)["eligible"])
        result = media.evaluate_watchlist_candidate(fields, [{"company": "墨芯人工智能", "aliases": ["墨芯"]}], day)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["matches"][0]["bodyMatch"], "墨芯")
        fields["body"] = "蓝点触控发布产品。" + "产品技术与应用情况。" * 12
        self.assertFalse(media.evaluate_watchlist_candidate(fields, ["墨芯人工智能", "蓝点触控"], day)["eligible"])

    def test_hidden_body_mentions_do_not_satisfy_company_gate(self):
        fields = media.parse_publisher_detail(PEDAILY_URL,
            pedaily_html(body="这是其他公司的技术信息。" * 12 + '<script>墨芯人工智能</script>'))
        result = media.evaluate_watchlist_candidate(fields, ["墨芯人工智能"], date(2026, 12, 10))
        self.assertFalse(result["eligible"])
        self.assertEqual(result["reason"], "watchlist_body_missing")

    def test_general_product_news_allowed_without_amount_or_financing_gate(self):
        fields = media.parse_publisher_detail(PEDAILY_URL,
            pedaily_html(title="蓝点触控发布新一代力觉传感器", body="蓝点触控发布新一代力觉传感器。" + "产品技术与应用情况。" * 12))
        result = media.evaluate_watchlist_candidate(fields, ["蓝点触控"], date(2026, 12, 10))
        self.assertTrue(result["eligible"])
        for key in ("status", "sourceId", "sourceRole", "evidenceGrade", "qualityScore", "canonicalEventId"):
            self.assertNotIn(key, result)

    def test_short_body_empty_watchlist_ascii_boundary_and_duplicate_company(self):
        fields = media.parse_publisher_detail(PEDAILY_URL, pedaily_html(body="墨芯人工智能完成融资。"))
        self.assertEqual(media.evaluate_watchlist_candidate(fields, ["墨芯人工智能"], date(2026, 12, 10))["reason"], "scoped_body_too_short")
        fields = media.parse_publisher_detail(PEDAILY_URL, pedaily_html())
        self.assertFalse(media.evaluate_watchlist_candidate(fields, [], date(2026, 12, 10))["eligible"])
        result = media.evaluate_watchlist_candidate(fields,
            [{"company": "墨芯人工智能", "trackSlug": "first"}, {"company": "墨芯人工智能", "trackSlug": "second"}], date(2026, 12, 10))
        self.assertEqual(len(result["matches"]), 1)
        self.assertEqual(result["matches"][0]["trackSlugs"], ["first", "second"])
        ascii_fields = {**fields, "title": "OpenAIFake launches a product", "body": "OpenAI releases a product. " * 8}
        self.assertFalse(media.evaluate_watchlist_candidate(ascii_fields, ["OpenAI"], date(2026, 12, 10))["eligible"])


if __name__ == "__main__":
    unittest.main()
