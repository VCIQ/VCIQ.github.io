"""Export a bounded, read-only RSS review snapshot for browser-memory viewing.

No network, decisions, credentials, private paths, raw bodies or database writes.
The digest binds the exported bytes; it is not authenticity or fact verification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus, urlsplit

from .contracts import ContractError
from .guard import GuardError, output_path
from .review import ReviewStore
from .review_cli import settings
from .rss_topic_review import TopicReviewStore
from .rss_body_auxiliary import BodyAuxiliaryStore

MAX_BYTES = 2 * 1024 * 1024
MAX_ARTICLES = 2000
MAX_PAGE_ITEMS = 2000
HASH = re.compile(r"[0-9a-f]{64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
LEADS = {"company_discovery", "funding", "product", "technology", "listing"}
CATEGORIES = {"recent-topic", "history", "promotion", "insufficient"}
FALSE_FLAGS = ("originalVerified", "factVerified", "entityConfirmed", "publish")


def _require(condition, code="rss_review_snapshot_invalid"):
    if not condition:
        raise ContractError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _text(value, maximum, *, empty=False):
    _require(isinstance(value, str) and len(value) <= maximum and (empty or bool(value.strip())))
    _require(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]", value))
    return value


def _date(value, *, nullable=False):
    if value is None and nullable:
        return None
    _require(isinstance(value, str) and len(value) <= 40)
    _require(bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)", value)))
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ContractError("rss_review_snapshot_date") from None
    _require(parsed.utcoffset() is not None)
    return value


def _hash(value):
    _require(isinstance(value, str) and bool(HASH.fullmatch(value)))
    return value


def _run(value):
    _require(isinstance(value, str) and bool(UUID.fullmatch(value)))
    return value


def _url(value):
    _text(value, 2000)
    _require(not re.search(r"[\s\\\x00-\x1f\x7f]", value) and "#" not in value)
    _require(value.startswith("https://mp.weixin.qq.com/"))
    parsed = urlsplit(value)
    _require(parsed.scheme == "https" and parsed.netloc == "mp.weixin.qq.com" and not parsed.fragment)
    if re.fullmatch(r"/s/[A-Za-z0-9_-]+", parsed.path):
        _require("?" not in value, "rss_review_snapshot_url")
        return value
    _require(parsed.path == "/s" and bool(parsed.query), "rss_review_snapshot_url")
    try:
        pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True, errors="strict")
    except (ValueError, UnicodeError):
        raise ContractError("rss_review_snapshot_url") from None
    _require(len(pairs) == 3 and [k for k, _ in pairs] == ["__biz", "mid", "idx"], "rss_review_snapshot_url")
    _require(all(v and not re.search(r"[\s\\\x00-\x1f\x7f]", k + v) for k, v in pairs))
    _require(all(re.fullmatch(r"[0-9]+", v) for k, v in pairs if k in {"mid", "idx"}), "rss_review_snapshot_url")
    # Match the website's URLSearchParams serialization, including percent escapes.
    expected = "&".join(k + "=" + quote_plus(v, safe="*").replace("~", "%7E") for k, v in pairs)
    _require(parsed.query == expected, "rss_review_snapshot_url")
    return value


def _base(doc, *, source_name, source_run, section):
    sid = doc["signalId"]
    _require(isinstance(sid, str) and bool(re.fullmatch(r"wechat:article:[0-9a-f]{64}", sid)))
    return {
        "signalId": sid, "contentHash": _hash(doc["contentHash"]),
        "sourceRunId": _run(source_run), "sourceName": _text(source_name, 160),
        "title": _text(doc["title"], 500), "canonicalUrl": _url(doc["canonicalUrl"]),
        "publishedAt": _date(doc.get("publishedAt"), nullable=True), "section": section,
        "leadTypes": [], "reviewItemCount": 0, "topicCategory": None,
        "reviewStatus": "pending", "companyId": None,
        **{key: False for key in FALSE_FLAGS}, "excerpt": None,
    }


def _excerpt(body, article):
    _require(body.get("kind") == "rss_body_auxiliary_item" and body.get("status") == "auxiliary-only")
    _require(body.get("contentOrigin") == "rss-aggregator" and body.get("linkageScope") == "article-identity")
    _require(body.get("companyId") is None and all(body.get(key) is False for key in FALSE_FLAGS))
    _require(body.get("fullBodyRetained") is False and body.get("fullBodyReplayable") is False)
    _require(body["sourceRunId"] == article["sourceRunId"] and body["canonicalUrl"] == article["canonicalUrl"])
    value = _text(body["excerpt"], 240)
    digest = _hash(body["excerptSha256"])
    _require(hashlib.sha256(value.encode("utf-8")).hexdigest() == digest, "rss_review_snapshot_excerpt_digest")
    receipt = body["receiptId"]
    _require(isinstance(receipt, str) and bool(re.fullmatch(r"rss-body-receipt:[0-9a-f]{64}", receipt)))
    source = body["sourceId"]
    _require(isinstance(source, str) and bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", source)))
    return {"text": value, "sha256": digest, "observedAt": _date(body["bodyObservedAt"]),
            "receiptId": receipt, "sourceId": source, "sourceRunId": _run(body["sourceRunId"]),
            "fullBodyRetained": False, "fullBodyReplayable": False,
            **{key: False for key in FALSE_FLAGS}}


def build_snapshot(main, topics, bodies, *, generated_at=None):
    """Allowlist and join already validated store views; never export raw rows."""
    for view, key in ((main, "queueVersion"), (topics, "topicVersion"), (bodies, "bodyVersion")):
        _require(view.get("ok") is True and view.get("publish") is False)
        _require(type(view.get("total")) is int and view["total"] == len(view["items"]))
        _require(view[key] is None or bool(HASH.fullmatch(view[key])))
    articles = {}
    for row in main["items"]:
        doc, item, snap = row["snapshot"]["observation"], row["item"], row["snapshot"]
        if doc.get("platform") != "wechat" or "wechat-rss-subscriptions" not in doc.get("trackRefs", []):
            continue
        _require(row["active"] is True and snap.get("entityConfirmed") is False and snap.get("factVerified") is False)
        _require(doc.get("accessStatus") == "unverified" and item.get("subject", {}).get("companyId") is None)
        _require(item.get("status") in {"pending", "accepted", "rejected"} and item.get("leadType") in LEADS)
        _require(len(item["evidence"]) == 1)
        evidence = item["evidence"][0]
        _require(all(evidence.get(k) == doc.get(k) for k in ("signalId", "contentHash", "canonicalUrl", "publishedAt")))
        record = _base(doc, source_name=doc["author"]["displayName"], source_run=doc["runId"], section="company-review")
        record["reviewStatus"] = item["status"]
        key = doc["signalId"], doc["contentHash"]
        if key in articles:
            prior = articles[key]
            _require(all(prior[k] == v for k, v in record.items() if k not in {"leadTypes", "reviewItemCount"}), "rss_review_snapshot_conflict")
            record = prior
        else:
            articles[key] = record
        _require(item["leadType"] not in record["leadTypes"], "rss_review_snapshot_duplicate_lead")
        record["leadTypes"].append(item["leadType"])
        record["leadTypes"].sort()
        record["reviewItemCount"] += 1
    for topic in topics["items"]:
        _require(topic.get("kind") == "rss_topic_review_item" and topic.get("status") == "pending-attribution")
        _require(topic.get("companyId") is None and all(topic.get(k) is False for k in FALSE_FLAGS))
        _require(topic.get("category") in CATEGORIES)
        key = topic["signalId"], topic["contentHash"]
        # An overlapping or revised catalog needs explicit reconciliation.
        _require(key not in articles, "rss_review_snapshot_section_overlap")
        record = _base(topic, source_name=topic["sourceName"], source_run=topic["selectedSourceRunId"], section="topic-review")
        record["topicCategory"], record["reviewStatus"] = topic["category"], topic["status"]
        articles[key] = record
    _require(len(articles) <= MAX_ARTICLES, "rss_review_snapshot_limit")
    _require(len({a["signalId"] for a in articles.values()}) == len(articles), "rss_review_snapshot_signal_conflict")
    _require(len({a["canonicalUrl"] for a in articles.values()}) == len(articles), "rss_review_snapshot_url_conflict")
    for body in bodies["items"]:
        key = body["signalId"], body["contentHash"]
        _require(key in articles and articles[key]["excerpt"] is None, "rss_review_snapshot_orphan_excerpt")
        articles[key]["excerpt"] = _excerpt(body, articles[key])
    ordered = [articles[key] for key in sorted(articles)]
    payload = {"generatedAt": _date(generated_at or datetime.now(timezone.utc).isoformat()),
               "mode": "shadow", "readOnly": True, "publish": False,
               "versions": {"queueVersion": main["queueVersion"], "topicVersion": topics["topicVersion"], "bodyVersion": bodies["bodyVersion"]},
               "counts": {"mainQueueItems": main["total"],
                          "rssReviewItems": sum(a["reviewItemCount"] for a in ordered),
                          "rssReviewArticles": sum(a["section"] == "company-review" for a in ordered),
                          "topicArticles": sum(a["section"] == "topic-review" for a in ordered),
                          "rssArticles": len(ordered), "excerpts": sum(a["excerpt"] is not None for a in ordered)},
               "articles": ordered}
    result = {"schemaVersion": 1, "kind": "vciq_rss_review_snapshot", "payloadSha256": hashlib.sha256(canonical(payload)).hexdigest(), "payload": payload}
    _require(len(canonical(result)) + 1 <= MAX_BYTES, "rss_review_snapshot_limit")
    return result


def _pages(read, version):
    first, items, cursor = None, [], 0
    for _ in range(MAX_PAGE_ITEMS // 100 + 1):
        page = read(offset=cursor, limit=100)
        _require(page.get("ok") is True and type(page.get("total")) is int and 0 <= page["total"] <= MAX_PAGE_ITEMS)
        _require(isinstance(page.get("items"), list) and len(page["items"]) <= 100)
        if first is None:
            first = page
        _require(page[version] == first[version] and page["total"] == first["total"], "rss_review_snapshot_changed")
        items.extend(page["items"])
        nxt = page["nextOffset"]
        if nxt is None:
            _require(len(items) == first["total"])
            return {**first, "items": items, "offset": 0, "nextOffset": None}
        _require(type(nxt) is int and page["items"] and nxt == cursor + len(page["items"]))
        cursor = nxt
    raise ContractError("rss_review_snapshot_limit")


def _private_hashes(root, roots):
    result = {}
    for name in ("reviews.sqlite3", "topic-reviews.sqlite3", "rss-body-auxiliary.sqlite3", "signals.sqlite3", "runtime.json", "shadow.stop"):
        path = output_path(root, name, repo_roots=roots)
        if path.exists():
            with path.open("rb") as stream:
                result[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def export_snapshot(root, roots):
    before = _private_hashes(root, roots)
    with ReviewStore(root, repo_roots=roots, readonly=True) as main_store, \
            TopicReviewStore(root, repo_roots=roots, readonly=True) as topic_store, \
            BodyAuxiliaryStore(root, repo_roots=roots, readonly=True) as body_store:
        main = _pages(main_store.view, "queueVersion")
        topics = _pages(lambda **kw: topic_store.view(category="all", **kw), "topicVersion")
        bodies = _pages(body_store.view, "bodyVersion")
        result = build_snapshot(main, topics, bodies)
        for store, old, key in ((main_store, main, "queueVersion"), (topic_store, topics, "topicVersion"), (body_store, bodies, "bodyVersion")):
            current = store.view(offset=0, limit=1, **({"category": "all"} if key == "topicVersion" else {}))
            _require(current[key] == old[key] and current["total"] == old["total"], "rss_review_snapshot_changed")
    _require(before == _private_hashes(root, roots), "rss_review_snapshot_state_changed")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runtime-config", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        root, roots = settings(args.state_dir, args.runtime_config)
        value = export_snapshot(root, roots)
        sys.stdout.buffer.write(canonical(value) + b"\n")
        return 0
    except (ContractError, GuardError) as error:
        code = error.code
    except Exception:
        code = "rss_review_snapshot_unavailable"
    print(json.dumps({"ok": False, "error": code, "publish": False}), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
