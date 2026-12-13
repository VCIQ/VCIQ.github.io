"""Bounded RSS secondary excerpts, separate from every signal/review decision.

Only a fresh, complete feed response may produce an excerpt. The fixed private
index keeps receipts and frozen article-identity links, never HTML/full bodies.
An intent is deterministic for its sealed-run targets and is claimed before any
network call. Replaying an interrupted or failed intent never fetches it again.
Hashes record integrity and measurements, not publisher or factual authenticity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from uuid import NAMESPACE_URL, UUID, uuid5

from .batch import ROOT, decode, private_root, read_private
from .contracts import ContractError, assert_safe, canonical_bytes, content_hash, digest, validate
from .guard import GuardError, assert_unchanged, output_path, protected_snapshot
from .review import read_transaction
from .rss_topic_review import TopicReviewStore, _basis, _check_source, _runtime, _stop
from .shadow_state import run_lock
from .signal_store import SignalStore
from .wechat_rss_import import _instant, _link_projection, _sources

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import wechat_rss_candidate_audit as audit  # noqa: E402

VERSION = "wechat-rss-body-auxiliary-v1"
DB_NAME = "rss-body-auxiliary.sqlite3"
APPLICATION_ID = 1447252788
MIGRATION = Path(__file__).parent / "migrations/001_rss_body_auxiliary.sql"
TABLES = {"body_meta", "body_intents", "body_receipts"}
MAX_INTENTS = 100
MAX_FEEDS = 3
MAX_PER_FEED = 2
EXCERPT_CHARS = 240
TARGET_FIELDS = {"sourceId", "sourceRunId", "candidateId", "signalId", "contentHash", "canonicalUrl"}
BODY_STATUSES = {"available", "not-present-in-feed-window", "body-empty", "conflicting-feed-items",
                 "sensitive-excerpt-withheld", "feed-not-accepted"}
TERMS = ("人工智能", "大模型", "模型", "推理", "训练", "Agent", "企业", "科研", "论文",
         "NeurIPS", "开发", "工程", "性能", "评估", "Google Play", "Chrome", "Gemini", "Kimi", "MSRA", "微软")
FALSE_FIELDS = ("fullBodyRetained", "fullBodyReplayable", "originalVerified", "factVerified", "entityConfirmed", "publish")
ITEM_FIELDS = {"schemaVersion", "kind", "intentId", "receiptId", "sourceRunId", "sourceId", "sourceName",
               "signalId", "contentHash", "canonicalUrl", "contentOrigin", "linkageScope", "frozenSnapshotObservedAt",
               "bodyObservedAt", "observedTitle", "observedTitleTruncated", "observedPublishedAt", "revisionComparison", "oldBodyHashComparison",
               "excerpt", "excerptChars", "excerptSha256", "excerptTruncated", "bodyTextSha256", "bodyTextChars",
               "bodyFieldSha256", "bodyFieldChars", "bodyFieldHashScope", "bodyField", "topicLiteralHits", "responseSha256",
               "companyId", "status", "heuristic", *FALSE_FIELDS}
TRANSPORT_FIELDS = {"requests", "status", "httpStatus", "curlExitCode", "bytes", "decompressedBytesAccepted",
                    "decompressedByteLimit", "wireBytes", "timeoutSeconds", "timings", "timeoutPhase", "errorType"}
TRANSPORT_STATUSES = {"ok", "blocked-url", "timeout", "transport-error", "tls-verification-failed", "dns-error",
                      "connection-error", "response-too-large", "missing-http-metadata", "redirect-blocked", "rate-limited", "http-error"}
RECEIPT_FIELDS = {"schemaVersion", "kind", "version", "intentId", "receiptId", "bindingHash", "sourceId", "sourceName",
                  "feedUrl", "feedUrlSha256", "startedAt", "completedAt", "status", "transport", "responseSha256",
                  "responseBytesAccepted", "responseHashScope", "completeFeedAccepted", "inspectedItems", "fullBodyRetained",
                  "fullBodyReplayable", "originalRequests", "items", "outcomes"}


class BodyAuxiliaryError(ContractError):
    pass


def _error(code):
    raise BodyAuxiliaryError(code)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _hex(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False


def _now():
    return datetime.now(UTC).isoformat()


def _targets(values):
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_FEEDS * MAX_PER_FEED:
        _error("body_target_count")
    result = []
    for item in values:
        if not isinstance(item, dict) or set(item) != TARGET_FIELDS:
            _error("body_target_shape")
        assert_safe(item)
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", str(item["sourceId"]))
                or not _uuid(item["sourceRunId"]) or not _hex(item["contentHash"])
                or not isinstance(item["candidateId"], str) or not 1 <= len(item["candidateId"]) <= 128):
            _error("body_target_identity")
        link = _link_projection(item["canonicalUrl"])
        if link["canonicalUrl"] != item["canonicalUrl"] or item["signalId"] != "wechat:article:" + link["nativeId"]:
            _error("body_target_canonical")
        result.append(dict(item))
    counts = Counter(item["sourceId"] for item in result)
    if (len(counts) > MAX_FEEDS or any(n != MAX_PER_FEED for n in counts.values())
            or len({(i["sourceId"], i["signalId"]) for i in result}) != len(result)):
        _error("body_target_scope")
    return sorted(result, key=lambda x: tuple(x[k] for k in ("sourceId", "signalId", "contentHash", "sourceRunId", "candidateId", "canonicalUrl")))


def make_plan(targets):
    targets = _targets(targets)
    identity = digest({"version": VERSION, "targets": targets})
    return {"schemaVersion": 1, "kind": "rss_body_auxiliary_plan",
            "intentId": str(uuid5(NAMESPACE_URL, "vciq-rss-body:" + identity)), "targets": targets}


def _validate_plan(plan):
    if (not isinstance(plan, dict) or set(plan) != {"schemaVersion", "kind", "intentId", "targets"}
            or type(plan["schemaVersion"]) is not int or plan["schemaVersion"] != 1
            or plan["kind"] != "rss_body_auxiliary_plan"):
        _error("body_plan_shape")
    expected = make_plan(plan["targets"])
    if plan["intentId"] != expected["intentId"]:
        _error("body_plan_deterministic_identity")
    return expected


def _read_plan(root, relative, roots):
    return _validate_plan(decode(read_private(root, relative, roots, maximum=64 * 1024)))


def _resolve(plan, root, roots):
    """Derive source permissions and snapshots only from real sealed RSS inputs."""
    basis, raw_sources, candidates, manifests = {}, {}, {}, []
    for run_id in sorted({t["sourceRunId"] for t in plan["targets"]}):
        projection = decode(read_private(root, "rss-imports/" + run_id + "/projection.json", roots))
        found = _basis(root, roots, run_id, {"generatedFrom": {"rssInputSha256": projection["inputRef"]["sha256"]}})
        basis[run_id] = found
        original = decode(read_private(root, projection["inputRef"]["path"], roots))
        for source in _sources(original):
            raw_sources[(run_id, source["sourceId"])] = source
            for row in source.get("feed", {}).get("candidates", []):
                candidates[(run_id, source["sourceId"], row["id"])] = row
        manifests.append({"runId": run_id, "manifestHash": found["bundle"].fingerprint,
                          "inputSha256": found["inputSha256"], "projectionSha256": found["projectionSha256"]})
    with SignalStore(root, repo_roots=roots, readonly=True) as store, read_transaction(store.db):
        for found in basis.values():
            _check_source(store, found)
    sources, bindings = {}, []
    for target in plan["targets"]:
        run_id, source_id = target["sourceRunId"], target["sourceId"]
        doc = basis[run_id]["provenance"].get((source_id, target["candidateId"]))
        if not doc or any(target[k] != doc[k] for k in ("signalId", "contentHash", "canonicalUrl")):
            _error("body_target_not_in_sealed_run")
        raw_source = raw_sources[(run_id, source_id)]
        name = doc["author"]["displayName"]
        if not name or not audit.approved_feed(raw_source["feedUrl"]):
            _error("body_source_permission")
        aliases = sorted({name, raw_source.get("feed", {}).get("feedTitle") or name})
        spec = {"id": source_id, "name": name, "url": raw_source["feedUrl"], "enabled": False,
                "expectedTitleAliases": aliases}
        if source_id in sources and sources[source_id] != spec:
            _error("body_source_conflict")
        sources[source_id] = spec
        old_hash = candidates[(run_id, source_id, target["candidateId"])].get("contentSha256")
        if old_hash is not None and not _hex(old_hash):
            _error("body_previous_hash")
        bindings.append({**target, "linkedObservation": doc, "previousBodyFieldSha256": old_hash})
    return {"targets": bindings, "sources": [sources[key] for key in sorted(sources)], "sourceBatches": manifests}


def _prepare(plan, root, roots):
    resolved = _resolve(plan, root, roots)
    items, offset, version = [], 0, None
    with TopicReviewStore(root, repo_roots=roots, readonly=True) as topic:
        while True:
            page = topic.view(category="recent-topic", offset=offset, limit=100)
            if version is not None and version != page["topicVersion"]:
                _error("body_topic_changed")
            version = page["topicVersion"]
            items.extend(page["items"])
            if page["nextOffset"] is None:
                break
            offset = page["nextOffset"]
    expected = []
    for source_id in sorted({t["sourceId"] for t in plan["targets"]}):
        selected = [i for i in items if i["sourceId"] == source_id]
        selected.sort(key=lambda i: (-_instant(i["publishedAt"]).timestamp(), i["signalId"], i["contentHash"]))
        if len(selected) < MAX_PER_FEED:
            _error("body_topic_source_short")
        for item in selected[:MAX_PER_FEED]:
            expected.append({k: item[k] for k in ("sourceId", "signalId", "contentHash", "canonicalUrl")} |
                            {"sourceRunId": item["selectedSourceRunId"], "candidateId": item["rssCandidateId"]})
    if _targets(expected) != plan["targets"]:
        _error("body_not_latest_two_recent_topics")
    return {"schemaVersion": 1, "kind": "rss_body_auxiliary_binding", "version": VERSION,
            "plan": plan, "planHash": digest(plan), "topicVersionAtBinding": version, **resolved}


def _validate_binding(value):
    fields = {"schemaVersion", "kind", "version", "plan", "planHash", "topicVersionAtBinding", "targets", "sources", "sourceBatches"}
    if (not isinstance(value, dict) or set(value) != fields or value["schemaVersion"] != 1
            or value["kind"] != "rss_body_auxiliary_binding" or value["version"] != VERSION):
        _error("body_binding_shape")
    plan = _validate_plan(value["plan"])
    if digest(plan) != value["planHash"] or not _hex(value["topicVersionAtBinding"]):
        _error("body_binding_identity")
    if len(value["targets"]) != len(plan["targets"]):
        _error("body_binding_targets")
    sources = {s["id"]: s for s in value["sources"]}
    if len(sources) != len(value["sources"]) or set(sources) != {t["sourceId"] for t in plan["targets"]}:
        _error("body_binding_sources")
    for source in sources.values():
        if (set(source) != {"id", "name", "url", "enabled", "expectedTitleAliases"}
                or source["enabled"] is not False or not audit.approved_feed(source["url"])
                or not isinstance(source["name"], str) or not source["name"]
                or not isinstance(source["expectedTitleAliases"], list)
                or not 1 <= len(source["expectedTitleAliases"]) <= 2):
            _error("body_binding_source_shape")
    for target, frozen in zip(plan["targets"], value["targets"]):
        if set(frozen) != TARGET_FIELDS | {"linkedObservation", "previousBodyFieldSha256"} or {k: frozen[k] for k in TARGET_FIELDS} != target:
            _error("body_binding_target")
        doc = validate(frozen["linkedObservation"], expected_kind="signal_observation")
        if (any(doc[k] != target[k] for k in ("signalId", "contentHash", "canonicalUrl"))
                or doc["runId"] != target["sourceRunId"] or content_hash(doc) != target["contentHash"]
                or doc["author"]["displayName"] != sources[target["sourceId"]]["name"]
                or frozen["previousBodyFieldSha256"] is not None and not _hex(frozen["previousBodyFieldSha256"])):
            _error("body_binding_observation")
    if ({b["runId"] for b in value["sourceBatches"]} != {t["sourceRunId"] for t in plan["targets"]}
            or any(set(b) != {"runId", "manifestHash", "inputSha256", "projectionSha256"}
                   or any(not _hex(b[k]) for k in ("manifestHash", "inputSha256", "projectionSha256")) for b in value["sourceBatches"])):
        _error("body_binding_batches")
    assert_safe(value)
    return value


def _verify_resolved(binding, root, roots):
    resolved = _resolve(binding["plan"], root, roots)
    if any(resolved[k] != binding[k] for k in ("targets", "sources", "sourceBatches")):
        _error("body_binding_source_changed")


class PlainText(HTMLParser):
    """One bounded excerpt plus hashes/counts; never retains the full text."""
    SUPPRESSED = {"script", "style", "template", "iframe", "object", "embed", "svg", "math", "noscript", "form", "head"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.hash = hashlib.sha256()
        self.chars = 0
        self.excerpt = ""
        self.hits = set()
        self.tail = ""

    def handle_starttag(self, tag, attrs):
        if tag in self.SUPPRESSED and tag not in self.VOID:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if tag in self.hidden:
            del self.hidden[len(self.hidden) - 1 - self.hidden[::-1].index(tag):]

    def handle_startendtag(self, tag, attrs):
        pass

    def accept(self, data):
        safe = "".join(" " if unicodedata.category(c) in {"Cc", "Cf"} else c for c in data)
        value = " ".join(safe.split())
        if not value:
            return
        piece = (" " if self.chars else "") + value
        self.hash.update(piece.encode("utf-8"))
        self.chars += len(piece)
        if len(self.excerpt) < EXCERPT_CHARS:
            self.excerpt += piece[:EXCERPT_CHARS - len(self.excerpt)]
        search = (self.tail + piece).casefold()
        for term in TERMS:
            if term.casefold() in search:
                self.hits.add(term)
        self.tail = search[-64:]

    def handle_data(self, data):
        if not self.hidden:
            self.accept(data)


def _body(item):
    selected = None
    for name in ("encoded", "content", "description", "summary"):
        for child in item:
            if audit.local_name(child.tag) == name and "".join(child.itertext()).strip():
                selected = child
                break
        if selected is not None:
            break
    parser = PlainText()
    if selected is None:
        return None
    field = audit.local_name(selected.tag)
    nested = len(selected) > 0
    raw = ET.tostring(selected, encoding="unicode") if nested else "".join(selected.itertext()).strip()
    if nested:
        def walk(node, hidden=False):
            hidden = hidden or audit.local_name(node.tag) in PlainText.SUPPRESSED
            if not hidden and node.text:
                parser.accept(node.text)
            for child in node:
                walk(child, hidden)
                if not hidden and child.tail:
                    parser.accept(child.tail)
        walk(selected)
    elif audit.local_name(item.tag) == "entry" and selected.attrib.get("type", "text") == "text":
        parser.accept(raw)
    else:
        parser.feed(raw)
        parser.close()
    return {"excerpt": parser.excerpt, "excerptChars": len(parser.excerpt), "excerptSha256": _sha(parser.excerpt.encode()),
            "excerptTruncated": parser.chars > len(parser.excerpt), "bodyTextSha256": parser.hash.hexdigest(),
            "bodyTextChars": parser.chars, "bodyFieldSha256": _sha(raw.encode()), "bodyFieldChars": len(raw),
            "bodyFieldHashScope": "serialized-body-element-utf8" if nested else "decoded-field-text-utf8",
            "bodyField": "content" if field in {"encoded", "content"} else "description",
            "topicLiteralHits": [term for term in TERMS if term in parser.hits][:16]}


class BodyCollector:
    def __init__(self, targets):
        self.targets = {t["canonicalUrl"]: t for t in targets}
        self.found, self.conflicts = {}, set()

    def __call__(self, item):
        link = audit.child_text(item, "link")
        if not link:
            for child in item:
                if audit.local_name(child.tag) == "link" and child.attrib.get("rel", "alternate") == "alternate":
                    link = child.attrib.get("href", "").strip()
                    if link:
                        break
        try:
            canonical = _link_projection(link)["canonicalUrl"]
        except ContractError:
            return
        if canonical not in self.targets:
            return
        title = audit.child_text(item, "title")
        published = audit.parse_date(audit.child_text(item, "pubdate", "published", "date", "updated"))
        body = _body(item)
        record = {"title": title[:220], "titleSha256": _sha(title.encode()), "titleTruncated": len(title) > 220,
                  "publishedAt": published.isoformat() if published else None, "body": body}
        if canonical in self.found and self.found[canonical] != record:
            self.conflicts.add(canonical)
        else:
            self.found.setdefault(canonical, record)


def _receipt_id(intent_id, source_id):
    return "rss-body-receipt:" + digest({"intentId": intent_id, "sourceId": source_id})


def _source_identity(plan, source_id):
    # Regrouping the same source targets into a different multi-feed intent
    # cannot spend another network request on that already reserved source.
    return digest({"version": VERSION, "targets": [t for t in plan["targets"] if t["sourceId"] == source_id]})


def fetch_body_receipt(binding, spec, started_at, *, transport=None, clock=_now):
    """Only this function fetches. Its body collector is provisional until close."""
    intent_id = binding["plan"]["intentId"]
    targets = [t for t in binding["targets"] if t["sourceId"] == spec["id"]]
    collector = BodyCollector(targets)
    parser = audit.StreamingFeedParser(spec, _instant(started_at), item_consumer=collector)
    response = hashlib.sha256()
    accepted = 0
    failure = None

    def consume(chunk):
        nonlocal accepted, failure
        response.update(chunk)
        accepted += len(chunk)
        if failure is None:
            try:
                parser.feed(chunk)
            except (ET.ParseError, ValueError):
                failure = "xml-parse-error"

    details = (transport or audit._stream_curl)(spec["url"], consume, timeout_seconds=audit.TOTAL_TIMEOUT_SECONDS)
    feed = None
    if details.get("status") == "ok" and failure is None:
        try:
            feed = parser.close()
        except (ET.ParseError, ValueError):
            failure = "xml-parse-error"
    completed = clock()
    status = details.get("status", "transport-error")
    if status == "ok":
        status = failure or ("ok" if feed["identityStatus"] == "name-matched" else "feed-name-review")
    receipt_id = _receipt_id(intent_id, spec["id"])
    items, outcomes = [], []
    for target in targets:
        canonical = target["canonicalUrl"]
        record = collector.found.get(canonical)
        outcome = "feed-not-accepted" if status != "ok" else "conflicting-feed-items" if canonical in collector.conflicts else "not-present-in-feed-window" if record is None else "body-empty" if not record["body"] or not record["body"]["bodyTextChars"] else "available"
        if outcome == "available":
            try:
                assert_safe(record["body"]["excerpt"])
                assert_safe(record["title"])
            except ContractError:
                outcome = "sensitive-excerpt-withheld"
        outcomes.append({"signalId": target["signalId"], "contentHash": target["contentHash"], "status": outcome})
        if outcome != "available":
            continue
        old, body = target["linkedObservation"], record["body"]
        old_hash = target["previousBodyFieldSha256"]
        comparison = "unknown" if old_hash is None or body["bodyFieldHashScope"] != "decoded-field-text-utf8" else "unchanged-body-field" if old_hash == body["bodyFieldSha256"] else "different-body-field"
        same_metadata = (not record["titleTruncated"] and record["title"] == old["title"]
                         and record["publishedAt"] is not None and record["publishedAt"] == old["publishedAt"]
                         and comparison != "different-body-field")
        items.append({"schemaVersion": 1, "kind": "rss_body_auxiliary_item", "intentId": intent_id, "receiptId": receipt_id,
                      "sourceRunId": target["sourceRunId"], "sourceId": spec["id"], "sourceName": spec["name"],
                      **{k: target[k] for k in ("signalId", "contentHash", "canonicalUrl")},
                      "contentOrigin": "rss-aggregator", "linkageScope": "article-identity",
                      "frozenSnapshotObservedAt": old["observedAt"], "bodyObservedAt": completed,
                      "observedTitle": record["title"], "observedTitleTruncated": record["titleTruncated"],
                      "observedPublishedAt": record["publishedAt"],
                      "revisionComparison": "fixed-snapshot-metadata-match" if same_metadata else "new-rss-revision",
                      "oldBodyHashComparison": comparison, **body, "responseSha256": response.hexdigest(),
                      "companyId": None, "status": "auxiliary-only", "heuristic": True,
                      **{k: False for k in FALSE_FIELDS}})
    kept_transport = {key: details[key] for key in TRANSPORT_FIELDS if key in details}
    return {"schemaVersion": 1, "kind": "rss_body_auxiliary_receipt", "version": VERSION,
            "intentId": intent_id, "receiptId": receipt_id, "bindingHash": digest(binding), "sourceId": spec["id"],
            "sourceName": spec["name"], "feedUrl": spec["url"], "feedUrlSha256": _sha(spec["url"].encode()),
            "startedAt": started_at, "completedAt": completed, "status": status, "transport": kept_transport,
            "responseSha256": response.hexdigest(), "responseBytesAccepted": accepted,
            "responseHashScope": "complete-decompressed-response" if details.get("status") == "ok" else "accepted-response-prefix",
            "completeFeedAccepted": status == "ok", "inspectedItems": feed["inspectedItems"] if feed else 0,
            "fullBodyRetained": False, "fullBodyReplayable": False, "originalRequests": 0,
            "items": items, "outcomes": outcomes}


def _validate_item(item, target, receipt, spec):
    if (not isinstance(item, dict) or set(item) != ITEM_FIELDS or item["schemaVersion"] != 1
            or item["kind"] != "rss_body_auxiliary_item" or item["contentOrigin"] != "rss-aggregator"
            or item["linkageScope"] != "article-identity" or item["companyId"] is not None
            or item["status"] != "auxiliary-only" or item["heuristic"] is not True
            or any(item[k] is not False for k in FALSE_FIELDS)
            or any(item[k] != target[k] for k in ("signalId", "contentHash", "canonicalUrl", "sourceRunId", "sourceId"))
            or item["sourceName"] != spec["name"] or item["frozenSnapshotObservedAt"] != target["linkedObservation"]["observedAt"]
            or any(item[k] != receipt[k] for k in ("intentId", "receiptId", "responseSha256"))
            or item["bodyObservedAt"] != receipt["completedAt"]):
        _error("body_item_identity")
    if (not isinstance(item["excerpt"], str) or not 1 <= len(item["excerpt"]) <= EXCERPT_CHARS
            or item["excerptChars"] != len(item["excerpt"]) or item["excerptSha256"] != _sha(item["excerpt"].encode())
            or type(item["bodyTextChars"]) is not int or not item["excerptChars"] <= item["bodyTextChars"] <= audit.MAX_BYTES
            or item["excerptTruncated"] is not (item["bodyTextChars"] > item["excerptChars"])
            or type(item["bodyFieldChars"]) is not int or not 1 <= item["bodyFieldChars"] <= audit.MAX_BYTES
            or any(not _hex(item[k]) for k in ("excerptSha256", "bodyTextSha256", "bodyFieldSha256", "responseSha256"))
            or not item["excerptTruncated"] and item["bodyTextSha256"] != item["excerptSha256"]
            or item["bodyFieldHashScope"] not in {"decoded-field-text-utf8", "serialized-body-element-utf8"}
            or item["bodyField"] not in {"content", "description"}
            or item["revisionComparison"] not in {"fixed-snapshot-metadata-match", "new-rss-revision"}
            or item["oldBodyHashComparison"] not in {"unknown", "unchanged-body-field", "different-body-field"}
            or not isinstance(item["topicLiteralHits"], list) or len(item["topicLiteralHits"]) > 16
            or any(term not in TERMS for term in item["topicLiteralHits"])):
        _error("body_item_content")
    if (not isinstance(item["observedTitle"], str) or len(item["observedTitle"]) > 220
            or type(item["observedTitleTruncated"]) is not bool):
        _error("body_item_observed_title")
    if item["observedPublishedAt"] is not None:
        _instant(item["observedPublishedAt"])
    old_hash = target["previousBodyFieldSha256"]
    comparison = "unknown" if old_hash is None or item["bodyFieldHashScope"] != "decoded-field-text-utf8" else "unchanged-body-field" if old_hash == item["bodyFieldSha256"] else "different-body-field"
    old = target["linkedObservation"]
    matched = (not item["observedTitleTruncated"] and item["observedTitle"] == old["title"]
               and item["observedPublishedAt"] is not None and item["observedPublishedAt"] == old["publishedAt"]
               and comparison != "different-body-field")
    if item["oldBodyHashComparison"] != comparison or item["revisionComparison"] != ("fixed-snapshot-metadata-match" if matched else "new-rss-revision"):
        _error("body_item_revision_comparison")
    assert_safe(item)


def _validate_receipt(receipt, binding, spec):
    if (not isinstance(receipt, dict) or set(receipt) != RECEIPT_FIELDS or receipt.get("schemaVersion") != 1
            or receipt.get("kind") != "rss_body_auxiliary_receipt" or receipt.get("version") != VERSION
            or receipt.get("intentId") != binding["plan"]["intentId"]
            or receipt.get("receiptId") != _receipt_id(binding["plan"]["intentId"], spec["id"])
            or receipt.get("bindingHash") != digest(binding) or receipt.get("sourceId") != spec["id"]
            or receipt.get("sourceName") != spec["name"] or receipt.get("feedUrl") != spec["url"]
            or receipt.get("feedUrlSha256") != _sha(spec["url"].encode())
            or receipt.get("fullBodyRetained") is not False or receipt.get("fullBodyReplayable") is not False
            or receipt.get("originalRequests") != 0 or not _hex(receipt.get("responseSha256"))
            or _instant(receipt["completedAt"]) < _instant(receipt["startedAt"])
            or receipt.get("completeFeedAccepted") is not (receipt.get("status") == "ok")):
        _error("body_receipt_identity")
    transport = receipt["transport"]
    if (not isinstance(transport, dict) or not set(transport) <= TRANSPORT_FIELDS
            or transport.get("status") not in TRANSPORT_STATUSES
            or type(transport.get("requests")) is not int or transport["requests"] not in {0, 1}
            or type(receipt["responseBytesAccepted"]) is not int or not 0 <= receipt["responseBytesAccepted"] <= audit.MAX_BYTES
            or type(transport.get("bytes")) is not int or not receipt["responseBytesAccepted"] <= transport["bytes"] <= audit.MAX_BYTES + 1
            or receipt["responseBytesAccepted"] != transport.get("decompressedBytesAccepted")
            or type(receipt["inspectedItems"]) is not int or not 0 <= receipt["inspectedItems"] <= audit.MAX_ITEMS
            or receipt["responseHashScope"] != ("complete-decompressed-response" if transport["status"] == "ok" else "accepted-response-prefix")
            or transport["status"] == "ok" and (transport.get("httpStatus") != 200 or transport["requests"] != 1
                or transport.get("curlExitCode") != 0 or transport["bytes"] != receipt["responseBytesAccepted"]
                or receipt["status"] not in {"ok", "xml-parse-error", "feed-name-review"})
            or transport["status"] != "ok" and receipt["status"] != transport["status"]):
        _error("body_receipt_transport_consistency")
    targets = {t["signalId"]: t for t in binding["targets"] if t["sourceId"] == spec["id"]}
    if any(_instant(receipt["startedAt"]) < _instant(t["linkedObservation"]["observedAt"]) for t in targets.values()):
        _error("body_backdated_receipt")
    outcomes = receipt.get("outcomes")
    if (not isinstance(outcomes, list) or len(outcomes) != len(targets)
            or {o.get("signalId") for o in outcomes} != set(targets)):
        _error("body_receipt_outcomes")
    for outcome in outcomes:
        if (set(outcome) != {"signalId", "contentHash", "status"} or outcome["status"] not in BODY_STATUSES
                or outcome["contentHash"] != targets[outcome["signalId"]]["contentHash"]):
            _error("body_receipt_outcome")
    items = receipt.get("items")
    expected = {o["signalId"] for o in outcomes if o["status"] == "available"}
    if (not isinstance(items, list) or len(items) != len(expected) or {i["signalId"] for i in items} != expected
            or items and receipt["status"] != "ok"):
        _error("body_receipt_partial_items")
    for item in items:
        _validate_item(item, targets[item["signalId"]], receipt, spec)
    assert_safe(receipt)
    return receipt


def _db_path(root, roots):
    for suffix in ("", "-journal", "-wal", "-shm"):
        path = output_path(root, DB_NAME + suffix, repo_roots=roots)
        if path.exists() and (not path.is_file() or path.stat().st_nlink != 1 or os.name == "posix" and path.stat().st_mode & 0o077):
            raise GuardError("body_private_permissions")
    return output_path(root, DB_NAME, repo_roots=roots)


class BodyAuxiliaryStore:
    def __init__(self, root, *, repo_roots=(ROOT,), readonly=True):
        self.roots = tuple(repo_roots)
        self.root = private_root(root, self.roots)
        self.readonly, self.db = readonly, None
        path = _db_path(self.root, self.roots)
        if not path.exists() and readonly:
            return
        if not path.exists():
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600))
        _db_path(self.root, self.roots)
        try:
            self.db = sqlite3.connect("file:" + quote(str(path), safe="/") + ("?mode=ro" if readonly else "?mode=rw"), uri=True, timeout=5, isolation_level=None)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA trusted_schema=OFF")
            self.db.execute("PRAGMA foreign_keys=ON")
            migration = MIGRATION.read_text(encoding="utf-8")
            checksum = _sha(migration.encode())
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            app = self.db.execute("PRAGMA application_id").fetchone()[0]
            tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not readonly and version == app == 0 and not tables:
                self.db.execute("PRAGMA journal_mode=DELETE")
                self.db.execute("PRAGMA synchronous=FULL")
                self.db.executescript("BEGIN IMMEDIATE;\n" + migration + "\nINSERT INTO body_meta VALUES(1,'" + checksum + "');\nPRAGMA application_id=" + str(APPLICATION_ID) + ";\nPRAGMA user_version=1;\nCOMMIT;")
            elif version != 1 or app != APPLICATION_ID or tables != TABLES:
                _error("body_store_schema")
            if self.db.execute("SELECT migration_hash FROM body_meta WHERE singleton=1").fetchone()[0] != checksum:
                _error("body_store_migration")
            if readonly:
                self.db.execute("PRAGMA query_only=ON")
            else:
                self.db.execute("PRAGMA journal_mode=DELETE")
                self.db.execute("PRAGMA synchronous=FULL")
        except BaseException:
            if self.db is not None:
                self.db.close()
            raise

    def close(self):
        if self.db is not None:
            self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @contextmanager
    def transaction(self):
        if self.readonly or self.db is None:
            _error("body_store_readonly")
        _db_path(self.root, self.roots)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def _catalog(self):
        if self.db is None:
            return {}, [], None
        with read_transaction(self.db):
            intents = self.db.execute("SELECT * FROM body_intents ORDER BY intent_id").fetchall()
            rows = self.db.execute("SELECT * FROM body_receipts ORDER BY commit_order,receipt_id").fetchall()
            if len(intents) > MAX_INTENTS or len(rows) > MAX_INTENTS * MAX_FEEDS:
                _error("body_catalog_limit")
            bindings, states = {}, {}
            for row in intents:
                binding = _validate_binding(decode(row["binding_json"].encode()))
                if (binding["plan"]["intentId"] != row["intent_id"] or binding["planHash"] != row["plan_hash"]
                        or digest(binding) != row["binding_hash"] or row["state"] not in {"reserved", "complete"}):
                    _error("body_intent_integrity")
                _instant(row["created_at"])
                bindings[row["intent_id"]] = binding
                states[row["intent_id"]] = row["state"]
            checked, membership = [], {}
            for row in rows:
                binding = bindings.get(row["intent_id"])
                if binding is None:
                    _error("body_receipt_without_intent")
                specs = {s["id"]: s for s in binding["sources"]}
                if (row["source_id"] not in specs or row["receipt_id"] != _receipt_id(row["intent_id"], row["source_id"])
                        or row["source_identity"] != _source_identity(binding["plan"], row["source_id"])):
                    _error("body_receipt_index_identity")
                membership.setdefault(row["intent_id"], []).append(row)
                if row["state"] == "complete":
                    receipt = _validate_receipt(decode(row["receipt_json"].encode()), binding, specs[row["source_id"]])
                    if (digest(receipt) != row["receipt_hash"] or receipt["startedAt"] != row["started_at"]
                            or receipt["completedAt"] != row["completed_at"] or type(row["commit_order"]) is not int or row["commit_order"] < 1):
                        _error("body_receipt_integrity")
                    checked.append((row["commit_order"], receipt))
                elif row["state"] in {"reserved", "attempted"}:
                    if any(row[k] is not None for k in ("completed_at", "receipt_json", "receipt_hash", "commit_order")):
                        _error("body_uncommitted_receipt")
                    if row["state"] == "reserved" and row["started_at"] is not None:
                        _error("body_reserved_receipt_started")
                    if row["state"] == "attempted":
                        _instant(row["started_at"])
                else:
                    _error("body_receipt_state")
            for intent_id, binding in bindings.items():
                members = membership.get(intent_id, [])
                if ({r["source_id"] for r in members} != {s["id"] for s in binding["sources"]}
                        or len(members) != len(binding["sources"])
                        or states[intent_id] == "complete" and any(r["state"] != "complete" for r in members)):
                    _error("body_intent_inventory")
            signatures = [[order, r["receiptId"], digest(r)] for order, r in checked]
            version = digest({"version": VERSION, "receipts": signatures})
            return bindings, checked, version

    def find_intent(self, intent_id):
        bindings, receipts, _ = self._catalog()
        binding = bindings.get(intent_id)
        if binding is None:
            return None
        selected = [r for _, r in receipts if r["intentId"] == intent_id]
        return {"binding": binding, "receipts": selected, "complete": len(selected) == len(binding["sources"])}

    def reserve(self, binding, created_at):
        _validate_binding(binding)
        with self.transaction():
            if self.db.execute("SELECT 1 FROM body_intents WHERE intent_id=?", (binding["plan"]["intentId"],)).fetchone():
                _error("body_intent_already_reserved")
            if self.db.execute("SELECT COUNT(*) FROM body_intents").fetchone()[0] >= MAX_INTENTS:
                _error("body_catalog_limit")
            self.reject_source_conflicts(binding["plan"])
            self.db.execute("INSERT INTO body_intents VALUES(?,?,?,?,?,?)", (binding["plan"]["intentId"], binding["planHash"], canonical_bytes(binding).decode(), digest(binding), "reserved", created_at))
            for source in binding["sources"]:
                self.db.execute("INSERT INTO body_receipts VALUES(?,?,?,?,'reserved',NULL,NULL,NULL,NULL,NULL)", (_receipt_id(binding["plan"]["intentId"], source["id"]), binding["plan"]["intentId"], source["id"], _source_identity(binding["plan"], source["id"])))

    def reject_source_conflicts(self, plan):
        if self.db is None:
            return
        for source_id in {t["sourceId"] for t in plan["targets"]}:
            if self.db.execute("SELECT 1 FROM body_receipts WHERE source_identity=?", (_source_identity(plan, source_id),)).fetchone():
                _error("body_source_targets_already_reserved")

    def claim(self, receipt_id, started_at):
        with self.transaction():
            changed = self.db.execute("UPDATE body_receipts SET state='attempted',started_at=? WHERE receipt_id=? AND state='reserved'", (started_at, receipt_id)).rowcount
            if changed != 1:
                _error("body_network_attempt_already_claimed")

    def seal(self, binding, spec, receipt):
        _validate_receipt(receipt, binding, spec)
        with self.transaction():
            row = self.db.execute("SELECT * FROM body_receipts WHERE receipt_id=?", (receipt["receiptId"],)).fetchone()
            if row is None or row["state"] != "attempted" or row["started_at"] != receipt["startedAt"]:
                _error("body_receipt_not_claimed")
            order = self.db.execute("SELECT COALESCE(MAX(commit_order),0)+1 FROM body_receipts").fetchone()[0]
            self.db.execute("UPDATE body_receipts SET state='complete',completed_at=?,receipt_json=?,receipt_hash=?,commit_order=? WHERE receipt_id=?", (receipt["completedAt"], canonical_bytes(receipt).decode(), digest(receipt), order, receipt["receiptId"]))
            remaining = self.db.execute("SELECT COUNT(*) FROM body_receipts WHERE intent_id=? AND state!='complete'", (receipt["intentId"],)).fetchone()[0]
            if not remaining:
                self.db.execute("UPDATE body_intents SET state='complete' WHERE intent_id=?", (receipt["intentId"],))

    def view(self, *, offset=0, limit=50, signal_ids=None):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            _error("body_page_bounds")
        if signal_ids is not None and (not isinstance(signal_ids, list) or len(signal_ids) > 100 or any(not isinstance(s, str) for s in signal_ids)):
            _error("body_signal_filter")
        _, receipts, version = self._catalog()
        chosen = {}
        for order, receipt in sorted(receipts, reverse=True, key=lambda row: row[0]):
            for item in receipt["items"]:
                chosen.setdefault((item["signalId"], item["contentHash"]), item)
        filtered = [chosen[key] for key in sorted(chosen) if signal_ids is None or key[0] in signal_ids]
        total = len(filtered)
        return {"ok": True, "kind": "rss_body_auxiliary_view", "readOnly": True, "publish": False,
                "bodyVersion": version, "receiptCount": len(receipts), "total": total, "offset": offset,
                "nextOffset": offset + limit if offset + limit < total else None, "items": filtered[offset:offset + limit]}

    def lookup(self, pairs):
        if not isinstance(pairs, list) or len(pairs) > 100 or any(not isinstance(p, dict) or set(p) != {"signalId", "contentHash"}
                or not isinstance(p["signalId"], str) or not _hex(p["contentHash"]) for p in pairs):
            _error("body_lookup_bounds")
        wanted = {(p["signalId"], p["contentHash"]) for p in pairs}
        # The full catalog is checked before selecting/deduplicating any item.
        _, receipts, version = self._catalog()
        chosen = {}
        for _, receipt in sorted(receipts, reverse=True, key=lambda row: row[0]):
            for item in receipt["items"]:
                key = (item["signalId"], item["contentHash"])
                if key in wanted:
                    chosen.setdefault(key, item)
        return {"ok": True, "kind": "rss_body_auxiliary_lookup", "bodyVersion": version,
                "readOnly": True, "publish": False, "items": [chosen[k] for k in sorted(chosen)]}


def _invariants(root, roots, runtime):
    _runtime(root, runtime, roots)
    _stop(root, roots)
    return {name: _sha(read_private(root, name, roots)) for name in (runtime, "shadow.stop", "signals.sqlite3", "reviews.sqlite3", "topic-reviews.sqlite3")}


def _summary(binding, receipts, *, mode, requests, version=None):
    outcomes = Counter(o["status"] for r in receipts for o in r["outcomes"])
    return {"ok": True, "kind": "rss_body_auxiliary_result", "mode": mode, "version": VERSION,
            "intentId": binding["plan"]["intentId"], "planHash": binding["planHash"],
            "targetCount": len(binding["targets"]), "sourceCount": len(binding["sources"]),
            "receiptCount": len(receipts), "complete": len(receipts) == len(binding["sources"]),
            "availableItems": outcomes["available"], "outcomeCounts": dict(outcomes), "bodyVersion": version,
            "networkRequests": requests, "originalRequests": 0, "signalWrites": 0, "reviewWrites": 0, "topicWrites": 0,
            "publish": False, "originalVerified": False, "factVerified": False, "fullBodyRetained": False,
            "fullBodyReplayable": False, "automaticRetryAllowed": False, "stopPreserved": True}


def run_auxiliary(state_dir, plan_relative, *, runtime_config, apply=False, live=False, replay=False,
                  repo_roots=(ROOT,), transport=None, clock=_now):
    if replay and (apply or live) or apply != live:
        _error("body_explicit_live_apply_required")
    roots = tuple(repo_roots)
    root = private_root(state_dir, roots)
    plan = _read_plan(root, plan_relative, roots)
    before = _invariants(root, roots, runtime_config)
    protected = protected_snapshot(roots[0])
    with BodyAuxiliaryStore(root, repo_roots=roots, readonly=True) as store:
        existing = store.find_intent(plan["intentId"])
        if existing is not None:
            if existing["binding"]["plan"] != plan:
                _error("body_existing_plan_conflict")
            _verify_resolved(existing["binding"], root, roots)
            return _summary(existing["binding"], existing["receipts"], mode="replay" if replay or apply else "preview-existing", requests=0, version=store.view()["bodyVersion"])
        store.reject_source_conflicts(plan)
    if replay:
        _error("body_replay_missing")
    binding = _prepare(plan, root, roots)
    if not apply:
        return {**_summary(binding, [], mode="preview", requests=0), "writesPerformed": False,
                "targets": plan["targets"], "maximumNetworkRequests": len(binding["sources"])}
    with run_lock(root, roots):
        if _invariants(root, roots, runtime_config) != before:
            _error("body_state_changed_before_apply")
        if _read_plan(root, plan_relative, roots) != plan:
            _error("body_plan_changed")
        # Selection and actual sealed source snapshots are rechecked under lock.
        if _prepare(plan, root, roots) != binding:
            _error("body_binding_changed")
        with BodyAuxiliaryStore(root, repo_roots=roots, readonly=False) as store:
            store.reserve(binding, clock())
            requests = 0
            for spec in binding["sources"]:
                if _invariants(root, roots, runtime_config) != before:
                    _error("body_existing_state_changed")
                if _read_plan(root, plan_relative, roots) != plan:
                    _error("body_plan_changed")
                assert_unchanged(protected, repo_root=roots[0])
                started = clock()
                store.claim(_receipt_id(plan["intentId"], spec["id"]), started)
                receipt = fetch_body_receipt(binding, spec, started, transport=transport, clock=clock)
                requests += receipt["transport"].get("requests", 0)
                if _invariants(root, roots, runtime_config) != before:
                    _error("body_existing_state_changed")
                if _read_plan(root, plan_relative, roots) != plan:
                    _error("body_plan_changed")
                _verify_resolved(binding, root, roots)
                assert_unchanged(protected, repo_root=roots[0])
                store.seal(binding, spec, receipt)
            result = store.find_intent(plan["intentId"])
            if _invariants(root, roots, runtime_config) != before:
                _error("body_existing_state_changed")
            return {**_summary(binding, result["receipts"], mode="live-apply", requests=requests, version=store.view()["bodyVersion"]),
                    "writesPerformed": True, "privateIndexOnly": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runtime-config", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--live", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true")
    group.add_argument("--replay", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run_auxiliary(args.state_dir, args.plan, runtime_config=args.runtime_config, apply=args.apply, live=args.live, replay=args.replay)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ContractError, GuardError, sqlite3.Error, OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": getattr(exc, "code", "body_operation_failed")}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
