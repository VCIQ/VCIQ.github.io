"""Prepare a bounded website RSS release in a reviewed Git worktree.

This is a local operator handoff, not an HTTP upload endpoint. An expected
packet hash binds reviewed bytes; hashes do not authenticate the collector.
No network calls, credential access, commits, pushes or deployments.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

from . import cena_local_handoff as handoff
from . import crawl_articles, source_evidence, article_publication_gate
from . import article_observation, tracking_quality, snapshot_retention
from . import enrich_tracking_snapshot, source_health_runtime
from . import prelisting_collection_report
from . import reviewed_rss_projection, automatic_rss_projection
from .apply_social_reviewed_release import worktree_guard, stage_bundle

ROOT = Path(__file__).resolve().parents[1]
ARTICLES = "public/data/articles.json"
SUMMARY = "public/data/prelisting_collection_summary.json"
POLICY = "config/cena_local_release_policy.json"
INPUTS = (ARTICLES, SUMMARY, POLICY, "config/user_tracking.json",
          "config/company_registry.json", "config/intelligence_sources.json",
          "config/source_health_policy.json", "public/data/source_health.json",
          "public/data/automatic-rss.json", "public/data/reviewed-rss.json")
EXPECTED_POLICY = {
    "schemaVersion": 1, "sourceId": handoff.SOURCE, "feedUrl": handoff.FEED,
    "mode": "local-reviewed-git-release", "maxItems": 3,
    "automaticCloudCollection": False,
}

def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()

def load_object(raw):
    value = reviewed_rss_projection.strict_json(raw.decode('utf-8'))
    handoff.require(isinstance(value, dict), "invalid-release-input-object")
    return value

def read_inputs(root):
    before = {}
    for name in INPUTS:
        path = root / name
        handoff.require(path.is_file() and not path.is_symlink()
                        and path.resolve().is_relative_to(root.resolve()),
                        "invalid-release-input-path")
        before[name] = path.read_bytes()
    return before

def verified_wechat_items(before, tracks):
    manual = reviewed_rss_projection.validate_feed(load_object(before["public/data/reviewed-rss.json"]))
    automatic = automatic_rss_projection.validate_feed(
        load_object(before["public/data/automatic-rss.json"]), {track["name"] for track in tracks})
    # Respect the existing manual override and withdrawal identity contract.
    manual_ids = {item["id"] for item in [*manual["items"], *manual["tombstones"]]}
    manual_urls = {reviewed_rss_projection.publication_identity_url(item["href"])
                   for item in manual["items"]}
    return [*manual["items"], *(item for item in automatic["items"]
            if item["id"] not in manual_ids
            and reviewed_rss_projection.publication_identity_url(item["href"]) not in manual_urls)]

def prepare_bundle(root, packet, now):
    """Recompute only this release; do not delete or rewrite unrelated rows."""
    before = read_inputs(root)
    handoff.require(load_object(before[POLICY]) == EXPECTED_POLICY, "local-source-not-approved")
    baseline = load_object(before[ARTICLES])
    tracking = load_object(before["config/user_tracking.json"])
    registry = load_object(before["config/company_registry.json"])
    config = load_object(before["config/intelligence_sources.json"])
    health = load_object(before["public/data/source_health.json"])
    policy = load_object(before["config/source_health_policy.json"])
    handoff.require(isinstance(health.get("sources"), dict), "invalid-source-health")
    quarantined = source_health_runtime.publication_quarantine_ids(health, policy)
    tracks = enrich_tracking_snapshot.enabled_tracks(tracking)
    handoff.require(bool(tracks), "empty-tracking-config")
    handoff.require(isinstance(baseline.get("sourceStatus"), list), "invalid-baseline-status")
    for item in packet.get("items", []) if isinstance(packet.get("items"), list) else []:
        handoff.require(isinstance(item, dict) and reviewed_rss_projection.public_text(item.get("title"), 220) == item["title"], "noncanonical-public-title")
    accepted, report = handoff.replay(
        packet, before[ARTICLES], now, native=crawl_articles,
        source_evidence=source_evidence, publication_gate=article_publication_gate,
        observation=article_observation, tracking_quality=tracking_quality,
        retention=snapshot_retention, enabled_tracks=[x["name"] for x in tracks],
        quarantined_ids=quarantined, wechat_items=verified_wechat_items(before, tracks),
    )
    if not accepted:
        return before, {}, {**report, "changed": False, "published": False}
    # A local RSS append cannot recreate a full-run ledger or a public-page
    # observation bound to the previous article snapshot. Fail closed rather
    # than silently erase those receipts or attach them to different bytes.
    prior_summary = load_object(before[SUMMARY])
    prior_counts = prior_summary.get("summary", {})
    prior_evidence = prior_summary.get("evidence", {})
    handoff.require(isinstance(prior_counts, dict) and isinstance(prior_evidence, dict),
                    "invalid-baseline-summary-evidence")
    handoff.require(
        prior_summary.get("batchObservedAt") is None
        and prior_summary.get("displayObservedAt") is None
        and prior_counts.get("currentRunLedgerBound") in (None, False)
        and prior_counts.get("companiesWithCurrentRunRetention") is None
        and prior_counts.get("companiesWithVerifiedDisplayedArticles") is None
        and prior_counts.get("companyPagesVerified", 0) in (None, 0)
        and prior_counts.get("displayCoverageComplete") in (None, False)
        and prior_evidence.get("currentRunKind") in (None, "unavailable")
        and prior_evidence.get("publicationVerified") in (None, False)
        and prior_evidence.get("deploymentVerified") in (None, False),
        "release-would-discard-bound-prelisting-evidence",
    )
    existing = baseline["articles"]
    existing_by_id = {row["id"]: row for row in existing}
    handoff.require(len(existing_by_id) == len(existing), "duplicate-baseline-id")
    observed = handoff.stamp(packet["observedAt"]).astimezone(timezone.utc).isoformat()
    revision = max(handoff.stamp(baseline["generatedAt"]), handoff.stamp(observed))
    status = {
        "id": handoff.SOURCE, "name": handoff.PUBLISHER, "status": "ok",
        "scanned": packet["rawCount"], "accepted": len(accepted),
        "failed": 0, "platform": "专业媒体",
        "rssRawEntries": packet["rawCount"], "collectionRoute": "local-reviewed-handoff",
        "lastAttemptAt": observed,
    }
    # Preserve the historical full/frequent crawl audit and existing source rows.
    # A scoped local release does not imply any other source was refreshed.
    candidate = {**baseline, "articles": [*existing, *accepted],
                 "articleCount": len(existing) + len(accepted),
                 "generatedAt": revision.astimezone(timezone.utc).isoformat(),
                 "sourceStatus": crawl_articles.merge_source_status(baseline["sourceStatus"], [status])}
    candidate, removed = snapshot_retention.apply_retention(candidate)
    handoff.require(removed == 0, "release-would-remove-existing-material")
    candidate = enrich_tracking_snapshot.enrich(candidate, tracking)
    # Only the CENA route ran. Recomputed coverage counts may change, but the
    # previous discovery-run timestamps must not be represented as fresh crawls.
    for slug, old_coverage in baseline.get("trackCoverage", {}).items():
        if slug in candidate["trackCoverage"] and "lastRun" in old_coverage:
            candidate["trackCoverage"][slug]["lastRun"] = old_coverage["lastRun"]
    candidate, removed = snapshot_retention.apply_retention(candidate)
    handoff.require(removed == 0, "enrichment-would-remove-material")
    next_by_id = {row["id"]: row for row in candidate["articles"]}
    handoff.require(all(next_by_id.get(key) == row for key, row in existing_by_id.items()),
                    "release-would-change-unrelated-article")
    handoff.require(all(row["id"] in next_by_id for row in accepted), "candidate-not-retained")
    old_status = {row["id"]: row for row in baseline["sourceStatus"] if row["id"] != handoff.SOURCE}
    next_status = {row["id"]: row for row in candidate["sourceStatus"] if row["id"] != handoff.SOURCE}
    handoff.require(old_status == next_status, "release-would-change-unrelated-source-status")
    candidate["qualityGate"] = crawl_articles.evaluate_quality(
        candidate["articles"], candidate["sourceStatus"], config.get("qualityGate", {}))
    # This scoped release has not rerun user-source scoring. Preserve that
    # historical report, just as the original full/frequent crawl audit is kept.
    previous_quality = baseline.get("qualityGate", {})
    if isinstance(previous_quality.get("trackingQuality"), dict):
        candidate["qualityGate"]["trackingQuality"] = previous_quality["trackingQuality"]
    handoff.require(candidate["qualityGate"].get("passed") is True, "snapshot-quality-held")
    handoff.require(not snapshot_retention.validate_retention(candidate), "snapshot-retention-held")
    article_bytes = encoded(candidate)
    # Rebuild the existing prelisting public summary against exact staged bytes.
    # Do not assert that historical candidate ledger or display evidence applies.
    prelisting = prelisting_collection_report.build_report(
        tracking, registry, article_bytes,
        config_sha256=handoff.digest(before["config/user_tracking.json"]),
        registry_sha256=handoff.digest(before["config/company_registry.json"]),
    )
    summary_bytes = encoded(prelisting_collection_report.public_summary(prelisting))
    after = {ARTICLES: article_bytes, SUMMARY: summary_bytes}
    return before, after, {
        **report, "changed": True, "published": False,
        "newArticleCount": len(accepted), "articleCount": len(candidate["articles"]),
        "retainedBaselineCount": len(existing), "qualityGatePassed": True,
        "articleSnapshotSha256": handoff.digest(article_bytes),
        "packetSha256": handoff.digest(handoff.encoded(packet)),
        "displayVerificationPending": True,
    }

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--expected-packet-sha256", required=True)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        worktree_guard(ROOT, args.expected_head)
        handoff.require(args.packet.is_file() and not args.packet.is_symlink()
                        and args.packet.stat().st_size <= handoff.MAX_PACKET
                        and not args.packet.resolve().is_relative_to(ROOT.resolve()),
                        "review-packet-path")
        raw = args.packet.read_bytes()
        handoff.require(re.fullmatch(r"[0-9a-f]{64}", args.expected_packet_sha256)
                        and handoff.digest(raw) == args.expected_packet_sha256,
                        "review-packet-hash-mismatch")
        packet = load_object(raw)
        before, after, report = prepare_bundle(ROOT, packet, datetime.now(timezone.utc))
        if args.apply and after:
            # Recheck the reviewed packet's age and every input immediately
            # before staging. Existing guard also checks clean HEAD/worktree.
            def guard():
                worktree_guard(ROOT, args.expected_head)
                handoff.validate(packet, before[ARTICLES], datetime.now(timezone.utc))
                handoff.require(args.packet.read_bytes() == raw, "review-packet-changed")
            stage_bundle(ROOT, before, after, guard=guard)
        print(json.dumps({**report, "applied": bool(args.apply and after),
                          "handoff": "reviewed-git-release-then-existing-pages-validation"},
                         ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"ok": False, "errorType": type(exc).__name__, "published": False}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
