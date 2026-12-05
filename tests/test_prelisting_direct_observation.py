"""Synthetic regressions for the separately observed official QZB route."""
from datetime import date
import json
import unittest

from tools import audit_prelisting_direct_observation as route

DAY = date(2026, 12, 5)
TITLE = "泉智博发布一体化关节技术进展"
BODY = "泉智博技术团队公布一体化关节模组研发进展，并介绍控制算法与生产验证方案。" * 4


def url(day="2026-11-20", number=1):
    return f"https://www.motorevo.cn/news/{day}-{number}.html"


def card(day="2026-11-20", number=1, title=TITLE):
    return (f'<a class="news-item" href="{url(day, number)}"><div class="title">{title}</div>'
            f'<div class="meta"><span class="date">{day}</span></div></a>')


def index(cards=None):
    return ('<title>新闻资讯 · 泉智博科技</title><div class="news-page container">'
            '<div class="news-list">' + (card() if cards is None else cards) + '</div></div>')


def detail(day="2026-11-20", title=TITLE, body=BODY, number=1):
    metadata = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": title,
                "datePublished": day, "mainEntityOfPage": url(day, number),
                "publisher": {"@type": "Organization", "name": "泉智博科技"},
                "author": {"@type": "Organization", "name": "研发中心"}}
    return (f'<title>{title} · 泉智博科技</title><meta property="og:url" content="{url(day, number)}">'
            '<script type="application/ld+json">' + json.dumps(metadata, ensure_ascii=False) + '</script>'
            '<div class="news-detail-page container"><div class="detail-header">'
            f'<h1 class="title">{title}</h1><div class="meta"><span class="date">{day}</span><span><i class="far fa-user"></i>研发中心</span></div></div>'
            f'<div class="detail-content">{body}</div>'
            '<div class="related"><span class="date">2026-12-04</span></div></div>')


def row(day="2026-11-20", number=1, title=TITLE):
    return {"url": url(day, number), "indexTitle": title, "indexDate": day}


class TestObservationRoute(unittest.TestCase):
    def test_recent_index_detail_and_identity_can_create_candidate(self):
        rows, stats = route.discover("qzb", index(), DAY)
        self.assertEqual(stats["eligibleForDetail"], 1)
        result = route.verify("qzb", rows[0], detail(), DAY)
        self.assertEqual(result["status"], "review_candidate")
        self.assertEqual(result["publishedAt"], "2026-11-20")
        self.assertGreaterEqual(result["bodyLength"], 80)
        self.assertEqual(len(result["bodySha256"]), 64)
        self.assertFalse(result["goldEligible"])

    def test_historical_documents_are_separated_after_full_detail_validation(self):
        rows, stats = route.discover("qzb", index(card("2026-06-15")), DAY)
        self.assertEqual(rows, [])
        self.assertEqual(stats["indexOutsideWindow"], 1)
        self.assertEqual(stats["eligibleForDetail"], 0)
        result = route.verify("qzb", row("2026-06-15"), detail("2026-06-15"), DAY)
        self.assertEqual(result["status"], "outside_window")
        self.assertEqual(result["publishedAt"], "2026-06-15")
        self.assertGreater(result["bodyLength"], 80)
        broken = route.verify("qzb", row("2026-06-15"), detail("2026-06-15", body="missing"), DAY)
        self.assertEqual(broken["status"], "held")

    def test_window_boundaries_future_rows_and_two_detail_limit(self):
        html = index(card("2026-10-20", 1) + card("2026-10-21", 2) + card("2026-12-01", 3)
                     + card("2026-12-05", 4) + card("2026-12-06", 5))
        rows, stats = route.discover("qzb", html, DAY)
        self.assertEqual([r["indexDate"] for r in rows], ["2026-12-05", "2026-12-01"])
        self.assertEqual(stats["eligibleForDetail"], 3)
        self.assertEqual(stats["omittedByLimit"], 1)
        self.assertEqual(stats["indexOutsideWindow"], 1)
        self.assertEqual(stats["indexDateConflict"], 1)

    def test_month_only_missing_and_invalid_days_never_use_url_or_body_fallback(self):
        for value in ("2026-11", "", "2026-02-30", "2026-11-20 10:00", "2026-11-20 / 2026-12-01"):
            html = detail().replace('<span class="date">2026-11-20</span>', f'<span class="date">{value}</span>', 1)
            result = route.verify("qzb", row(), html, DAY)
            self.assertEqual(result["status"], "held")
            self.assertIsNone(result["publishedAt"])
        self.assertIsNone(route.publication_day("2026-12"))

    def test_index_day_and_detail_day_must_agree(self):
        changed = row(); changed["indexDate"] = "2026-11-19"
        result = route.verify("qzb", changed, detail(), DAY)
        self.assertEqual(result["reason"], "index_detail_date_conflict")
        bad = index(card().replace('<span class="date">2026-11-20</span>', '<span class="date">2026-11-19</span>'))
        rows, stats = route.discover("qzb", bad, DAY)
        self.assertEqual(rows, [])
        self.assertEqual(stats["indexDateConflict"], 1)

    def test_duplicate_conflicting_cards_and_unscoped_links_do_not_add_candidates(self):
        rows, stats = route.discover("qzb", index(card() + card()), DAY)
        self.assertEqual(len(rows), 1)
        self.assertEqual(stats["scopedDetailUrls"], 1)
        rows, stats = route.discover("qzb", index(card() + card(title="不同标题")), DAY)
        self.assertEqual(rows, [])
        self.assertEqual(stats["indexConflicts"], 1)
        self.assertEqual(route.discover("qzb", index("") + card(), DAY)[0], [])

    def test_domain_query_path_and_identity_guards(self):
        for value in (url() + "?token=x", url() + "#fragment", url().replace("www.motorevo.cn", "evil.test"),
                      "https://www.motorevo.cn/en/news/2026-11-20-1.html", "https://www.motorevo.cn/news/page-2.html"):
            self.assertIsNone(route.scoped_url("qzb", value))
        html = detail().replace("泉智博科技</title>", "其他企业</title>")
        self.assertEqual(route.verify("qzb", row(), html, DAY)["reason"], "publisher_identity_unverified")
        html = detail().replace(f'content="{url()}"', f'content="{url(number=2)}"')
        self.assertEqual(route.verify("qzb", row(), html, DAY)["reason"], "detail_canonical_url_conflict")

    def test_sidebar_company_mentions_hidden_dates_and_duplicate_headers_do_not_verify(self):
        html = detail(body="这是一篇没有目标企业身份的技术文章。" * 12)
        self.assertEqual(route.verify("qzb", row(), html, DAY)["reason"], "entity_not_in_article_body")
        html = detail().replace('<span class="date">2026-11-20</span>', '<span class="date" hidden>2026-11-20</span>', 1)
        self.assertEqual(route.verify("qzb", row(), html, DAY)["status"], "held")
        html = detail().replace('<h1 class="title">', '<h1 class="title">duplicate</h1><h1 class="title">', 1)
        self.assertEqual(route.verify("qzb", row(), html, DAY)["status"], "held")

    def test_conflicting_publication_metadata_is_held(self):
        html = detail() + '<meta property="article:published_time" content="2026-11-21T00:00:00+08:00">'
        self.assertEqual(route.verify("qzb", row(), html, DAY)["reason"], "publication_metadata_date_conflict")
        html = detail() + '<meta property="article:modified_time" content="2026-12-05T00:00:00+08:00">'
        self.assertEqual(route.verify("qzb", row(), html, DAY)["publishedAt"], "2026-11-20")

    def test_jsonld_publisher_author_day_and_identity_must_agree(self):
        changes = [
            ('"name": "泉智博科技"', '"name": "其他企业"'),
            ('"name": "研发中心"', '"name": "外部发布者"'),
            ('"datePublished": "2026-11-20"', '"datePublished": "2026-11-21"'),
            ('"mainEntityOfPage": "' + url() + '"', '"mainEntityOfPage": "' + url(number=2) + '"'),
            ('"headline": "' + TITLE + '"', '"headline": "另一个事件"'),
            ('application/ld+json', 'application/javascript'),
            ('class="far fa-user"', 'class="far fa-eye"'),
        ]
        for old, new in changes:
            with self.subTest(change=new):
                self.assertEqual(route.verify("qzb", row(), detail().replace(old, new), DAY)["status"], "held")


if __name__ == "__main__":
    unittest.main()
