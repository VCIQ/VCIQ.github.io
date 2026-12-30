#!/usr/bin/env python3
"""Research-only fifth cohort: first-party blog plus isolated supplementary leads.

Gitee commentary and controlling-parent disclosures are never promoted into
the first-party article ledger. No automatic redirects, production or Gold.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import unittest
from datetime import date, datetime, timezone
from urllib.parse import urljoin, urlsplit, unquote

from . import audit_prelisting_direct_expanded as e

GONG = "https://suanli.cn/blog/"
GITEE = "https://blog.gitee.com/category/%e5%85%ac%e5%8f%b8%e6%96%b0%e9%97%bb/"
PARENT = "https://cn.unt-c.com/news"
PARENT_PAGES = (PARENT + "-2", PARENT + "-3")
FLAGS = e.FLAGS
ZERO = {"productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0}
WINDOW = 45
BUDGET = 8
CN_DATE = re.compile(r"(20\d{2})年(\d{1,2})月(\d{1,2})日")


def scoped(url, base, pattern):
    try:
        u = urlsplit(urljoin(base, url))
        if (u.scheme != "https" or u.netloc != urlsplit(base).netloc
                or u.username or u.password or u.query or u.fragment
                or not re.fullmatch(pattern, u.path)):
            return None
        return u.geturl()
    except ValueError:
        return None


def gong_url(url):
    return scoped(url, GONG, r"/blog/20\d{2}/(?:[a-z0-9]{20,64}/){2,3}")


def gitee_url(url):
    u = scoped(url, GITEE, r"/20\d{2}/\d{2}/\d{2}/(?:[a-zA-Z0-9_-]|%[0-9a-fA-F]{2}){1,600}/")
    if u:
        slug = unquote(urlsplit(u).path.split("/")[-2])
        if any(c in slug for c in "/\\?#%\x00"):
            return None
    return u


def parent_url(url):
    return scoped(url, PARENT, r"/news/[1-9]\d{0,8}")


def iso(value):
    try:
        d = date.fromisoformat(value)
        return d.isoformat() if d.isoformat() == value else None
    except (TypeError, ValueError):
        return None


def cn_day(text):
    m = CN_DATE.fullmatch(e.clean(text))
    if not m:
        return None
    try:
        return date(*map(int, m.groups())).isoformat()
    except ValueError:
        return None


def within(day, as_of):
    return 0 <= (as_of - date.fromisoformat(day)).days <= WINDOW


def is_inside(node, ancestor):
    p = node.parent
    while p is not None:
        if p is ancestor:
            return True
        p = p.parent
    return False


def under_tag(node, tag):
    p = node.parent
    while p is not None:
        if p.tag == tag:
            return True
        p = p.parent
    return False


def children(page, node, predicate):
    return [n for n in page.nodes if is_inside(n, node) and predicate(n)]


def canonical(page, url, *, trailing_slash_equivalent=False):
    links = {n.attrs.get("href") for n in page.nodes
             if n.tag == "link" and n.attrs.get("rel") == "canonical"}
    # The observed Gong listing has a trailing slash while the fetched page's
    # canonical omits it. Only this exact one-character variant is equivalent;
    # another path, host, query or multiple canonical values remain rejected.
    return links == {url} or (trailing_slash_equivalent and url.endswith("/")
                              and links == {url[:-1]})


def meta(page, prop, attribute="property"):
    values = {n.attrs.get("content") for n in page.nodes if n.tag == "meta"
              and n.attrs.get(attribute) == prop}
    return next(iter(values)) if len(values) == 1 else None


def common(url, company, html):
    return {"url": url, "company": company, **FLAGS, "goldEligible": False,
            "eventDate": None, "canonicalEventId": None, "financingFactsAdjudicated": False,
            "htmlSha256": hashlib.sha256(html.encode()).hexdigest()}


def fingerprint_fields(body):
    return {"bodyLength": len(body), "bodySha256": e.fingerprint(body),
            "bodyFingerprintVersion": e.HASH_VERSION}


def strip_observed_suffix(title, url):
    """Remove only an actual literal self-path suffix in the duplicated title."""
    path = urlsplit(url).path.strip("/")
    m = re.search(r"\s+(blog/20\d{2}/[A-Za-z0-9/]+)$", title)
    if m and m[1].rstrip("/").casefold() == path.casefold():
        return title[:m.start()].strip()
    return title


def _gong_company_title(title):
    return bool(re.search(r"共绩科技|共绩算力", title))


def _gong_detail_window(ordered, found):
    """Revisit one older issuer item without taking a viable detail slot.

    Only a matching index and detail title can pass gong_verify. A title
    without the issuer can therefore yield at most context. Preserve every
    alias group in the original window and never promote a partial group.
    """
    selected = ordered[:BUDGET]
    if len(ordered) <= BUDGET:
        return selected

    def terminal(url):
        return urlsplit(url).path.rstrip("/").split("/")[-1]

    counts = {}
    for url in found:
        key = terminal(url)
        counts[key] = counts.get(key, 0) + 1

    def single(row):
        return counts[terminal(row["url"])] == 1

    slot = next((i for i in reversed(range(len(selected)))
                 if single(selected[i]) and not _gong_company_title(selected[i]["indexTitle"])), None)
    if slot is not None:
        for row in ordered[BUDGET:]:
            if single(row) and _gong_company_title(row["indexTitle"]):
                selected.pop(slot)
                selected.append(row)
                break
    return selected


def gong_discover(html, as_of):
    page = e.Page(html)
    found = {}
    for n in page.nodes:
        if n.tag != "a" or not under_tag(n, "article"):
            continue
        url = gong_url(n.attrs.get("href") or "")
        if not url:
            continue
        title = e.unique_text(children(page, n, lambda x: x.tag == "h2"))
        title = strip_observed_suffix(title, url)
        days = {cn_day(x.text) for x in children(page, n, lambda x: x.tag == "div"
                and "text-[#64687A]" in x.classes and CN_DATE.fullmatch(x.text))}
        day = next(iter(days)) if len(days) == 1 else None
        found.setdefault(url, set()).add((title, day))
    accepted, conflicts, old = [], [], []
    for url, rows in found.items():
        if len(rows) != 1:
            conflicts.append({"url": url, "reason": "duplicate_index_conflict"})
            continue
        title, day = next(iter(rows))
        if not title or not day or date.fromisoformat(day) > as_of:
            conflicts.append({"url": url, "reason": "missing_or_invalid_index_metadata"})
            continue
        row = {"url": url, "indexTitle": title, "indexDate": day,
               "pathDepth": len(urlsplit(url).path.strip("/").split("/")) - 2}
        (accepted if within(day, as_of) else old).append(row)
    accepted.sort(key=lambda r: (r["indexDate"], -r["pathDepth"], r["url"]), reverse=True)
    return _gong_detail_window(accepted, found), {"scopedDetailUrls": len(found), "indexOutsideWindow": len(old),
            "indexConflicts": conflicts, "eligibleForDetail": len(accepted),
            "omittedByLimit": max(0, len(accepted) - BUDGET)}


def gong_verify(row, html, as_of):
    url = row["url"]
    if gong_url(url) != url:
        raise ValueError("out-of-scope blog URL")
    p = e.Page(html)
    out = {**row, **common(url, "共绩科技", html)}
    titles = e.select(p, tag="h1", cls="!mt-0")
    heading = titles[0].parent if len(titles) == 1 else None
    title = strip_observed_suffix(e.unique_text(titles), url)
    body = e.unique_text(e.select(p, tag="article"))
    days = [n.text for n in p.nodes if heading is not None and n.parent is heading
            and "text-gray-500" in n.classes and CN_DATE.fullmatch(n.text)]
    day = cn_day(days[0]) if len(days) == 1 else None
    if not canonical(p, url, trailing_slash_equivalent=True) or meta(p, "author", "name") != "共绩算力团队":
        return {**out, "status": "held", "reason": "canonical_or_publisher_mismatch"}
    if not title or title != row["indexTitle"] or not day or day != row["indexDate"]:
        return {**out, "status": "held", "reason": "index_detail_metadata_conflict"}
    if not within(day, as_of) or len(body) < 80 or not re.search(r"共绩科技|共绩算力", body):
        return {**out, "status": "held", "reason": "date_body_or_entity_gate"}
    scope = ("company_operating_update" if _gong_company_title(title)
             else "technical_context_only")
    return {**out, "title": title, "publishedAt": day, **fingerprint_fields(body),
            "sourceRole": "company_news", "originHint": None, "originIndependence": "unverified",
            "dateEvidence": "index_and_detail", "categoryHint": "business_or_technical_news",
            "contentScope": scope, "status": "verified_detail"}


def reconcile_gong(rows):
    """Deduplicate only actual fetched same-title/date/body aliases.

    Three-segment URLs alone never synthesize an unobserved shorter URL.
    A body mismatch within a same terminal-ID group is held for review.
    """
    groups = {}
    for row in rows:
        terminal = urlsplit(row["url"]).path.rstrip("/").split("/")[-1]
        groups.setdefault(terminal, []).append(row)
    kept, aliases, held = [], [], []
    for group in groups.values():
        good = [r for r in group if r["status"] == "verified_detail"]
        if len(good) != len(group):
            held.extend({**r, "status": "held", "reason": r.get("reason", "related_alias_unverified")} for r in group)
            continue
        facts = {(r["title"], r["publishedAt"], r["bodySha256"], r["bodyLength"]) for r in good}
        if len(facts) != 1:
            held.extend({**r, "status": "held", "reason": "terminal_id_content_conflict"} for r in group)
            continue
        # Every URL has its own observed detail and self-canonical evidence.
        # Prefer an actually observed shorter URL; no guessed canonical URL.
        ordered = sorted(good, key=lambda r: (r["pathDepth"], r["url"]))
        primary = ordered[0]
        status = "review_candidate" if primary["contentScope"] == "company_operating_update" else "context_only"
        kept.append({**primary, "status": status})
        aliases.extend({**r, "status": "duplicate_body_alias", "retainedUrl": primary["url"]} for r in ordered[1:])
    return kept, aliases, held


def bounded_fetch(rows, verify, get=e.fetch, sleep=time.sleep):
    receipts, errors = [], 0
    for row in rows:
        if errors >= 2:
            receipts.append({**row, "status": "not_attempted_circuit_stop"})
            continue
        sleep(1)
        html, fetch = get(row["url"])
        if html is None:
            receipts.append({**row, **fetch})
            errors = 2 if fetch["status"] == "access_limited" else errors + 1
            continue
        errors = 0
        receipts.append(verify(row, html))
    return receipts


def run_gong(day, get=e.fetch, sleep=time.sleep):
    html, rec = get(GONG)
    out = {"company": "共绩科技", "indexUrl": GONG, "indexFetch": rec, "articles": [],
           "aliasReceipts": [], "heldDetails": []}
    if html is None:
        return {**out, "status": rec["status"], "detailRouteVerified": False}
    rows, counts = gong_discover(html, day)
    raw = bounded_fetch(rows, lambda r, h: gong_verify(r, h, day), get, sleep)
    kept, aliases, held = reconcile_gong(raw)
    complete = bool(kept) and not held and not counts["indexConflicts"] and not counts["omittedByLimit"]
    return {**out, **counts, "articles": kept, "aliasReceipts": aliases, "heldDetails": held,
            "detailRouteVerified": bool(kept), "status": "complete_bounded_scan" if complete else "partial"}


def gitee_discover(html, as_of):
    p = e.Page(html)
    rows = {}
    for n in p.nodes:
        if n.tag != "a" or not n.under("list-title") or not n.under("list-item"):
            continue
        u = gitee_url(n.attrs.get("href") or "")
        if not u:
            continue
        parts = urlsplit(u).path.strip("/").split("/")
        hint = iso("-".join(parts[:3]))
        if not hint or not n.text or not within(hint, as_of):
            continue
        rows.setdefault(u, set()).add(n.text)
    conflicts = [u for u, titles in rows.items() if len(titles) != 1]
    accepted = [{"url": u, "indexTitle": next(iter(t)), "pathDateHint": "-".join(urlsplit(u).path.strip("/").split("/")[:3])}
                for u, t in rows.items() if len(t) == 1]
    return accepted[:BUDGET], {"pathDateHintWithinWindow": len(rows),
                              "indexTitleConflicts": conflicts, "omittedByLimit": max(0, len(accepted)-BUDGET)}


def gitee_verify(row, html, day):
    p = e.Page(html)
    out = {**row, **common(row["url"], "开源中国", html)}
    title = e.unique_text(e.select(p, tag="h1", cls="post-title"))
    body = e.unique_text(e.select(p, cls="post-content"))
    stamp = meta(p, "article:published_time")
    try:
        dt = datetime.fromisoformat(stamp)
        published = dt.date().isoformat() if dt.tzinfo is not None else None
    except (ValueError, TypeError):
        published = None
    if (gitee_url(row["url"]) != row["url"] or not canonical(p, row["url"])
            or meta(p, "og:author") != "Gitee" or title != row["indexTitle"]
            or not published or published != row["pathDateHint"] or not within(published, day)
            or len(body) < 80 or "开源中国" not in body):
        return {**out, "status": "held", "reason": "metadata_or_entity_gate"}
    identities = sorted(set(re.findall(r"深圳奥思网络科技有限公司|开源共识[（(]上海[）)]网络技术有限公司", body)))
    return {**out, "status": "context_only", "reason": "product_blog_commentary_and_legal_entity_mapping_unreviewed",
            "title": title, "publishedAt": published, "dateEvidence": "detail_publication_metadata",
            "sourceRole": "official_product_blog_context", "observedLegalNames": identities,
            **fingerprint_fields(body)}


def run_gitee(day, get=e.fetch, sleep=time.sleep):
    html, rec = get(GITEE)
    out = {"company": "开源中国", "indexUrl": GITEE, "indexFetch": rec, "contextReceipts": [],
           "candidatePromotionAllowed": False}
    if html is None:
        return {**out, "status": rec["status"]}
    rows, counts = gitee_discover(html, day)
    results = bounded_fetch(rows, lambda r, h: gitee_verify(r, h, day), get, sleep)
    return {**out, **counts, "contextReceipts": results, "status": "context_only",
            "readableDetails": sum(r["status"] == "context_only" for r in results)}


def parent_discover(html):
    p = e.Page(html)
    rows = {}
    for n in p.nodes:
        if n.tag != "a" or "niin-case" not in n.classes or not n.under("new-infor-inof"):
            continue
        u = parent_url(n.attrs.get("href") or "")
        if not u:
            continue
        ds = e.dates(n.text)
        d = next(iter(ds)) if len(ds) == 1 and "invalid" not in ds else None
        rows.setdefault(u, set()).add((n.text, d))
    pagination = {urljoin(PARENT, n.attrs.get("href") or "") for n in p.nodes
                  if n.tag == "a" and "comp-tabli" in n.classes}
    candidates = []
    others = 0
    for u, values in rows.items():
        if len(values) == 1:
            text, d = next(iter(values))
            if "芯联动力" in text and d:
                candidates.append({"url": u, "indexDate": d, "indexLabel": text})
                continue
        others += 1
    return candidates, len(rows), others, pagination


def parent_verify(row, html, as_of):
    p = e.Page(html)
    out = {**row, **common(row["url"], "芯联动力", html)}
    title = e.unique_text(e.select(p, tag="h1", cls="account-reve-tit", under="account-reve"))
    body = e.unique_text(e.select(p, cls="account-reve-edr", under="account-reve"))
    d = e.unique_text(e.select(p, cls="account-reve-day", under="account-reve"))
    site = e.unique_text(e.select(p, tag="title"))
    if (parent_url(row["url"]) != row["url"] or not site.endswith("芯联集成电路制造股份有限公司")
            or not title or "芯联动力" not in title or title not in row["indexLabel"]
            or iso(d) != row["indexDate"] or date.fromisoformat(d) > as_of
            or len(body) < 80 or "芯联动力" not in body
            or not re.search(r"芯联集成.{0,60}(?:控股企业|控股子公司)芯联动力", body)):
        return {**out, "status": "held", "reason": "parent_target_relation_or_metadata_gate"}
    return {**out, "title": title, "publishedAt": d, **fingerprint_fields(body),
            "sourceRole": "controlling_parent_disclosure", "publisher": "芯联集成电路制造股份有限公司",
            "status": "supplementary_context_only" if within(d, as_of) else "historical_context_only"}


def run_parent(day, get=e.fetch, sleep=time.sleep):
    out = {"company": "芯联动力", "indexUrl": PARENT, "pages": [], "contextReceipts": [],
           "candidatePromotionAllowed": False}
    rows = {}
    urls = [PARENT]
    for i, u in enumerate(urls):
        if i:
            sleep(1)
        h, r = get(u)
        record = {"url": u, "fetch": r}
        if h is None:
            out["pages"].append(record)
            # A restricted index stops all further calls to this source.
            if r["status"] == "access_limited":
                return {**out, "status": "access_limited", "readableDetails": 0}
            break
        found, count, other, pagination = parent_discover(h)
        record.update(scopedLinks=count, targetLinks=len(found), nonTargetOrAmbiguousLinks=other)
        out["pages"].append(record)
        if i == 0:
            urls.extend(v for v in PARENT_PAGES if v in pagination)
        for row in found:
            old = rows.get(row["url"])
            if old and old != row:
                raise ValueError("parent index conflict")
            rows[row["url"]] = row
    # Only target-labelled news. Historic examples are supplementary, never recent.
    if len(rows) > BUDGET:
        return {**out, "status": "partial", "omittedByLimit": len(rows)-BUDGET}
    results = bounded_fetch(list(rows.values()), lambda row, html: parent_verify(row, html, day), get, sleep)
    return {**out, "contextReceipts": results, "status": "supplementary_context_only",
            "readableDetails": sum(r["status"] in {"historical_context_only", "supplementary_context_only"} for r in results)}


class Tests(unittest.TestCase):
    day = date(2026,12,2)
    short = GONG + "2026/" + "a"*26 + "/" + "b"*26 + "/"
    long = GONG + "2026/" + "c"*26 + "/" + "a"*26 + "/" + "b"*26 + "/"
    title = "共绩算力经营动态"
    body = "共绩科技公布企业产品与经营进展。" * 10

    def card(self, url, title=None, day="2026年11月25日"):
        return ('<article><a href="'+url+'"><div class="text-[#64687A]">'+day
                +'</div><h2>'+(title or self.title)+'</h2></a></article>')

    def detail(self, url, title=None, body=None, day="2026年11月25日"):
        return ('<link rel="canonical" href="'+url+'"><meta name="author" content="共绩算力团队">'
                '<div><h1 class="!mt-0">'+(title or self.title)+'</h1><div class="text-gray-500">'+day
                +'</div></div><article>'+(body or self.body)+'</article>')

    def test_revisit_when_newer_context_pushes_out_company_news(self):
        urls = [self.short.replace("b"*26, str(i).zfill(26)) for i in range(10)]
        prior = self.card(self.short)
        before, _ = gong_discover(prior, self.day)
        self.assertEqual(before[0]["url"], self.short)
        for n in (8, 9, 10):
            page = prior + "".join(self.card(u, "技术教程", "2026年11月26日") for u in urls[:n])
            rows, stats = gong_discover(page, self.day)
            self.assertEqual(len(rows), 8)
            self.assertEqual(stats["omittedByLimit"], n + 1 - 8)
            self.assertEqual(rows[-1], before[0])
            self.assertEqual(gong_verify(rows[-1], self.detail(self.short), self.day)["status"],
                             "verified_detail")
            self.assertEqual(gong_verify(rows[-1], self.detail(self.short, "更改标题"), self.day)["status"],
                             "held")
        self.assertNotIn(self.short, [r["url"] for r in gong_discover(page[len(prior):], self.day)[0]])

    def test_no_displacement_of_company_or_partial_aliases(self):
        urls = [self.short.replace("b"*26, str(i).zfill(26)) for i in range(8)]
        newer = "".join(self.card(u, self.title, "2026年11月26日") for u in urls)
        self.assertNotIn(self.short, [r["url"] for r in gong_discover(newer+self.card(self.short), self.day)[0]])
        context = newer.replace(self.title, "技术教程")
        for extra in (self.card(self.short)+self.card(self.long),
                      self.card(self.short)+self.card(self.long, day="2026年01月01日"),
                      self.card(self.short, day="2026年01月01日"),
                      self.card(self.short, day="2026年12月03日"),
                      self.card(self.short)+self.card(self.short, "共绩科技冲突标题")):
            self.assertEqual(gong_discover(context+extra, self.day)[0], gong_discover(context, self.day)[0])

    def test_scoped_urls(self):
        self.assertEqual(gong_url(self.short),self.short)
        self.assertIsNone(gong_url("https://example.org"+urlsplit(self.short).path))
        self.assertIsNone(gong_url(self.short+"?x=1"))
        self.assertIsNone(gitee_url("https://blog.gitee.com/2026/12/01/%2f/"))

    def test_index_and_detail(self):
        rows, stats = gong_discover(self.card(self.short),self.day)
        self.assertEqual(stats["scopedDetailUrls"],1)
        self.assertEqual(gong_verify(rows[0], self.detail(self.short),self.day)["status"],"verified_detail")

    def test_alias_dedupe_exact_evidence(self):
        suffix = " "+urlsplit(self.long).path.strip("/")
        rows,_=gong_discover(self.card(self.short)+self.card(self.long,self.title+suffix),self.day)
        details=[gong_verify(r,self.detail(r["url"],self.title+(suffix if r["url"]==self.long else "")),self.day) for r in rows]
        kept,aliases,held=reconcile_gong(details)
        self.assertEqual(len(kept),1)
        self.assertEqual(kept[0]["url"],self.short)
        self.assertEqual(len(aliases),1)
        self.assertEqual(held,[])

    def test_alias_conflict_held(self):
        rows,_=gong_discover(self.card(self.short)+self.card(self.long),self.day)
        details=[gong_verify(r,self.detail(r["url"],body=self.body+("不同" if r["url"]==self.long else "")),self.day) for r in rows]
        self.assertEqual(len(reconcile_gong(details)[2]),2)

    def test_index_detail_date_and_canonical_mismatch(self):
        r=gong_discover(self.card(self.short),self.day)[0][0]
        self.assertEqual(gong_verify(r,self.detail(self.short,day="2026年11月24日"),self.day)["status"],"held")
        self.assertEqual(gong_verify(r,self.detail(self.long),self.day)["status"],"held")

    def test_technical_context_not_candidate(self):
        r=gong_discover(self.card(self.short,"技术教程"),self.day)[0][0]
        row=gong_verify(r,self.detail(self.short,"技术教程"),self.day)
        self.assertEqual(reconcile_gong([row])[0][0]["status"],"context_only")

    def test_contextual_gitee_never_candidate(self):
        u="https://blog.gitee.com/2026/12/01/geo-example/"
        title="开源中国上市评论"
        r={"url":u,"indexTitle":title,"pathDateHint":"2026-12-01"}
        html=('<link rel="canonical" href="'+u+'"><meta property="og:author" content="Gitee">'
              '<meta property="article:published_time" content="2026-12-01T08:00:23+08:00">'
              '<h1 class="post-title">'+title+'</h1><div class="post-content">'+"开源中国公开信息分析。" * 20+"</div>")
        self.assertEqual(gitee_verify(r,html,self.day)["status"],"context_only")
        self.assertEqual(gitee_verify(r,html.replace("2026-12-01T","2026-11-30T"),self.day)["status"],"held")

    def test_parent_target_filter(self):
        html=('<ul class="new-infor-inof"><a class="niin-case" href="/news/139">2026.06.19 芯联动力获奖</a>'
              '<a class="niin-case" href="/news/140">2026.06.22 芯联集成新闻</a></ul>')
        rows,count,other,_=parent_discover(html)
        self.assertEqual((len(rows),count,other),(1,2,1))

    def test_parent_role_isolated(self):
        u=PARENT+"/139"
        r={"url":u,"indexDate":"2026-06-19","indexLabel":"2026.06.19 芯联动力获奖"}
        html=('<title>芯联动力获奖-芯联集成电路制造股份有限公司</title><section class="account-reve">'
              '<h1 class="account-reve-tit">芯联动力获奖</h1><div class="account-reve-day">2026-06-19</div>'
              '<div class="account-reve-edr">芯联集成控股企业芯联动力'+("经营进展。" * 30)+'</div></section>')
        got=parent_verify(r,html,self.day)
        self.assertEqual(got["status"],"historical_context_only")
        self.assertEqual(got["sourceRole"],"controlling_parent_disclosure")
        self.assertEqual(parent_verify(r,html.replace("控股企业","客户"),self.day)["status"],"held")

    def test_rate_limit_stop(self):
        calls=[]
        def get(u):
            calls.append(u)
            return None,{"status":"access_limited","http":"429"}
        rows=[{"url":self.short},{"url":self.long}]
        got=bounded_fetch(rows,lambda r,h:r,get,lambda _:None)
        self.assertEqual(len(calls),1)
        self.assertEqual(got[1]["status"],"not_attempted_circuit_stop")

    def test_parent_index_rate_limit_stops_detail_fetch(self):
        calls=[]
        html=('<ul class="new-infor-inof"><a class="niin-case" href="/news/139">2026.06.19 芯联动力获奖</a></ul>'
              '<a class="comp-tabli" href="/news-2">2</a>')
        def get(u):
            calls.append(u)
            return (html,{"status":"ok","http":"200"}) if u==PARENT else (None,{"status":"access_limited","http":"429"})
        got=run_parent(self.day,get,lambda _:None)
        self.assertEqual(calls,[PARENT,PARENT+"-2"])
        self.assertEqual(got["status"],"access_limited")
        self.assertEqual(got["contextReceipts"],[])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--as-of",type=date.fromisoformat)
    args=p.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    day=args.as_of or datetime.now(timezone.utc).date()
    gong=run_gong(day)
    report={"schemaVersion":1,**FLAGS,**ZERO,"asOf":day.isoformat(),"windowDays":WINDOW,
            "firstParty":gong,"supplementary":[run_gitee(day),run_parent(day)],
            "limits":"First-page direct route; contextual product blog and parent disclosures are isolated and never added to direct company coverage."}
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if gong["status"]=="complete_bounded_scan" else 2


if __name__=="__main__":
    raise SystemExit(main())
