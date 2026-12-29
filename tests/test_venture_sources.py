import unittest
from unittest.mock import patch

from tools import venture_sources as reader


class VentureSourcesTest(unittest.TestCase):
    def test_dated_permalinks_only(self):
        def card(path, title):
            return f'<h1><a href="{path}">{title}</a></h1><p>摘要<span>媒体</span></p>'
        body = card("/flash/20261201-123.html", "飞航科技完成亿元A轮融资")
        body += card("/flash/20261201-124.html", "飞航科技拟完成亿元A轮融资")
        body += card("/flash/20260230-125.html", "飞航科技完成B轮融资")
        body += card("https://other.example/flash/20261201-126.html", "飞航科技完成B轮融资")
        self.assertEqual(reader._flash("投中网", lambda url: body), [
            {"title": "飞航科技完成亿元A轮融资", "url": "https://www.chinaventure.com.cn/flash/20261201-123.html",
             "date": "2026-12-01", "publisher": "投中网", "kind": "media"}])

    def test_no_redirects_or_unrelated_hosts(self):
        fetch = reader.fetcher(reader.FLASH)
        with self.assertRaises(ValueError):
            fetch("https://other.example/")
        with patch.object(reader.subprocess, "run") as call:
            call.return_value.stdout = b"response\n302"
            call.return_value.returncode = 0
            with self.assertRaises(OSError):
                fetch(reader.FLASH)

    def test_isolated_failure(self):
        def broken(name, fetch):
            raise TimeoutError()
        rows, state = reader._read(("official", "测试机构", reader.FLASH, broken))
        self.assertFalse(state["ok"])
        self.assertEqual(rows, [])
