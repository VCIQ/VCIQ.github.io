#!/usr/bin/env python3
"""Reconcile a local/shadow candidate ledger without editing the snapshot."""
import argparse
import json
from pathlib import Path

try:
    from .article_candidate_ledger import private_ledger_path, reconcile_snapshot, write_private_ledger
except ImportError:
    from article_candidate_ledger import private_ledger_path, reconcile_snapshot, write_private_ledger


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--stage", required=True)
    args = parser.parse_args()
    try:
        args.ledger = private_ledger_path(args.ledger)
    except ValueError as exc:
        parser.error(str(exc))
    payload = json.loads(args.ledger.read_text(encoding="utf-8"))
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    reconcile_snapshot(payload, snapshot, stage=args.stage)
    write_private_ledger(args.ledger, payload)
    print(json.dumps(payload["snapshotReconciliation"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
