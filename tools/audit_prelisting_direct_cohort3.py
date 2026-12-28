#!/usr/bin/env python3
"""Research-only four-site extension. Never publishes or enrolls sources.

Separate from the existing seven-site ledger until cohort integration is reviewed.
The only dates admitted are explicit article publication dates. Index dates are
source-specific listing evidence; event dates in summaries are never used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from urllib.parse import urljoin, urlsplit, urlunsplit, unquote

from . import audit_prelisting_direct_expanded as e

SITES = {
    "mw": ("劢微机器人", "https://www.mw-robot.com/news"),
    "bx": ("邦芯半导体", "https://www.bxsemi.com/news/"),
    "thor": ("速显微", "https://www.thorsianway.com/about/company"),
    "qh": ("青禾晶元", "https://www.isabersgroup.com/info-430"),
}
WINDOW = e.WINDOW
MAX_DETAILS = e.MAX_DETAILS
FLAGS = e.FLAGS
ZERO = {"productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0}
HISTORY = {
    "bx": "https://www.bxsemi.com/%e5%87%ba%e8%b4%a7%e7%aa%81%e7%a0%b4200%e5%8f%b0%ef%bc%81%e9%82%a6%e8%8a%af%e5%8d%8a%e5%af%bc%e4%bd%93%e5%ba%86%e5%85%b8%e6%b4%bb%e5%8a%a8%e5%9c%86%e6%bb%a1%e4%b8%be%e8%a1%8c/",
    "qh": "https://www.isabersgroup.com/newsshow-1771",
}


def scoped_url(kind, href):
    base = SITES[kind][1]
    try:
        u = urlsplit(urljoin(base, href))
        if (u.scheme != "https" or u.netloc != urlsplit(base).netloc
                or u.username or u.password or u.query or u.fragment):
            return None
        pattern = {"mw": r"/gongsixinwen/[1-9]\d{0,8}",
                   "thor": r"/about/news_detail/[0-9a-f]{24}",
                   "qh": r"/newsshow-[1-9]\d{0,8}"}.get(kind)
        path = u.path
        if kind == "bx":
            # WordPress articles are root-level Chinese percent-encoded slugs.
            # Listing ancestry and detail selectors provide additional gates.
            if not re.fullmatch(r"/(?:[A-Za-z0-9_-]|%[0-9a-fA-F]{2}){1,900}/", path):
                return None
            decoded = unquote(path[1:-1], errors="strict")
            if (not re.search(r"[\u3400-\u9fff]", decoded)
                    or any(c in decoded for c in "/\\?#%\x00")
                    or any(ord(c) < 32 for c in decoded)):
                return None
            path = re.sub(r"%[0-9A-Fa-f]{2}", lambda m: m.group(0).lower(), path)
        elif not re.fullmatch(pattern, path):
            return None
        return urlunsplit((u.scheme, u.netloc, path, "", ""))
    except (ValueError, UnicodeError):
        return None


def inside(node, parent):
    p = node.parent
    while p is not None:
        if p is parent:
            return True
        p = p.parent
    return False


def ancestor(node, tag):
    p = node.parent
    while p is not None:
        if p.tag == tag:
            return p
        p = p.parent
    return None


def within(page, parent, tag=None, cls=None):
    return [n for n in page.nodes if inside(n, parent)
            and (tag is None or n.tag == tag) and (cls is None or cls in n.classes)]


def listing_dates(kind, page, node):
    if kind == "mw":
        dates = within(page, node, tag="p", cls="cn3")
        return e.dates(e.unique_text(dates)) if dates else set()
    if kind == "bx":
        # The listing's publication date is a trailing explicit yyyy/mm/dd,
        # not any date appearing in the article title.
        m = re.search(r"(20\d{2}/\d{1,2}/\d{1,2})\s*$", node.text)
        return e.dates(m.group(1)) if m else set()
    if kind == "qh":
        dl = ancestor(node, "dl")
        return e.dates(e.unique_text(within(page, dl, tag="dt"))) if dl else set()
    # Thor cards contain event dates in excerpts, not a publication date.
    return set()


def listing_anchor(kind, node):
    if node.tag != "a":
        return False
    if kind == "mw":
        return node.under("swiper-slide2") and node.under("indexnewsa1") and not node.under("news-box2a")
    if kind == "bx":
        return node.under("post-item")
    if kind == "qh":
        return (node.parent is not None and node.parent.tag == "dd"
                and node.under("tex") and (node.under("innew") or node.under("newlist")))
    return (("_page__news_item__1H2z7" in node.classes
             and node.under("_page__news_content__2JB1z"))
            or (node.under("company_newsSection__2Yl23")
                and (("company_newsRowCard__xckJS" in node.classes
                      and node.under("company_newsList__5aFUs"))
                     or "company_featuredNewsCard__xBzvn" in node.classes)))


def discover(kind, html, as_of):
    page = e.Page(html)
    found = {}
    for node in page.nodes:
        if not listing_anchor(kind, node):
            continue
        url = scoped_url(kind, node.attrs.get("href") or "")
        if url:
            found.setdefault(url, set()).update(listing_dates(kind, page, node))
    rows, history = [], {}
    stats = {"scopedDetailUrls": len(found), "indexDateConflict": 0,
             "indexOutsideWindow": 0, "indexDateMissing": 0}
    for url, ds in found.items():
        if len(ds) > 1 or "invalid" in ds:
            stats["indexDateConflict"] += 1
            continue
        day = next(iter(ds), None)
        row = {"url": url, "indexDate": day}
        if day is None:
            stats["indexDateMissing"] += 1
        elif not 0 <= (as_of - date.fromisoformat(day)).days <= WINDOW:
            stats["indexOutsideWindow"] += 1
            history[url] = row
            continue
        rows.append(row)
    rows.sort(key=lambda r: (r["indexDate"] is not None, r["indexDate"] or ""), reverse=True)
    stats["eligibleForDetail"] = len(rows)
    stats["omittedByLimit"] = max(0, len(rows) - MAX_DETAILS)
    return rows[:MAX_DETAILS], stats, history


def extract(kind, html):
    page = e.Page(html)
    s = e.select
    if kind == "mw":
        titles = [n for n in s(page, tag="p", cls="cn1", under="box1") if n.under("news-info1")]
        days = [n for n in s(page, tag="p", cls="cn2", under="box1") if n.under("news-info1")]
        bodies = s(page, cls="public-content", under="news-info1")
    elif kind == "bx":
        titles = s(page, tag="h1", cls="entry-title", under="article-inner")
        days = s(page, tag="time", cls="published", under="article-inner")
        bodies = s(page, cls="entry-content", under="article-inner")
    elif kind == "thor":
        titles = s(page, tag="h3", cls="_id__title__2USLj", under="_id__details_main__1T892")
        titles += [n for n in s(page, tag="h1", cls="_id__title__2USLj",
                                under="_id__details_main__1T892")
                   if n.under("_id__article_head__ePnyN")]
        days = s(page, cls="_id__time__7w2ez", under="_id__details_main__1T892")
        bodies = s(page, cls="_id__text__3qBLJ", under="_id__details_main__1T892")
    else:
        titles = s(page, tag="dd", under="newshow-l")
        days = s(page, tag="dt", under="newshow-l")
        bodies = s(page, cls="newtex", under="newcon-l")
    return tuple(e.unique_text(nodes) for nodes in (titles, days, bodies))


def verify(kind, row, html, as_of):
    company = SITES[kind][0]
    if scoped_url(kind, row["url"]) != row["url"]:
        raise ValueError("out of scope detail URL")
    title, date_text, body = extract(kind, html)
    out = {**row, "company": company, **FLAGS, "goldEligible": False,
           "htmlSha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
           "eventDate": None, "canonicalEventId": None, "financingFactsAdjudicated": False}
    if not title:
        return {**out, "status": "held", "reason": "missing_or_ambiguous_title"}
    out["title"] = title[:300]
    dates = e.dates(date_text)
    if len(dates) != 1 or "invalid" in dates:
        return {**out, "status": "held", "reason": "missing_or_ambiguous_publication_date"}
    published = next(iter(dates))
    out["publishedAt"] = published
    if row.get("indexDate") is not None and row["indexDate"] != published:
        return {**out, "status": "held", "reason": "index_detail_date_conflict"}
    if len(body) < 80:
        return {**out, "status": "held", "reason": "missing_or_ambiguous_body"}
    if company not in title and company not in body:
        return {**out, "status": "held", "reason": "entity_not_in_article"}
    category = ("capital_progress" if re.search(r"股改|股份制改造", title)
                else "financing_report" if "融资" in title else "business_or_technical_news")
    out.update(bodyLength=len(body), bodySha256=e.fingerprint(body),
               bodyFingerprintVersion=e.HASH_VERSION, categoryHint=category,
               sourceRole="company_news", originHint=None, originIndependence="unverified",
               dateEvidence="index_and_detail" if row.get("indexDate") else "detail_only")
    age = (as_of - date.fromisoformat(published)).days
    if age < 0:
        return {**out, "status": "held", "reason": "future_publication_date"}
    if age > WINDOW:
        return {**out, "status": "outside_window", "reason": "detail_date_outside_window"}
    if e.RECRUIT.search(title):
        return {**out, "status": "excluded_recruitment", "reason": "recruitment_title"}
    return {**out, "status": "review_candidate"}


def run_site(kind, as_of, get=e.fetch, sleep=time.sleep):
    company, index = SITES[kind]
    html, fetch = get(index)
    out = {"site": kind, "company": company, "indexUrl": index,
           "indexFetch": fetch, "articles": [], "historicalRouteChecks": []}
    if html is None:
        return {**out, "status": fetch["status"]}
    rows, stats, history = discover(kind, html, as_of)
    out.update(stats)
    failures = 0
    for row in rows:
        if failures >= 2:
            out["articles"].append({**row, "status": "not_attempted_circuit_stop"})
            continue
        sleep(1)
        content, rec = get(row["url"])
        if content is None:
            out["articles"].append({**row, **rec})
            failures = 2 if rec["status"] == "access_limited" else failures + 1
            continue
        failures = 0
        out["articles"].append(verify(kind, row, content, as_of))
    # One previously observed historical example, only if actually discovered
    # on this index and if the normal scan has no eligible recent URLs.
    # Never let a historical route check enter the current candidate list.
    known = HISTORY.get(kind)
    if not rows and known in history and failures < 2:
        sleep(1)
        content, rec = get(known)
        result = verify(kind, history[known], content, as_of) if content is not None else {**history[known], **rec}
        out["historicalRouteChecks"].append(result)
    ok = {"review_candidate", "outside_window", "excluded_recruitment"}
    out["status"] = ("uncertain_empty_index" if not stats["scopedDetailUrls"] else
                     "partial" if stats["indexDateConflict"] or stats["omittedByLimit"]
                     or any(a["status"] not in ok for a in out["articles"])
                     or any(a["status"] != "outside_window" for a in out["historicalRouteChecks"])
                     else "complete_bounded_scan")
    out["detailDateRecoveredFromUndatedIndex"] = sum(
        row.get("indexDate") is None and row.get("dateEvidence") == "detail_only"
        and bool(row.get("publishedAt")) for row in out["articles"])
    out["detailOutsideWindowCount"] = sum(
        row.get("status") == "outside_window" for row in out["articles"])
    out["recentReviewCandidateCount"] = sum(
        row.get("status") == "review_candidate" for row in out["articles"])
    out["detailRouteVerified"] = any(
        a["status"] in ok and a.get("bodySha256")
        for a in out["articles"] + out["historicalRouteChecks"])
    return out


class Tests(unittest.TestCase):
    day = date(2026, 12, 2)

    def test_scope(self):
        self.assertEqual(scoped_url("mw", "/gongsixinwen/175"), "https://www.mw-robot.com/gongsixinwen/175")
        self.assertIsNone(scoped_url("mw", "https://example.org/gongsixinwen/175"))
        self.assertIsNone(scoped_url("thor", "/about/news_detail/69fab1eda723c74c0dfec468?x=1"))
        self.assertIsNone(scoped_url("bx", "/%e9%82%a6%2fsecret/"))
        self.assertIsNone(scoped_url("bx", "/contacts-cn/"))
        self.assertEqual(scoped_url("bx", HISTORY["bx"].replace("%e5", "%E5")), HISTORY["bx"])

    def test_mw_listing_dates_and_recommendations(self):
        html = ('<div class="indexnewsa1"><div class="swiper-slide2"><a href="/gongsixinwen/175">'
                '<p class="cn3">2026-11-05</p>2025-01-01 经营新闻</a></div></div>'
                '<div class="news-box2a"><a href="/gongsixinwen/9">2026-11-11</a></div>')
        rows, stats, _ = discover("mw", html, self.day)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["indexDate"], "2026-11-05")
        self.assertEqual(stats["scopedDetailUrls"], 1)

    def test_thor_event_date_not_publication_date(self):
        html = ('<div class="_page__news_content__2JB1z"><a class="_page__news_item__1H2z7"'
                ' href="/about/news_detail/69fab1eda723c74c0dfec468">2026-11-22 活动</a></div>')
        rows, _, _ = discover("thor", html, self.day)
        self.assertIsNone(rows[0]["indexDate"])

    def test_thor_company_news_listing_scope(self):
        a = "/about/news_detail/6b1b9d3183060ee6873ef33c"
        b = "/about/news_detail/6b1b9d0783060ee6873ef128"
        c = "/about/news_detail/6b1b9d3083060ee6873ef327"
        html = (f'<a class="company_newsRowCard__xckJS" href="{c}">外部推荐</a>'
                '<section class="company_newsSection__2Yl23">'
                f'<a class="company_featuredNewsCard__xBzvn" href="{b}">2026.07</a>'
                '<div class="company_newsList__5aFUs">'
                f'<a class="company_newsRowCard__xckJS" href="{a}">2026年11月</a>'
                f'<a class="company_newsRowCard__xckJS" href="{c}?x=1">错误路径</a>'
                f'<a href="{c}">非新闻卡片</a></div></section>')
        rows, stats, _ = discover("thor", html, self.day)
        self.assertEqual({r["url"] for r in rows}, {scoped_url("thor", a), scoped_url("thor", b)})
        self.assertEqual(stats["indexDateMissing"], 2)

    def test_thor_new_detail_heading_and_exact_date(self):
        url = scoped_url("thor", "/about/news_detail/6b1b9d3083060ee6873ef327")
        html = ('<div class="_id__details_main__1T892"><div class="_id__article_head__ePnyN">'
                '<h1 class="_id__title__2USLj">速显微动态</h1>'
                '<div class="_id__time__7w2ez">2026/11/05</div></div>'
                '<div class="_id__text__3qBLJ">' + "速显微技术发展。" * 20 + '</div></div>')
        row = {"url": url, "indexDate": None}
        out = verify("thor", row, html, self.day)
        self.assertEqual(out["publishedAt"], "2026-11-05")
        self.assertEqual(out["status"], "review_candidate")
        self.assertEqual(verify("thor", row, html, date(2026, 12, 28))["status"], "outside_window")
        self.assertEqual(verify("thor", row, html.replace("_id__article_head__ePnyN", "other"), self.day)["reason"], "missing_or_ambiguous_title")
        ambiguous = html.replace("</h1>", '</h1><h3 class="_id__title__2USLj">其他标题</h3>')
        self.assertEqual(verify("thor", row, ambiguous, self.day)["reason"], "missing_or_ambiguous_title")

    def test_qh_card(self):
        html = ('<div class="newlist"><div class="tex"><dl><dt>2026-11-05</dt>'
                '<dd><a href="/newsshow-1771">青禾晶元新闻</a></dd></dl></div></div>'
                '<div><a href="/newsshow-9">2026-11-05</a></div>')
        rows, _, _ = discover("qh", html, self.day)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["indexDate"], "2026-11-05")

    def test_bx_date_from_tail(self):
        html = '<div class="post-item"><a href="' + HISTORY["bx"] + '">2025/12/31 经营 2026/01/21</a></div>'
        rows, stats, history = discover("bx", html, self.day)
        self.assertEqual(rows, [])
        self.assertEqual(stats["indexOutsideWindow"], 1)
        self.assertEqual(history[HISTORY["bx"]]["indexDate"], "2026-01-21")

    def test_duplicate_conflicting_dates(self):
        html = '<div class="indexnewsa1"><div class="swiper-slide2">' + "".join(
            '<a href="/gongsixinwen/175"><p class="cn3">' + d + '</p></a>'
            for d in ("2026-11-05", "2026-11-06")) + '</div></div>'
        rows, stats, _ = discover("mw", html, self.day)
        self.assertEqual(rows, [])
        self.assertEqual(stats["indexDateConflict"], 1)

    def mw_detail(self, title="劢微机器人展会", day="2026-11-05", body=None):
        return ('<div class="news-info1"><div class="box1"><p class="cn1">' + title
                + '</p><p class="cn2">发布日期：' + day
                + '</p></div><div class="public-content">' + (body or "劢微机器人经营技术动态。" * 20)
                + '</div></div><div class="news-info2">推荐 2026-12-01</div>')

    def test_mw_verify_and_conflicts(self):
        row = {"url": scoped_url("mw", "/gongsixinwen/175"), "indexDate": "2026-11-05"}
        self.assertEqual(verify("mw", row, self.mw_detail(), self.day)["status"], "review_candidate")
        self.assertEqual(verify("mw", row, self.mw_detail(day="2026-11-06"), self.day)["status"], "held")
        self.assertEqual(verify("mw", row, self.mw_detail(body="短"), self.day)["status"], "held")

    def test_bx_uses_published_not_updated(self):
        html = ('<div class="article-inner"><h1 class="entry-title">邦芯半导体新闻</h1>'
                '<time class="published">2026/01/21</time><time class="updated">2026/11/30</time>'
                '<div class="entry-content">' + "邦芯半导体经营进展。" * 20 + '</div></div>')
        out = verify("bx", {"url": HISTORY["bx"], "indexDate": "2026-01-21"}, html, self.day)
        self.assertEqual(out["status"], "outside_window")
        self.assertIn("bodySha256", out)

    def test_thor_detail_explicit_date(self):
        html = ('<div class="_id__details_main__1T892"><h3 class="_id__title__2USLj">速显微动态</h3>'
                '<div class="_id__time__7w2ez">时间：2026/11/28 浏览：</div>'
                '<div class="_id__text__3qBLJ">' + "2026年4月26日速显微经营情况。" * 20 + '</div></div>')
        out = verify("thor", {"url": scoped_url("thor", "/about/news_detail/69fab1eda723c74c0dfec468"),
                              "indexDate": None}, html, self.day)
        self.assertEqual(out["publishedAt"], "2026-11-28")
        self.assertEqual(out["dateEvidence"], "detail_only")

    def test_thor_undated_listing_recovered_only_by_detail_dates(self):
        url = scoped_url("thor", "/about/news_detail/69fab1eda723c74c0dfec468")
        listing = ('<div class="_page__news_content__2JB1z">'
                   '<a class="_page__news_item__1H2z7" href="' + url + '">'
                   '2026-11-30 展会记录</a></div>')
        detail = ('<div class="_id__details_main__1T892">'
                  '<h3 class="_id__title__2USLj">速显微动态</h3>'
                  '<div class="_id__time__7w2ez">发布日期：2026/04/28</div>'
                  '<div class="_id__text__3qBLJ">' + "速显微技术发展。" * 20 + '</div></div>')
        out = run_site("thor", self.day,
                       lambda u: (listing if u == SITES["thor"][1] else detail,
                                  {"status": "ok", "http": "200"}), lambda _: None)
        self.assertEqual(out["indexDateMissing"], 1)
        self.assertEqual(out["detailDateRecoveredFromUndatedIndex"], 1)
        self.assertEqual(out["detailOutsideWindowCount"], 1)
        self.assertEqual(out["recentReviewCandidateCount"], 0)

    def test_qh_detail_body_scoped(self):
        html = ('<div class="newshow-l"><dl><dt>集团资讯 2026-11-24</dt><dd>青禾晶元新闻</dd></dl></div>'
                '<div class="newcon-l"><div class="newtex">' + "青禾晶元新闻。" * 20
                + '</div></div><div class="newcon-r">旧新闻 2025-01-01</div>')
        out = verify("qh", {"url": HISTORY["qh"], "indexDate": "2026-11-24"}, html, self.day)
        self.assertEqual(out["status"], "review_candidate")
        self.assertEqual(out["originIndependence"], "unverified")

    def test_future_and_missing_date(self):
        row = {"url": scoped_url("mw", "/gongsixinwen/175"), "indexDate": None}
        self.assertEqual(verify("mw", row, self.mw_detail(day="2026-12-03"), self.day)["reason"], "future_publication_date")
        self.assertEqual(verify("mw", row, self.mw_detail(day="2026-11"), self.day)["status"], "held")

    def test_circuit_stop(self):
        index = SITES["mw"][1]
        html = '<div class="indexnewsa1">' + "".join(
            '<div class="swiper-slide2"><a href="/gongsixinwen/' + str(i)
            + '"><p class="cn3">2026-11-05</p></a></div>' for i in (1, 2, 3)) + '</div>'
        calls = []
        def get(url):
            calls.append(url)
            return (html, {"status": "ok", "http": "200"}) if url == index else (None, {"status": "access_limited", "http": "429"})
        out = run_site("mw", self.day, get, lambda _: None)
        self.assertEqual(len(calls), 2)
        self.assertEqual(out["status"], "partial")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--as-of", type=date.fromisoformat)
    args = p.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    day = args.as_of or datetime.now(timezone.utc).date()
    with ThreadPoolExecutor(max_workers=2) as pool:
        sites = list(pool.map(lambda k: run_site(k, day), SITES))
    report = {"schemaVersion": 1, **FLAGS, **ZERO, "asOf": day.isoformat(), "windowDays": WINDOW,
              "maxDetailsPerSite": MAX_DETAILS, "sites": sites,
              "limits": "First-page bounded research scan; historical route checks never count as recent candidates; not integrated into unified ledger."}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(s["status"] == "complete_bounded_scan" and s["detailRouteVerified"] for s in sites) else 2


if __name__ == "__main__":
    raise SystemExit(main())
