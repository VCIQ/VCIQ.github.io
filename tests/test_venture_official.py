import unittest

from tools.venture_official import SOURCES, collect


class VentureOfficialTest(unittest.TestCase):
    def test_qiming_detail_budget_and_date_scope(self):
        title = "启明星 | 星光科技完成A轮融资，启明创投领投"
        links = [f'<a href="/cn/node/{i}" data-node-id="{i}">{title}</a>' for i in (1, 1, 2, 3)]
        listing = ('<div class="news-list"><a href="https://example.org/cn/node/8" data-node-id="8">'
                   + title + '</a><a href="/cn/node/9">' + title + '</a>' + "".join(links) + '</div>')
        detail = (f'<h2>{title}</h2><div class="news-source"><span class="date-display-single">'
                  '2025/11/16</span></div><p>2024/10/13</p>')
        calls = []

        def fetch(url):
            calls.append(url)
            if url == SOURCES["启明创投"]:
                return listing
            if url.endswith("/1"):
                raise TimeoutError
            return detail

        rows = collect("启明创投", fetch)
        self.assertEqual(calls[1:], ["https://www.qimingvc.com/cn/node/1", "https://www.qimingvc.com/cn/node/2"])
        self.assertEqual(rows, [dict(title=title, url=calls[2], date="2025-11-16", publisher="启明创投", kind="official")])
        bad_detail = detail.replace("星光科技", "另一项目")
        self.assertEqual(collect("启明创投", lambda u: listing if u.endswith("newsroom") else bad_detail), [])

    def test_legend_matches_heading_and_publication_marker(self):
        title = "君联资本投资企业创新科技在港交所成功上市"
        listing = f'<a href="/d/news/22.html"><img src="20260321.jpg"><span>{title}</span></a>'
        page = f'<h3 class="title">{title}</h3><p class="mark"><font>发布时间：2025-02-12</font></p>'
        rows = collect("君联资本", lambda url: listing if url.endswith("/c/news.html") else page)
        self.assertEqual(rows[0]["date"], "2025-02-12")
        self.assertEqual(collect("君联资本", lambda _: listing), [])

    def test_shenzhen_requires_same_row_and_caps_results(self):
        card = ('<div class="main"><div class="time">2025-12-03</div>'
                '<div class="title"><a href="/article/{}">深创投集团已投企业创新科技登陆深交所创业板</a></div></div>')
        body = card.format(9).replace("2025-12-03", "2025-02-30") + card.format(8).replace("time", "other")
        body += "".join(card.format(i) for i in range(20, 40))
        rows = collect("深创投集团", lambda _: body)
        self.assertEqual(len(rows), 12)
        self.assertTrue(rows[0]["url"].endswith("/20"))

    def test_matrix_date_order_and_recognition_filter(self):
        row = '<li><span>05/08/2025</span><a href="/{}.html">{}</a></li>'
        page = ('<div class="newslist">' + row.format(41, "经纬创投荣获最佳投资策略榜单")
                + row.format(42, "经纬创投领投创新科技") + row.format(43, "经纬创投否认领投创新科技") + '</div>')
        result = collect("经纬创投", lambda _: page)
        self.assertEqual([r["date"] for r in result], ["2025-08-05"])

    def test_only_durable_wechat_articles_credited_to_firm(self):
        item = ('<li class="item aosdh"><a href="{}"><h2 class="title">中科创星种子轮投资「示例公司」</h2>'
                '<span class="more">来源 ：{}</span><span class="time">2025-10-26</span></a></li>')
        link = "https://mp.weixin.qq.com/s/abcdef_0123456789-abc"
        links = [link, link + "?timestamp=124", link.replace("https:", "http:"), link.replace("qq.com", "example.org")]
        body = "".join(item.format(u, "中科创星") for u in links) + item.format(link + "Z", "其他机构")
        rows = collect("中科创星", lambda _: body)
        self.assertEqual([(r["url"], r["kind"]) for r in rows], [(link, "wechat")])

    def test_hongshan_rss_goes_by_explicit_timestamp(self):
        item = ('<item><title>红杉中国投资策略：硬科技</title><link>https://www.hongshan.com/article/alpha/</link>'
                '<pubDate>Fri, 26 Dec 2025 18:56:48 +0000</pubDate></item>')
        feed = '<rss><channel>' + item + item.replace("www.hongshan.com", "example.org") + '</channel></rss>'
        rows = collect("红杉中国", lambda _: feed)
        self.assertEqual([r["date"] for r in rows], ["2025-12-27"])
        self.assertEqual(collect("红杉中国", lambda _: feed.replace(" +0000", "")), [])


if __name__ == "__main__":
    unittest.main()
