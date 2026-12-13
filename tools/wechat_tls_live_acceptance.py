"""Resume the existing bounded WeChat campaign after the CA fix.

Defaults to a read-only preview. Uses the existing private request ledger,
backoff, stop control and publication-disabled acceptance runner.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.social.bounded_acceptance import run_once


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--budget-name")
    args = parser.parse_args()
    state = ROOT.parent / "social-shadow-v1"
    grant = None
    if args.budget_name:
        if Path(args.budget_name).name != args.budget_name or not args.budget_name.endswith(".json"):
            parser.error("budget-name must be a JSON basename inside the existing private state")
        grant = state / args.budget_name
    if args.live and grant is None:
        parser.error("a bounded current request grant is required for --live")
    result = run_once(state_dir=state, runtime_file=state / "runtime.json",
        platform="wechat", keyword="DeepSeek", campaign="media-continuity-20261205",
        provider="bing-rss", live=args.live, grant_file=grant)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
