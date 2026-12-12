"""Offline RSS evidence import into the existing private signal/review pipeline.

RSS observations stay discovery-only. Original full URLs remain in the private
input evidence; normalized batches contain the existing sanitized canonical URL.
No network client, production writer, review decision or stop-latch setter runs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from .adapters.wechat import identity
from .adapters.wechat_transport import FetchError
from .batch import ROOT, MAX_FILE, MAX_LINE, build_batch, decode, private_root, read_private, read_batch, seal_batch, write_private
from .contracts import ContractError, assert_safe, canonical_bytes, content_hash, digest, load_json, query_id, validate
from .guard import GuardError, assert_unchanged, output_path, protected_snapshot, runtime_paths
from .ingest import import_from_path
from .lead_builder import build_leads, company_index, mentioned
from .review import ReviewStore
from .signal_store import SignalStore
from .shadow_state import run_lock
from tools.wechat_link_policy import classify_wechat_article_url

VERSION = "wechat-rss-import-v1"
PROVIDER = "wechat-rss"
REGISTRY = ROOT / "config/company_registry.json"
FEED_PATHS = {
    "wechat2rss.xlab.app": r"/feed/[a-f0-9]{32,64}\.xml",
    "wechat2rss.bestblogs.dev": r"/feed/[a-f0-9]{32,64}\.xml",
    "raw.githubusercontent.com": r"/osnsyc/Wechat-Scholar/main/channels/gh_[a-f0-9]{12}\.xml",
}


def _instant(value):
    if not isinstance(value, str):
        raise ContractError("rss_timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        raise ContractError("rss_timestamp") from None


def _approved_feed(value):
    try:
        parsed = urlsplit(value)
        return (parsed.scheme == "https" and parsed.hostname in FEED_PATHS
                and parsed.username is None and parsed.password is None
                and parsed.port in (None, 443) and not parsed.query and not parsed.fragment
                and re.fullmatch(FEED_PATHS[parsed.hostname], parsed.path) is not None)
    except (ValueError, TypeError):
        return False


def _sources(document):
    if not isinstance(document, dict) or document.get("schemaVersion") != 1:
        raise ContractError("rss_evidence_shape")
    selected = {}
    # The correction is separate evidence, never a silently rewritten old URL.
    for group in ("initial", "googleCorrection", "boundedFollowup"):
        records = document.get(group, [])
        if not isinstance(records, list):
            raise ContractError("rss_evidence_shape")
        for source in records:
            if not isinstance(source, dict) or source.get("type") != "source":
                continue
            sid = source.get("sourceId")
            if not isinstance(sid, str) or not re.fullmatch(r"wechat-rss-[a-z0-9-]{1,80}", sid):
                raise ContractError("rss_source_identity")
            if source.get("productionEnabled") is not False or not _approved_feed(source.get("feedUrl")):
                raise ContractError("rss_source_not_staged")
            moment = _instant(source.get("observedAt"))
            old = selected.get(sid)
            if old and moment == _instant(old["observedAt"]) and source != old:
                raise ContractError("rss_conflicting_source_observation")
            if old is None or moment >= _instant(old["observedAt"]):
                selected[sid] = source
    if not selected or len(selected) > 30:
        raise ContractError("rss_source_count")
    return sorted(selected.values(), key=lambda row: row["sourceId"])


def _link_projection(raw):
    """Derive an HTTPS candidate without contacting it or asserting access.

    The existing WeChat identity routine keeps IDs compatible with later original
    observations. Sensitive sn/signature values never enter sanitized payloads.
    """
    if not isinstance(raw, str) or len(raw) > 4096 or not raw:
        raise ContractError("rss_original_url")
    link_status = classify_wechat_article_url(raw)
    fallback = {"nativeId": "rss-unresolved-" + hashlib.sha256(raw.encode()).hexdigest(),
                "canonicalUrl": None, "originalUrl": None, "httpsCandidate": None,
                "linkStatus": link_status, "normalizations": [],
                "originalUrlSha256": hashlib.sha256(raw.encode()).hexdigest(),
                "originalUrlRedacted": True}
    try:
        parsed = urlsplit(raw)
        if (parsed.hostname != "mp.weixin.qq.com" or parsed.scheme not in {"http", "https"}
                or parsed.username is not None or parsed.password is not None
                or parsed.port is not None or parsed.fragment not in {"", "rd"}
                or re.search(r"[\s\\\x00-\x1f]", raw)):
            return fallback
        https = urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, ""))
        if classify_wechat_article_url(https) != "durable":
            return fallback
        native, canonical = identity(https)
        # Keep the original scheme and #rd marker in its redacted representation.
        canonical_parts = urlsplit(canonical)
        safe_original = urlunsplit((parsed.scheme, parsed.netloc, parsed.path,
                                    canonical_parts.query, parsed.fragment))
        normalizations = []
        if parsed.scheme == "http":
            normalizations.append("https-upgrade-candidate")
        if parsed.fragment:
            normalizations.append("fragment-removed-from-https-candidate")
        return {**fallback, "nativeId": native, "canonicalUrl": canonical,
                "originalUrl": safe_original, "httpsCandidate": canonical,
                "normalizations": normalizations, "originalUrlRedacted": safe_original != raw}
    except (ValueError, FetchError):
        return fallback


def _richer(current):
    if not current:
        return False
    doc = current["latest"]
    return (doc["accessStatus"] == "verified_public"
            or doc["textScope"] != "title_only" and bool(doc["excerpt"]))


def build_projection(document, registry, *, evidence_sha256, input_ref, vciq_commit,
                     existing=None):
    """Pure projection. The supplied registry uses the existing review rules."""
    if not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
        raise ContractError("rss_evidence_checksum")
    if not re.fullmatch(r"[0-9a-f]{40}", vciq_commit):
        raise ContractError("rss_import_commit")
    if not isinstance(input_ref, str) or not input_ref:
        raise ContractError("rss_input_reference")
    existing = existing or {}
    sources = _sources(document)
    config_hash = digest({"version": VERSION, "registry": registry,
                          "sources": [(s["sourceId"], s["feedUrl"], s.get("configuredName")) for s in sources]})
    seed = digest({"evidence": evidence_sha256, "config": config_hash, "commit": vciq_commit, "version": VERSION})
    run_id = str(uuid5(NAMESPACE_URL, "vciq-rss-import:" + seed))
    jobs, receipts, observations, provenance, health = [], [], [], [], []
    raw_count = preserved = duplicates = 0
    for source in sources:
        feed = source.get("feed", {})
        rows = feed.get("candidates", []) if isinstance(feed, dict) else []
        if (source.get("status") != "parsed" or source.get("transport", {}).get("status") != "ok"
                or source.get("transport", {}).get("httpStatus") != 200):
            health.append({"sourceId": source["sourceId"], "status": source.get("status"),
                           "imported": False, "reason": "source-not-successfully-parsed"})
            continue
        if not isinstance(rows, list) or not 1 <= len(rows) <= 200:
            raise ContractError("rss_candidate_count")
        name = source.get("configuredName")
        if not isinstance(name, str) or not name.strip() or len(name) > 120:
            raise ContractError("rss_source_name")
        assert_safe(name)
        observed = _instant(source["observedAt"]).isoformat()
        job = {
            "schemaVersion": 1, "kind": "crawl_job", "platform": "wechat",
            "engine": "wechat-public", "provider": PROVIDER, "operation": "import-rss",
            "mode": "shadow", "runId": run_id,
            "query": {"text": name + " RSS候选离线导入", "scope": "account",
                      "targetId": source["sourceId"], "termRefs": ["rss-feed:" + source["sourceId"]],
                      "providerFilters": {}},
            "trackRefs": ["wechat-rss-subscriptions"],
            "window": {"from": None, "to": None, "filterMode": "none"},
            "limits": {"maxSearchPages": 1, "maxRecords": len(rows), "maxWallSeconds": 10},
            "vciqCommit": vciq_commit, "configHash": config_hash,
            "upstreamCommit": None, "policyVersion": VERSION,
        }
        job["queryId"] = query_id(job)
        job["jobId"] = digest({"queryId": job["queryId"], "operation": job["operation"]})
        job["attemptId"] = str(uuid5(UUID(run_id), job["queryId"]))
        source_docs, seen, duplicate_rows = [], set(), 0
        for ordinal, row in enumerate(rows, 1):
            raw_count += 1
            if (not isinstance(row, dict) or row.get("originalVerified") is not False
                    or row.get("factVerified") is not False):
                raise ContractError("rss_candidate_verification_forbidden")
            candidate_id, title = row.get("id"), row.get("title")
            if not isinstance(candidate_id, str) or not candidate_id or not isinstance(title, str) or len(title) > 220:
                raise ContractError("rss_candidate_shape")
            assert_safe([candidate_id, title])
            link = _link_projection(row.get("url"))
            if row.get("linkStructure") != link["linkStatus"]:
                raise ContractError("rss_candidate_link_status_mismatch")
            signal_id = "wechat:article:" + link["nativeId"]
            hold = list(row.get("holdReasons", []))
            if not all(isinstance(reason, str) for reason in hold):
                raise ContractError("rss_hold_reasons")
            if feed.get("identityStatus") != "name-matched":
                hold.append("feed-name-review")
            if link["normalizations"]:
                hold.append("normalized-original-awaiting-verification")
            if link["canonicalUrl"] is None:
                hold.append("original-identity-unresolved")
            raw_date = row.get("publishedAt")
            published, precision = None, "unknown"
            if raw_date:
                try:
                    parsed = _instant(raw_date)
                    if parsed <= _instant(observed):
                        published, precision = parsed.isoformat(), "second"
                    else:
                        hold.append("future-date")
                except ContractError:
                    hold.append("date-review")
            else:
                hold.append("date-review")
            item = {
                "schemaVersion": 1, "kind": "signal_observation", "signalId": signal_id,
                "platform": "wechat", "nativeId": link["nativeId"], "contentType": "article",
                "nativeAliases": [], "canonicalUrl": link["canonicalUrl"], "accessStatus": "unverified",
                "title": title, "titleOrigin": "upstream" if title else "missing",
                "excerpt": "", "textScope": "title_only", "publishedAt": published,
                "publishedPrecision": precision, "updatedAt": None, "observedAt": observed,
                "author": {"displayName": name if feed.get("identityStatus") == "name-matched" else None,
                           "maskStatus": "unknown", "creatorKey": None},
                **{key: job[key] for key in ("queryId", "jobId", "runId", "attemptId", "trackRefs")},
                "queryTerms": [name], "matchedTerms": [name] if mentioned(name, title) else [],
                "entityCandidates": [],
                "metrics": {key: {"value": None, "approximate": False} for key in ("likes", "comments", "shares", "views")},
                "evidence": {"grade": "D", "role": "discovery", "verification": "unverified"},
            }
            item["contentHash"] = content_hash(item)
            validate(item, expected_kind="signal_observation")
            disposition = "signal-import"
            if signal_id in seen:
                duplicate_rows += 1
                duplicates += 1
                disposition = "duplicate-in-source"
            elif _richer(existing.get(signal_id)):
                duplicate_rows += 1
                preserved += 1
                disposition = "existing-richer-observation-preserved"
            else:
                source_docs.append(item)
            seen.add(signal_id)
            provenance.append({
                "sourceId": source["sourceId"], "sourceName": name, "sourceURL": source["feedUrl"],
                "candidateId": candidate_id, "ordinal": ordinal, "signalId": signal_id,
                "inputRef": {"path": input_ref, "sha256": evidence_sha256,
                             "sourceId": source["sourceId"], "candidateId": candidate_id},
                "originalURL": link["originalUrl"], "originalUrlSha256": link["originalUrlSha256"],
                "originalUrlRedacted": link["originalUrlRedacted"], "rawOriginalPreservedInInput": True,
                "httpsVerificationCandidate": link["httpsCandidate"],
                "normalizations": link["normalizations"], "linkStatus": link["linkStatus"],
                "publishedAt": raw_date, "observedAt": observed,
                "factVerified": False, "originalVerified": False, "published": False,
                "holdReasons": sorted(set(hold)), "disposition": disposition,
            })
        health.append({"sourceId": source["sourceId"], "status": "parsed", "imported": bool(source_docs),
                       "inputCandidates": len(rows), "emittedObservations": len(source_docs),
                       "duplicateOrPreserved": duplicate_rows})
        if not source_docs:
            continue
        jobs.append(validate(job, expected_kind="crawl_job"))
        receipt = {
            "schemaVersion": 1, "kind": "query_receipt",
            **{key: job[key] for key in ("jobId", "queryId", "runId", "attemptId", "platform", "provider", "upstreamCommit")},
            "startedAt": observed, "completedAt": observed, "status": "ok",
            "completeness": "bounded", "stopReason": "item_limit",
            "counts": {"searchItems": 0, "rawRows": len(rows), "emittedRows": len(source_docs),
                       "rejectedRows": 0, "duplicateRows": duplicate_rows, "budgetSkipped": 0, "detailFailures": 0},
            "pageReceipts": [], "normalizerVersion": VERSION, "patchsetHash": digest([]), "errorCode": None,
        }
        receipts.append(validate(receipt, expected_kind="query_receipt"))
        observations.extend(source_docs)
    if not raw_count:
        raise ContractError("rss_no_candidates")
    created = max(_instant(s["observedAt"]) for s in sources).isoformat()
    projection = {
        "schemaVersion": 1, "kind": "wechat-rss-private-projection", "version": VERSION, "runId": run_id,
        "inputRef": {"path": input_ref, "sha256": evidence_sha256},
        "mode": "shadow", "published": False, "factVerified": False, "originalVerified": False,
        "receiptTimeBasis": "provided-audit-observedAt; offline-import-not-a-search",
        "sourceSelectionPolicy": "latest-attempt-no-fallback",
        "rows": provenance, "sources": health,
    }
    assert_safe(projection)
    bundle = build_batch(jobs, receipts, observations, created_at=created) if jobs else None
    projection["sealedBatchManifestHash"] = bundle.fingerprint if bundle else None
    return {
        "runId": run_id, "createdAt": created, "jobs": jobs, "receipts": receipts,
        "observations": observations, "projection": projection, "bundle": bundle,
        "summary": {"sourceCount": len(sources), "inputCandidates": raw_count,
                    "signalObservations": len(observations),
                    "uniqueSignalIds": len({x["signalId"] for x in observations}),
                    "duplicateCandidateRows": duplicates, "richerObservationsPreserved": preserved,
                    "reviewCandidatesFromImportedTitles": sum(len(build_leads(x, registry)) for x in observations),
                    "factVerified": False, "originalVerified": False, "networkRequests": 0},
    }


def _require_stopped(root, roots):
    marker = decode(read_private(root, "shadow.stop", roots, maximum=MAX_LINE))
    if not isinstance(marker, dict) or marker.get("stop") is not True:
        raise GuardError("rss_import_requires_stopped_collection")


def _write_once(root, relative, payload, roots):
    target = output_path(root, relative, repo_roots=roots)
    if target.exists():
        if read_private(root, relative, roots) != payload:
            raise ContractError("rss_projection_conflict")
        return False
    write_private(root, relative, payload, roots)
    return True


def _private_directory(root, relative, roots):
    # pathlib parents=True applies mode only to the leaf. Create every level
    # explicitly, and refuse existing permissive directories instead of chmod.
    output_path(root, relative + "/.path-check", repo_roots=roots)
    directory = root
    for part in relative.split("/"):
        directory = directory / part
        directory.mkdir(mode=0o700, exist_ok=True)
        if not directory.is_dir() or os.name == "posix" and directory.stat().st_mode & 0o077:
            raise GuardError("rss_private_directory_permissions")


def _saved_plan(root, prefix, document, registry, params, roots):
    path = output_path(root, prefix + "/projection.json", repo_roots=roots)
    if not path.exists():
        if output_path(root, prefix + "/batch/manifest.json", repo_roots=roots).exists():
            raise ContractError("rss_orphan_batch")
        return None
    saved = decode(read_private(root, prefix + "/projection.json", roots))
    if not isinstance(saved, dict) or not isinstance(saved.get("rows"), list):
        raise ContractError("rss_projection_shape")
    # Reconstruct the original immutable import plan from the only stateful
    # decision it recorded. This is evidence of a prior omission, never a claim
    # that a source currently has verified access.
    omissions = {}
    for row in saved["rows"]:
        if not isinstance(row, dict):
            raise ContractError("rss_projection_shape")
        if row.get("disposition") == "existing-richer-observation-preserved":
            omissions[row.get("signalId")] = {
                "latest": {"accessStatus": "verified_public", "textScope": "article_excerpt", "excerpt": ""}
            }
    expected = build_projection(document, registry, existing=omissions, **params)
    if canonical_bytes(saved) != canonical_bytes(expected["projection"]):
        raise ContractError("rss_projection_conflict")
    batch_path = output_path(root, prefix + "/batch/manifest.json", repo_roots=roots)
    if batch_path.exists():
        sealed = read_batch(root, prefix + "/batch", repo_roots=roots)
        if expected["bundle"] is None or sealed.fingerprint != expected["bundle"].fingerprint:
            raise ContractError("rss_projection_batch_conflict")
    return expected


def _current_plan(root, plan, document, registry, params, roots):
    existing = {}
    if output_path(root, "signals.sqlite3", repo_roots=roots).exists():
        with SignalStore(root, repo_roots=roots, readonly=True) as source:
            existing = {doc["signalId"]: source.get_signal(doc["signalId"]) for doc in plan["observations"]}
    if any(_richer(value) for value in existing.values()):
        return build_projection(document, registry, existing=existing, **params)
    return plan


def _result(plan, evidence_sha, prefix, *, existing_plan=False):
    return {**plan["summary"], "ok": True, "mode": "shadow", "publish": False,
            "applied": False, "evidenceSha256": evidence_sha, "runId": plan["runId"],
            "batchRelative": prefix + "/batch", "projectionRelative": prefix + "/projection.json",
            "existingImportPlan": existing_plan,
            "writesPerformed": False, "productionChanged": False, "stopPreserved": True}


def import_private_evidence(state_dir, evidence_relative, registry, *, vciq_commit,
                            apply=False, require_existing=False, repo_roots=(ROOT,)):
    """Preview or idempotently import a private existing evidence file.

    The stop latch is required and is never cleared. All writes use the existing
    sealed-batch, transactional signal-store and pinned-review APIs.
    """
    root = private_root(state_dir, repo_roots)
    _require_stopped(root, repo_roots)
    raw = read_private(root, evidence_relative, repo_roots, maximum=MAX_FILE)
    evidence_sha = hashlib.sha256(raw).hexdigest()
    document = decode(raw)
    params = {"evidence_sha256": evidence_sha, "input_ref": evidence_relative, "vciq_commit": vciq_commit}
    base_plan = build_projection(document, registry, **params)
    prefix = "rss-imports/" + base_plan["runId"]
    if not apply:
        saved = _saved_plan(root, prefix, document, registry, params, repo_roots)
        if require_existing and saved is None:
            raise ContractError("rss_replay_requires_existing_plan")
        plan = saved or _current_plan(root, base_plan, document, registry, params, repo_roots)
        return _result(plan, evidence_sha, prefix, existing_plan=saved is not None)
    with run_lock(root, repo_roots):
        _require_stopped(root, repo_roots)
        # Re-read under the coordinator lock. Generic callers that do not hold
        # this lock are covered by SignalStore's in-transaction RSS downgrade guard.
        if read_private(root, evidence_relative, repo_roots, maximum=MAX_FILE) != raw:
            raise ContractError("rss_evidence_changed")
        saved = _saved_plan(root, prefix, document, registry, params, repo_roots)
        if require_existing and saved is None:
            raise ContractError("rss_replay_requires_existing_plan")
        plan = saved or _current_plan(root, base_plan, document, registry, params, repo_roots)
        result = _result(plan, evidence_sha, prefix, existing_plan=saved is not None)
        return _commit_projection(root, repo_roots, plan, registry, prefix, result)


def _commit_projection(root, repo_roots, plan, registry, prefix, result):
    _require_stopped(root, repo_roots)
    _private_directory(root, prefix, repo_roots)
    _write_once(root, prefix + "/projection.json",
                canonical_bytes(plan["projection"]) + b"\n", repo_roots)
    ingestion = {"ok": True, "duplicate": False, "contentCommitted": False,
                 "insertedSignals": 0, "insertedObservations": 0, "insertedVersions": 0}
    if plan["bundle"] is not None:
        seal_batch(root, prefix + "/batch", plan["jobs"], plan["receipts"], plan["observations"],
                   repo_roots=repo_roots, created_at=plan["createdAt"])
        _require_stopped(root, repo_roots)
        ingestion = import_from_path(root, prefix + "/batch", repo_roots=repo_roots)
        if not ingestion["ok"]:
            raise ContractError(ingestion["error"])
    _require_stopped(root, repo_roots)
    with SignalStore(root, repo_roots=repo_roots) as source:
        with ReviewStore(root, repo_roots=repo_roots) as reviews:
            review = reviews.materialize(source, registry)
    _require_stopped(root, repo_roots)
    return {**result, "applied": True, "writesPerformed": True,
            "ingestion": ingestion, "review": review}


def _relative(root, value):
    path = Path(value)
    if path.is_absolute():
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            raise GuardError("input_outside_state") from None
    return path.as_posix()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preview", "apply", "replay"))
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runtime-config", type=Path, required=True)
    parser.add_argument("--evidence", required=True, help="Existing evidence file under private state")
    parser.add_argument("--companies", help="Optional existing company registry snapshot under private state")
    parser.add_argument("--vciq-commit", required=True)
    args = parser.parse_args(argv)
    before = None
    try:
        root = private_root(args.state_dir, (ROOT,))
        runtime = validate(decode(read_private(root, _relative(root, args.runtime_config), (ROOT,), maximum=MAX_LINE)),
                           expected_kind="runtime_config")
        if runtime["enabled"] or any(row["enabled"] for row in runtime["platforms"].values()):
            raise GuardError("rss_import_requires_disabled_runtime")
        roots = (ROOT,) + ((Path(runtime["mediacrawlerDir"]),) if runtime["mediacrawlerDir"] else ())
        if runtime_paths(runtime, repo_root=ROOT, runtime_file=args.runtime_config) != root:
            raise GuardError("state_directory_mismatch")
        if args.companies:
            registry = company_index(decode(read_private(root, _relative(root, args.companies), roots)))
        else:
            if REGISTRY.is_symlink():
                raise GuardError("registry_symlink_forbidden")
            registry = company_index(load_json(REGISTRY))
        before = protected_snapshot(ROOT)
        result = import_private_evidence(root, _relative(root, args.evidence), registry,
                                         vciq_commit=args.vciq_commit,
                                         apply=args.command != "preview",
                                         require_existing=args.command == "replay", repo_roots=roots)
        assert_unchanged(before, repo_root=ROOT)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (ContractError, GuardError) as exc:
        code = exc.code
    except Exception:
        code = "rss_import_input_or_io_error"
    if before is not None:
        try:
            assert_unchanged(before, repo_root=ROOT)
        except GuardError:
            code = "production_modified"
    print(json.dumps({"ok": False, "error": code, "mode": "shadow", "publish": False,
                      "networkRequests": 0, "productionChanged": code == "production_modified"}),
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
