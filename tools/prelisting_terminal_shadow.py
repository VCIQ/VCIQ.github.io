"""Runner-private replay from a governed core capture to the final snapshot.

The default stage deliberately cannot write the public index. A separate
explicit staging mode is restricted to the isolated read-only validation
workflow. A separate, disabled-by-default production staging path can be tested in
this draft. It is not a publication receipt, and must not be enabled until
withdrawal, cross-run retention, and deployment acceptance are complete.
No historical/private-ledger candidates are accepted by this entrypoint.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import tempfile
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path

from . import (article_publication_gate, crawl_articles, crawl_with_wechat_registry,
               enrich_tracking_snapshot, migrate_article_entities,
               prelisting_capacity_handoff as handoff, prelisting_direct_sources,
               snapshot_retention, source_evidence, source_health_runtime,
               tracking_quality)
from .prelisting_company_scope import configured_companies, classified_company
from .prelisting_index_governance import ROOT, governance_sha256
from .prelisting_prior_publication import (capture_prior_publication,
                                           prior_publication_matches_baseline)
from .prelisting_history_recheck import recheck_prior
from .prelisting_independent_index import build_index, reviewed_stale_event_holds


def private_directory() -> Path:
    runner = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    if runner.is_relative_to(ROOT.resolve()) or ROOT.resolve().is_relative_to(runner):
        raise ValueError("runner directory must be separate from checkout")
    run = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    if not run.isdecimal() or not attempt.isdecimal():
        raise ValueError("invalid runner identity")
    path = runner / f"vciq-prelisting-shadow-{run}-{attempt}"
    if path.is_symlink():
        raise ValueError("invalid private directory")
    return path


def _write_new(path: Path, value: dict) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, separators=(",", ":"))
        out.flush()
        os.fsync(out.fileno())


def stage_verified_index(path: Path, result: dict, final_bytes: bytes, *,
                         read_snapshot, read_policy) -> None:
    """Atomic staging for isolated validation, never a production authorization.

    The caller must pass a freshly replayed result, not a file from an earlier
    run. Check both inputs again immediately before replacing the staged file.
    """
    if (result.get("snapshotSha256") != hashlib.sha256(final_bytes).hexdigest()
            or result.get("governanceSha256") != read_policy()
            or read_snapshot() != final_bytes):
        raise ValueError("staged index inputs changed")
    raw = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError("staged index exceeds byte safety ceiling")
    fd, name = tempfile.mkstemp(prefix=".prelisting-index-", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        if read_snapshot() != final_bytes or read_policy() != result["governanceSha256"]:
            raise ValueError("staged index inputs changed")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def make_handoff(capture: dict, core: bytes, policy: str, baseline: str, *,
                 prior_publication: dict | None = None) -> dict:
    handoff._checked_core(capture, core)
    value = {"version": 1, "capture": capture,
            "core": base64.b64encode(core).decode("ascii"),
            "policy": policy, "baseline": baseline}
    if prior_publication is not None:
        if prior_publication.get("baselineBlob") != baseline:
            raise ValueError("prior publication baseline changed")
        value["priorPublication"] = prior_publication
    return {**value, "handoffSha256": _digest(value)}


def _digest(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def _observed_at(row: dict, observed: datetime) -> bool:
    try:
        actual = datetime.fromisoformat(str(row.get("lastVerifiedAt", "")).replace("Z", "+00:00"))
        return actual.tzinfo is not None and actual == observed
    except ValueError:
        return False


def _new_rows_withheld(payload: dict) -> set[str]:
    """Preserve the existing batch publication hold even if health later recovers."""
    return {str(s.get("id") or s.get("sourceId") or "")
            for s in payload.get("sourceStatus", [])
            if s.get("status") == "disabled" or s.get("publicationWithheld") is True}


def _fresh_direct(row: dict, observed: datetime, now: datetime) -> bool:
    """A fresh verification marker alone cannot substitute for fresh body evidence."""
    if not _observed_at(row, observed) or not prelisting_direct_sources.verified_company_attribution(row):
        return False
    try:
        actual = datetime.fromisoformat(row["collectionEvidence"]["observedAt"].replace("Z", "+00:00"))
        return actual.tzinfo is not None and observed <= actual <= now
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def build_shadow(envelope: dict, final_bytes: bytes, *, baseline: str,
                 policy: str, final_policy: str, day: date, tracking: dict,
                 companies, company_route_slugs: set[str], quarantined: set[str],
                 now: datetime | None = None) -> dict:
    if (envelope.get("handoffSha256") != _digest({k: v for k, v in envelope.items()
                                                if k != "handoffSha256"})
            or envelope.get("version") != 1 or envelope.get("policy") != policy
            or envelope.get("baseline") != baseline):
        raise ValueError("capture input versions changed")
    core_bytes = base64.b64decode(envelope["core"], validate=True)
    capture = envelope["capture"]
    core = handoff._checked_core(capture, core_bytes)
    observed = datetime.fromisoformat(capture["observedAt"].replace("Z", "+00:00"))
    now = now if now is not None else datetime.now(timezone.utc)
    if observed.tzinfo is None or not 0 <= (day - observed.date()).days <= 1:
        raise ValueError("capture is not from the current refresh window")
    final = json.loads(final_bytes)
    if snapshot_retention.validate_retention(final):
        raise ValueError("terminal retention failed")
    # Only the directly verified, freshly observed subset is tested here. Do
    # not extend this replay to old publications or other source adapters until
    # their terminal removal and source-status rules are proven.
    prepared = handoff.prepare_capacity_rows(capture, core_bytes, tracking=tracking,
                    company_route_slugs=company_route_slugs, companies=companies)
    disabled = {s["id"] for s in final.get("sourceStatus", [])
                if s.get("status") == "disabled"}
    # The snapshot may keep previously published rows from a quarantined source
    # under the existing policy. Independent capacity rows do not get that
    # exception. Honor any hold recorded during the core or terminal batch.
    blocked_new = disabled | quarantined | _new_rows_withheld(core) | _new_rows_withheld(final)
    candidates = [r for r in prepared["rows"]
                  if r.get("sourceId") not in blocked_new
                  and _fresh_direct(r, observed, now)]
    keys = {handoff._identity(r) for r in candidates}
    combined = deepcopy(final)
    combined["articles"].extend(deepcopy(candidates))
    combined["articleCount"] = len(combined["articles"])
    migrated, _ = migrate_article_entities.migrate(combined, tracking,
                   company_route_slugs=company_route_slugs, remove_invalid_dates=True)
    enriched = enrich_tracking_snapshot.enrich(migrated, tracking)
    eligible = source_evidence.enrich_article_sources([r for r in enriched["articles"]
                   if crawl_with_wechat_registry._publishable_article(r)])
    approved, _ = article_publication_gate.filter_publishable_articles(eligible)
    rows = []
    for r in approved:
        if (handoff._identity(r) not in keys or not classified_company(r, companies)
                or r.get("sourceId") in blocked_new
                or not _fresh_direct(r, observed, now)
                or any(tracking_quality._same_event(r, current) for current in final["articles"])
                or any(tracking_quality._same_event(r, previous) for previous in rows)):
            continue
        rows.append(r)
    stale_ids, stale_urls = reviewed_stale_event_holds(day)
    return build_index(final_bytes, approved_capacity_rows=rows, companies=companies,
                       as_of=day, governance_sha256=final_policy,
                       blocked_ids=stale_ids, blocked_urls=stale_urls,
                       disabled_sources=disabled)


def capture_cli(mode: str, baseline: str, crawler_args: list[str]) -> int:
    sys.argv = [sys.argv[0], *crawler_args]
    try:
        directory = private_directory()
        directory.mkdir(mode=0o700)
        policy = governance_sha256(include_health=False)
    except FileExistsError:
        # Never run a refresh that could subsequently consume an older
        # handoff from the very same run/attempt directory.
        raise ValueError("duplicate independent index capture attempt")
    except (OSError, ValueError, KeyError, TypeError):
        # Only a preflight failure may fall back to the original crawler.
        # Never run a second crawl after the first one has started.
        print("Independent index shadow preflight unavailable; continuing ordinary refresh.")
        return handoff.governed_entrypoint(mode).main()
    prior = None
    if os.environ.get("VCIQ_PRELISTING_INDEX_PUBLISH") == "true":
        try:
            _require_production_stage_context()
            prior = capture_prior_publication(baseline)
        except Exception:
            print("Independent index prior publication unavailable; no history handoff.")
    code, captured, core = handoff.capture_governed_refresh(mode, strict=False)
    if code != 0:
        return code
    try:
        if not captured or governance_sha256(include_health=False) != policy:
            print("Independent index shadow: input changed, no handoff")
            return 0
        if prior is not None:
            try:
                day = datetime.now(timezone.utc).date()
                stale_ids, stale_urls = reviewed_stale_event_holds(day)
                prior["currentOriginalRecheck"] = recheck_prior(
                    prior, captured, json.loads(core), day,
                    blocked_sources=source_health_runtime.load_publication_quarantine(),
                    blocked_ids=stale_ids, blocked_urls=stale_urls)
            except Exception:
                print("Independent index prior original evidence unavailable; no history restoration.")
        _write_new(directory / "handoff.json", make_handoff(captured, core, policy, baseline,
                                                           prior_publication=prior))
    except (OSError, ValueError, KeyError, TypeError):
        print("Independent index shadow handoff unavailable; ordinary refresh succeeded.")
    return 0


def index_receipt(raw: bytes, final_bytes: bytes, policy: str) -> dict:
    """Report exact runner-private index bytes and same-snapshot coverage.

    No article content, URL, or private candidate data is emitted by this receipt.
    A count of capacity companies is not the net increase over the snapshot.
    """
    result = json.loads(raw)
    snapshot_sha = hashlib.sha256(final_bytes).hexdigest()
    if (result.get("snapshotSha256") != snapshot_sha
            or result.get("governanceSha256") != policy
            or result.get("articleCount") != len(result["rows"])):
        raise ValueError("terminal receipt inputs changed")
    by_origin = {origin: [r for r in result["rows"] if r["origin"] == origin]
                 for origin in ("snapshot", "capacity", "history")}
    if sum(map(len, by_origin.values())) != len(result["rows"]):
        raise ValueError("unknown index row origin")
    company_sets = {origin: {r["company"] for r in rows}
                    for origin, rows in by_origin.items()}
    snapshot_companies = company_sets["snapshot"]
    all_companies = set().union(*company_sets.values())
    return {"shadowOnly": True, "snapshotSha256": snapshot_sha,
            "indexSha256": hashlib.sha256(raw).hexdigest(),
            "governanceSha256": policy, "indexBytes": len(raw),
            "articleCount": result["articleCount"], "companyCount": len(all_companies),
            "snapshotCount": len(by_origin["snapshot"]),
            "snapshotCompanyCount": len(snapshot_companies),
            "capacityCount": len(by_origin["capacity"]),
            "capacityCompanyCount": len(company_sets["capacity"]),
            "capacityOnlyCompanyCount": len(company_sets["capacity"] - snapshot_companies),
            "historyCount": len(by_origin["history"]),
            "historyCompanyCount": len(company_sets["history"])}


def _require_production_stage_context() -> None:
    """Only the existing main writers may prepare a production index.

    A staging receipt is never a repository push or deployment receipt.
    Keep this opt-in disabled until all #696 release gates are accepted.
    """
    if (os.environ.get("VCIQ_PRELISTING_INDEX_PUBLISH") != "true"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_WORKFLOW") not in {
                "Refresh public intelligence", "Refresh public intelligence every two hours"}
            or os.environ.get("GITHUB_EVENT_NAME") not in {"schedule", "push", "workflow_dispatch"}):
        raise ValueError("production index staging requires an opted-in main refresh writer")


def terminal_cli(baseline: str, label: str, *, stage_index: bool = False,
                 stage_production: bool = False, baseline_ref: str | None = None) -> int:
    if stage_index and stage_production:
        raise ValueError("index staging modes are mutually exclusive")
    if stage_production:
        _require_production_stage_context()
        if (not isinstance(baseline_ref, str) or len(baseline_ref) != 40
                or any(c not in "0123456789abcdef" for c in baseline_ref)):
            raise ValueError("production replay requires exact pre-write baseline commit")
    if stage_index and (os.environ.get("GITHUB_WORKFLOW") != "Validate article rolling retention (shadow only)"
                        or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"):
        raise ValueError("index staging is restricted to the isolated read-only validation workflow")
    directory = private_directory()
    envelope = json.loads((directory / "handoff.json").read_text(encoding="utf-8"))
    final_bytes = crawl_articles.OUTPUT_PATH.read_bytes()
    policy = governance_sha256(include_health=False)
    final_policy = governance_sha256()
    tracking = json.loads((ROOT / "config/user_tracking.json").read_text(encoding="utf-8"))
    result = build_shadow(envelope, final_bytes, baseline=baseline, policy=policy,
                          final_policy=final_policy, day=datetime.now(timezone.utc).date(),
                          tracking=tracking, companies=configured_companies(),
                          company_route_slugs=migrate_article_entities.load_company_route_slugs(),
                          quarantined=source_health_runtime.load_publication_quarantine())
    if (crawl_articles.OUTPUT_PATH.read_bytes() != final_bytes
            or governance_sha256() != final_policy):
        raise ValueError("terminal inputs changed during replay")
    private_index = directory / f"index-{label}.json"
    _write_new(private_index, result)
    private_bytes = private_index.read_bytes()
    receipt = index_receipt(private_bytes, final_bytes, final_policy)
    # Prior publication is not current eligibility. Keep counts separate.
    prior = envelope.get("priorPublication")
    if prior is not None and not prior_publication_matches_baseline(prior, baseline, baseline_ref):
        # Do not relabel a stale prior proof as current evidence. The newly
        # verified capacity rows remain independent of this historical proof.
        receipt["priorPublicationHoldReason"] = "pre-write-baseline-or-index-changed"
        prior = None
    if prior is not None:
        receipt["priorPublicationProof"] = {
            k: prior[k] for k in ("sourceSha", "runId", "snapshotSha256", "indexSha256",
                                  "governanceSha256", "baselineBlob", "indexBlob")}
        receipt["priorPublicationCandidateCount"] = len(prior["rows"])
        receipt["priorPublicationCurrentEligibilityVerified"] = False
        if "currentOriginalRecheck" in prior:
            recheck = prior["currentOriginalRecheck"]
            receipt["priorOriginalRecheck"] = {
                "attemptCount": recheck["attemptCount"],
                "outcomes": recheck["outcomes"],
                "matchingOriginalCount": len(recheck["matchedRows"]),
                "currentWithdrawalVerified": False,
            }
    if stage_index or stage_production:
        staged = ROOT / "public/data/prelisting_independent_index.json"
        stage_verified_index(staged, result, final_bytes,
                             read_snapshot=crawl_articles.OUTPUT_PATH.read_bytes,
                             read_policy=governance_sha256)
        if staged.read_bytes() != private_bytes:
            raise ValueError("staged index differs from verified private bytes")
    if stage_production:
        receipt.update(shadowOnly=False, productionStaged=True,
                       publicationVerified=False, deploymentVerified=False)
    print(json.dumps(receipt))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("full", "frequent", "terminal"))
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--label", default="initial")
    parser.add_argument("--baseline-ref")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument("--stage-index", action="store_true")
    stage.add_argument("--stage-production-index", action="store_true")
    args, crawler_args = parser.parse_known_args()
    if not args.baseline or not all(c in "0123456789abcdef" for c in args.baseline) or len(args.baseline) != 40:
        parser.error("invalid baseline blob")
    if args.phase == "terminal":
        if crawler_args or not args.label.isalnum():
            parser.error("invalid terminal arguments")
        return terminal_cli(args.baseline, args.label, stage_index=args.stage_index,
                            stage_production=args.stage_production_index, baseline_ref=args.baseline_ref)
    if args.stage_index or args.stage_production_index:
        parser.error("staging is only permitted after terminal replay")
    return capture_cli(args.phase, args.baseline, crawler_args)


if __name__ == "__main__":
    raise SystemExit(main())
