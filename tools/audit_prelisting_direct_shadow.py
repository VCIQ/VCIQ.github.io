#!/usr/bin/env python3
"""Bounded, read-only first-party news pilot for two verified prelisting sites.

Prints a research-only JSON report to stdout. Never writes repository state,
enrolls sources, assigns financing event IDs, or calls production publishers.
"""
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
from urllib.parse import urlsplit, urlunsplit, urljoin, urldefrag

SITES = (
    ("微纳核芯", "https://www.nanocorechip.com/index/news/index.html?category_id=1", "nano"),
    ("脑虎科技", "https://www.neuroxess.com/news/", "neuro"),
)
WINDOW_DAYS = 45
MAX_DETAILS = 12
MAX_BYTES = 1500000
BODY_FINGERPRINT_VERSION = 1
DATE_RE = re.compile(r"(?<!\d)(20\d{2})[-./](\d{1,2})[-./](\d{1,2})(?!\d)")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr"}
SKIP = {"script", "style", "noscript", "svg", "template", "nav", "footer", "header", "aside", "form"}


def clean(value):
    return " ".join(value.split())


def body_fingerprint(body):
    """Fingerprint extracted text, not HTML, preserving numbers and punctuation."""
    normalized = unicodedata.normalize("NFC", clean(body))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def dates(value):
    result = set()
    for m in DATE_RE.finditer(value):
        try:
            result.add(date(*(int(n) for n in m.groups())).isoformat())
        except ValueError:
            result.add("invalid")
    return result


def detail_url(kind, base, href):
    """Exact verified hosts and detail shapes; no redirects or arbitrary targets."""
    try:
        u = urlsplit(urldefrag(urljoin(base, href))[0])
        if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
            return None
        if kind == "nano":
            if u.hostname != "www.nanocorechip.com" or not re.fullmatch(
                r"/index/news/detail(?:/index)?", u.path
            ) or not re.fullmatch(r"id=[1-9]\d{0,8}", u.query):
                return None
            return urlunsplit(("https", u.hostname, "/index/news/detail/index", u.query, ""))
        if kind == "neuro" and u.hostname == "www.neuroxess.com" and not u.query and re.fullmatch(
            r"/news/[a-zA-Z0-9][a-zA-Z0-9-]{4,240}/?", u.path
        ):
            if u.path.strip("/").split("/")[-1].lower() in {"index", "category", "page", "search"}:
                return None
            return "https://" + u.hostname + u.path.rstrip("/") + "/"
    except ValueError:
        return None
    return None


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.anchor = None
        self.links = []
        self.meta = {}
        self.nano_titles = []
        self.nano_dates = []
        self.nano_body = []
        self.neuro_titles = []
        self.neuro_dates = []
        self.neuro_body = []
        self.article_count = 0
        self.primary_article = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        if tag == "article":
            self.article_count += 1
        if tag not in VOID:
            self.stack.append((tag, classes, self.article_count if tag == "article" else 0))
        if tag == "meta":
            k = a.get("property") or a.get("name") or ""
            if k in {"article:published_time", "og:title"} and a.get("content"):
                self.meta.setdefault(k, []).append(a["content"])
        if tag == "a":
            self.anchor = [a.get("href") or "", []]

    def handle_endtag(self, tag):
        if tag == "a" and self.anchor is not None:
            self.links.append((self.anchor[0], clean(" ".join(self.anchor[1]))))
            self.anchor = None
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                self.stack = self.stack[:i]
                break

    def handle_data(self, value):
        value = clean(value)
        if not value or any(t in SKIP for t, _, _ in self.stack):
            return
        if self.anchor is not None:
            self.anchor[1].append(value)
        classes = set().union(*(c for _, c, _ in self.stack))
        if "news-detail" in classes:
            if "news-title" in classes:
                self.nano_titles.append(value)
            if "news-detail-date" in classes:
                self.nano_dates.append(value)
            if "news-content" in classes and not ({"news-title", "news-detail-date"} & classes):
                self.nano_body.append(value)
        if any(t == "article" and i == 1 for t, _, i in self.stack):
            if "article-detail__title" in classes:
                self.neuro_titles.append(value)
            if "news-item__date" in classes:
                self.neuro_dates.append(value)
            if any(t == "p" for t, _, _ in self.stack) and self.anchor is None:
                self.neuro_body.append(value)


def parse(html):
    p = Page()
    p.feed(html)
    return p


def discover(kind, base, html, as_of):
    """Only actual links on the first page; no guessed IDs or broad site search."""
    p = parse(html)
    seen = {}
    for href, label in p.links:
        u = detail_url(kind, base, href)
        if not u:
            continue
        ds = dates(label)
        if len(ds) != 1 or "invalid" in ds:
            continue
        d = next(iter(ds))
        seen.setdefault(u, set()).add(d)
    rows = []
    counts = {"datedDetailUrls": len(seen), "conflictingIndexDate": 0, "outsideWindow": 0}
    for u, ds in seen.items():
        if len(ds) != 1:
            counts["conflictingIndexDate"] += 1
            continue
        d = next(iter(ds))
        age = (as_of - date.fromisoformat(d)).days
        if age < 0 or age > WINDOW_DAYS:
            counts["outsideWindow"] += 1
            continue
        rows.append({"url": u, "indexDate": d})
    rows.sort(key=lambda x: (x["indexDate"], x["url"]), reverse=True)
    counts["withinWindow"] = len(rows)
    counts["omittedByLimit"] = max(0, len(rows)-MAX_DETAILS)
    return rows[:MAX_DETAILS], counts


def verify(company, kind, row, html, as_of):
    p = parse(html)
    if kind == "nano":
        title = clean(" ".join(dict.fromkeys(p.nano_titles)))
        detail_dates = dates(" ".join(p.nano_dates))
        body = clean(" ".join(p.nano_body))
    else:
        title = clean(" ".join(dict.fromkeys(p.neuro_titles)))
        detail_dates = dates(" ".join(p.neuro_dates + p.meta.get("article:published_time", [])))
        body = clean(" ".join(p.neuro_body))
    result = {**row, "company": company, "reviewOnly": True, "goldEligible": False,
              "htmlSha256": hashlib.sha256(html.encode("utf-8")).hexdigest()}
    if not title or len(body) < 80:
        return {**result, "status": "held", "reason": "missing_detail_title_or_body"}
    if detail_dates != {row["indexDate"]}:
        return {**result, "status": "held", "reason": "missing_or_conflicting_detail_date",
                "detailDates": sorted(detail_dates)}
    if not 0 <= (as_of-date.fromisoformat(row["indexDate"])).days <= WINDOW_DAYS:
        return {**result, "status": "held", "reason": "outside_window"}
    if company not in title and company not in body:
        return {**result, "status": "held", "reason": "entity_not_in_article"}
    kind_hint = ("capital_progress" if "股份制改造" in title or "股改" in title
                 else "financing_report" if "融资" in title
                 else "business_or_technical_news")
    return {**result, "status": "review_candidate", "title": title[:300],
            "publishedAt": row["indexDate"], "categoryHint": kind_hint,
            "bodyLength": len(body), "eventDate": None,
            "bodySha256": body_fingerprint(body),
            "bodyFingerprintVersion": BODY_FINGERPRINT_VERSION,
            "canonicalEventId": None, "financingFactsAdjudicated": False}


def fetch(url):
    # No automatic redirects, credentials, proxy override or access-control bypass.
    # All live URLs are fixed indexes or links admitted by detail_url.
    try:
        p = subprocess.run(
            ["curl", "--silent", "--show-error", "--compressed", "--proto", "=https",
             "--connect-timeout", "5", "--max-time", "12", "--max-filesize", str(MAX_BYTES),
             "--write-out", "\n%{http_code}\t%{content_type}", url],
            capture_output=True, timeout=15,
        )
        raw, _, trailer = p.stdout.rpartition(b"\n")
        code, _, ctype = trailer.decode("ascii", errors="replace").partition("\t")
        if code in {"403", "429"}:
            return None, {"status": "access_limited", "http": code, "curlExit": p.returncode}
        if p.returncode or code != "200" or len(raw) > MAX_BYTES:
            return None, {"status": "fetch_error", "http": code, "curlExit": p.returncode}
        if "html" not in ctype.lower():
            return None, {"status": "non_html", "http": code}
        try:
            return raw.decode("utf-8", errors="strict"), {"status": "ok", "http": code}
        except UnicodeError:
            return None, {"status": "decode_error", "http": code}
    except (OSError, subprocess.TimeoutExpired):
        return None, {"status": "fetch_error", "http": "unknown"}


def run_site(company, base, kind, as_of, get=fetch, sleep=time.sleep):
    html, receipt = get(base)
    out = {"company": company, "indexUrl": base, "indexFetch": receipt, "articles": []}
    if html is None:
        return out
    rows, counts = discover(kind, base, html, as_of)
    out.update(counts)
    failures = 0
    for row in rows:
        if failures >= 2:
            out["articles"].append({**row, "status": "not_attempted_circuit_stop"})
            continue
        sleep(1.0)
        body, detail_receipt = get(row["url"])
        if body is None:
            out["articles"].append({**row, **detail_receipt})
            failures = 2 if detail_receipt["status"] == "access_limited" else failures+1
            continue
        failures = 0
        out["articles"].append(verify(company, kind, row, body, as_of))
    return out


class ShadowTests(unittest.TestCase):
    day = date(2026, 12, 2)
    base = SITES[0][1]
    detail = "https://www.nanocorechip.com/index/news/detail/index?id=67"
    index = '<a href="/index/news/detail/index?id=67#content">2026-11-17 微纳核芯新闻</a>'
    article = ('<div class="news-detail"><div class="news-title">微纳核芯完成股份制改造</div>'
               '<div class="news-detail-date">发表时间：2026-11-17</div>'
               '<div class="news-content"><p>' + "微纳核芯公开披露公司经营进展，相关信息以公告为准。" * 8 + '</p></div></div>')

    def test_scoped_url_and_duplicate(self):
        html = self.index + self.index + '<a href="https://example.org/index/news/detail/index?id=67">2026-11-17</a>'
        rows, counts = discover("nano", self.base, html, self.day)
        self.assertEqual(rows, [{"url": self.detail, "indexDate": "2026-11-17"}])
        self.assertEqual(counts["datedDetailUrls"], 1)
        self.assertIsNone(detail_url("nano", self.base, "/index/news/index.html?category_id=1"))
        self.assertIsNone(detail_url("nano", self.base, "/index/news/detail/index?id=67&redirect=bad"))
        self.assertIsNone(detail_url("neuro", SITES[1][1], "/news/"))

    def test_window_and_index_conflict(self):
        html = self.index + self.index.replace("2026-11-17", "2026-11-18")
        self.assertEqual(discover("nano", self.base, html, self.day)[1]["conflictingIndexDate"], 1)
        html = self.index.replace("2026-11-17", "2026-07-17")
        self.assertEqual(discover("nano", self.base, html, self.day)[1]["outsideWindow"], 1)

    def test_detail_and_capital_not_financing(self):
        row = {"url": self.detail, "indexDate": "2026-11-17"}
        got = verify("微纳核芯", "nano", row, self.article, self.day)
        self.assertEqual(got["status"], "review_candidate")
        self.assertEqual(got["categoryHint"], "capital_progress")
        self.assertIsNone(got["eventDate"])
        self.assertFalse(got["goldEligible"])
        self.assertEqual(verify("微纳核芯", "nano", row, self.article.replace("2026-11-17", "2026-11-18"), self.day)["status"], "held")
        self.assertEqual(verify("微纳核芯", "nano", row, self.article.replace("微纳核芯", "别家公司"), self.day)["reason"], "entity_not_in_article")

    def test_body_fingerprint_ignores_page_shell_but_not_body_edit(self):
        row = {"url": self.detail, "indexDate": "2026-11-17"}
        a = verify("微纳核芯", "nano", row, self.article, self.day)
        b = verify("微纳核芯", "nano", row,
                   "<nav>页面导航变化</nav><script>var n=2;</script>" + self.article, self.day)
        c = verify("微纳核芯", "nano", row,
                   self.article.replace("经营进展", "融资进展"), self.day)
        self.assertNotEqual(a["htmlSha256"], b["htmlSha256"])
        self.assertEqual(a["bodySha256"], b["bodySha256"])
        self.assertNotEqual(a["bodySha256"], c["bodySha256"])
        self.assertEqual(a["bodyFingerprintVersion"], BODY_FINGERPRINT_VERSION)

    def test_fingerprint_normalizes_whitespace_and_unicode_not_amount(self):
        self.assertEqual(body_fingerprint("Cafe\u0301  7亿元"),
                         body_fingerprint("Café\n7亿元"))
        self.assertNotEqual(body_fingerprint("7亿元"), body_fingerprint("7.0亿元"))

    def test_neuro_date_conflict_and_related_news(self):
        row = {"url": SITES[1][1]+"test-article/", "indexDate": "2026-10-28"}
        html = ('<meta property="article:published_time" content="2026-10-28T08:30:25+08:00">'
                '<article><h1 class="article-detail__title">脑虎科技完成B轮融资</h1>'
                '<span class="news-item__date">2026.10.28</span><p>' + "脑虎科技公布公司新闻，融资事实以公开披露为准。" * 8 + '</p></article>'
                '<article><span class="news-item__date">2026.11.16</span></article>')
        got = verify("脑虎科技", "neuro", row, html, self.day)
        self.assertEqual(got["status"], "review_candidate")
        self.assertEqual(got["categoryHint"], "financing_report")
        self.assertEqual(verify("脑虎科技", "neuro", row, html.replace("2026.10.28", "2026.10.29"), self.day)["status"], "held")

    def test_circuit_stops_on_access_limit(self):
        calls = []
        index = self.index + self.index.replace("id=67", "id=65")
        def get(u):
            calls.append(u)
            return (index, {"status":"ok"}) if u == self.base else (None, {"status":"access_limited","http":"429"})
        out = run_site("微纳核芯", self.base, "nano", self.day, get, lambda _: None)
        self.assertEqual(len(calls), 2)
        self.assertEqual([x["status"] for x in out["articles"]], ["access_limited", "not_attempted_circuit_stop"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    args = ap.parse_args()
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ShadowTests))
        return 0 if result.wasSuccessful() else 1
    report = {"schemaVersion": 1, "reviewOnly": True, "notForAutomatedIngestion": True,
              "asOf": args.as_of.isoformat(), "windowDays": WINDOW_DAYS,
              "maxDetailsPerSite": MAX_DETAILS, "sites": [], "productionWrites": 0, "goldPromotions": 0}
    for company, base, kind in SITES:
        report["sites"].append(run_site(company, base, kind, args.as_of))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
