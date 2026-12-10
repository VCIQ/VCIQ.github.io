#!/usr/bin/env python3
"""Research-only, bounded five-site direct news adapter. JSON to stdout only."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import time
import unicodedata
import unittest
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from concurrent.futures import ThreadPoolExecutor

SITES = {
    "cardopt": ("杉数科技", "https://www.cardopt.com/news", r"/news/detail\?id=[1-9]\d{0,8}", ("list_flex",), ("hotlist",)),
    "elibot": ("艾利特机器人", "https://www.elibot.com/about/news", r"/about/news/[1-9]\d{0,8}/?", ("home_news_li",), ()),
    "houmo": ("后摩智能", "https://www.houmoai.com/News.html", r"/[1-9]\d{0,7}/[1-9]\d{0,8}/NewsDetails\.html", ("news-list",), ("recommend-list",)),
    "renshine": ("仁烁光能", "https://www.renshinesolar.com/article", r"/article/detail\?id=[1-9]\d{0,8}", ("list",), ("swiper-slide",)),
    "cqm": ("国测量子", "https://www.cqmtek.com/news/", r"/news/[1-9]\d{0,8}/", ("cqm-news-grid", "cqm-featured-copy"), ()),
}
WINDOW = 45
MAX_DETAILS = 8
MAX_BYTES = 1500000
FLAGS = {"reviewOnly": True, "notForAutomatedIngestion": True}
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
SKIP = {"script", "style", "svg", "noscript", "template", "nav", "footer", "form"}
DATE = re.compile(r"(?<!\d)(20\d{2})(?:[-./]|\s+)(\d{1,2})[-./](\d{1,2})(?!\d)")
RECRUIT = re.compile(r"招聘|职等你来|诚聘|招贤|人才招聘|校园招聘|社会招聘")
HASH_VERSION = 1


def clean(text):
    return unicodedata.normalize("NFC", " ".join(text.split()))


def fingerprint(text):
    return hashlib.sha256(clean(text).encode("utf-8")).hexdigest()


def dates(text):
    result = set()
    for m in DATE.finditer(text):
        try:
            result.add(date(*map(int, m.groups())).isoformat())
        except ValueError:
            result.add("invalid")
    return result


def scoped_url(kind, href):
    _, index, pattern, _, _ = SITES[kind]
    try:
        u = urlsplit(urljoin(index, href))
        if (u.scheme != "https" or u.netloc != urlsplit(index).netloc
                or u.username or u.password or u.fragment):
            return None
        path = u.path + ("?" + u.query if u.query else "")
        if not re.fullmatch(pattern, path):
            return None
        # Elite accepts both trailing-slash shapes, but do not invent redirects.
        return urlunsplit((u.scheme, u.netloc, u.path, u.query, ""))
    except ValueError:
        return None


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = dict(attrs)
        self.parent = parent
        self.classes = set((self.attrs.get("class") or "").split())
        self.parts = []

    @property
    def text(self):
        return clean(" ".join(self.parts))

    def under(self, token):
        p = self.parent
        while p is not None:
            if token in p.classes:
                return True
            p = p.parent
        return False


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.nodes = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.stack[-1] if self.stack else None)
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if any(n.tag in SKIP for n in self.stack):
            return
        if data.strip():
            for n in self.stack:
                n.parts.append(data)


def select(page, *, tag=None, cls=None, ident=None, under=None):
    return [n for n in page.nodes if (tag is None or n.tag == tag)
            and (cls is None or cls in n.classes)
            and (ident is None or n.attrs.get("id") == ident)
            and (under is None or n.under(under))]


def unique_text(nodes):
    # Multiple elements with different or identical content are ambiguous,
    # rather than letting an unrelated second article win.
    return nodes[0].text if len(nodes) == 1 else ""


def discover(kind, html, as_of):
    """Admit only actual index anchors in verified listing containers."""
    _, _, _, allowed, excluded = SITES[kind]
    found = {}
    for n in Page(html).nodes:
        if n.tag != "a" or not any(n.under(c) for c in allowed) or any(n.under(c) for c in excluded):
            continue
        u = scoped_url(kind, n.attrs.get("href") or "")
        if u is None:
            continue
        # For the cardopt/elite/houmo listings, a date is in anchor text.
        # Renshine and featured CQM cards sometimes omit it; only a detail
        # publication date can then justify inclusion.
        ds = dates(n.text)
        found.setdefault(u, set()).update(ds)
    rows = []
    stats = {"scopedDetailUrls": len(found), "indexDateConflict": 0,
             "indexOutsideWindow": 0, "indexDateMissing": 0}
    for u, ds in found.items():
        if len(ds) > 1 or "invalid" in ds:
            stats["indexDateConflict"] += 1
            continue
        d = next(iter(ds), None)
        if d is None:
            stats["indexDateMissing"] += 1
        elif not 0 <= (as_of - date.fromisoformat(d)).days <= WINDOW:
            stats["indexOutsideWindow"] += 1
            continue
        rows.append({"url": u, "indexDate": d})
    # Preserve listing order for undated rows; prefer dated recent items.
    rows.sort(key=lambda x: (x["indexDate"] is not None, x["indexDate"] or ""), reverse=True)
    stats["eligibleForDetail"] = len(rows)
    stats["omittedByLimit"] = max(0, len(rows) - MAX_DETAILS)
    return rows[:MAX_DETAILS], stats


def extract(kind, html):
    page = Page(html)
    if kind == "cardopt":
        t = select(page, tag="h1", cls="public_title")
        d = select(page, cls="date")
        b = select(page, cls="new_content")
        origin = ""
    elif kind == "elibot":
        t = select(page, tag="h1", cls="std_title3", under="newdet_cont_le")
        d = select(page, cls="newdet_cont_le_date", under="newdet_cont_le")
        b = select(page, cls="newdet_cont_le_edr", under="newdet_cont_le")
        origin = ""
    elif kind == "houmo":
        t = select(page, tag="h3", under="article-header")
        d = select(page, cls="date", under="article-header")
        b = select(page, ident="js_content", under="article-content")
        origin = ""
    elif kind == "renshine":
        t = select(page, cls="title", under="topBox")
        d = select(page, cls="time", under="topBox")
        b = select(page, cls="rich-text-content", under="botBox")
        origin = ""
    else:
        t = select(page, tag="h1", cls="cqm-article-title", under="cqm-article-head")
        d = select(page, tag="time", cls="cqm-date", under="cqm-article-head")
        b = select(page, cls="cqm-article-content", under="cqm-article-body")
        head = unique_text(select(page, cls="cqm-article-head"))
        # Do not label a company website repost as independently sourced.
        m = re.search(r"来源[：:]\s*(.{1,80}?)(?=\s+" + re.escape(unique_text(t)) + r"|$)", head) if unique_text(t) else None
        origin = m.group(1).strip() if m else ""
    return unique_text(t), unique_text(d), unique_text(b), origin


def verify(kind, row, html, as_of):
    company = SITES[kind][0]
    url = row["url"]
    if scoped_url(kind, url) != url:
        raise ValueError("out of scope detail URL")
    title, date_text, body, origin = extract(kind, html)
    result = {**row, "company": company, **FLAGS, "goldEligible": False,
              "htmlSha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
              "eventDate": None, "canonicalEventId": None, "financingFactsAdjudicated": False}
    if not title:
        return {**result, "status": "held", "reason": "missing_or_ambiguous_title"}
    result["title"] = title[:300]
    ds = dates(date_text)
    if len(ds) != 1 or "invalid" in ds:
        return {**result, "status": "held", "reason": "missing_or_ambiguous_publication_date"}
    published = next(iter(ds))
    result["publishedAt"] = published
    if row.get("indexDate") is not None and row["indexDate"] != published:
        return {**result, "status": "held", "reason": "index_detail_date_conflict"}
    if not 0 <= (as_of - date.fromisoformat(published)).days <= WINDOW:
        return {**result, "status": "outside_window", "reason": "detail_date_outside_window"}
    if RECRUIT.search(title):
        return {**result, "status": "excluded_recruitment", "reason": "recruitment_title"}
    if len(body) < 80:
        return {**result, "status": "held", "reason": "missing_or_ambiguous_body"}
    names = (company, "艾利特") if kind == "elibot" else (company,)
    if not any(n in title or n in body for n in names):
        return {**result, "status": "held", "reason": "entity_not_in_article"}
    if kind == "cardopt" and title.startswith("钛媒体"):
        origin = "钛媒体"
    category = ("capital_progress" if re.search(r"股改|股份制改造", title)
                else "financing_report" if "融资" in title else "business_or_technical_news")
    return {**result, "status": "review_candidate", "bodyLength": len(body),
            "bodySha256": fingerprint(body), "bodyFingerprintVersion": HASH_VERSION,
            "categoryHint": category, "sourceRole": "company_news",
            "originHint": origin or None, "originIndependence": "unverified",
            "dateEvidence": "index_and_detail" if row.get("indexDate") else "detail_only"}


def transport_failure_class(curl_exit, http_code):
    """Diagnostic labels only; leave all existing fetch/publication gates intact."""
    if curl_exit in {51, 60, 77, 83}:
        return "tls_certificate_verification"
    if curl_exit in {35, 58, 59, 90, 91}:
        return "tls_handshake_or_identity"
    if curl_exit == 28:
        return "timeout"
    if curl_exit == 6:
        return "dns_resolution"
    if curl_exit == 7:
        return "connection"
    if curl_exit:
        return "other_curl_failure"
    return "http_status" if http_code != "200" else "invalid_or_oversized_response"


def fetch(url):
    # No redirects, no TLS bypass, no credentials; bounded response and timeout.
    try:
        p = subprocess.run(["curl", "--silent", "--show-error", "--compressed",
                            "--proto", "=https", "--connect-timeout", "5", "--max-time", "12",
                            "--max-filesize", str(MAX_BYTES),
                            "--write-out", "\n%{http_code}\t%{content_type}", url],
                           capture_output=True, timeout=15)
        raw, _, trailer = p.stdout.rpartition(b"\n")
        http, _, ctype = trailer.decode("ascii", errors="replace").partition("\t")
        result = {"http": http, "curlExit": p.returncode}
        if http in {"403", "429"}:
            return None, {**result, "status": "access_limited"}
        if p.returncode or http != "200" or len(raw) > MAX_BYTES or "html" not in ctype.lower():
            return None, {**result, "status": "fetch_error",
                          "transportFailureClass": transport_failure_class(p.returncode, http)}
        try:
            return raw.decode("utf-8", errors="strict"), {**result, "status": "ok"}
        except UnicodeError:
            return None, {**result, "status": "decode_error"}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, {"status": "fetch_error", "http": "unknown",
                      "transportFailureClass": "timeout" if isinstance(exc, subprocess.TimeoutExpired)
                      else "local_process_error"}


def run_site(kind, as_of, get=fetch, sleep=time.sleep):
    company, index, *_ = SITES[kind]
    html, receipt = get(index)
    out = {"site": kind, "company": company, "indexUrl": index, "indexFetch": receipt, "articles": []}
    if html is None:
        return {**out, "status": receipt["status"]}
    rows, stats = discover(kind, html, as_of)
    out.update(stats)
    out["currentWindowFinding"] = (
        "all_scoped_index_dates_outside_window"
        if (stats["scopedDetailUrls"] > 0
            and stats["indexOutsideWindow"] == stats["scopedDetailUrls"])
        else "details_required_for_recency" if rows
        else "index_uncertain")
    failures = 0
    for row in rows:
        if failures >= 2:
            out["articles"].append({**row, "status": "not_attempted_circuit_stop"})
            continue
        sleep(1)
        content, detail_receipt = get(row["url"])
        if content is None:
            out["articles"].append({**row, **detail_receipt})
            failures = 2 if detail_receipt["status"] == "access_limited" else failures + 1
            continue
        failures = 0
        out["articles"].append(verify(kind, row, content, as_of))
    acceptable = {"review_candidate", "outside_window", "excluded_recruitment"}
    out["status"] = ("uncertain_empty_index" if not stats["scopedDetailUrls"] else
                     "partial" if stats["indexDateConflict"] or stats["omittedByLimit"]
                     or any(a["status"] not in acceptable for a in out["articles"])
                     else "complete_bounded_scan")
    out["recentReviewCandidateCount"] = sum(a["status"] == "review_candidate" for a in out["articles"])
    return out


class Tests(unittest.TestCase):
    day = date(2026, 12, 2)
    body = "杉数科技公开披露经营进展，相关信息以公告为准。" * 8

    def card(self, title="杉数科技完成D轮融资", day="2026-11-23", body=None):
        return ('<h1 class="public_title">' + title + '</h1><div class="date">' + day
                + '</div><div class="new_content ql-editor">' + (self.body if body is None else body)
                + '</div><div class="hotlist"><h3>旧文章</h3></div>')

    def test_scoped_urls(self):
        self.assertIsNotNone(scoped_url("cardopt", "/news/detail?id=5"))
        for href in ("https://evil.example/news/detail?id=5", "/news/detail?id=5&x=1",
                     "http://www.cardopt.com/news/detail?id=5", "/news/detail?id=5#x"):
            self.assertIsNone(scoped_url("cardopt", href))

    def test_list_excludes_hotlist_and_old(self):
        h = ('<div class="list_flex"><a href="/news/detail?id=5">2026 11/23 杉数</a>'
             '<a href="/news/detail?id=5">2026 11/23 杉数</a>'
             '<a href="/news/detail?id=4">2026 09/01 杉数</a></div>'
             '<div class="hotlist"><a href="/news/detail?id=8">2026 12/01</a></div>')
        rows, s = discover("cardopt", h, self.day)
        self.assertEqual(len(rows), 1)
        self.assertEqual(s["indexOutsideWindow"], 1)

    def test_conflict_and_missing_date(self):
        h = ('<div class="list"><a href="/article/detail?id=1">新闻</a>'
             '<a href="/article/detail?id=2">2026-11-01</a>'
             '<a href="/article/detail?id=2">2026-11-02</a></div>')
        rows, s = discover("renshine", h, self.day)
        self.assertIsNone(rows[0]["indexDate"])
        self.assertEqual(s["indexDateConflict"], 1)

    def test_date_and_entity_gate(self):
        r = {"url": scoped_url("cardopt", "/news/detail?id=5"), "indexDate": "2026-11-23"}
        self.assertEqual(verify("cardopt", r, self.card(), self.day)["status"], "review_candidate")
        self.assertEqual(verify("cardopt", r, self.card(day="2026-11-22"), self.day)["reason"], "index_detail_date_conflict")
        self.assertEqual(verify("cardopt", r, self.card(title="别家公司", body="其他公司" * 30), self.day)["reason"], "entity_not_in_article")
        self.assertEqual(verify("cardopt", r, self.card(body=""), self.day)["reason"], "missing_or_ambiguous_body")

    def test_fingerprint_and_origin(self):
        r = {"url": scoped_url("cardopt", "/news/detail?id=5"), "indexDate": "2026-11-23"}
        h = self.card(title="钛媒体 | 杉数科技D轮融资")
        a = verify("cardopt", r, h, self.day)
        b = verify("cardopt", r, h + "<footer>新推荐</footer>", self.day)
        c = verify("cardopt", r, h.replace("经营进展", "融资进展"), self.day)
        self.assertEqual(a["bodySha256"], b["bodySha256"])
        self.assertNotEqual(a["htmlSha256"], b["htmlSha256"])
        self.assertNotEqual(a["bodySha256"], c["bodySha256"])
        self.assertEqual(a["originHint"], "钛媒体")
        self.assertIsNone(a["canonicalEventId"])
        self.assertFalse(a["goldEligible"])

    def test_elibot(self):
        h = ('<div class="newdet_cont_le"><h1 class="std_title3">艾利特展会</h1>'
             '<div class="newdet_cont_le_date">2026-10-29</div>'
             '<div class="newdet_cont_le_edr">' + "艾利特产品技术。" * 20 + '</div></div>'
             '<div class="newdet_cont_ri">2023/01/01</div>')
        r = {"url": scoped_url("elibot", "/about/news/195"), "indexDate": "2026-10-29"}
        self.assertEqual(verify("elibot", r, h, self.day)["status"], "review_candidate")

    def test_houmo(self):
        h = ('<div class="article-content"><div class="article-header"><h3>后摩智能生态大会</h3>'
             '<span class="date">2026-10-20</span></div><div id="js_content">'
             + "后摩智能产品进展。" * 20 + '</div></div><span class="date">2025-01-01</span>')
        r = {"url": scoped_url("houmo", "/1/48/NewsDetails.html"), "indexDate": "2026-10-20"}
        self.assertEqual(verify("houmo", r, h, self.day)["status"], "review_candidate")

    def test_renshine_detail_only_old(self):
        h = ('<div class="topBox"><div class="title">仁烁光能技术进展</div><div class="time">2026-09-10</div></div>'
             '<div class="botBox"><div class="rich-text-content">' + "仁烁光能技术。" * 20 + '</div></div>')
        r = {"url": scoped_url("renshine", "/article/detail?id=91"), "indexDate": None}
        self.assertEqual(verify("renshine", r, h, self.day)["status"], "outside_window")
        self.assertEqual(verify("renshine", r, h.replace("2026-09-10", "2026-11-10"), self.day)["dateEvidence"], "detail_only")

    def test_cqm_recruitment_and_repost(self):
        h = ('<header class="cqm-article-head"><time class="cqm-date">2026.10.30</time>'
             '来源：国测量子微信公众号 <h1 class="cqm-article-title">国测量子经营会议</h1></header>'
             '<article class="cqm-article-body"><div class="cqm-article-content">'
             + "国测量子公开披露经营会议。" * 15 + '</div></article>')
        r = {"url": scoped_url("cqm", "/news/40/"), "indexDate": "2026-10-30"}
        got = verify("cqm", r, h, self.day)
        self.assertEqual(got["status"], "review_candidate")
        self.assertEqual(got["originHint"], "国测量子微信公众号")
        self.assertEqual(verify("cqm", r, h.replace("国测量子经营会议", "百万年薪，职等你来"), self.day)["status"], "excluded_recruitment")

    def test_ambiguous_body(self):
        h = self.card() + '<div class="new_content">other</div>'
        r = {"url": scoped_url("cardopt", "/news/detail?id=5"), "indexDate": "2026-11-23"}
        self.assertEqual(verify("cardopt", r, h, self.day)["reason"], "missing_or_ambiguous_body")

    def test_access_limit_stops(self):
        h = '<div class="list_flex">' + "".join('<a href="/news/detail?id=%d">2026 11/23</a>' % i for i in (1,2,3)) + '</div>'
        calls = []
        def get(u):
            calls.append(u)
            return (h, {"status": "ok"}) if len(calls) == 1 else (None, {"status": "access_limited", "http": "429"})
        a = run_site("cardopt", self.day, get, lambda _: None)
        self.assertEqual(len(calls), 2)
        self.assertEqual(a["status"], "partial")

    def test_budget_and_empty(self):
        h = '<div class="list">' + "".join('<a href="/article/detail?id=%d">新闻</a>' % i for i in range(1,20)) + '</div>'
        rows, stats = discover("renshine", h, self.day)
        self.assertEqual(len(rows), MAX_DETAILS)
        self.assertEqual(stats["omittedByLimit"], 19 - MAX_DETAILS)
        got = run_site("renshine", self.day, lambda u: ("<html>empty</html>", {"status": "ok"}), lambda _: None)
        self.assertEqual(got["status"], "uncertain_empty_index")

    def test_renshine_historical_index_is_not_recent_coverage(self):
        listing = ('<div class="list"><a href="/article/detail?id=91">'
                   '2026-08-20 仁烁光能动态</a></div>')
        got = run_site("renshine", self.day,
                       lambda _: (listing, {"status": "ok", "http": "200"}), lambda _: None)
        self.assertEqual(got["status"], "complete_bounded_scan")
        self.assertEqual(got["currentWindowFinding"], "all_scoped_index_dates_outside_window")
        self.assertEqual(got["recentReviewCandidateCount"], 0)
        self.assertEqual(got["indexOutsideWindow"], 1)

    def test_transport_diagnostic_preserves_existing_fetch_statuses(self):
        self.assertEqual(transport_failure_class(60, "000"), "tls_certificate_verification")
        self.assertEqual(transport_failure_class(35, "000"), "tls_handshake_or_identity")
        self.assertEqual(transport_failure_class(28, "000"), "timeout")
        self.assertEqual(transport_failure_class(0, "500"), "http_status")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    args = p.parse_args()
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        return 0 if result.wasSuccessful() else 1
    with ThreadPoolExecutor(max_workers=2) as pool:
        sites = list(pool.map(lambda kind: run_site(kind, args.as_of), SITES))
    result = {"schemaVersion": 1, **FLAGS, "asOf": args.as_of.isoformat(),
              "windowDays": WINDOW, "maxDetailsPerSite": MAX_DETAILS, "sites": sites,
              "productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if all(s["status"] == "complete_bounded_scan" for s in sites) else 2


if __name__ == "__main__":
    raise SystemExit(main())
