"""Pinned, offline RSS topic review inventory; never changes company decisions.

First apply proves the exact fixed-batch minus main-queue difference. Replays use
that frozen exclusion set. Current source revisions/main coverage are read-only
display annotations and never change the original dataset identity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from contextlib import contextmanager, nullcontext
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from .batch import ROOT, MAX_LINE, decode, private_root, read_batch, read_private
from .contracts import CONTENT_FIELDS, ContractError, assert_safe, canonical_bytes, content_hash, digest, validate
from .guard import GuardError, assert_unchanged, output_path, protected_snapshot, runtime_paths
from .lead_builder import validate_item as validate_company_item
from .review import ReviewStore, read_transaction
from .shadow_state import run_lock
from .signal_store import SignalStore, stamp
from .wechat_rss_import import VERSION as RSS_VERSION, _instant, _link_projection, _sources

VERSION = "wechat-rss-topic-review-v1"
DEFAULT_RUN_ID = "bf523385-8a6f-5bc2-a9f0-d436feda5deb"
DB_NAME = "topic-reviews.sqlite3"
APPLICATION_ID = 1447252787
MIGRATION = Path(__file__).parent / "migrations/001_rss_topic_reviews.sql"
TABLES = {"topic_meta", "topic_import", "topic_items"}
MAX_INPUT = 2 * 1024 * 1024
MAX_ITEMS = 2000
MAX_DATASETS = 100
MAX_MEMBERSHIPS = 10000
CATEGORIES = {
    "近期研究技术主题待归属": "recent-topic", "历史背景待审": "history",
    "招聘活动推广背景待审": "promotion", "标题信息不足待人工浏览": "insufficient",
}
ITEM_FIELDS = {"schemaVersion", "kind", "itemKey", "rssCandidateId", "signalId", "contentHash",
               "title", "sourceName", "sourceId", "publishedAt", "canonicalUrl", "category",
               "topicLiteralHits", "routingReason", "nextReviewStep", "companyId", "status",
               "heuristic", "entityConfirmed", "factVerified", "originalVerified", "publish"}


class TopicReviewError(ContractError):
    pass


def _error(code):
    raise TopicReviewError(code)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _text(value, maximum, code):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        _error(code)
    assert_safe(value)
    return value


def _article_key(url):
    try:
        p = urlsplit(url)
        q = parse_qs(p.query, strict_parsing=True)
        if (p.scheme != "https" or p.hostname != "mp.weixin.qq.com" or p.netloc != "mp.weixin.qq.com"
                or p.path != "/s" or p.fragment or set(q) != {"__biz", "mid", "idx"}
                or any(len(v) != 1 for v in q.values())):
            raise ValueError
        values = {k: q[k][0] for k in ("__biz", "mid", "idx")}
        if (not re.fullmatch(r"[A-Za-z0-9+/=]{1,200}", values["__biz"])
                or not values["mid"].isdigit() or not values["idx"].isdigit()
                or url != "https://mp.weixin.qq.com/s?" + urlencode(values)):
            raise ValueError
        return "wechat:" + "|".join(values.values())
    except (ValueError, TypeError, AttributeError):
        _error("topic_canonical_url")


def _validate_item(item):
    if (not isinstance(item, dict) or set(item) != ITEM_FIELDS or type(item["schemaVersion"]) is not int or item["schemaVersion"] != 1
            or item["kind"] != "rss_topic_review_item" or item["category"] not in CATEGORIES.values()
            or item["companyId"] is not None or item["status"] != "pending-attribution"
            or item["heuristic"] is not True
            or any(item[k] is not False for k in ("entityConfirmed", "factVerified", "originalVerified", "publish"))):
        _error("topic_item_shape")
    if not re.fullmatch(r"shadow-topic:[0-9a-f]{64}", item["itemKey"]): _error("topic_item_key")
    _article_key(item["canonicalUrl"])
    assert_safe(item)
    return item


def pin_reference(item):
    return "social-topic-review:" + digest({k: item[k] for k in ("itemKey", "signalId", "contentHash")})


def db_path(root, roots):
    for suffix in ("", "-journal", "-wal", "-shm"):
        path = output_path(root, DB_NAME + suffix, repo_roots=roots)
        if path.exists() and (not path.is_file() or path.stat().st_nlink != 1 or os.name == "posix" and path.stat().st_mode & 0o077):
            raise GuardError("private_topic_permissions_required")
    return output_path(root, DB_NAME, repo_roots=roots)


def _main_coverage(main):
    rows = main.db.execute("SELECT item_json FROM candidates WHERE active=1 ORDER BY candidate_key").fetchall()
    if len(rows) > MAX_ITEMS: _error("topic_main_queue_limit")
    items = [validate_company_item(decode(row[0].encode())) for row in rows]
    return main.queue_version(), {e["signalId"] for item in items for e in item["evidence"]}, items


def _check_pin(source, item):
    row = source.db.execute("SELECT signal_id,content_hash FROM evidence_pins WHERE reference_id=?", (pin_reference(item),)).fetchone()
    if not row or tuple(row) != (item["signalId"], item["contentHash"]):
        _error("topic_evidence_not_pinned")
    if not source.db.execute("SELECT 1 FROM versions WHERE signal_id=? AND content_hash=?", (item["signalId"], item["contentHash"])).fetchone():
        _error("topic_evidence_missing")


def _validated_membership(row):
    """Index columns cannot choose/deduplicate a card before data verification."""
    item = _validate_item(decode(row["item_json"].encode()))
    observation = validate(decode(row["observation_json"].encode()), expected_kind="signal_observation")
    if (digest({"item": item, "observation": observation}) != row["fingerprint"]
            or (row["item_key"], row["signal_id"], row["content_hash"], row["category"]) !=
               (item["itemKey"], item["signalId"], item["contentHash"], item["category"])
            or (observation["signalId"], observation["contentHash"], observation["title"], observation["canonicalUrl"], observation["publishedAt"]) !=
               (item["signalId"], item["contentHash"], item["title"], item["canonicalUrl"], item["publishedAt"])
            or observation["runId"] != row["source_run_id"]
            or observation["author"]["displayName"] != item["sourceName"]
            or content_hash(observation) != item["contentHash"]):
        _error("topic_item_conflict")
    return item


class TopicReviewStore:
    def __init__(self, state_dir, *, repo_roots=(ROOT,), readonly=True, timeout=5):
        self.roots, self.readonly = tuple(repo_roots), readonly
        self.root = private_root(state_dir, self.roots)
        path = db_path(self.root, self.roots)
        if not path.exists():
            if readonly: _error("topic_store_missing")
            try: os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600))
            except FileExistsError: pass
        db_path(self.root, self.roots)
        self.db = None
        try:
            self.db = sqlite3.connect("file:" + quote(str(path), safe="/") + ("?mode=ro" if readonly else "?mode=rw"), uri=True, timeout=timeout, isolation_level=None)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA foreign_keys=ON"); self.db.execute("PRAGMA trusted_schema=OFF")
            sql = MIGRATION.read_text(encoding="utf-8")
            expected = _sha(sql.encode())
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            app = self.db.execute("PRAGMA application_id").fetchone()[0]
            tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if version == 0 and app == 0 and not tables and not readonly:
                self.db.execute("PRAGMA journal_mode=DELETE"); self.db.execute("PRAGMA synchronous=FULL")
                self.db.executescript("BEGIN IMMEDIATE;\n" + sql + "\nINSERT INTO topic_meta VALUES(1,'" + expected + "');\nPRAGMA application_id=" + str(APPLICATION_ID) + ";\nPRAGMA user_version=1;\nCOMMIT;")
            elif version != 1 or app != APPLICATION_ID or tables != TABLES:
                _error("topic_store_schema")
            meta = self.db.execute("SELECT migration_hash FROM topic_meta WHERE singleton=1").fetchone()
            if not meta or meta[0] != expected: _error("topic_migration_mismatch")
            if readonly: self.db.execute("PRAGMA query_only=ON")
            else:
                self.db.execute("PRAGMA journal_mode=DELETE"); self.db.execute("PRAGMA synchronous=FULL")
        except BaseException as exc:
            if self.db is not None: self.db.close()
            if isinstance(exc, sqlite3.Error): _error("topic_database_error")
            raise

    def close(self): self.db.close()
    def __enter__(self): return self
    def __exit__(self, *_): self.close()

    @contextmanager
    def transaction(self):
        if self.readonly: _error("topic_readonly")
        db_path(self.root, self.roots)
        try:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.db.execute("COMMIT")
            except BaseException:
                if self.db.in_transaction: self.db.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            _error("topic_busy" if getattr(exc, "sqlite_errorcode", None) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED} else "topic_database_error")

    def _manifest_row(self, row):
        result = decode(row["manifest_json"].encode())
        if (result.get("datasetId") != row["dataset_id"] or digest(result.get("identity")) != row["dataset_id"]
                or result.get("topicVersion") != row["topic_version"]
                or result.get("identity", {}).get("sourceRunId") != row["source_run_id"]):
            _error("topic_manifest_conflict")
        signatures = [list(r) for r in self.db.execute("SELECT item_key,fingerprint,category FROM topic_items WHERE dataset_id=? ORDER BY item_key", (row["dataset_id"],))]
        if (digest(signatures) != result["identity"]["projectionHash"]
                or digest({"datasetId": row["dataset_id"], "items": signatures}) != row["topic_version"]
                or len(signatures) != result["itemCount"]):
            _error("topic_inventory_conflict")
        return result

    def manifest(self, source_run_id=None):
        if source_run_id is None:
            rows = self.db.execute("SELECT * FROM topic_import ORDER BY import_order").fetchall()
            if len(rows) > 1: _error("topic_source_run_required")
            row = rows[0] if rows else None
        else:
            row = self.db.execute("SELECT * FROM topic_import WHERE source_run_id=?", (source_run_id,)).fetchone()
        return self._manifest_row(row) if row else None

    def catalog(self):
        rows = self.db.execute("SELECT * FROM topic_import ORDER BY import_order").fetchall()
        if len(rows) > MAX_DATASETS or self.db.execute("SELECT COUNT(*) FROM topic_items").fetchone()[0] > MAX_MEMBERSHIPS:
            _error("topic_catalog_limit")
        if self.db.execute("SELECT COUNT(*) FROM topic_items i LEFT JOIN topic_import p USING(dataset_id) WHERE p.dataset_id IS NULL").fetchone()[0]:
            _error("topic_orphan_items")
        return [(self._manifest_row(row), row["import_order"]) for row in rows]

    def _publish(self, plan, main_version):
        manifest = plan["manifest"]
        if self.manifest(manifest["identity"]["sourceRunId"]) is not None: _error("topic_dataset_already_exists")
        if (self.db.execute("SELECT COUNT(*) FROM topic_import").fetchone()[0] >= MAX_DATASETS
                or self.db.execute("SELECT COUNT(*) FROM topic_items").fetchone()[0] + len(plan["rows"]) > MAX_MEMBERSHIPS):
            _error("topic_catalog_limit")
        order = self.db.execute("SELECT COALESCE(MAX(import_order),0)+1 FROM topic_import").fetchone()[0]
        self.db.execute("INSERT INTO topic_import VALUES(?,?,?,?,?,?,?)", (manifest["datasetId"], manifest["identity"]["sourceRunId"], order,
                        canonical_bytes(manifest).decode(), manifest["topicVersion"], stamp(), main_version))
        for row in plan["rows"]:
            item = _validate_item(row["item"])
            self.db.execute("INSERT INTO topic_items VALUES(?,?,?,?,?,?,?,?)", (item["itemKey"], manifest["datasetId"], item["signalId"], item["contentHash"], item["category"], canonical_bytes(item).decode(), canonical_bytes(row["observation"]).decode(), row["fingerprint"]))

    def verify_inventory(self, plan):
        """Validate stored bytes and indexed columns, not only hash columns."""
        if self.manifest(plan["manifest"]["identity"]["sourceRunId"]) != plan["manifest"]: _error("topic_replay_projection_conflict")
        stored = self.db.execute("SELECT * FROM topic_items WHERE dataset_id=? ORDER BY item_key", (plan["manifest"]["datasetId"],)).fetchall()
        if len(stored) != len(plan["rows"]): _error("topic_inventory_conflict")
        for row, expected in zip(stored, plan["rows"]):
            item = expected["item"]
            wanted = (item["itemKey"], plan["manifest"]["datasetId"], item["signalId"], item["contentHash"],
                      item["category"], canonical_bytes(item).decode(), canonical_bytes(expected["observation"]).decode(), expected["fingerprint"])
            if tuple(row) != wanted: _error("topic_saved_item_conflict")

    def view(self, *, offset=0, limit=50, category="recent-topic"):
        if (type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100
                or category not in {*CATEGORIES.values(), "all"}):
            _error("topic_page_bounds")
        with SignalStore(self.root, repo_roots=self.roots, readonly=True) as source, ReviewStore(self.root, repo_roots=self.roots, readonly=True) as main:
            with read_transaction(source.db), read_transaction(main.db), read_transaction(self.db):
                source.db.execute("SELECT COUNT(*) FROM evidence_pins").fetchone()
                main_version, covered, _ = _main_coverage(main)
                catalog = self.catalog()
                if not catalog: _error("topic_import_missing")
                all_rows = self.db.execute("""SELECT i.*,p.source_run_id,p.import_order FROM topic_items i
                    JOIN topic_import p USING(dataset_id) ORDER BY p.import_order DESC,i.item_key""").fetchall()
                # Select the latest committed routing BEFORE filtering category.
                # Same signal/content has one card, but all batch snapshots remain.
                chosen, memberships, checked = {}, {}, {}
                for row in all_rows:
                    item = _validated_membership(row)
                    _check_pin(source, item)
                    checked[(row["dataset_id"], row["item_key"])] = item
                    key = (row["signal_id"], row["content_hash"])
                    chosen.setdefault(key, row)
                    memberships[key] = memberships.get(key, 0) + 1
                category_counts = {key: 0 for key in CATEGORIES.values()}
                selected = [chosen[key] for key in sorted(chosen)]
                for row in selected: category_counts[row["category"]] += 1
                filtered = [row for row in selected if category == "all" or row["category"] == category]
                total, rows = len(filtered), filtered[offset:offset + limit]
                items = []
                for row in rows:
                    item = checked[(row["dataset_id"], row["item_key"])]
                    current = source.get_signal(item["signalId"])
                    if not current: _error("topic_signal_missing")
                    latest = current["latest"]
                    historical = (latest["contentHash"] != item["contentHash"] or latest["accessStatus"] != "unverified" or latest["textScope"] != "title_only")
                    items.append({**item, "sourceRevisionStatus": "historical-rss-snapshot-newer-source-available" if historical else "current-rss-title-snapshot",
                                  "mainQueueCoverageStatus": "also-in-main-review" if item["signalId"] in covered else "not-in-main-review",
                                  "selectedDatasetId": row["dataset_id"], "selectedSourceRunId": row["source_run_id"],
                                  "datasetMembershipCount": memberships[(row["signal_id"], row["content_hash"])]})
                catalog_version = catalog[0][0]["topicVersion"] if len(catalog) == 1 else digest(
                    {"version": VERSION, "datasets": [[order, m["datasetId"], m["topicVersion"]] for m, order in catalog]})
                response = {"ok": True, "kind": "rss_topic_review_page", "mode": "shadow", "publish": False,
                            "readOnly": True, "frozenEvidence": True, "topicVersion": catalog_version, "topicVersionScope": "catalog",
                            "datasetId": catalog[0][0]["datasetId"] if len(catalog) == 1 else None,
                            "sourceRunId": catalog[0][0]["identity"]["sourceRunId"] if len(catalog) == 1 else None,
                            "datasetCount": len(catalog), "totalMemberships": len(all_rows),
                            "routingSelection": "latest-committed-dataset-per-signal-content-before-category-filter",
                            "datasets": [{"datasetId": m["datasetId"], "sourceRunId": m["identity"]["sourceRunId"],
                                          "itemCount": m["itemCount"], "datasetVersion": m["topicVersion"], "importOrder": order} for m, order in catalog],
                            "mainQueueVersion": main_version, "category": category, "categoryCounts": category_counts,
                            "catalogTotal": len(selected), "offset": offset, "total": total,
                            "nextOffset": offset + limit if offset + limit < total else None, "items": items}
                assert_safe(response)
                return response


def _relative(root, value):
    path = Path(value)
    if path.is_absolute():
        try: path = path.relative_to(root)
        except ValueError: raise GuardError("topic_input_outside_state") from None
    return path.as_posix()


def _runtime(root, relative, roots):
    raw = read_private(root, relative, roots, maximum=MAX_LINE)
    runtime = validate(decode(raw), expected_kind="runtime_config")
    if (runtime["enabled"] or runtime["publish"] or runtime["mode"] != "shadow"
            or any(row["enabled"] for row in runtime["platforms"].values())):
        raise GuardError("topic_disabled_runtime_required")
    if runtime_paths(runtime, repo_root=roots[0], runtime_file=root / relative) != root:
        raise GuardError("state_directory_mismatch")
    return raw, runtime


def _stop(root, roots):
    if read_private(root, "shadow.stop", roots, maximum=MAX_LINE) != b'{"stop":true}\n':
        raise GuardError("topic_canonical_stop_required")


def _basis(root, roots, run_id, routing):
    try:
        if str(UUID(run_id)) != run_id: raise ValueError
    except (ValueError, TypeError, AttributeError): _error("topic_run_id")
    prefix = "rss-imports/" + run_id
    bundle = read_batch(root, prefix + "/batch", repo_roots=roots)
    if bundle.manifest["runId"] != run_id: _error("topic_batch_run_mismatch")
    projection_raw = read_private(root, prefix + "/projection.json", roots)
    projection = decode(projection_raw)
    if (projection.get("runId") != run_id or projection.get("kind") != "wechat-rss-private-projection"
            or projection.get("sealedBatchManifestHash") != bundle.fingerprint):
        _error("topic_projection_mismatch")
    original = read_private(root, projection["inputRef"]["path"], roots)
    input_sha = _sha(original)
    if input_sha != projection["inputRef"]["sha256"] or routing.get("generatedFrom", {}).get("rssInputSha256") != input_sha:
        _error("topic_input_provenance")
    jobs = {job["attemptId"]: job for job in bundle.records("jobs.jsonl")}
    if any(j["provider"] != "wechat-rss" or j["operation"] != "import-rss" or j["policyVersion"] != RSS_VERSION for j in jobs.values()):
        _error("topic_not_rss_batch")
    first_job = next(iter(jobs.values()))
    seed = digest({"evidence": input_sha, "config": first_job["configHash"],
                   "commit": first_job["vciqCommit"], "version": first_job["policyVersion"]})
    if str(uuid5(NAMESPACE_URL, "vciq-rss-import:" + seed)) != run_id:
        _error("topic_input_run_binding")
    raw_candidates, raw_sources = {}, {}
    for source in _sources(decode(original)):
        raw_sources[source["sourceId"]] = source
        for candidate in source.get("feed", {}).get("candidates", []):
            key = (source["sourceId"], candidate["id"])
            if key in raw_candidates: _error("topic_duplicate_rss_candidate")
            raw_candidates[key] = candidate
    observations = bundle.records("observations.jsonl")
    docs = {doc["signalId"]: doc for doc in observations}
    if len(docs) != len(observations) or not 1 <= len(docs) <= MAX_ITEMS: _error("topic_batch_count")
    provenance, seen_signals = {}, set()
    for row in projection["rows"]:
        if row["disposition"] != "signal-import": continue
        key = (row["sourceId"], row["candidateId"])
        if key in provenance or key not in raw_candidates or row["signalId"] not in docs or row["signalId"] in seen_signals:
            _error("topic_projection_candidate")
        doc = docs[row["signalId"]]
        candidate, raw_source = raw_candidates[key], raw_sources[key[0]]
        link = _link_projection(candidate["url"])
        published = None
        if candidate.get("publishedAt"):
            try:
                parsed = _instant(candidate["publishedAt"])
                if parsed <= _instant(raw_source["observedAt"]): published = parsed.isoformat()
            except ContractError: pass
        expected_name = raw_source["configuredName"] if raw_source.get("feed", {}).get("identityStatus") == "name-matched" else None
        expected_ref = {**projection["inputRef"], "sourceId": key[0], "candidateId": key[1]}
        if (candidate["title"] != doc["title"] or jobs[doc["attemptId"]]["query"]["targetId"] != row["sourceId"]
                or link["nativeId"] != doc["nativeId"] or link["canonicalUrl"] != doc["canonicalUrl"]
                or "wechat:article:" + link["nativeId"] != doc["signalId"]
                or published != doc["publishedAt"] or expected_name != doc["author"]["displayName"]
                or _instant(raw_source["observedAt"]).isoformat() != doc["observedAt"]
                or row.get("inputRef") != expected_ref
                or candidate.get("originalVerified") is not False or candidate.get("factVerified") is not False):
            _error("topic_projection_observation")
        seen_signals.add(row["signalId"])
        provenance[key] = doc
    if len(provenance) != len(docs) or seen_signals != set(docs): _error("topic_projection_count")
    return {"bundle": bundle, "docs": docs, "provenance": provenance,
            "projectionSha256": _sha(projection_raw), "inputSha256": input_sha}


def _check_source(source, basis):
    bundle = basis["bundle"]
    row = source.db.execute("SELECT manifest_hash FROM batches WHERE run_id=?", (bundle.manifest["runId"],)).fetchone()
    if not row or row[0] != bundle.fingerprint: _error("topic_batch_not_imported")
    stored = source.db.execute("""SELECT o.payload_json,o.payload_hash FROM observations o JOIN attempts a USING(attempt_id)
        WHERE a.run_id=? ORDER BY o.signal_id""", (bundle.manifest["runId"],)).fetchall()
    expected = sorted(basis["docs"].values(), key=lambda d: d["signalId"])
    if len(stored) != len(expected): _error("topic_source_observation_count")
    for row, doc in zip(stored, expected):
        actual = validate(decode(row[0].encode()), expected_kind="signal_observation")
        if actual != doc or row[1] != digest(doc) or content_hash(doc) != doc["contentHash"]: _error("topic_source_observation_conflict")
        version = source.db.execute("SELECT content_json FROM versions WHERE signal_id=? AND content_hash=?", (doc["signalId"], doc["contentHash"])).fetchone()
        if not version:
            _error("topic_source_version_missing")
        if decode(version[0].encode()) != {key: doc[key] for key in CONTENT_FIELDS}:
            _error("topic_source_version_conflict")


def _plan(basis, routing, input_sha, excluded, main_items):
    if routing.get("draft") is True or routing.get("applyReady") is False: _error("topic_routing_draft")
    if (routing.get("schemaVersion") != 1 or routing.get("mode") != "offline-heuristic-supplement-routing"
            or not isinstance(routing.get("items"), list) or not 0 <= len(routing["items"]) <= MAX_ITEMS):
        _error("topic_routing_shape")
    docs, rows, selected = basis["docs"], [], set()
    if len(set(excluded)) != len(excluded) or not set(excluded) <= set(docs): _error("topic_exclusion_set")
    for suggestion in routing["items"]:
        if (suggestion.get("heuristic") is not True or any(suggestion.get(k) is not False for k in
            ("companyConfirmed", "publisherCompanyBindingCreated", "originalVerified", "factVerified", "inCurrentCompanyQueue", "dbWritten", "reviewDecisionWritten"))):
            _error("topic_routing_verification_forbidden")
        key = (suggestion.get("sourceId"), suggestion.get("candidateId"))
        if key not in basis["provenance"]: _error("topic_unknown_candidate")
        doc = basis["provenance"][key]
        if doc["signalId"] in selected: _error("topic_duplicate_candidate")
        selected.add(doc["signalId"])
        if (suggestion.get("title") != doc["title"] or suggestion.get("publishedAt") != doc["publishedAt"]
                or suggestion.get("canonicalUrl") != doc["canonicalUrl"]
                or suggestion.get("articleKey") != _article_key(doc["canonicalUrl"])
                or suggestion.get("sourceDisplayName") != doc["author"]["displayName"]):
            _error("topic_routing_observation_mismatch")
        category = CATEGORIES.get(suggestion.get("routingRecommendation"))
        if category is None: _error("topic_category")
        terms = suggestion.get("topicLiteralHits")
        if not isinstance(terms, list) or len(terms) > 64: _error("topic_terms")
        terms = [_text(t, 100, "topic_term") for t in terms]
        item = {"schemaVersion": 1, "kind": "rss_topic_review_item", "rssCandidateId": key[1],
                "signalId": doc["signalId"], "contentHash": doc["contentHash"], "title": doc["title"],
                "sourceName": doc["author"]["displayName"], "sourceId": key[0], "publishedAt": doc["publishedAt"],
                "canonicalUrl": doc["canonicalUrl"], "category": category, "topicLiteralHits": terms,
                "routingReason": _text(suggestion.get("routingReason"), 2048, "topic_reason"),
                "nextReviewStep": _text(suggestion.get("nextReviewStep"), 2048, "topic_next_step"),
                "companyId": None, "status": "pending-attribution", "heuristic": True,
                "entityConfirmed": False, "factVerified": False, "originalVerified": False, "publish": False}
        item["itemKey"] = "shadow-topic:" + digest({"version": VERSION, "item": item})
        _validate_item(item)
        rows.append({"item": item, "observation": doc, "fingerprint": digest({"item": item, "observation": doc})})
    if selected & set(excluded) or selected | set(excluded) != set(docs): _error("topic_exact_difference")
    summary = routing.get("summary", {})
    checks = {"allImportedArticleCount": len(docs), "currentQueueUniqueArticles": len(excluded),
              "supplementArticleCount": len(rows), "uniqueSupplementArticleKeys": len(rows),
              "overlapWithCurrentQueueArticleKeys": 0, "unionArticleKeyCount": len(docs)}
    if any(type(summary.get(k)) is not int or summary[k] != v for k, v in checks.items()): _error("topic_summary_mismatch")
    counts = {category: 0 for category in CATEGORIES.values()}
    for row in rows: counts[row["item"]["category"]] += 1
    routing_counts = summary.get("routingCounts")
    if (not isinstance(routing_counts, dict) or set(routing_counts) - set(CATEGORIES)
            or any(type(v) is not int for v in routing_counts.values())
            or any(routing_counts.get(label, 0) != counts[key] for label, key in CATEGORIES.items())):
        _error("topic_summary_categories")
    rows.sort(key=lambda row: row["item"]["itemKey"])
    signatures = [[r["item"]["itemKey"], r["fingerprint"], r["item"]["category"]] for r in rows]
    identity = {"version": VERSION, "routingSha256": input_sha, "sourceRunId": basis["bundle"].manifest["runId"],
                "sourceManifestHash": basis["bundle"].fingerprint, "rssInputSha256": basis["inputSha256"],
                "sourceProjectionSha256": basis["projectionSha256"], "excludedSignalIdsHash": digest(sorted(excluded)),
                "projectionHash": digest(signatures)}
    dataset = digest(identity)
    manifest = {"schemaVersion": 1, "kind": "rss_topic_review_import", "identity": identity, "datasetId": dataset,
                "excludedSignalIds": sorted(excluded), "itemCount": len(rows), "sourceArticleCount": len(docs),
                "categoryCounts": counts, "topicVersion": digest({"datasetId": dataset, "items": signatures})}
    assert_safe(manifest)
    return {"manifest": manifest, "rows": rows}


def sync_topics(state_dir, routing_relative, *, runtime_config, run_id=DEFAULT_RUN_ID,
                apply=False, replay=False, repo_roots=(ROOT,)):
    if apply and replay: _error("topic_apply_replay_conflict")
    roots = tuple(repo_roots)
    root = private_root(state_dir, roots)
    routing_relative = _relative(root, routing_relative)
    runtime_relative = _relative(root, runtime_config)
    raw_runtime, _ = _runtime(root, runtime_relative, roots)
    _stop(root, roots)
    raw = read_private(root, routing_relative, roots, maximum=MAX_INPUT)
    routing = decode(raw)
    if not isinstance(routing, dict): _error("topic_routing_shape")
    if routing.get("runId", run_id) != run_id: _error("topic_run_id_mismatch")
    for name in ("signals.sqlite3", "reviews.sqlite3"):
        if not output_path(root, name, repo_roots=roots).is_file(): _error("topic_required_database_missing")
    mutate = apply or replay
    before = protected_snapshot(roots[0])
    def unchanged():
        _stop(root, roots)
        if read_private(root, routing_relative, roots, maximum=MAX_INPUT) != raw: _error("topic_routing_changed")
        if _runtime(root, runtime_relative, roots)[0] != raw_runtime: _error("topic_runtime_changed")
        assert_unchanged(before, repo_root=roots[0])
    with run_lock(root, roots) if mutate else nullcontext():
        unchanged()
        basis = _basis(root, roots, run_id, routing)
        saved = None
        if db_path(root, roots).exists():
            with TopicReviewStore(root, repo_roots=roots) as topic:
                topic.catalog()
                saved = topic.manifest(run_id)
        if replay and saved is None: _error("topic_replay_missing")
        if saved and (saved["identity"]["routingSha256"] != _sha(raw) or saved["identity"]["sourceRunId"] != run_id):
            _error("topic_dataset_conflict")
        with SignalStore(root, repo_roots=roots, readonly=not mutate) as source, ReviewStore(root, repo_roots=roots, readonly=True) as main:
            with read_transaction(source.db), read_transaction(main.db):
                _check_source(source, basis)
                main_version, covered, main_items = _main_coverage(main)
                excluded = saved["excludedSignalIds"] if saved else sorted(covered & set(basis["docs"]))
                plan = _plan(basis, routing, _sha(raw), excluded, main_items)
            manifest = plan["manifest"]
            if saved and saved != manifest: _error("topic_replay_projection_conflict")
            if saved:
                with TopicReviewStore(root, repo_roots=roots) as topic:
                    with read_transaction(topic.db): topic.verify_inventory(plan)
                for row in plan["rows"]: _check_pin(source, row["item"])
            inserted_pins = 0
            if mutate and not saved:
                for row in plan["rows"]:
                    inserted_pins += source.pin_evidence(pin_reference(row["item"]), row["item"]["signalId"], row["item"]["contentHash"])
            if mutate:
                # Lock order matches company decisions: content -> main review -> topic.
                # Pins commit first; interruptions may leave pins, never visible unpinned topics.
                with source.transaction(), read_transaction(main.db):
                    unchanged()
                    refreshed = _basis(root, roots, run_id, routing)
                    if refreshed["bundle"].fingerprint != basis["bundle"].fingerprint or refreshed["projectionSha256"] != basis["projectionSha256"]:
                        _error("topic_basis_changed")
                    _check_source(source, basis)
                    if main.queue_version() != main_version: _error("topic_main_queue_changed")
                    for row in plan["rows"]: _check_pin(source, row["item"])
                    with TopicReviewStore(root, repo_roots=roots, readonly=False) as topic:
                        with topic.transaction():
                            topic.catalog()
                            current = topic.manifest(run_id)
                            if current is not None:
                                if current != manifest: _error("topic_dataset_conflict")
                                topic.verify_inventory(plan)
                            elif saved is not None: _error("topic_replay_missing")
                            else: topic._publish(plan, main_version)
                            if main.queue_version() != main_version: _error("topic_main_queue_changed")
            unchanged()
            return {"ok": True, "mode": "shadow", "publish": False, "applied": mutate,
                    "replayed": saved is not None, "changed": mutate and saved is None,
                    "writesPerformed": mutate and saved is None, "insertedItems": len(plan["rows"]) if mutate and saved is None else 0,
                    "insertedEvidencePins": inserted_pins, "evidencePinned": mutate or saved is not None,
                    "datasetId": manifest["datasetId"], "topicVersion": manifest["topicVersion"],
                    "datasetVersion": manifest["topicVersion"], "topicVersionScope": "dataset",
                    "categoryCounts": manifest["categoryCounts"], "itemCount": manifest["itemCount"],
                    "sourceArticleCount": manifest["sourceArticleCount"], "excludedArticleCount": len(excluded),
                    "mainQueueVersion": main_version, "mainQueueUnchanged": True,
                    "networkRequests": 0, "productionChanged": False, "stopPreserved": True,
                    "factVerified": False, "originalVerified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runtime-config", type=Path, required=True)
    parser.add_argument("--routing", required=True)
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--replay", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = private_root(args.state_dir, (ROOT,))
        _, runtime = _runtime(root, _relative(root, args.runtime_config), (ROOT,))
        roots = (ROOT,) + ((Path(runtime["mediacrawlerDir"]),) if runtime["mediacrawlerDir"] else ())
        result = sync_topics(root, args.routing, runtime_config=args.runtime_config, run_id=args.run_id,
                             apply=args.apply, replay=args.replay, repo_roots=roots)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (ContractError, GuardError) as exc:
        code = exc.code
    except Exception:
        code = "topic_input_or_io_error"
    print(json.dumps({"ok": False, "error": code, "mode": "shadow", "publish": False, "networkRequests": 0}, ensure_ascii=False), file=sys.stderr)
    return 2


if __name__ == "__main__": raise SystemExit(main())
