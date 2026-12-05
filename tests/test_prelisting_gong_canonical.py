"""The real Gong canonical slash variant must not admit unrelated articles."""
from datetime import date
import unittest

from tools import audit_prelisting_direct_cohort5 as gong


URL = gong.GONG + "2026/" + "a" * 26 + "/" + "b" * 26 + "/"
TITLE = "共绩算力云平台产品更新"
ROW = {"url": URL, "indexTitle": TITLE, "indexDate": "2026-11-25", "pathDepth": 2}


def detail(canonical, extra="", author="共绩算力团队"):
    return (f'<link rel="canonical" href="{canonical}">{extra}'
            f'<meta name="author" content="{author}">'
            f'<div><h1 class="!mt-0">{TITLE}</h1>'
            '<div class="text-gray-500">2026年11月25日</div></div>'
            '<article>' + "共绩科技介绍共绩算力云平台的本次更新。" * 10 + '</article>')


class Tests(unittest.TestCase):
    def test_same_observed_article_accepts_one_terminal_slash_variant(self):
        for canonical in (URL, URL[:-1]):
            with self.subTest(canonical=canonical):
                result = gong.gong_verify(ROW, detail(canonical), date(2026, 12, 5))
                self.assertEqual(result["status"], "verified_detail")
                self.assertEqual(result["publishedAt"], "2026-11-25")
                kept, aliases, held = gong.reconcile_gong([result])
                self.assertEqual(len(kept), 1)
                self.assertEqual(kept[0]["status"], "review_candidate")
                self.assertFalse(aliases or held)

    def test_other_canonical_values_remain_held(self):
        for canonical in (URL + "/", URL[:-1] + "?ref=other", URL[:-1] + "#section",
                          URL.replace("suanli.cn", "example.org"),
                          URL.replace("b" * 26, "c" * 26)):
            with self.subTest(canonical=canonical):
                result = gong.gong_verify(ROW, detail(canonical), date(2026, 12, 5))
                self.assertEqual(result["status"], "held")
                self.assertEqual(result["reason"], "canonical_or_publisher_mismatch")

    def test_conflicting_canonicals_and_publisher_remain_held(self):
        extra = f'<link rel="canonical" href="{URL}">'
        self.assertEqual(gong.gong_verify(ROW, detail(URL[:-1], extra=extra), date(2026, 12, 5))["status"], "held")
        self.assertEqual(gong.gong_verify(ROW, detail(URL[:-1], author="其他发布者"), date(2026, 12, 5))["status"], "held")

    def test_gitee_canonical_is_still_exact(self):
        page = gong.e.Page(f'<link rel="canonical" href="{URL[:-1]}">')
        self.assertFalse(gong.canonical(page, URL))
