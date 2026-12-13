#!/usr/bin/env python3
"""Decide whether the lightweight public-intelligence crawl is actually due."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ARTICLES_PATH = ROOT / "public" / "data" / "articles.json"
MIN_CRAWL_AGE_MINUTES = 90
TAIPEI = ZoneInfo("Asia/Taipei")
FULL_REFRESH_RESERVATION_START_HOUR = 6
FULL_REFRESH_RESERVATION_END_HOUR = 9


def _parse_timestamp(value: Any) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def last_news_crawl_at(payload: dict[str, Any]) -> str:
    audit = payload.get("refreshAudit")
    if not isinstance(audit, dict):
        return ""
    explicit = str(audit.get("lastNewsCrawlAt") or "").strip()
    if explicit:
        return explicit

    # Backward-compatible fallback for snapshots produced before the
    # dedicated source-crawl clock existed. Only a completed full/frequent
    # pipeline can establish freshness; generic generatedAt is deliberately
    # ignored because derived-data jobs also change it.
    if audit.get("pipelineCompleted") is not True:
        return ""
    if str(audit.get("mode") or "") not in {"full", "frequent"}:
        return ""
    stages = audit.get("stages")
    if isinstance(stages, list) and stages and "core-and-tracking-sources" not in stages:
        return ""
    return str(audit.get("completedAt") or "").strip()


def last_full_refresh_at(payload: dict[str, Any]) -> str:
    audit = payload.get("refreshAudit")
    if not isinstance(audit, dict):
        return ""
    explicit = str(audit.get("lastFullRefreshAt") or "").strip()
    if explicit:
        return explicit

    # Backward compatibility for a snapshot whose latest audit is itself a
    # completed full refresh from before lastFullRefreshAt was introduced.
    if audit.get("pipelineCompleted") is True and str(audit.get("mode") or "") == "full":
        return str(audit.get("completedAt") or "").strip()
    return ""


def _awaiting_daily_full_refresh(payload: dict[str, Any], current: datetime) -> bool:
    local_now = current.astimezone(TAIPEI)
    if local_now.hour < FULL_REFRESH_RESERVATION_START_HOUR:
        return False
    if local_now.hour >= FULL_REFRESH_RESERVATION_END_HOUR:
        # The daily full refresh owns the early-morning window, but a failed or
        # delayed full refresh must not freeze lightweight intelligence for the
        # rest of the day. Fail open once the reservation window expires.
        return False

    raw = last_full_refresh_at(payload)
    last_full = _parse_timestamp(raw)
    if last_full is not None:
        return last_full.astimezone(TAIPEI).date() != local_now.date()

    # During rollout there may be no durable full-refresh marker yet because a
    # frequent refresh replaced the old audit object. Treat that the same as a
    # missing daily full refresh while the reservation window is active.
    return True


def evaluate_due(
    payload: dict[str, Any],
    *,
    event_name: str,
    force: bool = False,
    now: datetime | None = None,
    min_age_minutes: int = MIN_CRAWL_AGE_MINUTES,
) -> dict[str, Any]:
    raw = last_news_crawl_at(payload)
    full_raw = last_full_refresh_at(payload)
    current = (now or datetime.now(UTC)).astimezone(UTC)

    # workflow_dispatch is also used by automatic workflow handoffs. It must
    # not imply a forced crawl by itself; only the explicit force input may
    # bypass the shared reservation and freshness gates.
    if force:
        return {
            "due": True,
            "ageMinutes": 0,
            "lastNewsCrawlAt": raw,
            "lastFullRefreshAt": full_raw,
            "reason": "forced-dispatch",
        }

    if _awaiting_daily_full_refresh(payload, current):
        return {
            "due": False,
            "ageMinutes": -1,
            "lastNewsCrawlAt": raw,
            "lastFullRefreshAt": full_raw,
            "reason": "awaiting-daily-full-refresh",
        }

    last = _parse_timestamp(raw)
    if last is None:
        return {
            "due": True,
            "ageMinutes": -1,
            "lastNewsCrawlAt": raw,
            "lastFullRefreshAt": full_raw,
            "reason": "missing-news-crawl-audit",
        }

    age_minutes = max(0, int((current - last).total_seconds() // 60))
    return {
        "due": age_minutes >= min_age_minutes,
        "ageMinutes": age_minutes,
        "lastNewsCrawlAt": raw,
        "lastFullRefreshAt": full_raw,
        "reason": "age-threshold",
    }


def tracking_recovery_state() -> str:
    """Recognize only the Pages validator's stale-tracking recovery case."""
    result = subprocess.run(
        ["node", "scripts/validate-tracking-snapshot.mjs"],
        cwd=ROOT, capture_output=True, text=True, timeout=60, check=False,
    )
    if result.returncode == 0 and result.stdout.startswith("Tracking snapshot valid:"):
        return "current"
    lines = [line for line in (result.stdout + "\n" + result.stderr).splitlines()
             if line.strip()]
    stale = "tracking configuration is newer than the article snapshot"
    missing = "missing crawler coverage record"
    if (result.returncode == 1 and any(stale in line for line in lines)
            and all(line.startswith("TRACKING_SNAPSHOT_ERROR:")
                    and (stale in line or missing in line) for line in lines)):
        return "stale"
    raise RuntimeError("Tracking recovery validator failed outside the recognized stale-input case")


def evaluate_dispatch_due(payload: dict[str, Any], *, event_name: str, force: bool,
                          recovery: bool, rolling: bool, require_ledger: bool,
                          ref: str, now: datetime | None = None) -> dict[str, Any]:
    result = evaluate_due(payload, event_name=event_name, force=force, now=now)
    if not recovery:
        return result
    if event_name != "workflow_dispatch" or ref != "refs/heads/main" or not force:
        raise ValueError("Tracking recovery requires an explicit forced dispatch on main")
    # Audited/rolling recovery must still produce its own verified ledger.
    if rolling or require_ledger:
        return result
    if tracking_recovery_state() == "current":
        # The request is satisfied. Preserve the real clock and report a no-op.
        ordinary = evaluate_due(payload, event_name=event_name, now=now)
        return {**ordinary, "due": False, "reason": "tracking-snapshot-already-current"}
    return result


def main() -> int:
    payload = json.loads(ARTICLES_PATH.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise SystemExit("article snapshot must be an object")
    result = evaluate_dispatch_due(
        payload,
        event_name=os.environ.get("EVENT_NAME", ""),
        force=_env_flag("FORCE_CRAWL"),
        recovery=_env_flag("RECHECK_TRACKING_SNAPSHOT"),
        rolling=_env_flag("VCIQ_ROLLING_RETENTION_ENABLED"),
        require_ledger=_env_flag("REQUIRE_CANDIDATE_LEDGER"),
        ref=os.environ.get("GITHUB_REF", ""),
    )
    print(json.dumps(result, ensure_ascii=False))
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"due={str(result['due']).lower()}\n")
            output.write(f"age_minutes={result['ageMinutes']}\n")
            output.write(f"last_news_crawl_at={result['lastNewsCrawlAt']}\n")
            output.write(f"last_full_refresh_at={result['lastFullRefreshAt']}\n")
            output.write(f"reason={result['reason']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
