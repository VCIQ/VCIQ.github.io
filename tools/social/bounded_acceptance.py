"""One explicit, stopped-by-default collection; immutable evidence for later review.

No relocation pointers, login automation, scheduler installation, publication, or
implicit retry. Preview is read-only. Each --live invocation can collect one
registered keyword on one platform and always restores the coordinator stop.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from .batch import ROOT, MAX_LINE, decode, private_root, read_batch, read_private
from .contracts import PLATFORMS, ContractError, digest, load_json, validate
from .guard import GuardError, assert_unchanged, output_path, protected_snapshot, runtime_paths
from .planning_cli import revision
from .policy import DEFAULT_POLICY, load_policy
from .query_compile import compile_query
from .query_registry import QueryRegistry, build_query_registry
from .review_cli import registry_input
from .scheduler import instant, plan_jobs, utc
from .scheduler_state import read_state
from .shadow_run import Coordinator, code
from .shadow_state import STOP_FILE, load, run_prefix, save, require_stop_owner
from .wechat_runner import atomic_json

MAX_INVOCATIONS = 1000


def campaign_prefix(campaign):
    if not isinstance(campaign, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", campaign):
        raise ContractError("acceptance_campaign_name")
    return "acceptance/" + campaign


def private_input(root, path, roots):
    selected = Path(path)
    try:
        relative = selected.relative_to(root).as_posix()
    except ValueError:
        raise GuardError("acceptance_input_outside_state") from None
    if output_path(root, relative, repo_roots=roots) != selected:
        raise GuardError("acceptance_input_outside_state")
    return read_private(root, relative, roots, maximum=MAX_LINE)


def bounded_policy(source, cadence_hours):
    if type(cadence_hours) is not int or not 1 <= cadence_hours <= 168:
        raise ContractError("acceptance_cadence_hours")
    policy = copy.deepcopy(source)
    policy["budget"].update(jobsPerPlatformPerRun=1, pagesPerJob=1, recordsPerJob=1,
        wallSecondsPerJob=min(120, source["budget"]["wallSecondsPerJob"]))
    # This affects the next successful sample only; an existing nextDueAt is
    # respected by both planning and claiming, and failures keep their backoff.
    policy["cadenceHours"] = {key: cadence_hours for key in source["cadenceHours"]}
    return validate(policy, expected_kind="discovery_policy")


def keyword_registry(tracking, policy, platform, keyword, provider):
    full = build_query_registry(tracking, policy, platforms=(platform,), providers=(provider,))
    compiled = compile_query(platform, provider if platform == "wechat" else "mediacrawler", keyword)
    selected = tuple(row for row in full.entries if row["query"]["text"] == compiled and not row["excludedReason"])
    if len(selected) != 1:
        raise ContractError("acceptance_keyword_not_registered")
    return QueryRegistry(selected, full.terms, full.scope)


def run_once(*, state_dir, runtime_file, platform, keyword, campaign, live=False,
             tracking_file=ROOT / "config/user_tracking.json", policy_file=DEFAULT_POLICY,
             cadence_hours=1, provider="sogou-weixin", python=None, grant_file=None, clock=None):
    clock = clock or (lambda: datetime.now(UTC))
    started = clock()
    if platform not in PLATFORMS:
        raise ContractError("acceptance_platform")
    prefix = campaign_prefix(campaign)
    root = private_root(state_dir, (ROOT,))
    require_stop_owner(root, (ROOT,))
    raw_runtime = private_input(root, runtime_file, (ROOT,))
    baseline = validate(decode(raw_runtime), expected_kind="runtime_config")
    if baseline["enabled"] or any(row["enabled"] for row in baseline["platforms"].values()):
        raise ContractError("acceptance_disabled_baseline_required")
    if runtime_paths(baseline, repo_root=ROOT, runtime_file=runtime_file) != root:
        raise GuardError("state_directory_mismatch")
    roots = (ROOT, *([Path(baseline["mediacrawlerDir"])] if baseline["mediacrawlerDir"] else []))
    private_root(root, roots)
    if read_private(root, STOP_FILE, roots, maximum=MAX_LINE) != b'{"stop":true}\n':
        raise ContractError("bounded_stop_marker_required")
    tracking = load_json(tracking_file)
    policy = bounded_policy(load_policy(policy_file), cadence_hours)
    registry = keyword_registry(tracking, policy, platform, keyword, provider)
    snapshot = read_state(root, repo_roots=roots)
    config_hash = digest({"tracking": tracking, "policy": policy})
    plan = plan_jobs(registry, snapshot, started, policy, vciq_commit=revision(ROOT),
        config_hash=config_hash, upstream_commit=load_json(ROOT / "workers/mediacrawler/upstream.lock.json")["commit"])
    coordinator = Coordinator(root, roots=roots, clock=clock)
    if coordinator.unfinished():
        raise ContractError("shadow_recovery_required")
    active = copy.deepcopy(baseline)
    active.update(enabled=True, interactiveAuthAllowed=False)
    for name in PLATFORMS:
        active["platforms"][name]["enabled"] = name == platform
    query_id = registry.entries[0]["queryId"]
    decision = {"ok": True, "status": "ready" if plan["jobs"] else "idle", "liveExecuted": False,
        "writesPerformed": False, "platform": platform, "queryId": query_id,
        "mode": "shadow", "publish": False, "plannedJobs": len(plan["jobs"]),
        "limits": {"jobs": 1, "pages": 1, "records": 1, "jobWallSeconds": policy["budget"]["wallSecondsPerJob"],
            "runWallSeconds": 150}, "cadenceHours": cadence_hours,
        "nextDueAt": snapshot["queries"].get(query_id, {}).get("nextDueAt"),
        "pauseReason": snapshot["platforms"].get(platform, {}).get("pauseReason"),
        "pauseUntil": snapshot["platforms"].get(platform, {}).get("pauseUntil"),
        "authentication": "checked_by_worker_on_each_live_run", "stopRequested": True}
    grant = None
    if platform == "wechat" and grant_file is not None:
        grant = decode(private_input(root, grant_file, roots))
    if not live:
        # Verifies paths/pinned code only. It does not assert session validity.
        if platform != "wechat" and plan["jobs"]:
            from .worker import preflight
            preflight(active, policy, live=True, runtime_file=runtime_file, python_executable=python, platform=platform)
        decision["requestGrantRequired"] = platform == "wechat" and grant is None
        return decision
    if platform == "wechat" and plan["jobs"] and grant is None:
        raise ContractError("wechat_request_grant_required")
    invocation = str(uuid4())
    destination = prefix + "/" + invocation
    run_id = plan["jobs"][0]["runId"] if plan["jobs"] else None
    before = protected_snapshot(ROOT)
    intent = {"schemaVersion": 1, "campaign": campaign, "invocationId": invocation,
        "invocationMode": "explicit_once", "startedAt": utc(started), "platform": platform,
        "queryId": query_id, "runId": run_id, "vciqCommit": plan["vciqCommit"],
        "configHash": config_hash, "sourceRuntimeHash": hashlib.sha256(raw_runtime).hexdigest(),
        "cadenceHours": cadence_hours, "limits": decision["limits"]}
    save(root, destination + "/intent.json", intent, roots, exclusive=True)
    temp_runtime = output_path(root, destination + "/runtime.json", repo_roots=roots)
    result = {**decision, "status": "blocked", "ok": False, "writesPerformed": True}
    controls_unchanged = False
    try:
        if plan["jobs"]:
            if platform != "wechat":
                from .worker import preflight
                preflight(active, policy, live=True, runtime_file=runtime_file, python_executable=python, platform=platform)
            companies = registry_input(root, roots)
            atomic_json(root, destination + "/runtime.json", active, roots=roots)
            result = coordinator.run(plan, registry, policy, companies, runtime=active, runtime_file=temp_runtime,
                live=True, python=python, grant=grant, wall_seconds=150, resume_once=True)
        else:
            result = {**decision, "writesPerformed": True}
    except Exception as exc:
        # A storage failure can escape after the collector started. Read its
        # durable journal; never describe an unknown execution as zero traffic.
        executed = False
        if run_id:
            journal_path = run_prefix(run_id) + "/journal.json"
            try:
                if output_path(root, journal_path, repo_roots=roots).exists():
                    executed = load(root, journal_path, roots)["collectorInvocations"] > 0
            except (ContractError, GuardError, OSError, KeyError):
                executed = None
        result = {"ok": False, "status": "blocked", "error": code(exc), "liveExecuted": executed,
            "pipelineComplete": False, "mode": "shadow", "publish": False}
    finally:
        # Never alter the source runtime. The per-invocation runtime is disabled
        # even when preflight, collection or storage fails.
        if temp_runtime.exists():
            disabled = copy.deepcopy(active)
            disabled["enabled"] = False
            for row in disabled["platforms"].values():
                row["enabled"] = False
            atomic_json(root, destination + "/runtime.json", disabled, roots=roots)
        controls_unchanged = private_input(root, runtime_file, roots) == raw_runtime
        assert_unchanged(before, repo_root=ROOT)
    try:
        stop_restored = read_private(root, STOP_FILE, roots, maximum=MAX_LINE) == b'{"stop":true}\n'
    except (ContractError, GuardError, OSError):
        stop_restored = False
    receipt = {"schemaVersion": 1, "invocationId": invocation, "runId": run_id,
        "completedAt": utc(clock()), "stopRestored": stop_restored,
        "sourceRuntimeUnchanged": controls_unchanged, "productionChanged": False, "result": result}
    save(root, destination + "/receipt.json", receipt, roots, exclusive=True)
    return {**result, "invocationId": invocation, "stopRequested": stop_restored,
        "sourceRuntimeUnchanged": controls_unchanged, "receiptPath": destination + "/receipt.json",
        "ok": bool(result.get("ok")) and stop_restored and controls_unchanged}


def summarize(*, state_dir, campaign, days=7, now=None):
    """Read retained batches; no receipt replay is counted as a fresh sample."""
    now = now or datetime.now(UTC)
    if type(days) is not int or not 1 <= days <= 30:
        raise ContractError("acceptance_observation_days")
    root = private_root(state_dir, (ROOT,))
    roots = (ROOT,)
    parent = output_path(root, campaign_prefix(campaign) + "/.check", repo_roots=roots).parent
    children = sorted(parent.iterdir()) if parent.exists() else []
    if len(children) > MAX_INVOCATIONS:
        raise ContractError("acceptance_history_limit")
    rows, seen_runs, seen_attempts = [], set(), set()
    for child in children:
        # UUID validation also rejects unrelated directories and symlinks.
        run_prefix(child.name)
        if child.is_symlink() or not child.is_dir():
            raise GuardError("acceptance_history_directory")
        relative = campaign_prefix(campaign) + "/" + child.name
        intent = load(root, relative + "/intent.json", roots)
        if intent["campaign"] != campaign or intent["invocationId"] != child.name:
            raise ContractError("acceptance_history_identity")
        stamp = instant(intent["startedAt"])
        if stamp > now:
            raise ContractError("acceptance_future_sample")
        row = {"invocationId": child.name, "platform": intent["platform"], "startedAt": utc(stamp),
            "status": "interrupted", "observations": 0, "queryId": intent["queryId"]}
        receipt_path = relative + "/receipt.json"
        if output_path(root, receipt_path, repo_roots=roots).exists():
            receipt = load(root, receipt_path, roots)
            if receipt["invocationId"] != child.name or receipt["runId"] != intent["runId"]:
                raise ContractError("acceptance_history_identity")
            completed = instant(receipt["completedAt"])
            if completed < stamp or completed > now:
                raise ContractError("acceptance_sample_time")
            result = receipt["result"]
            row["status"] = "idle" if result.get("status") == "idle" else "failed"
            run_id = intent["runId"]
            if run_id is not None:
                if run_id in seen_runs:
                    raise ContractError("acceptance_duplicate_run")
                seen_runs.add(run_id)
            if (run_id and result.get("pipelineComplete") and result.get("liveExecuted")
                    and not result.get("replayed") and result.get("receiptJobs") == 1):
                saved_report = load(root, run_prefix(run_id) + "/report.json", roots)
                if saved_report != result:
                    raise ContractError("acceptance_report_changed")
                batch = read_batch(root, run_prefix(run_id) + "/batch", repo_roots=roots)
                jobs, receipts, observations = (batch.records(name) for name in
                    ("jobs.jsonl", "query_receipts.jsonl", "observations.jsonl"))
                if len(jobs) != 1 or len(receipts) != 1:
                    raise ContractError("acceptance_batch_cardinality")
                job, query_receipt = jobs[0], receipts[0]
                if (job["runId"] != run_id or job["queryId"] != intent["queryId"]
                        or job["platform"] != intent["platform"] or job["attemptId"] in seen_attempts
                        or batch.fingerprint != result["manifestHash"]):
                    raise ContractError("acceptance_batch_identity")
                seen_attempts.add(job["attemptId"])
                row["receiptStatus"] = query_receipt["status"]
                row["observations"] = len(observations)
                if (result.get("ok") and receipt["stopRestored"] and receipt["sourceRuntimeUnchanged"]
                        and query_receipt["status"] in {"ok", "empty"}):
                    row["status"] = "stored" if observations else "empty"
        rows.append(row)
    rows.sort(key=lambda row: (row["startedAt"], row["invocationId"]))
    platforms = {}
    for platform in PLATFORMS:
        samples = [row for row in rows if row["platform"] == platform]
        if not samples:
            continue
        first, last = instant(samples[0]["startedAt"]), instant(samples[-1]["startedAt"])
        successes = [row for row in samples if row["status"] in {"stored", "empty"}]
        window_end = first + timedelta(days=days)
        covered = sorted({int((instant(row["startedAt"]) - first).total_seconds() // 86400)
            for row in successes if instant(row["startedAt"]) < window_end})
        complete = now >= window_end and covered == list(range(days))
        counts = Counter(row["status"] for row in samples)
        platforms[platform] = {"invocations": len(samples), "successfulStoredRuns": len(successes),
            "runsWithContent": counts["stored"], "emptyRuns": counts["empty"], "failedRuns": counts["failed"],
            "idleRuns": counts["idle"], "interruptedRuns": counts["interrupted"],
            "observations": sum(row["observations"] for row in samples), "firstSampleAt": utc(first),
            "lastSampleAt": utc(last), "observedSpanHours": round((last - first).total_seconds() / 3600, 3),
            "successfulUtcDates": sorted({instant(row["startedAt"]).date().isoformat() for row in successes}),
            "completeElapsedDays": max(0, int((now - first).total_seconds() // 86400)),
            "coveredDailySlots": covered, "requiredDailySlots": days, "dailyWindowComplete": complete,
            "stabilityPass": complete and not counts["failed"] and not counts["interrupted"],
            "windowEndsAt": utc(window_end)}
    return {"ok": True, "campaign": campaign, "asOf": utc(now), "platforms": platforms,
        "samples": rows, "scheduledSamplesAttested": False, "liveExecuted": False,
        "writesPerformed": False, "crossPlatformEventAcceptance": "requires_evidence_review"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Read-only preview unless --live is supplied")
    run.add_argument("--runtime-config", type=Path, required=True)
    run.add_argument("--platform", choices=PLATFORMS, required=True)
    run.add_argument("--keyword", required=True)
    run.add_argument("--config", type=Path, default=ROOT / "config/user_tracking.json")
    run.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    run.add_argument("--cadence-hours", type=int, default=1)
    run.add_argument("--wechat-provider", choices=("sogou-weixin", "bing-rss"), default="sogou-weixin")
    run.add_argument("--budget-file", type=Path)
    run.add_argument("--python", type=Path)
    run.add_argument("--live", action="store_true")
    summary = commands.add_parser("summary", help="Read and verify retained invocation/batch evidence")
    summary.add_argument("--days", type=int, default=7)
    for command in (run, summary):
        command.add_argument("--state-dir", type=Path, required=True)
        command.add_argument("--campaign", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "summary":
            result = summarize(state_dir=args.state_dir, campaign=args.campaign, days=args.days)
        else:
            result = run_once(state_dir=args.state_dir, runtime_file=args.runtime_config,
                platform=args.platform, keyword=args.keyword, campaign=args.campaign, live=args.live,
                tracking_file=args.config, policy_file=args.policy, cadence_hours=args.cadence_hours,
                provider=args.wechat_provider, python=args.python, grant_file=args.budget_file)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result.get("ok") else 2
    except (ContractError, GuardError, OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": code(exc), "mode": "shadow", "publish": False}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
