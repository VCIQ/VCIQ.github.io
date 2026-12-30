import unittest

from tools.venture_peer_sources import SOURCES, collect


class VenturePeerSourcesTest(unittest.TestCase):
    def read(self, name, body):
        calls = []

        def fetch(url):
            calls.append(url)
            return body

        rows = collect(name, fetch)
        self.assertEqual(calls, [SOURCES[name]])
        return rows

    def test_deepzero_uses_heading_link_and_footer_in_its_own_card(self):
        template = ('<div class="txt"><div class="top"><a href="/news/news_center/{}.html">'
                    '<h5>联合方案 | DeepZero &amp; 合作伙伴</h5></a></div>'
                    '<div class="info"><a href="/news/news_center/3.html">摘要与图片日期 2024-05-01</a></div>'
                    '<div class="bot"><div class="date">{}</div></div></div>')
        body = template.format(1, "") + template.format(2, "2024-06-02")
        self.assertEqual(self.read("深演智能", body), [
            dict(kind="official", publisher="深演智能", date="2024-06-02",
                 title="联合方案 | DeepZero & 合作伙伴", url="https://www.deepzero.com/news/news_center/2.html")
        ])

    def test_eclicktech_only_accepts_exact_company_permalinks(self):
        item = ('<a href="{}"><div><h4>品牌营销工具更新</h4><h6>2024-02-29</h6></div></a>')
        paths = [
            "https://www.eclicktech.com.cn/index.php?c=show&amp;id=1245",
            "/html/company/91.html",
            "/index.php?c=show&id=1245&callback=elsewhere",
            "/index.php?c=show&id=xyz",
            "/html/company/92.html?ref=home",
            "/html/company/",
        ]
        rows = self.read("易点天下", "".join(item.format(p) for p in paths))
        self.assertEqual([row["url"] for row in rows], [
            "https://www.eclicktech.com.cn/index.php?c=show&id=1245",
            "https://www.eclicktech.com.cn/html/company/91.html",
        ])
        misplaced = '<a href="/html/company/91.html"><div><h5>新闻没有日期</h5></div><div><h6>2024-01-01</h6></div></a>'
        with self.assertRaises(ValueError):
            self.read("易点天下", misplaced)

    def test_meetsocial_exact_date_and_no_guessing(self):
        def card(n, day):
            return (f'<a href="/news/{n}"><img alt="not the title" src="/20240101.jpg">'
                    f'<div class="new_s_txt"><div class="new_m_box"><time>{day}</time></div>'
                    '<h3>飞书深诺 <b>Marvy 2.0</b> 正式发布</h3></div></a>')

        body = "".join(card(i, d) for i, d in enumerate(
            ["yesterday", "", "Feb 30, 2024", "Jan 1, 2999", "Jan 4, 2024", "Dec 30, 2024"]))
        rows = self.read("飞书深诺", body)
        self.assertEqual([item["date"] for item in rows], ["2024-12-30", "2024-01-04"])
        self.assertEqual(rows[0]["title"], "飞书深诺 Marvy 2.0 正式发布")

    def test_noumena_feature_and_list_reject_external_and_ambiguous_articles(self):
        item = '<a href="{}"><time>2024.07.18</time><b>GrowX 工作台发布</b><i>→</i></a>'
        feature = '<a href="new-product.html"><div><time>2024.07.28</time><h2>发布新产品演示</h2></div></a>'
        paths = ["growx-launch.html", "growx-launch.html", "index.html", "https://www.news.cn/news/foreign.html",
                 "https://www.noumena.com.cn@example.org/news/growx.html", "//example.org/news/growx.html",
                 "https://www.noumena.com.cn.other.org/news/growx.html", "http://www.noumena.com.cn/news/a1.html",
                 "javascript:alert(1)", "../news/escape.html", "post.html#item", "post.html?query=1", "a\\b.html"]
        body = feature + "".join(item.format(p) for p in paths)
        body += item.format("duplicate.html") + item.format("duplicate.html").replace("07.18", "07.19")
        rows = self.read("物自体科技（Noumena）", body)
        self.assertEqual([item["url"] for item in rows], [
            "https://www.noumena.com.cn/news/new-product.html",
            "https://www.noumena.com.cn/news/growx-launch.html",
        ])

    def test_changelog_keeps_title_and_checks_visible_date_against_datetime(self):
        card = ('<a href="/changelog/update-one"><p class="changelog-card-date">'
                '<time datetime="2024-12-10">Dec 10, 2024</time></p>'
                '<h3 class="changelog-card-title">Create video ads</h3><p>Read more</p></a>')
        self.assertEqual(self.read("Madgicx", card)[0]["title"], "Create video ads")
        with self.assertRaises(ValueError):
            self.read("Madgicx", card.replace("Dec 10", "Dec 11"))

    def test_skai_newsroom_ignores_undated_navigation_links(self):
        card = ('<a href="/press-releases/new-team/"><span class="tab-content__post-date">'
                'September 23, 2024</span><h2>Skai promotes new leader</h2></a>')
        body = '<a href="/press-releases/new-team/">Read more</a>' + card
        self.assertEqual(self.read("Skai", body)[0]["date"], "2024-09-23")

    def test_growthgpt_limit_is_applied_after_sorting_and_deduplication(self):
        item = ('<a href="/zh/blog/release-{0}"><time dateTime="2024-08-{0:02}">2024/08/{0:02}</time>'
                '<h2>Halo 更新说明</h2><p>正文摘要</p></a>')
        body = "".join(item.format(i) for i in range(1, 26)) + item.format(25)
        rows = self.read("LeapMind Growth", body)
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[0]["date"], "2024-08-25")
        self.assertEqual(rows[-1]["date"], "2024-08-06")

    def test_unrecognised_page_is_an_outage(self):
        for name in SOURCES:
            with self.subTest(name=name), self.assertRaises(ValueError):
                collect(name, lambda _: "<html><h1>Try again later</h1></html>")
