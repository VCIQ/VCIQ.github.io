import unittest

from tools.venture_calls import SOURCES, collect


TITLE = "示例科创引导基金公开征集子基金管理机构的公告"
NEWS = "https://news.pedaily.cn/202612/573620.shtml"


def card(url=NEWS, title=TITLE, day="2026-12-24"):
    return (f'<li class="h-news"><h3><a href="{url}" target="_blank">{title}</a></h3>'
            f'<span class="date"><i class="clock"></i> {day} 11:30</span></li>')


def detail(body, title=TITLE):
    return (f'<h1 id="newstitle">{title}</h1><!--content_start--><p>{body}</p>'
            '<!--content_end--><p>其他项目报名截止时间：2030年5月9日。</p>')


class VentureCallsTest(unittest.TestCase):
    def test_one_card_one_url_and_explicit_cutoff(self):
        mapping = {
            SOURCES["投资界"]: card() * 2,
            NEWS: detail("文件获取日期为12月18日。报名截止时间：2026年12月31日。"),
        }
        self.assertEqual(collect("投资界", mapping.__getitem__), [{
            "date": "2026-12-24", "publisher": "投资界", "title": TITLE,
            "kind": "call", "url": NEWS, "deadline": "2026-12-31",
        }])
        mapping[NEWS] = detail("递交响应文件截止时间：2026年12月28日14:00（北京时间）。")
        self.assertEqual(collect("投资界", mapping.__getitem__)[0]["deadline"], "2026-12-28 14:00")

    def test_official_notices_require_attributable_dates(self):
        nj = ('<div class="list-box"><div class="text-sm">2026-09-30</div>'
              f'<a href="/article/1389" data-v-x><div class="text-lg">{TITLE}</div></a></div>')
        sx = (f'<li><a href="../info/1011/2955.htm"><div><h3 class="line-clamp1">{TITLE}</h3>'
              '<time><img src="a.png"><span>2026-06-02</span></time></div></a></li>')
        rows = collect("南京市创新投资集团", lambda _: nj + nj.replace("2026-09-30", "").replace("1389", "99"))
        self.assertEqual([(r["url"], r["date"]) for r in rows], [
            ("https://www.njicg.com/article/1389", "2026-09-30")])
        rows = collect("陕西财金投资", lambda _: sx)
        self.assertEqual(rows[0]["url"], "https://www.sxcjtz.cn/info/1011/2955.htm")
        self.assertEqual(rows[0]["date"], "2026-06-02")

    def test_reject_results_and_non_manager_calls(self):
        bad = ["基金托管银行遴选公告", "基金管理人遴选结果公示", "科创母基金拟出资子基金公示",
               "母基金招GP终止公告", "产业基金管理办法征集意见稿", "子基金管理人征集预公告",
               "征集城市更新项目的公告", "科创基金已投资项目申报通知"]
        html = ''.join(card(title=t) for t in bad)
        html += f'<!--{card()}--><script>{card()}</script><template>{card()}</template>'
        html += card(day="2026-02-30") + card(day="") + card(NEWS + "?next=1") + card("//another.test/")
        self.assertEqual(collect("投资界", lambda _: html), [])

    def test_ambiguous_date_or_unmatched_detail_never_claims_a_deadline(self):
        for page in (
            detail("文件获取截止时间：2026年12月31日。"),
            detail("申报截止时间：2026年12月31日。", "另一基金"),
            detail("申报截止时间：2026年12月31日。报名截止时间：2026年12月30日。"),
            detail("申报截止时间：2026年12月31日。现延期至另行通知。"),
            detail("申报截止时间：2026年13月45日。"),
            detail("申报截止时间：2026年11月30日。"),
        ):
            rows = collect("投资界", lambda url: page if url == NEWS else card())
            self.assertNotIn("deadline", rows[0])

    def test_bound_the_budget_and_keep_list_evidence_on_detail_failure(self):
        calls = []

        def fetch(url):
            calls.append(url)
            if url == SOURCES["投资界"]:
                return "".join(card(NEWS.replace("573620", str(570000 + n))) for n in range(25))
            raise TimeoutError("unavailable")

        rows = collect("投资界", fetch)
        self.assertEqual(len(rows), 20)
        self.assertEqual(len(calls), 4)
        self.assertTrue(all("deadline" not in row for row in rows))
