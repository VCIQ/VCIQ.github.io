import unittest

from tools.venture_funds import SOURCES, collect


SOURCE = "投资界·募资事件"
TITLE = "示例资本二期人民币主基金完成16亿元终关"
URL = "https://news.pedaily.cn/202612/573620.shtml"


def card(title=TITLE, url=URL, day="2026-12-24"):
    return (f'<li><h3><a href="{url}" target="_blank">{title}</a></h3>'
            f'<span class="date"><i class="clock"></i> {day} 11:30</span></li>')


class VentureFundsTest(unittest.TestCase):
    def test_all_lists_use_one_request_and_keep_original_headline(self):
        for name, source in SOURCES.items():
            with self.subTest(name=name):
                requests = []

                def fetch(url):
                    requests.append(url)
                    return card("首发｜A&amp;B  " + TITLE) + card()

                self.assertEqual(collect(name, fetch), [{
                    "publisher": name, "kind": "media", "date": "2026-12-24",
                    "url": URL, "title": "首发｜A&B " + TITLE,
                }])
                self.assertEqual(requests, [source])

    def test_close_phrasing(self):
        for title in (
            "星连资本完成美元一期首关，双币基金架构形成",
            "首关15亿，上海生物医药基金二期落地",
            "静水湖创投人民币盲池基金完成二关",
            "TCGX 超额完成6亿美元亚洲生命科学一期基金募集",
            "朝希资本二期人民币主基金完成16亿元终关",
            "比邻星上海四期创投基金完成首关及备案",
            "高盛最新一期私募股权基金完成募集",
        ):
            with self.subTest(title=title):
                self.assertEqual(collect(SOURCE, lambda url: card(title))[0]["title"], title)

    def test_reject_plans_aggregates_securities_and_no_close(self):
        for title in (
            "某科技基金拟完成募集", "某创投基金将完成首关", "某基金尚未完成终关",
            "基金二期募集目标为10亿", "某基金宣布募集300亿美元", "某基金完成首关？",
            "某基金终止募集", "示例基金启动募集", "示例基金完成募集期延长",
            "某基金管理人遴选项目征集完成", "示例资本完成新一轮融资",
            "鸿富两支可控核聚变基金完成募集", "安宏资本宣布募集300亿美元",
            "示例基金与某某资本旗下基金完成募集", "示例产业基金累计完成15亿募资",
            "某基金完成募集；另一基金完成首关", "周报丨某基金完成首关",
            "某公募基金完成16亿元募集", "某ＥＴＦ基金募集完成",
            "某基金被投企业完成IPO募资", "某基金所投公司配套募集资金完成",
        ):
            with self.subTest(title=title):
                self.assertEqual(collect(SOURCE, lambda url: card(title)), [])

    def test_only_visible_dated_canonical_articles(self):
        html = card("某地产业园揭牌")
        html += f'<!--{card()}--><script>{card()}</script><template>{card()}</template>'
        html += card(day="2026-12-32") + card(day="2026-11-30") + card(day="")
        html += card(url=URL + "?next=1") + card(url=URL.replace("news.", "example."))
        html += card(url="https://news.pedaily.cn/202611/571272.shtml", day="2026-11-03")
        self.assertEqual(collect(SOURCE, lambda url: html), [])
        with self.assertRaises(ValueError):
            collect(SOURCE, lambda url: "<html>Unavailable</html>")

    def test_newest_first_and_bounded(self):
        html = "".join(card(url=URL.replace("573620", str(570000 + n)), day=f"2026-12-{n:02}")
                       for n in range(1, 26))
        rows = collect(SOURCE, lambda url: html)
        self.assertEqual(len(rows), 20)
        self.assertEqual((rows[0]["date"], rows[-1]["date"]), ("2026-12-25", "2026-12-06"))
