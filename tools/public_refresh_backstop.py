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


if __name__ == "__main__":
    print(json.dumps(check(datetime.now(UTC))))
