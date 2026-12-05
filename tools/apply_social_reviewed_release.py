"""Validate/stage a public social release packet in an isolated release worktree.

Never reads private review databases, fetches, commits, pushes or dispatches.
The final publication unit is the subsequently reviewed single Git commit.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

from . import social_reviewed_publications as public
from .social.contracts import assert_safe
from .social.batch import decode

ROOT = Path(__file__).resolve().parents[1]
ARTICLE_PATH = "public/data/articles.json"
MANIFEST_PATH = "config/social_reviewed_publications.json"
SUMMARY_PATH = "public/data/prelisting_collection_summary.json"


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def prepare_bundle(root, packet):
    """Recompute the approved one-record change; never trust arbitrary patch rows."""
    public.exact(packet, ("schemaVersion", "kind", "changed", "baselineArticlesSha256", "baselineManifestSha256",
                          "upsertArticles", "removeArticleIds", "appendPublications", "snapshotUpdates",
                          "collectionCountsChanged", "productionChanged"), "social_apply_packet_fields")
    public.require(type(packet["schemaVersion"]) is int and packet["schemaVersion"] == 1 and packet["kind"] == "social-reviewed-release-patch"
                   and packet["collectionCountsChanged"] is False and packet["productionChanged"] is False,
                   "social_apply_packet_kind")
    assert_safe(packet)
    before = {}
    for name in (ARTICLE_PATH, MANIFEST_PATH, SUMMARY_PATH):
        path = root / name
        public.require(not path.is_symlink() and path.is_file(), "social_apply_regular_file_required")
        before[name] = path.read_bytes()
    public.require(hashlib.sha256(before[ARTICLE_PATH]).hexdigest() == public.sha(packet["baselineArticlesSha256"])
                   and hashlib.sha256(before[MANIFEST_PATH]).hexdigest() == public.sha(packet["baselineManifestSha256"]),
                   "social_apply_stale_baseline")
    snapshot = decode(before[ARTICLE_PATH])
    manifest = public.validate_manifest(decode(before[MANIFEST_PATH]))
    if packet["changed"] is False:
        public.require(packet["upsertArticles"] == packet["removeArticleIds"] == packet["appendPublications"] == []
                       and packet["snapshotUpdates"] == {}, "social_apply_noop_shape")
        return before, {}, {"changed": False, "articleCount": snapshot["articleCount"]}
    public.require(packet["changed"] is True and len(packet["appendPublications"]) == len(packet["upsertArticles"]) == 1,
                   "social_apply_single_review_required")
    record = public.validate_record(packet["appendPublications"][0])
    staged_manifest = public.validate_manifest({**manifest, "records": [*manifest["records"], record]})
    article = copy.deepcopy(packet["upsertArticles"][0])
    public.require(public.article_identity(article) == record["article"], "social_apply_article_binding")
    existing = snapshot["articles"]
    from . import crawl_articles, enrich_tracking_snapshot, snapshot_retention
    from .article_publication_gate import filter_publishable_articles
    from .tracking_quality import apply_tracking_quality
    if record["mode"] == "related_source":
        originals = [r for r in existing if r["id"] == article["id"]]
        public.require(len(originals) == 1, "social_apply_target_missing")
        expected = copy.deepcopy(originals[0])
        related = expected.get("relatedSources", [])
        public.require(isinstance(related, list) and all(isinstance(r, dict) for r in related)
                       and not any(r.get("url") == record["source"]["url"] for r in related), "social_apply_related_duplicate")
        source = record["source"]
        expected["relatedSources"] = [*related, {"name": source["publisher"], "url": source["url"],
            "platform": public.PLATFORMS[source["platform"]], "title": source["title"]}]
        public.require(article == expected, "social_apply_related_cannot_rewrite_target")
        rows = [article if r["id"] == article["id"] else copy.deepcopy(r) for r in existing]
    else:
        allowed = {"id", "sourceId", "title", "summary", "company", "companySlug", "publishedAt", "type", "region", "sector", "importance",
                   "sourceRole", "firstSeenAt", "firstSeenEstimated", "lastVerifiedAt", "lastVerifiedEstimated", "source",
                   "qualityScore", "qualitySignals", "qualityStatus", "trackSlugs"}
        public.require(set(article).issubset(allowed) and public.verified_publication(article, staged_manifest) is not None,
                       "social_apply_unreviewed_article")
        from .source_evidence import enrich_source_evidence
        source = record["source"]
        expected_source = enrich_source_evidence({"name": source["publisher"], "url": source["url"],
            "platform": public.PLATFORMS[source["platform"]], "level": "待交叉验证"},
            source_id=article["sourceId"], explicit_role="discovery")
        public.require(article["source"] == expected_source, "social_apply_source_fields")
        public.require(article["firstSeenEstimated"] is False and article["lastVerifiedEstimated"] is False
                       and public.moment(article["lastVerifiedAt"]) == public.moment(record["collection"]["observedAt"]),
                       "social_apply_observation_binding")
        public.require(not any(r["id"] == article["id"] or r["source"]["url"] == article["source"]["url"] for r in existing),
                       "social_apply_existing_source")
        public.require(not crawl_articles.validate_article(article), "social_apply_article_invalid")
        scored, _ = apply_tracking_quality([copy.deepcopy(article)], crawl_articles.load_config(), cluster=False)
        approved, _ = filter_publishable_articles([*existing, *scored])
        approved = [r for r in approved if r["id"] == article["id"]]
        public.require(approved == [article], "social_apply_publication_or_quality_held")
        repaired = crawl_articles.repair_media_company_attribution(approved, social_manifest=staged_manifest)
        tracks = enrich_tracking_snapshot.enabled_tracks(decode((root / "config/user_tracking.json").read_bytes()))
        enrich_tracking_snapshot.assign_track_slugs(repaired, tracks, social_manifest=staged_manifest)
        public.require(repaired == [article], "social_apply_postprocessing_changed")
        public.require(not any(crawl_articles._title_fingerprint(r) == crawl_articles._title_fingerprint(article)
            or snapshot_retention.canonical_article_url(r) == snapshot_retention.canonical_article_url(article)
            for r in existing), "social_apply_same_event_review_required")
        rows = [*copy.deepcopy(existing), article]
    generated = max((snapshot["generatedAt"], record["review"]["reviewedAt"]), key=public.moment)
    result = {**copy.deepcopy(snapshot), "articles": rows, "articleCount": len(rows), "generatedAt": generated}
    result, _ = snapshot_retention.apply_retention(result)
    public.require(any(r["id"] == article["id"] for r in result["articles"]), "social_apply_retention_held")
    result["qualityGate"] = crawl_articles.evaluate_quality(result["articles"], result.get("sourceStatus", []),
                                                           crawl_articles.load_config().get("qualityGate", {}))
    public.require(result["qualityGate"]["passed"] is True, "social_apply_snapshot_quality_held")
    removed = sorted({r["id"] for r in existing} - {r["id"] for r in result["articles"]})
    metadata = {k: v for k, v in result.items() if k != "articles" and snapshot.get(k) != v}
    public.require(packet["removeArticleIds"] == removed and packet["snapshotUpdates"] == metadata,
                   "social_apply_patch_not_reproducible")
    from .prelisting_collection_report import build_report, public_summary
    tracking, registry = ((root / path).read_bytes() for path in ("config/user_tracking.json", "config/company_registry.json"))
    result_bytes = encoded(result)
    # Changing articles invalidates the old currentRun/display binding. Rebuild
    # exact snapshot counts; only the existing Pages observer may fill display.
    report = build_report(decode(tracking), decode(registry), result_bytes,
        config_sha256=hashlib.sha256(tracking).hexdigest(), registry_sha256=hashlib.sha256(registry).hexdigest())
    after = {ARTICLE_PATH: result_bytes, MANIFEST_PATH: encoded(staged_manifest), SUMMARY_PATH: encoded(public_summary(report))}
    return before, after, {"changed": True, "articleCount": len(result["articles"]), "addedArticleCount": len(result["articles"]) - len(existing),
                          "releaseId": record["releaseId"], "collectionCountsChanged": False, "displayVerificationPending": True}


def worktree_guard(root, expected_head):
    public.require((root / ".git").is_file() and not (root / ".git").is_symlink(), "social_apply_isolated_worktree_required")
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
    public.require(re.fullmatch(r"[a-f0-9]{40}", expected_head) is not None and git("rev-parse", "HEAD") == expected_head,
                   "social_apply_head_changed")
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD")
    public.require(branch not in {"main", "master"} and bool(branch), "social_apply_release_branch_required")
    public.require(not git("status", "--porcelain", "--untracked-files=no"), "social_apply_clean_worktree_required")


def stage_bundle(root, before, after, *, guard):
    """Stage all bytes first; each replacement is atomic and errors restore old bytes.

    A killed process may leave an uncommitted partial worktree, never a published
    commit. The clean-worktree guard refuses reuse until the operator resolves it.
    """
    staged, replaced = {}, []
    def temporary(path, data):
        fd, name = tempfile.mkstemp(prefix=".social-release-", dir=path.parent)
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), stat.S_IMODE(path.stat().st_mode))
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        return Path(name)
    try:
        for relative, data in after.items(): staged[relative] = temporary(root / relative, data)
        guard()
        public.require(all((root / p).read_bytes() == raw for p, raw in before.items()), "social_apply_baseline_changed")
        for relative, path in staged.items():
            os.replace(path, root / relative); replaced.append(relative)
    except BaseException:
        for relative in reversed(replaced):
            os.replace(temporary(root / relative, before[relative]), root / relative)
        raise
    finally:
        for path in staged.values(): path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--expected-packet-sha256", required=True)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        worktree_guard(ROOT, args.expected_head)
        public.require(not args.packet.is_symlink() and args.packet.stat().st_size <= 4 * 1024 * 1024, "social_apply_packet_file")
        raw = args.packet.read_bytes()
        public.require(hashlib.sha256(raw).hexdigest() == public.sha(args.expected_packet_sha256), "social_apply_packet_hash")
        before, after, report = prepare_bundle(ROOT, decode(raw))
        if args.apply and after:
            stage_bundle(ROOT, before, after, guard=lambda: worktree_guard(ROOT, args.expected_head))
        print(json.dumps({**report, "applied": bool(args.apply and after), "published": False,
                          "handoff": "review-and-commit-the-public-bundle-then-existing-PR-and-Pages"}, ensure_ascii=False, indent=2))
        return 0
    except public.ReleaseError as exc:
        code = exc.code
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError):
        code = "social_apply_input_or_io_error"
    print(json.dumps({"ok": False, "error": code, "published": False}), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
