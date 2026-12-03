"""Opt-in, process-isolated feed collection for shadow diagnostics only.

Each worker installs the normal runtime adapters, verifies the selected
source specification, and returns its in-memory candidates and audit
records to the parent. A timed-out worker is killed and reaped by
subprocess.run; unfinished candidate contents are never credited.
The production crawler and its request policies remain unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from . import article_candidate_ledger as audit
from . import crawl_articles as crawler
from . import crawl_with_innovation_listing_watchlist as entry

ROOT = Path(__file__).resolve().parents[1]
MAX_WORKERS = 2
MAX_SOURCES = 42
MAX_DEADLINE = 180
MAX_RESULT_CHARS = 16 * 1024 * 1024


def validate_deadline(seconds):
    if type(seconds) is not int or not 1 <= seconds <= MAX_DEADLINE:
        raise ValueError("source deadline must be an integer from 1 to 180 seconds")
    return seconds


def worker_capture(request):
    """Use the installed adapter for the exact frozen spec, not crawler.main."""
    from .audit_article_retention_live import plan_feed_sources
    selected = request["spec"]
    result = {}

    def run():
        specs, _ = plan_feed_sources(crawler.load_config(), [selected["id"]])
        if (len(specs) != 1 or json.dumps(specs[0], sort_keys=True)
                != json.dumps(selected, sort_keys=True)):
            raise ValueError("worker source specification changed")
        ledger = audit.CandidateLedger(request["observedAt"])
        token = audit.RAW_ACTIVE.set(ledger)
        try:
            rows, status = crawler._crawl_config_source(specs[0], request["userAgent"])
        finally:
            audit.RAW_ACTIVE.reset(token)
        result.update({
            "sourceId": selected["id"], "articles": rows, "status": status,
            "rawCandidates": ledger.raw_candidates,
            "adapterDecisions": ledger.adapter_decisions,
        })
        return 0

    # Child never runs production main or writes the parent's ledger.
    with patch.object(crawler, "main", side_effect=run):
        entry.main()
    if not result:
        raise RuntimeError("worker did not invoke capture")
    return result


def failure_status(spec, kind, seconds, deadline):
    return {
        "id": spec["id"], "name": spec.get("name", spec["id"]),
        "status": "error", "scanned": 0, "accepted": 0, "failed": 1,
        "platform": spec.get("platform", spec.get("name", spec["id"])),
        "error": kind, "attempted": True,
        "shadowIsolationFailure": kind,
        "shadowSourceDeadlineSeconds": deadline,
        "shadowSourceElapsedSeconds": seconds,
    }


def valid_result(result, source_id):
    if not isinstance(result, dict) or result.get("sourceId") != source_id:
        return False
    status = result.get("status")
    if not isinstance(status, dict) or status.get("id") != source_id:
        return False
    if status.get("status") not in {"ok", "empty", "partial", "error", "disabled"}:
        return False
    if not all(isinstance(result.get(key), list)
               and all(isinstance(row, dict) for row in result[key])
               for key in ("articles", "rawCandidates", "adapterDecisions")):
        return False
    return type(status.get("accepted")) is int and status["accepted"] == len(result["articles"])


def collect_one(spec, user_agent, observed_at, deadline):
    started = time.monotonic()
    failure = None
    result = None
    env = dict(os.environ)
    env.pop("VCIQ_CANDIDATE_LEDGER", None)
    request = {"spec": spec, "userAgent": user_agent, "observedAt": observed_at}
    try:
        process = subprocess.run(
            [sys.executable, "-m", "tools.audit_retention_isolated_sources", "--worker"],
            cwd=ROOT, env=env, input=json.dumps(request, ensure_ascii=False),
            text=True, encoding="utf-8", stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=deadline, check=False,
        )
        if process.returncode != 0:
            failure = "worker-exit-error"
        elif len(process.stdout) > MAX_RESULT_CHARS:
            failure = "worker-result-too-large"
        else:
            try:
                result = json.loads(process.stdout)
            except (ValueError, TypeError):
                failure = "invalid-worker-result"
            if failure is None and not valid_result(result, spec["id"]):
                failure = "invalid-worker-result"
    except subprocess.TimeoutExpired:
        failure = "source-deadline-exceeded"
    except (OSError, UnicodeError):
        failure = "worker-transport-error"
    seconds = round(time.monotonic() - started, 3)
    if failure:
        return {"sourceId": spec["id"], "articles": [], "rawCandidates": [],
                "adapterDecisions": [],
                "status": failure_status(spec, failure, seconds, deadline)}
    status = dict(result["status"])
    status.update(shadowSourceDeadlineSeconds=deadline,
                  shadowSourceElapsedSeconds=seconds)
    return {**result, "status": status}


def collect_isolated(specs, user_agent, ledger, deadline):
    """Bound each source separately, keep completed worker data in memory."""
    validate_deadline(deadline)
    if len(specs) > MAX_SOURCES:
        raise ValueError("isolated capture exceeds the 42-source diagnostic limit")
    incoming, statuses, errors = [], [], []
    if not specs:
        return incoming, statuses, errors
    with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(specs))) as executor:
        jobs = {}
        for spec in specs:
            print("shadow-isolated-queued " + json.dumps({
                "id": spec["id"], "adapter": spec.get("adapter", "default"),
                "deadlineSeconds": deadline,
            }), file=sys.stderr, flush=True)
            jobs[executor.submit(collect_one, spec, user_agent,
                                 ledger.observed_at, deadline)] = spec
        for future in as_completed(jobs):
            spec = jobs[future]
            result = future.result()
            status = result["status"]
            incoming.extend(result["articles"])
            ledger.raw_candidates.extend(result["rawCandidates"])
            ledger.adapter_decisions.extend(result["adapterDecisions"])
            statuses.append(status)
            if status.get("shadowIsolationFailure"):
                errors.append(spec["id"] + ": " + status["shadowIsolationFailure"])
            print("shadow-isolated-finish " + json.dumps({
                "id": spec["id"], "status": status["status"],
                "accepted": status["accepted"],
                "failure": status.get("shadowIsolationFailure"),
                "seconds": status["shadowSourceElapsedSeconds"],
            }), file=sys.stderr, flush=True)
    return incoming, sorted(statuses, key=lambda row: row["id"]), errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true", required=True)
    parser.parse_args()
    try:
        request = json.load(sys.stdin)
        # Keep adapter logs outside the machine-readable stdout response.
        with redirect_stdout(sys.stderr):
            result = worker_capture(request)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
