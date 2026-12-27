"""Check main from GitHub's runner. Never force a news crawl or write a snapshot."""
import json
import subprocess
from datetime import datetime, timedelta, timezone

API = "repos/VCIQ/VCIQ.github.io"
LIGHT = "frequent-intelligence-refresh.yml"
FULL = "scheduled-sync.yml"
UTC = timezone.utc
# The first automatic recovery took 11m24s. With checks ten minutes apart,
# reserve at least 15 minutes for queueing and the crawl on an on-time tick.
RECOVERY_AGE = timedelta(hours=2) - timedelta(minutes=10 + 15)


def github(path, *, payload=None):
    cmd = ["gh", "api", f"{API}/{path}"]
    if payload is not None:
        cmd.extend(["--method", "POST", "--input", "-", "--silent"])
    elif path.startswith("contents/"):
        cmd.extend(["-H", "Accept: application/vnd.github.raw+json"])
    result = subprocess.run(cmd, check=True, timeout=15, text=True, stdout=subprocess.PIPE,
                            input=json.dumps(payload) if payload is not None else None)
    if payload is None:
        return json.loads(result.stdout)


def check(now, api=github):
    if now.utcoffset() is None:
        raise ValueError("expected a timezone-aware clock")
    if 6 <= now.astimezone(timezone(timedelta(hours=8))).hour < 9:
        return {"status": "reserved"}
    health = api("contents/public/data/pipeline_health.json?ref=main")
    stamp = health["lastNewsCrawlAt"]
    last = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    if last.strftime("%Y-%m-%dT%H:%M:%SZ") != stamp or last > now:
        raise ValueError("invalid lastNewsCrawlAt on main")
    age = now - last
    receipt = {"lastNewsCrawlAt": stamp, "ageSeconds": int(age.total_seconds())}
    if age < RECOVERY_AGE:
        return dict(receipt, status="fresh")
    for workflow in (LIGHT, FULL):
        runs = api(f"actions/workflows/{workflow}/runs?branch=main&per_page=20")["workflow_runs"]
        if not isinstance(runs, list):
            raise ValueError("invalid Actions response")
        # Unknown, pending and waiting states block dispatch just like queued runs.
        for run in runs:
            if run["status"] != "completed":
                return dict(receipt, status="in-flight", workflow=workflow, runId=run.get("id"))
    # The target rechecks the current snapshot after acquiring the shared writer lock.
    api(f"actions/workflows/{LIGHT}/dispatches",
        payload={"ref": "main", "inputs": {"force_crawl": "false"}})
    return dict(receipt, status="dispatched")

DAILY_ZONE = timezone(timedelta(hours=8))


def timestamp(value, now):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None or stamp > now:
        raise ValueError("missing timezone or future timestamp")
    return stamp.astimezone(DAILY_ZONE)


def full_done(snapshot, now):
    audit = snapshot["refreshAudit"]
    if audit["pipelineCompleted"] is not True:
        raise ValueError("unconfirmed snapshot")
    full = timestamp(audit["lastFullRefreshAt"], now)
    crawl = timestamp(audit["lastNewsCrawlAt"], now)
    if full > crawl:
        raise ValueError("invalid full refresh clock")
    return full.date() == now.astimezone(DAILY_ZONE).date() and full.hour >= 6


def recovery_window(local):
    # The existing 06:30 full run gets first priority. No light dispatch before 09:00.
    return (6, 35) <= (local.hour, local.minute) < (9, 0)


def check_tick(now, api=github):
    """Use the existing tick to recover a missing daily run, never a failed run."""
    receipt = check(now, api)
    local = now.astimezone(DAILY_ZONE)
    if receipt["status"] != "reserved" or not recovery_window(local):
        return receipt
    slot = local.replace(hour=6, minute=30, second=0, microsecond=0)
    for workflow in (FULL, LIGHT):
        runs = api(f"actions/workflows/{workflow}/runs?branch=main&per_page=20")["workflow_runs"]
        if not isinstance(runs, list) or not runs:
            raise ValueError("missing workflow history")
        for run in runs:
            if run["status"] != "completed":
                return {"status": "in-flight", "workflow": workflow, "runId": run.get("id")}
            if workflow == FULL and timestamp(run["created_at"], now) >= slot:
                # Even a failed or cancelled request consumes the recovery attempt.
                return {"status": "daily-attempt-seen", "runId": run.get("id")}
    if full_done(api("contents/public/data/articles.json?ref=main"), now):
        return {"status": "daily-complete"}
    day = local.date().isoformat()
    api(f"actions/workflows/{FULL}/dispatches",
        payload={"ref": "main", "inputs": {"daily_recovery_date": day}})
    return {"status": "daily-recovery-requested", "date": day}


def daily_skip(snapshot, now, recovery_date):
    """Recheck the daily slot under the writer lock, including a late native run."""
    local = now.astimezone(DAILY_ZONE)
    if recovery_date and (not recovery_window(local) or recovery_date != local.date().isoformat()):
        return True
    try:
        return full_done(snapshot, now)
    except (KeyError, TypeError, ValueError):
        # A damaged clock must block recovery but not the regular full run that repairs it.
        return bool(recovery_date)


if __name__ == "__main__":
    import argparse
    import os
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--locked-daily", action="store_true")
    args = parser.parse_args()
    if args.locked_daily:
        try:
            snapshot = json.loads(Path("public/data/articles.json").read_bytes())
        except (OSError, ValueError):
            snapshot = {}
        skip = daily_skip(snapshot, datetime.now(UTC), os.environ.get("DAILY_RECOVERY_DATE", ""))
        print(json.dumps({"skipDailyCrawl": skip}))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            print(f"skip={str(skip).lower()}", file=handle)
    else:
        print(json.dumps(check_tick(datetime.now(UTC))))
