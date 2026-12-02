#!/usr/bin/env python3
"""Research-only direct article adapters plus a distinct official changelog route.

Never executes embedded JavaScript. Never publishes, enrolls sources, assigns
events or promotes Gold. DeepSeek's dated sections are not article receipts.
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
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

from . import audit_prelisting_direct_expanded as e

SITES = {
    "force": ("原力无限", "https://infiforce.cn/news"),
    "gen": ("简智机器人", "https://cn.genrobot.com/blog"),
}
DEEP = "https://api-docs.deepseek.com/zh-cn/updates/"
OLD_DEEP = "https://api-docs.deepseek.com/news/"
WINDOW = e.WINDOW
MAX_DETAILS = e.MAX_DETAILS
FLAGS = e.FLAGS
ZERO = {"productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0}
MONTHS = {m: i for i, m in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
GEN_IDENTITY = "简智新创（北京）机器人科技有限公司"
GEN_HISTORY = "https://cn.genrobot.com/blog/gen-human-ego"


def scoped_url(kind, href):
    base = SITES[kind][1]
    try:
        u = urlsplit(urljoin(base, href))
        if (u.scheme != "https" or u.netloc != urlsplit(base).netloc
                or u.username or u.password or u.fragment):
            return None
        if kind == "force":
            if u.path != "/news-detail" or not re.fullmatch(r"id=[1-9]\d{0,22}", u.query):
                return None
        elif u.query or not re.fullmatch(r"/blog/[a-z0-9][a-z0-9-]{1,100}", u.path):
            return None
        return urlunsplit((u.scheme, u.netloc, u.path, u.query, ""))
    except ValueError:
        return None


def inside(node, parent):
    n = node.parent
    while n is not None:
        if n is parent:
            return True
        n = n.parent
    return False


def children(page, parent, tag=None, cls=None):
    return [n for n in page.nodes if inside(n, parent)
            and (tag is None or n.tag == tag)
            and (cls is None or cls in n.classes)]


def parse_day(value, english=False):
    """Only an entire explicit publication field; never an event-text date."""
    value = e.clean(value).replace("\u200b", "").strip()
    if english:
        match = re.fullmatch(r"([A-Z][a-z]{2})\.\s*(\d{1,2}),\s*(20\d{2})", value)
        if not match or match[1] not in MONTHS:
            return None
        parts = (int(match[3]), MONTHS[match[1]], int(match[2]))
    else:
        match = re.fullmatch(r"(20\d{2})-(\d{2})-(\d{2})(?: \d{2}:\d{2}:\d{2})?", value)
        if not match:
            return None
        parts = tuple(map(int, match.groups()))
        if len(value) > 10:
            try:
                datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return None
    try:
        return date(*parts).isoformat()
    except ValueError:
        return None


def title_key(value):
    return "".join(c.casefold() for c in e.clean(value) if c.isalnum())


def discover(kind, html, as_of):
    p = e.Page(html)
    found = {}
    for node in p.nodes:
        if node.tag != "a":
            continue
        if kind == "force":
            if "new" not in node.classes or not node.under("news"):
                continue
            t = e.unique_text(children(p, node, cls="title"))
            d = e.unique_text(children(p, node, cls="date"))
            day = parse_day(d)
        else:
            if "featured-card" not in node.classes or not node.under("featured-track"):
                continue
            t = e.unique_text(children(p, node, tag="h2"))
            d = e.unique_text(children(p, node, tag="time"))
            day = parse_day(d, english=True)
        url = scoped_url(kind, node.attrs.get("href") or "")
        if url:
            found.setdefault(url, set()).add((t, day))
    rows, history = [], {}
    stats = {"scopedDetailUrls": len(found), "indexDateConflict": 0,
             "indexOutsideWindow": 0, "indexDateMissing": 0}
    for url, values in found.items():
        if len(values) != 1:
            stats["indexDateConflict"] += 1
            continue
        title, day = next(iter(values))
        if not title or not day:
            stats["indexDateMissing"] += 1
            continue
        row = {"url": url, "indexDate": day, "indexTitle": title}
        age = (as_of - date.fromisoformat(day)).days
        if age < 0:
            stats["indexDateConflict"] += 1
        elif age > WINDOW:
            stats["indexOutsideWindow"] += 1
            history[url] = row
        else:
            rows.append(row)
    rows.sort(key=lambda r: (r["indexDate"], r["url"]), reverse=True)
    stats["eligibleForDetail"] = len(rows)
    stats["omittedByLimit"] = max(0, len(rows) - MAX_DETAILS)
    return rows[:MAX_DETAILS], stats, history


class NuxtData(HTMLParser):
    """Capture only the explicitly named application/json SSR payload."""
    def __init__(self, html):
        super().__init__(convert_charrefs=False)
        self.active = False
        self.blocks = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("id") == "__NUXT_DATA__" and a.get("type") == "application/json":
            self.active = True
            self.blocks.append([])

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False

    def handle_data(self, value):
        if self.active:
            self.blocks[-1].append(value)


def force_payload(html, article_id):
    blocks = NuxtData(html).blocks
    if len(blocks) != 1:
        return None
    try:
        data = json.loads("".join(blocks[0]))
    except (ValueError, TypeError):
        return None
    if not isinstance(data, list) or len(data) > 20000:
        return None
    fields = ("id", "title", "author", "body", "publishTime")
    matches = []
    for item in data:
        if not isinstance(item, dict) or not all(k in item for k in fields):
            continue
        refs = [item[k] for k in fields]
        if not all(type(v) is int and 0 <= v < len(data) for v in refs):
            continue
        row = {k: data[item[k]] for k in fields}
        if row["id"] == article_id and all(isinstance(v, str) for v in row.values()):
            matches.append(row)
    return matches[0] if len(matches) == 1 else None


def force_detail(row, html):
    p = e.Page(html)
    title = e.unique_text(e.select(p, cls="title", under="inner"))
    author = e.unique_text(e.select(p, cls="date", under="inner"))
    body = e.unique_text(e.select(p, cls="content", under="inner"))
    payload = force_payload(html, urlsplit(row["url"]).query[3:])
    if not payload or not title or not body:
        return None, "missing_or_ambiguous_public_article_payload"
    if e.clean(payload["title"]) != title or e.clean(payload["author"]) != author:
        return None, "rendered_metadata_mismatch"
    if author != "原力无限":
        return None, "author_identity_mismatch"
    wrapped = e.Page('<div id="verified-body">' + payload["body"] + '</div>')
    payload_body = e.unique_text(e.select(wrapped, ident="verified-body"))
    if e.fingerprint(body) != e.fingerprint(payload_body):
        return None, "rendered_payload_body_mismatch"
    day = parse_day(payload["publishTime"])
    return (title, day, body, "embedded_public_json"), None


def meta_value(p, prop):
    values = [n.attrs.get("content", "") for n in p.nodes if n.tag == "meta"
              and n.attrs.get("property") == prop]
    return values[0] if len(values) == 1 else ""


def gen_detail(row, html):
    p = e.Page(html)
    document_title = e.unique_text(e.select(p, tag="title"))
    if not document_title.endswith(GEN_IDENTITY):
        return None, "site_identity_mismatch"
    # Two observed layouts: the standard blog article and a standalone
    # research project page with its own article:published_time metadata.
    standard = e.select(p, tag="article", cls="article-content")
    if len(standard) == 1:
        title = e.unique_text(e.select(p, tag="h1", under="article-heading"))
        field = e.unique_text(e.select(p, tag="time", cls="article-date", under="article-heading"))
        day = parse_day(field, english=True)
        body = standard[0].text
        meta = meta_value(p, "article:published_time")
        if meta and parse_day(meta) != day:
            return None, "detail_publication_metadata_conflict"
        source = "article_time"
    else:
        title = meta_value(p, "og:title")
        heading = e.unique_text(e.select(p, tag="h1", under="paper-head"))
        if not title or title_key(title) != title_key(heading):
            return None, "research_page_title_mismatch"
        day = parse_day(meta_value(p, "article:published_time"))
        body = e.unique_text(e.select(p, tag="main", ident="main", under="egodepth-page"))
        source = "article_published_time_metadata"
    if not re.search(r"GenRobot|简智", body, re.I):
        return None, "entity_not_in_article"
    return (title, day, body, source), None


def verify(kind, row, html, as_of):
    company = SITES[kind][0]
    if scoped_url(kind, row["url"]) != row["url"]:
        raise ValueError("out of scope URL")
    out = {**row, "company": company, **FLAGS, "goldEligible": False,
           "htmlSha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
           "eventDate": None, "canonicalEventId": None, "financingFactsAdjudicated": False}
    detail, reason = force_detail(row, html) if kind == "force" else gen_detail(row, html)
    if detail is None:
        return {**out, "status": "held", "reason": reason}
    title, day, body, source = detail
    if not title or not day:
        return {**out, "status": "held", "reason": "missing_title_or_publication_day"}
    if title_key(title) != title_key(row["indexTitle"]):
        return {**out, "status": "held", "reason": "index_detail_title_conflict"}
    if day != row["indexDate"]:
        return {**out, "status": "held", "reason": "index_detail_date_conflict"}
    if len(body) < 80 or (kind == "force" and company not in title and company not in body):
        return {**out, "status": "held", "reason": "missing_body_or_entity"}
    out.update(title=title[:300], publishedAt=day, bodyLength=len(body),
               bodySha256=e.fingerprint(body), bodyFingerprintVersion=e.HASH_VERSION,
               sourceRole="company_news", originHint=None, originIndependence="unverified",
               dateEvidence="index_and_detail", detailDateSource=source,
               categoryHint="financing_report" if "融资" in title or "投资" in title and kind == "force" else "business_or_technical_news")
    age = (as_of - date.fromisoformat(day)).days
    if age < 0:
        return {**out, "status": "held", "reason": "future_publication_date"}
    if age > WINDOW:
        return {**out, "status": "outside_window", "reason": "detail_date_outside_window"}
    if e.RECRUIT.search(title):
        return {**out, "status": "excluded_recruitment", "reason": "recruitment_title"}
    return {**out, "status": "review_candidate"}


def run_site(kind, as_of, get=e.fetch, sleep=time.sleep):
    company, index = SITES[kind]
    html, receipt = get(index)
    out = {"site": kind, "company": company, "indexUrl": index, "indexFetch": receipt,
           "articles": [], "historicalRouteChecks": []}
    if html is None:
        return {**out, "status": receipt["status"], "detailRouteVerified": False}
    rows, stats, history = discover(kind, html, as_of)
    out.update(stats)
    failures = 0
    for row in rows:
        if failures >= 2:
            out["articles"].append({**row, "status": "not_attempted_circuit_stop"})
            continue
        sleep(1)
        content, receipt = get(row["url"])
        if content is None:
            out["articles"].append({**row, **receipt})
            failures = 2 if receipt["status"] == "access_limited" else failures + 1
            continue
        failures = 0
        out["articles"].append(verify(kind, row, content, as_of))
    if not rows and kind == "gen" and GEN_HISTORY in history:
        sleep(1)
        content, receipt = get(GEN_HISTORY)
        out["historicalRouteChecks"].append(
            verify(kind, history[GEN_HISTORY], content, as_of) if content is not None
            else {**history[GEN_HISTORY], **receipt})
    allowed = {"review_candidate", "outside_window", "excluded_recruitment"}
    out["detailRouteVerified"] = any(a["status"] in allowed and a.get("bodySha256")
        for a in out["articles"] + out["historicalRouteChecks"])
    out["status"] = ("uncertain_empty_index" if not stats["scopedDetailUrls"] else
        "partial" if stats["indexDateConflict"] or stats["indexDateMissing"] or stats["omittedByLimit"]
        or not out["detailRouteVerified"]
        or any(a["status"] not in allowed for a in out["articles"])
        or any(a["status"] != "outside_window" for a in out["historicalRouteChecks"])
        else "complete_bounded_scan")
    return out


def deep_sections(html, as_of):
    """One dated official update section per actual unique anchor.

    A section has an explicit date heading and bounded sibling content.
    It is never represented as an independently dated article URL.
    """
    p = e.Page(html)
    areas = e.select(p, cls="theme-doc-markdown")
    if len(areas) != 1:
        return [], {"status": "held", "reason": "missing_unique_changelog"}
    area = areas[0]
    if e.unique_text(children(p, area, tag="h1")) != "更新日志":
        return [], {"status": "held", "reason": "wrong_changelog_title"}
    headings = [n for n in children(p, area, tag="h2")
                if re.fullmatch(r"时间\s*[:：]\s*20\d{2}-\d{2}-\d{2}\s*", n.text.replace("\u200b", ""))]
    if not headings or len({id(n.parent) for n in headings}) != 1:
        return [], {"status": "held", "reason": "ambiguous_date_section_layout"}
    siblings = [n for n in p.nodes if n.parent is headings[0].parent]
    anchors = [n.attrs.get("href", "") for n in p.nodes if n.tag == "a"]
    ids = [n.attrs.get("id") for n in p.nodes if n.attrs.get("id")]
    result = []
    seen_days = set()
    for h in headings:
        day = re.search(r"20\d{2}-\d{2}-\d{2}", h.text).group(0)
        if parse_day(day) is None or day in seen_days:
            return [], {"status": "held", "reason": "invalid_or_duplicate_update_day"}
        seen_days.add(day)
        anchor = h.attrs.get("id", "")
        if not re.fullmatch(r"时间-?20\d{2}-\d{2}-\d{2}", anchor) or not anchor.endswith(day) or ids.count(anchor) != 1 or "#" + anchor not in anchors:
            return [], {"status": "held", "reason": "missing_or_conflicting_section_anchor"}
        age = (as_of - date.fromisoformat(day)).days
        if age < 0:
            return [], {"status": "held", "reason": "future_update_day"}
        if age > WINDOW:
            continue
        pos = siblings.index(h)
        group = []
        for n in siblings[pos+1:]:
            if n.tag == "h2":
                break
            group.append(n)
        titles = [n.text.replace("\u200b", "").strip() for n in group if n.tag == "h3"]
        body = e.clean(" ".join(n.text for n in group if n.tag not in {"h3", "hr"}))
        if not titles or len(body) < 80 or "DeepSeek" not in body:
            return [], {"status": "held", "reason": "invalid_or_incomplete_update_section"}
        result.append({"company": "DeepSeek", "url": DEEP + "#" + anchor, "updateDate": day,
                       "title": "；".join(titles), "bodyLength": len(body),
                       "bodySha256": e.fingerprint(body), "bodyFingerprintVersion": e.HASH_VERSION,
                       "htmlSha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
                       "sourceRole": "company_news", "receiptType": "official_dated_changelog_section",
                       "dateEvidence": "explicit_official_update_heading", **FLAGS, "goldEligible": False,
                       "canonicalEventId": None, "financingFactsAdjudicated": False,
                       "status": "review_candidate"})
    if len(result) > MAX_DETAILS:
        return result[:MAX_DETAILS], {"status": "partial", "datedSections": len(headings),
                                      "omittedByLimit": len(result)-MAX_DETAILS}
    return result, {"status": "complete_bounded_scan", "datedSections": len(headings),
                    "omittedByLimit": 0}


def run_deep(as_of, get=e.fetch):
    html, receipt = get(DEEP)
    out = {"company": "DeepSeek", "indexUrl": DEEP, "priorRegisteredUrl": OLD_DEEP,
           "indexFetch": receipt, "sections": [], "routeType": "official_dated_changelog"}
    if html is None:
        return {**out, "status": receipt["status"], "sectionRouteVerified": False}
    sections, stats = deep_sections(html, as_of)
    return {**out, **stats, "sections": sections,
            "sectionRouteVerified": bool(sections) and stats["status"] == "complete_bounded_scan"}


class Tests(unittest.TestCase):
    day = date(2026, 12, 2)
    force_url = "https://infiforce.cn/news-detail?id=123"
    body = "原力无限公开披露公司经营进展，相关信息以公告为准。" * 8

    def force_html(self, day="2026-11-09 11:00:10", rendered=None, article_id="123"):
        payload = [{"id":1,"title":2,"author":3,"body":4,"publishTime":5},
                   article_id, "原力无限新闻", "原力无限", "<p>"+self.body+"</p>", day]
        return ('<div class="inner"><div class="title">原力无限新闻</div><div class="date">原力无限</div>'
                '<div class="content"><p>'+(self.body if rendered is None else rendered)+'</p></div></div>'
                '<script type="application/json" id="__NUXT_DATA__">'+json.dumps(payload, ensure_ascii=False)+'</script>')

    def force_row(self):
        return {"url":self.force_url, "indexDate":"2026-11-09", "indexTitle":"原力无限新闻"}

    def test_exact_url_scope(self):
        self.assertEqual(scoped_url("force", "/news-detail?id=123"), self.force_url)
        self.assertIsNone(scoped_url("force", "https://example.org/news-detail?id=123"))
        self.assertIsNone(scoped_url("force", "/news-detail?id=123&extra=1"))
        self.assertIsNone(scoped_url("gen", "/blog/../why"))
        self.assertIsNone(scoped_url("gen", "/blog/egodepth-bench#test"))

    def test_force_card_date_not_title_date(self):
        html = ('<div class="news"><a class="new" href="/news-detail?id=123">'
                '<div class="title">原力无限2026-10-01活动</div><div class="date">2026-11-09 11:00:10</div></a></div>')
        rows, stats, _ = discover("force", html, self.day)
        self.assertEqual(rows[0]["indexDate"], "2026-11-09")
        self.assertEqual(stats["scopedDetailUrls"], 1)

    def test_force_payload_cross_check(self):
        got = verify("force", self.force_row(), self.force_html(), self.day)
        self.assertEqual(got["status"], "review_candidate")
        self.assertEqual(got["detailDateSource"], "embedded_public_json")
        self.assertEqual(got["bodySha256"], e.fingerprint(self.body))

    def test_force_id_date_body_conflicts(self):
        self.assertEqual(verify("force", self.force_row(), self.force_html(article_id="321"), self.day)["status"], "held")
        self.assertEqual(verify("force", self.force_row(), self.force_html(day="2026-11-08 11:00:10"), self.day)["reason"], "index_detail_date_conflict")
        self.assertEqual(verify("force", self.force_row(), self.force_html(rendered=self.body+"变更"), self.day)["reason"], "rendered_payload_body_mismatch")

    def test_payload_not_executed(self):
        self.assertIsNone(force_payload('<script id="__NUXT_DATA__">alert(1)</script>', "123"))
        self.assertIsNone(force_payload(self.force_html()+self.force_html(), "123"))

    def test_gen_date_and_card(self):
        html = ('<div class="featured-track"><a class="featured-card" href="/blog/gen-human-ego">'
                '<time>Sep.23, 2026</time><h2>旧文章</h2></a>'
                '<a class="featured-card" href="/blog/egodepth-bench"><time>Dec.1, 2026</time><h2>新文章</h2></a></div>')
        rows, stats, _ = discover("gen", html, self.day)
        self.assertEqual(rows[0]["indexDate"], "2026-12-01")
        self.assertEqual(stats["indexOutsideWindow"], 1)
        self.assertIsNone(parse_day("Feb.30, 2026", english=True))

    def test_gen_project_metadata_and_identity(self):
        html = ('<title>Example - '+GEN_IDENTITY+'</title><meta property="og:title" content="EgoDepth-Bench: Benchmark">'
                '<meta property="article:published_time" content="2026-12-01">'
                '<div class="egodepth-page"><main id="main"><div class="paper-head"><h1>EgoDepth -Bench Benchmark</h1></div>'
                + "GenRobot published an evaluation and dataset. "*8 + '</main></div>')
        row = {"url":"https://cn.genrobot.com/blog/egodepth-bench","indexDate":"2026-12-01","indexTitle":"EgoDepth-Bench: Benchmark"}
        self.assertEqual(verify("gen", row, html, self.day)["status"], "review_candidate")
        self.assertEqual(verify("gen", row, html.replace(GEN_IDENTITY,"其他企业"), self.day)["reason"], "site_identity_mismatch")
        self.assertEqual(verify("gen", row, html.replace("2026-12-01","2026-11-30"), self.day)["reason"], "index_detail_date_conflict")

    def test_gen_standard(self):
        html = ('<title>Example - '+GEN_IDENTITY+'</title><div class="article-heading"><h1>GenRobot news</h1>'
                '<time class="article-date">Nov.23, 2026</time></div><article class="article-content">'
                + "GenRobot technical research. "*8 + '</article>')
        row = {"url":"https://cn.genrobot.com/blog/gen-human-ego","indexDate":"2026-11-23","indexTitle":"GenRobot news"}
        self.assertEqual(verify("gen", row, html, self.day)["status"], "review_candidate")

    def deep_html(self):
        return ('<div class="theme-doc-markdown"><div><h1>更新日志</h1>'
                '<h2 id="时间-2026-11-13">时间: 2026-11-13<a href="#时间-2026-11-13">\u200b</a></h2>'
                '<h3>新更新</h3><p>'+"DeepSeek 正式发布新功能。"*12+'</p>'
                '<h2 id="时间-2026-10-17">时间: 2026-10-17<a href="#时间-2026-10-17">\u200b</a></h2>'
                '<h3>旧更新</h3><p>'+"DeepSeek 旧版本。"*20+'</p></div></div>')

    def test_deep_explicit_section_isolation(self):
        rows, stats = deep_sections(self.deep_html(), self.day)
        self.assertEqual(stats["status"], "complete_bounded_scan")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["updateDate"], "2026-11-13")
        self.assertNotIn("publishedAt", rows[0])
        self.assertEqual(rows[0]["bodySha256"], e.fingerprint("DeepSeek 正式发布新功能。"*12))

    def test_deep_rejects_missing_anchor_and_title(self):
        for html in (self.deep_html().replace('href="#时间-2026-11-13"','href="#other"'),
                     self.deep_html().replace("更新日志", "产品介绍"),
                     self.deep_html().replace("时间-2026-11-13", "时间-2026-11-14")):
            self.assertEqual(deep_sections(html, self.day)[1]["status"], "held")

    def test_circuit_stop(self):
        listing = '<div class="news">'+''.join(
            '<a class="new" href="/news-detail?id='+str(i)+'"><div class="title">原力无限</div>'
            '<div class="date">2026-11-09 11:00:10</div></a>' for i in (1,2,3))+'</div>'
        calls = []
        def get(url):
            calls.append(url)
            return (listing, {"status":"ok","http":"200"}) if len(calls)==1 else (None, {"status":"access_limited","http":"429"})
        result=run_site("force", self.day, get, lambda _: None)
        self.assertEqual(len(calls),2)
        self.assertEqual(result["status"],"partial")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--as-of",type=date.fromisoformat)
    args=p.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    day=args.as_of or datetime.now(timezone.utc).date()
    with ThreadPoolExecutor(max_workers=2) as pool:
        sites=list(pool.map(lambda k:run_site(k,day),SITES))
    deep=run_deep(day)
    out={"schemaVersion":1,**FLAGS,**ZERO,"asOf":day.isoformat(),"windowDays":WINDOW,
         "maxDetailsPerSite":MAX_DETAILS,"sites":sites,"officialChangelog":deep,
         "limits":"Two article routes and one separate dated-section route; not unified ledger or production registration."}
    print(json.dumps(out,ensure_ascii=False,indent=2))
    return 0 if all(s["status"]=="complete_bounded_scan" and s["detailRouteVerified"] for s in sites) and deep["sectionRouteVerified"] else 2


if __name__=="__main__":
    raise SystemExit(main())
