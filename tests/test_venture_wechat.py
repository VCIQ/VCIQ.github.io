import unittest
from unittest.mock import Mock
from xml.sax.saxutils import escape

from tools.venture_wechat import SOURCES, collect


_URL = "https://mp.weixin.qq.com/s?__biz=MjM5NDk5MTA0MQ==&mid=123456&idx=1&sn=abc"
_DATE = "Tue, 22 Dec 2026 16:07:00 +0000"


def _item(title="真格天使项目「测试科技」完成 C 轮融资", url=_URL, date=_DATE):
    return (f"<item><title>{escape(title)}</title><description>ignored text</description>"
            f"<link>{escape(url)}</link><pubDate>{date}</pubDate></item>")


def _rss(*items, name="真格基金"):
    return f'<rss version="2.0"><channel><title>{name}</title>{"".join(items)}</channel></rss>'


class VentureWechatTests(unittest.TestCase):
    def test_one_request_and_public_metadata_only(self):
        fetch = Mock(return_value=_rss(_item(), _item(url=_URL + "&from=feed")))
        self.assertEqual(collect("真格基金", fetch), [{
            "title": "真格天使项目「测试科技」完成 C 轮融资", "url": _URL,
            "date": "2026-12-23", "publisher": "真格基金", "kind": "wechat",
        }])
        fetch.assert_called_once_with(SOURCES["真格基金"])
        self.assertEqual(len(SOURCES), len(set(SOURCES.values())))
        for url in SOURCES.values():
            self.assertRegex(url, r"^https://wechat2rss\.bestblogs\.dev/feed/[a-f0-9]{40}\.xml$")

    def test_identity_and_declarations(self):
        for xml in (_rss(_item(), name="真格基金观察"), "<rss/>", "<!DOCTYPE rss>" + _rss(_item())):
            with self.assertRaises(ValueError):
                collect("真格基金", lambda _: xml)
        fetch = Mock()
        with self.assertRaises(KeyError):
            collect("未登记公众号", fetch)
        fetch.assert_not_called()

    def test_excludes_temporary_foreign_or_unattributable_links(self):
        invalid = [
            _URL.replace("https://", "http://"), _URL.replace("mp.weixin.qq.com", "fake.example"),
            _URL + "&signature=temporary", _URL.replace("MjM5NDk5MTA0MQ", "other"),
            _URL.replace("/s?", "/s/short?"), _URL + "&idx=2", _URL + "&timestamp=123",
            "https://mp.weixin.qq.com/s/shareWithoutPublisher", "https://example.org/s/test",
        ]
        self.assertEqual(collect("真格基金", lambda _: _rss(*(_item(url=url) for url in invalid))), [])

    def test_ignores_missing_dates_noise_awards_and_hiring(self):
        skip = ["荣获早期投资机构榜单", "招聘投资策略分析师", "新基金荣誉入选年度机构",
                "一周投融资周报", "融资租赁交易完成", "企业否认完成 A 轮融资", "年度工作总结"]
        xml = _rss(_item(date=""), _item(date="unknown"), _item(date=_DATE[:-6]),
                   *(_item(title=t) for t in skip))
        self.assertEqual(collect("真格基金", lambda _: xml), [])

    def test_distinct_articles_same_issue_and_titles_preserved(self):
        titles = ["示例基金完成首关", "投资人月会都在聊什么？", "产业基金征集子基金管理人"]
        xml = _rss(*(_item(title=t, url=_URL.replace("idx=1", f"idx={i}"))
                     for i, t in enumerate(titles, 1)))
        self.assertEqual([r["title"] for r in collect("真格基金", lambda _: xml)], titles)


if __name__ == "__main__":
    unittest.main()
