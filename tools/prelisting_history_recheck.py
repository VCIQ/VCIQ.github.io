"""Private current-source evidence for already deployed independent index rows.

Never returns a publication authorization. In particular a live original is not
a general editorial withdrawal register. No new candidate enters the normal
crawler or public history via this module.
"""
from __future__ import annotations

import threading
import time
from datetime import date
from . import prelisting_direct_sources as direct
from .snapshot_retention import canonical_article_url

MAX_RECHECKS = 6
FAMILIES = {"expanded", "cohort3"}


def _url(value):
    return canonical_article_url({"source": {"url": value}})


def _article_url(article):
    return _url(article.get("source", {}).get("url", ""))


def _source_identity(source):
    # The normal terminal pipeline adds these three presentation fields.
    # They are not source identity or evidence authority. Keep all other
    # fields (including level, role, grade, exact original URL) strict.
    return {k: v for k, v in source.items()
            if k not in {"evidenceLabel", "evidencePolicy", "sourceRoleLabel"}}


def _scoped(spec, url):
    kind = spec["kind"]
    # These two reviewed adapters require their known slash shape.
    if kind in {"cqm", "bx"} and not url.endswith("/"):
        url += "/"
    parser = direct.expanded if spec["family"] == "expanded" else direct.third
    return parser.scoped_url(kind, url)


def observe_crawl(*, ledger, capture, crawl=direct.crawl_all,
                  get=direct.expanded.fetch, specs=None):
    """Wrap only the existing requests; never execute a second crawl.

    All scoped links in the actual index DOM are reserved, not just the
    selected eight detail rows. A failed or ambiguous scan cannot grant
    permission to perform a later detail probe.
    """
    try:
        specs = direct.load_registry() if specs is None else specs
        indices = {}
        for spec in specs:
            if spec["family"] in FAMILIES:
                indices.setdefault(spec["indexUrl"], []).append(spec)
        requested = set()
        listed = {}
        lock = threading.Lock()
    except Exception:
        return crawl(ledger=ledger)

    def observed_get(url):
        with lock:
            requested.add(_url(url))
        html, receipt = get(url)
        if html is not None and url in indices:
            for spec in indices[url]:
                try:
                    links = {_url(scoped) for node in direct.expanded.Page(html).nodes
                             if node.tag == "a" and
                             (scoped := _scoped(spec, node.attrs.get("href") or ""))}
                    with lock:
                        listed[spec["id"]] = sorted(links)
                except Exception:
                    # Missing proof, never infer that a link was absent.
                    with lock:
                        listed.pop(spec["id"], None)
        return html, receipt

    rows, statuses, errors = crawl(ledger=ledger, specs=specs, get=observed_get)
    try:
        capture.update({"requestedUrls": sorted(requested),
                        "listedUrls": listed,
                        "sourceStatus": statuses})
    except Exception:
        capture.clear()
    return rows, statuses, errors


def recheck_prior(prior, capture, core, day, *, blocked_sources=(),
                  blocked_ids=(), blocked_urls=(), specs=None,
                  get=direct.expanded.fetch, sleep=time.sleep):
    """Bounded, read-only re-observation of absent prior direct originals.

    At most one request per source and six total. No requests for URLs present
    in current listings, incoming rows, baseline, capacity tail, or terminal
    core. Missing source proof, any partial scan or a changed original holds
    the candidate. All returned matches remain private review evidence.
    """
    scan = capture.get("directScan", {})
    statuses = {s["id"]: s for s in scan.get("sourceStatus", [])}
    listed = scan.get("listedUrls", {})
    blocked = set(blocked_sources)
    blocked_ids = set(blocked_ids)
    # The crawler's input URL normalizer and the retention URL key need
    # not strip the same tracking parameters. Compare every reservation
    # with the same canonical key as the candidate before any new request.
    reserved = {_url(u) for u in scan.get("requestedUrls", [])}
    reserved.update(_url(u) for u in capture.get("currentInputUrls", []))
    reserved.update(_url(u) for u in blocked_urls)
    reserved.update(_article_url(r) for r in core.get("articles", []))
    reserved.update(_article_url(r) for r in capture.get("rows", []))
    for links in listed.values():
        reserved.update(_url(u) for u in links)
    if specs is None:
        specs = direct.load_registry()
    routes = {s["id"]: s for s in specs if s["family"] in FAMILIES}
    for s in core.get("sourceStatus", []):
        if s.get("status") == "disabled" or s.get("publicationWithheld") is True:
            blocked.add(s["id"])
    matched, outcomes, attempted_sources = [], {}, set()
    attempts = 0

    def count(reason):
        outcomes[reason] = outcomes.get(reason, 0) + 1

    for entry in prior.get("rows", []):
        if entry.get("origin") not in {"capacity", "history"}:
            continue
        article = entry["article"]
        sid = article.get("sourceId")
        spec, status = routes.get(sid), statuses.get(sid, {})
        url = _article_url(article)
        try:
            age = (day - date.fromisoformat(article["publishedAt"])).days
            evidence = article["collectionEvidence"]
            same_company = entry["company"] == article["company"] == spec["company"]
            scoped = _scoped(spec, article["source"]["url"])
        except (KeyError, TypeError, ValueError, AttributeError):
            count("held-identity")
            continue
        if not (same_company and scoped and _url(scoped) == url and 0 <= age <= 45
                and direct.verified_company_attribution(article)):
            count("held-identity-or-date")
            continue
        if sid in blocked or article["id"] in blocked_ids:
            count("held-current-policy")
            continue
        if url in reserved:
            count("already-observed-or-current")
            continue
        summary = status.get("indexSummary", {})
        if (sid not in listed or not listed[sid]
                or status.get("status") not in {"ok", "empty"}
                or status.get("publicationWithheld") is True
                or status.get("discoveryComplete") is not True
                or status.get("failed") != 0
                or summary.get("omittedByLimit") != 0
                or summary.get("indexDateConflict") != 0):
            count("held-incomplete-current-source")
            continue
        if attempts >= MAX_RECHECKS or sid in attempted_sources:
            count("held-request-budget")
            continue
        attempts += 1
        attempted_sources.add(sid)
        reserved.add(url)
        sleep(1)
        try:
            html, receipt = get(scoped)
            if html is None:
                count("held-original-unavailable")
                continue
            verified = direct.verify(spec, {"url": scoped, "indexDate": None}, html, day)
            if (verified.get("status") != "review_candidate"
                    or verified.get("dateEvidence") != "detail_only"
                    or direct.is_evergreen_company_profile(verified.get("title"))):
                count("held-current-parser")
                continue
            fresh = direct.make_article(spec, verified, direct.utc_now())
            if (fresh["id"] != article["id"] or fresh["publishedAt"] != article["publishedAt"]
                    or fresh["title"] != article["title"]
                    or _source_identity(fresh["source"]) != _source_identity(article["source"])
                    or fresh["collectionEvidence"]["bodySha256"] != evidence["bodySha256"]
                    or not direct.verified_company_attribution(fresh)):
                count("held-changed-original")
                continue
            matched.append(fresh)
            count("matching-live-original")
        except Exception:
            count("held-original-verification")
    return {"attemptCount": attempts, "outcomes": outcomes, "matchedRows": matched,
            "currentWithdrawalVerified": False}
