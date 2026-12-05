"""Prepare one reviewed social article/related source without writes or network.

The private request binds an accepted revision, original-page review evidence and
an exact public baseline. stdout is a public patch packet, never a raw batch or
an approval to bypass repository review. No apply mode is intentionally offered.
"""
from __future__ import annotations

import argparse
import copy
from datetime import UTC, datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys

from tools import social_reviewed_publications as public
from tools.prelisting_company_scope import configured_companies, classified_company
from .batch import ROOT, decode, read_batch, read_private
from .contracts import ContractError, assert_safe, digest, validate
from .guard import GuardError
from .lead_builder import validate_item
from .review import ReviewStore, pin_reference, read_transaction
from .signal_store import SignalStore

ARTICLES = ROOT / "public/data/articles.json"
MANIFEST = ROOT / "config/social_reviewed_publications.json"
MAX_PUBLIC_BYTES = 32 * 1024 * 1024


def private_json(root, relative, roots):
    return decode(read_private(root, relative, roots, maximum=512 * 1024))


def evidence_text(root, proof, roots, *, url, company, event_date, publication_date=None, publication_value=None, title=None):
    fields = {"path", "sha256", "url", "kind", "checkedAt", "companyText", "eventDateText", "eventText"}
    if publication_date is not None:
        fields |= {"title", "publisher", "publishedText", "publicationField"}
    public.exact(proof, fields, "social_release_original_evidence_fields")
    public.require(proof["url"] == url, "social_release_original_url")
    public.require(proof["kind"] in {"original_page_text", "native_response_text"}, "social_release_original_evidence_kind")
    public.public_url(url); public.sha(proof["sha256"]); public.moment(proof["checkedAt"])
    raw = read_private(root, proof["path"], roots, maximum=512 * 1024)
    public.require(hashlib.sha256(raw).hexdigest() == proof["sha256"], "social_release_original_evidence_hash")
    try:
        body = raw.decode("utf-8")
    except UnicodeError:
        raise public.ReleaseError("social_release_original_evidence_encoding") from None
    public.require(len(body.strip()) >= 100 and "\x00" not in body, "social_release_original_evidence_body")
    try:
        structured = json.loads(body)
    except (ValueError, RecursionError):
        structured = None
    public.require(not (isinstance(structured, dict) and (
        structured.get("kind") in {"signal_observation", "decision_request", "social_publication_review"}
        or {"signalId", "contentHash"}.issubset(structured)
        or isinstance(structured.get("observation"), dict))), "social_release_normalized_copy_is_not_original")
    names = {company["company"], *company["aliases"]}
    public.require(proof["companyText"] in names and proof["companyText"] in body,
                   "social_release_company_evidence")
    for key in ("companyText", "eventDateText", "eventText"):
        public.text(proof[key], 350)
        public.require(proof[key] in body, "social_release_original_locator")
    public.require(len(proof["eventText"]) >= 12, "social_release_event_evidence")
    def dated(fragment, expected):
        matches = re.findall(r"(?<!\d)(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})(?:日)?(?!\d)", fragment)
        public.require(len(matches) == 1, "social_release_explicit_date_required")
        parsed = "-".join((matches[0][0], matches[0][1].zfill(2), matches[0][2].zfill(2)))
        public.require(public.day(parsed) == public.day(expected), "social_release_original_date")
    dated(proof["eventDateText"], event_date)
    if publication_date is not None:
        public.require(proof["title"] == title and title in body, "social_release_original_title")
        public.text(proof["publisher"], 200); public.text(proof["publishedText"], 100)
        public.text(proof["publicationField"], 200)
        public.require(proof["publisher"] in body and proof["publishedText"] in body,
                       "social_release_original_locator")
        if proof["kind"] == "native_response_text" and re.fullmatch(r"[0-9]{10}(?:[0-9]{3})?", proof["publishedText"]):
            observed = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=
                int(proof["publishedText"]) if len(proof["publishedText"]) == 13 else int(proof["publishedText"]) * 1000)
            public.require(observed == public.moment(publication_value), "social_release_native_publication_instant")
        else:
            dated(proof["publishedText"], publication_date)
    return raw


def member(source, bundle, doc):
    """A sealed file and every stored reference must describe the same bytes."""
    row = source.db.execute("SELECT manifest_hash,manifest_json FROM batches WHERE run_id=?", (doc["runId"],)).fetchone()
    public.require(row and row["manifest_hash"] == bundle.fingerprint
                   and decode(row["manifest_json"].encode()) == bundle.manifest,
                   "social_release_batch_not_imported")
    matches = [r for r in bundle.records("observations.jsonl")
               if r["signalId"] == doc["signalId"] and r["attemptId"] == doc["attemptId"]]
    public.require(len(matches) == 1 and matches[0] == doc, "social_release_batch_observation")
    stored = source.db.execute("SELECT payload_hash,payload_json FROM observations WHERE attempt_id=? AND signal_id=?",
                               (doc["attemptId"], doc["signalId"])).fetchone()
    public.require(stored and stored["payload_hash"] == digest(doc)
                   and decode(stored["payload_json"].encode()) == doc, "social_release_stored_observation")
    jobs = [r for r in bundle.records("jobs.jsonl") if r["attemptId"] == doc["attemptId"]]
    receipts = [r for r in bundle.records("query_receipts.jsonl") if r["attemptId"] == doc["attemptId"]]
    public.require(len(jobs) == len(receipts) == 1, "social_release_attempt")
    stored_attempt = source.db.execute("SELECT job_json,receipt_json FROM attempts WHERE attempt_id=?", (doc["attemptId"],)).fetchone()
    public.require(stored_attempt and decode(stored_attempt["job_json"].encode()) == jobs[0]
                   and decode(stored_attempt["receipt_json"].encode()) == receipts[0], "social_release_stored_attempt")
    return jobs[0], receipts[0]


def collection_proof(root, roots, relative, bundle, doc, job, receipt):
    public.require(receipt["status"] == "ok" and receipt["counts"]["emittedRows"] > 0
                   and receipt["completeness"] in {"bounded", "exhausted"}, "social_release_successful_receipt_required")
    if job["provider"] == "operator-html":
        public.require(job["operation"] == "import-html" and doc["platform"] == "wechat", "social_release_collection_method")
        return "operator_html"
    public.require(job["operation"] == "search" and relative == "runs/" + doc["runId"] + "/batch",
                   "social_release_worker_batch_path")
    report = private_json(root, "runs/" + doc["runId"] + "/report.json", roots)
    public.require(report.get("ok") is True and report.get("pipelineComplete") is True
                   and report.get("liveExecuted") is True and report.get("replayed") is False
                   and report.get("batchIntegrityChecked") is True
                   and report.get("checkpointReconciliationRequired") is False
                   and report.get("runId") == doc["runId"] and report.get("manifestHash") == bundle.fingerprint
                   and report.get("plannedJobs") == report.get("receiptJobs") == 1
                   and report.get("observations") == len(bundle.records("observations.jsonl"))
                   and job["limits"]["maxSearchPages"] == job["limits"]["maxRecords"] == 1
                   and job["limits"]["maxWallSeconds"] <= 120, "social_release_live_bounded_receipt_required")
    attempts = [r for r in report.get("jobs", []) if r.get("attemptId") == doc["attemptId"]]
    public.require(len(attempts) == 1 and attempts[0].get("checkpointed") is True
                   and attempts[0].get("receiptPresent") is True and attempts[0].get("status") == "ok",
                   "social_release_checkpoint_required")
    return "bounded_worker"


def reviewed_observation(source, review, request, roots):
    public.require(source.root == review.root, "social_release_state_mismatch")
    row = review.db.execute("""SELECT c.item_json,c.snapshot_json,d.request_json,d.decided_at
        FROM candidates c JOIN decisions d ON c.candidate_key=d.candidate_key AND c.fingerprint=d.fingerprint
        WHERE c.active=1 AND c.candidate_key=? AND c.fingerprint=? AND d.decision='accepted'""",
        (request["candidateKey"], request["candidateFingerprint"])).fetchone()
    public.require(row is not None, "social_release_accepted_revision_required")
    item = validate_item(decode(row["item_json"].encode()))
    accepted = validate(decode(row["request_json"].encode()), expected_kind="decision_request")
    public.require(accepted["decision"] == "accepted" and accepted["candidateKey"] == request["candidateKey"]
                   and accepted["candidateFingerprint"] == request["candidateFingerprint"], "social_release_decision_identity")
    snapshot = validate(decode(row["snapshot_json"].encode())["observation"], expected_kind="signal_observation")
    public.require(len(item["evidence"]) == 1, "social_release_single_source_required")
    evidence = item["evidence"][0]
    pin = source.db.execute("SELECT signal_id,content_hash FROM evidence_pins WHERE reference_id=?",
                            (pin_reference(item, evidence),)).fetchone()
    ref = (snapshot["signalId"], snapshot["contentHash"])
    public.require(pin and tuple(pin) == ref and (evidence["signalId"], evidence["contentHash"]) == ref
                   and evidence["canonicalUrl"] == snapshot["canonicalUrl"]
                   and evidence["publishedAt"] == snapshot["publishedAt"], "social_release_evidence_pin")
    current = source.get_signal(snapshot["signalId"])
    public.require(current and all(current["latest"][k] == snapshot[k] for k in ("contentHash", "canonicalUrl", "author")),
                   "social_release_evidence_changed")
    doc = validate(current["latest"], expected_kind="signal_observation")
    public.require(doc["publishedPrecision"] in {"day", "second"} and doc["publishedAt"] is not None,
                   "social_release_complete_date_required")
    public.platform_url(doc["platform"], doc["canonicalUrl"])
    batch = read_batch(source.root, request["batch"], repo_roots=roots)
    job, receipt = member(source, batch, doc)
    method = collection_proof(source.root, roots, request["batch"], batch, doc, job, receipt)
    first_rows = source.db.execute("SELECT payload_json FROM observations WHERE signal_id=? ORDER BY observed_at,observation_id LIMIT 1",
                                   (doc["signalId"],)).fetchall()
    public.require(len(first_rows) == 1, "social_release_first_seen_evidence")
    first = validate(decode(first_rows[0]["payload_json"].encode()), expected_kind="signal_observation")
    public.require(public.moment(first["observedAt"]) == public.moment(current["firstSeenAt"]),
                   "social_release_first_seen_evidence")
    first_batch = read_batch(source.root, request["firstSeenBatch"], repo_roots=roots)
    member(source, first_batch, first)
    return doc, current["firstSeenAt"], row["decided_at"], {
        "method": method, "provider": job["provider"], "observedAt": doc["observedAt"],
        "batchSha256": batch.fingerprint, "firstSeenBatchSha256": first_batch.fingerprint,
        "receiptSha256": digest(receipt)}


def prepare_release(source, review, request, snapshot_bytes, manifest_bytes, expected_hash, *, now=None):
    """Pure public patch preparation around a read-only, consistent DB snapshot."""
    public.exact(request, ("schemaVersion", "kind", "candidateKey", "candidateFingerprint", "batch", "firstSeenBatch",
                           "company", "sourceEvidence", "targetEvidence", "representativeArticleId", "eventDate", "relationship",
                           "summary", "type", "region", "sector", "reviewMethod", "reviewedBy", "reviewedAt"),
                 "social_release_request_fields")
    public.require(type(request["schemaVersion"]) is int and request["schemaVersion"] == 1
                   and request["kind"] == "social_publication_review", "social_release_request_kind")
    assert_safe(request)
    public.require(hashlib.sha256(snapshot_bytes).hexdigest() == public.sha(expected_hash), "social_release_stale_baseline")
    public.require(len(snapshot_bytes) <= MAX_PUBLIC_BYTES and len(manifest_bytes) <= 2 * 1024 * 1024, "social_release_public_size")
    snapshot, manifest = decode(snapshot_bytes), public.validate_manifest(decode(manifest_bytes))
    public.require(isinstance(snapshot, dict) and isinstance(snapshot.get("articles"), list)
                   and type(snapshot.get("articleCount")) is int
                   and snapshot.get("articleCount") == len(snapshot["articles"]), "social_release_snapshot")
    existing = snapshot["articles"]
    public.require(len({r.get("id") for r in existing}) == len(existing), "social_release_duplicate_article_id")
    companies = list(configured_companies())
    matches = [c for c in companies if c["company"] == request["company"]]
    public.require(len(matches) == 1, "social_release_company_scope")
    company = matches[0]
    for key, limit in (("summary", 600), ("sector", 80), ("reviewedBy", 100)):
        public.text(request[key], limit)
    public.require(request["reviewMethod"] in {"human", "project_authorized_assistant"}, "social_release_review_method")
    public.require(request["relationship"] in {"originality_unresolved", "same_event_restatement"}, "social_release_relationship")
    reviewed_at = public.moment(request["reviewedAt"])
    public.require(reviewed_at <= (now or datetime.now(UTC)), "social_release_future_review")
    roots = source.roots
    with read_transaction(source.db), read_transaction(review.db):
        doc, first_seen, decided_at, collection = reviewed_observation(source, review, request, roots)
        public.require(public.moment(decided_at) <= reviewed_at, "social_release_review_before_acceptance")
        original = request["sourceEvidence"]
        original_bytes = evidence_text(source.root, original, roots, url=doc["canonicalUrl"], company=company,
                                       event_date=request["eventDate"], publication_date=doc["publishedAt"][:10],
                                       publication_value=doc["publishedAt"], title=doc["title"])
        if doc["author"]["displayName"] and doc["author"]["maskStatus"] != "masked":
            public.require(original["publisher"] == doc["author"]["displayName"], "social_release_publisher_changed")
        public.require(" ".join(original_bytes.decode().split()) not in " ".join(request["summary"].split()),
                       "social_release_full_original_forbidden")
    public.require(public.moment(doc["observedAt"]) <= public.moment(original["checkedAt"]) <= reviewed_at,
                   "social_release_time_order")
    related = request["relationship"] == "same_event_restatement"
    if related:
        targets = [r for r in existing if r["id"] == request["representativeArticleId"]]
        public.require(len(targets) == 1 and classified_company(targets[0], companies) == company["company"],
                       "social_release_same_event_target")
        article = copy.deepcopy(targets[0])
        public.require(article["source"]["url"] != doc["canonicalUrl"], "social_release_same_source")
        public.require(request["targetEvidence"] is not None, "social_release_target_evidence_required")
        evidence_text(source.root, request["targetEvidence"], roots, url=article["source"]["url"],
                      company=company, event_date=request["eventDate"])
        public.require(request["targetEvidence"]["eventText"] == original["eventText"], "social_release_same_event_shared_fact_required")
        public.require(public.moment(request["targetEvidence"]["checkedAt"]) <= reviewed_at, "social_release_time_order")
        public.require(article["type"] == request["type"] and article["sector"] == request["sector"]
                       and article["region"] == request["region"] and article["summary"] == request["summary"],
                       "social_release_restatement_cannot_rewrite_event")
    else:
        public.require(request["representativeArticleId"] is None and request["targetEvidence"] is None,
                       "social_release_unexpected_target")
        from tools.source_evidence import enrich_source_evidence
        article = {"id": "social-reviewed-" + digest({"signalId": doc["signalId"], "url": doc["canonicalUrl"]})[:24],
            "sourceId": public.PREFIX + doc["platform"], "title": doc["title"], "summary": request["summary"],
            "company": company["company"], "publishedAt": doc["publishedAt"][:10],
            "type": request["type"], "region": request["region"], "sector": request["sector"], "importance": 65,
            "sourceRole": "discovery", "firstSeenAt": first_seen, "firstSeenEstimated": False,
            "lastVerifiedAt": doc["observedAt"], "lastVerifiedEstimated": False,
            "source": enrich_source_evidence({"name": original["publisher"], "url": doc["canonicalUrl"],
                "platform": public.PLATFORMS[doc["platform"]], "level": "待交叉验证"},
                source_id=public.PREFIX + doc["platform"], explicit_role="discovery")}
        if company["companySlug"]:
            article["companySlug"] = company["companySlug"]
    release_id = digest({"candidateKey": request["candidateKey"], "fingerprint": request["candidateFingerprint"],
                         "articleId": article["id"], "company": company["company"], "relationship": request["relationship"]})
    record = {"releaseId": release_id, "mode": "related_source" if related else "article",
        "article": public.article_identity(article), "trackSlug": company["trackSlug"],
        "source": {"platform": doc["platform"], "url": doc["canonicalUrl"], "title": doc["title"],
            "titleOrigin": doc["titleOrigin"], "publisher": original["publisher"], "publishedAt": doc["publishedAt"],
            "publishedPrecision": doc["publishedPrecision"], "publishedAtRaw": original["publishedText"]},
        "firstSeenAt": first_seen, "collection": collection,
        "review": {"method": request["reviewMethod"], "reviewedBy": request["reviewedBy"], "reviewedAt": request["reviewedAt"],
            "sourceCheckedAt": original["checkedAt"], "evidenceSha256": digest({"source": original["sha256"],
                "target": request["targetEvidence"]["sha256"] if related else None, "review": request})},
        "event": {"date": request["eventDate"], "relationship": request["relationship"]}}
    public.validate_record(record)
    prior = [r for r in manifest["records"] if r["releaseId"] == release_id or r["source"]["url"] == doc["canonicalUrl"]]
    if prior:
        public.require(prior == [record], "social_release_previously_reviewed_conflict")
        current = [r for r in existing if r["id"] == article["id"]]
        public.require(len(current) == 1 and public.article_identity(current[0]) == record["article"], "social_release_existing_article_changed_or_expired")
        if related:
            public.require(any(r.get("url") == doc["canonicalUrl"] for r in current[0].get("relatedSources", [])),
                           "social_release_related_source_missing")
        return {"schemaVersion": 1, "kind": "social-reviewed-release-patch", "changed": False,
                "baselineArticlesSha256": expected_hash, "baselineManifestSha256": hashlib.sha256(manifest_bytes).hexdigest(),
                "upsertArticles": [], "removeArticleIds": [], "appendPublications": [], "snapshotUpdates": {},
                "collectionCountsChanged": False, "productionChanged": False}
    staged_manifest = public.validate_manifest({**manifest, "records": [*manifest["records"], record]})
    from tools import crawl_articles, enrich_tracking_snapshot, snapshot_retention
    from tools.article_publication_gate import filter_publishable_articles
    from tools.tracking_quality import apply_tracking_quality
    if related:
        sources = article.get("relatedSources", [])
        public.require(isinstance(sources, list) and all(isinstance(s, dict) for s in sources), "social_release_related_sources")
        public.require(not any(s.get("url") == doc["canonicalUrl"] for s in sources), "social_release_source_already_related")
        article["relatedSources"] = [*sources, {"name": original["publisher"], "url": doc["canonicalUrl"],
            "platform": public.PLATFORMS[doc["platform"]], "title": doc["title"]}]
        proposed_rows = [article if r["id"] == article["id"] else copy.deepcopy(r) for r in existing]
    else:
        public.require(not any(r["source"]["url"] == doc["canonicalUrl"] or r["id"] == article["id"] for r in existing),
                       "social_release_existing_source_requires_review")
        approved, _ = apply_tracking_quality([article], crawl_articles.load_config(), cluster=False)
        approved, _ = filter_publishable_articles([*existing, *approved])
        approved = [r for r in approved if r["id"] == article["id"]]
        public.require(len(approved) == 1, "social_release_publication_or_quality_held")
        approved = crawl_articles.repair_media_company_attribution(approved, social_manifest=staged_manifest)
        public.require(len(approved) == 1 and public.article_identity(approved[0]) == record["article"], "social_release_postprocessing_identity")
        tracks = enrich_tracking_snapshot.enabled_tracks(json.loads(enrich_tracking_snapshot.TRACKING_PATH.read_bytes()))
        enrich_tracking_snapshot.assign_track_slugs(approved, tracks, social_manifest=staged_manifest)
        public.require(company["trackSlug"] in approved[0]["trackSlugs"], "social_release_track_missing")
        public.require(not crawl_articles.validate_article(approved[0]), "social_release_article_invalid")
        # Reuse the ordinary duplicate identities without re-deduplicating
        # unrelated historical rows as a side effect of this one-record release.
        public.require(not any(crawl_articles._title_fingerprint(r) == crawl_articles._title_fingerprint(approved[0])
            or snapshot_retention.canonical_article_url(r) == snapshot_retention.canonical_article_url(approved[0])
            for r in existing), "social_release_same_event_review_required")
        proposed_rows = snapshot_retention.retain_latest_articles([*copy.deepcopy(existing), *approved], crawl_articles.MAX_ARTICLES)
        public.require(any(r["id"] == article["id"] for r in proposed_rows), "social_release_duplicate_or_retention_held")
    generated_at = max((snapshot["generatedAt"], request["reviewedAt"]), key=public.moment)
    proposed = {**copy.deepcopy(snapshot), "articles": proposed_rows, "articleCount": len(proposed_rows),
                "generatedAt": generated_at}
    proposed, _ = snapshot_retention.apply_retention(proposed)
    public.require(any(r["id"] == article["id"] for r in proposed["articles"]), "social_release_retention_held")
    quality = crawl_articles.evaluate_quality(proposed["articles"], proposed.get("sourceStatus", []),
                                             crawl_articles.load_config().get("qualityGate", {}))
    public.require(quality["passed"] is True, "social_release_snapshot_quality_held")
    proposed["qualityGate"] = quality
    # Do not invent refreshAudit/sourceStatus or a crawl-accepted/currentRun ledger.
    old_by_id = {r["id"]: r for r in existing}
    result_ids = {r["id"] for r in proposed["articles"]}
    packet = {"schemaVersion": 1, "kind": "social-reviewed-release-patch", "changed": True,
        "baselineArticlesSha256": expected_hash, "baselineManifestSha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "upsertArticles": [r for r in proposed["articles"] if old_by_id.get(r["id"]) != r],
        "removeArticleIds": sorted(set(old_by_id) - result_ids), "appendPublications": [record],
        "snapshotUpdates": {k: v for k, v in proposed.items() if k != "articles" and snapshot.get(k) != v},
        "collectionCountsChanged": False, "productionChanged": False}
    assert_safe(packet)
    return packet


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state-dir", type=Path, required=True)
    p.add_argument("--request", required=True, help="Private review JSON relative to state-dir")
    p.add_argument("--expected-articles-sha256", required=True)
    args = p.parse_args(argv)
    try:
        public.require(not ARTICLES.is_symlink() and not MANIFEST.is_symlink(), "social_release_public_symlink")
        articles, manifest = ARTICLES.read_bytes(), MANIFEST.read_bytes()
        with SignalStore(args.state_dir, readonly=True) as source, ReviewStore(args.state_dir, readonly=True) as review:
            request = private_json(source.root, args.request, source.roots)
            result = prepare_release(source, review, request, articles, manifest, args.expected_articles_sha256)
        public.require(ARTICLES.read_bytes() == articles and MANIFEST.read_bytes() == manifest, "social_release_baseline_changed")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (public.ReleaseError, ContractError, GuardError) as exc:
        code = exc.code
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        code = "social_release_input_or_io_error"
    print(json.dumps({"ok": False, "error": code, "productionChanged": False}), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
