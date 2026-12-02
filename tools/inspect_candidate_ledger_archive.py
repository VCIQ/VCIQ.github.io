#!/usr/bin/env python3
"""Read-only preflight for an operator-controlled private candidate archive.

This verifies local file permissions, schema and reconciliation arithmetic,
and produces checksums for comparison with a separately trusted backup.
It does not provision production storage, delete evidence or upload anything.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Any

try:
    from .article_candidate_ledger import REPOSITORY_ROOT, private_ledger_path, write_private_ledger
except ImportError:
    from article_candidate_ledger import REPOSITORY_ROOT, private_ledger_path, write_private_ledger


def _owner_only(info: os.stat_result) -> bool:
    return info.st_uid == os.geteuid() and not (stat.S_IMODE(info.st_mode) & 0o077)


def _inspect_file(path: Path) -> dict[str, Any]:
    entry: dict[str, Any] = {"name": path.name, "errors": []}
    errors = entry["errors"]
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not _owner_only(info):
        errors.append("not-owner-only-regular-file")
        return entry
    # Refuse symlinks even if swapped between listing and open.
    flags = os.O_RDONLY | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or not _owner_only(opened):
            errors.append("not-owner-only-regular-file")
            return entry
        data = handle.read()
    entry.update(sizeBytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    try:
        payload = json.loads(data)
    except (ValueError, UnicodeError):
        errors.append("invalid-json")
        return entry
    if not isinstance(payload, dict) or payload.get("schemaVersion") != 2:
        errors.append("unsupported-ledger-schema")
        return entry
    candidates, raw = payload.get("candidates"), payload.get("rawCandidates")
    if not isinstance(candidates, list) or not isinstance(raw, list):
        errors.append("missing-candidate-arrays")
        return entry
    entry.update(snapshotStatus=payload.get("snapshotStatus"),
                 candidateOccurrences=len(candidates), rawOccurrences=len(raw))
    reconciliation = payload.get("snapshotReconciliation")
    if reconciliation is None:
        entry["reconciliation"] = "not-reconciled"
        return entry
    try:
        total = reconciliation["articleCount"]
        matched = reconciliation["matchedArticleCount"]
        unmatched = reconciliation["unmatchedArticleCount"]
        if (any(type(n) is not int or n < 0 for n in (total, matched, unmatched))
                or matched + unmatched != total
                or len(reconciliation["unmatchedIdentities"]) != unmatched
                or sum(reconciliation["candidateOutcomes"].values()) != len(candidates)):
            errors.append("inconsistent-reconciliation")
        entry["reconciliation"] = "inconsistent" if errors else "matched" if unmatched == 0 else "unmatched"
        entry["articleCount"] = total
    except (KeyError, TypeError, AttributeError):
        errors.append("invalid-reconciliation")
    return entry


def inspect_archive(directory: Path) -> dict[str, Any]:
    if directory.is_symlink():
        raise ValueError("archive directory must not be a symlink")
    directory = directory.resolve()
    if directory.is_relative_to(REPOSITORY_ROOT):
        raise ValueError("archive must be outside the repository checkout")
    info = directory.stat()
    if not stat.S_ISDIR(info.st_mode) or not _owner_only(info):
        raise ValueError("archive must be an owner-only directory")
    entries = []
    for path in sorted(directory.glob("*.json")):
        try:
            entries.append(_inspect_file(path))
        except OSError:
            entries.append({"name": path.name, "errors": ["file-unreadable"]})
    return {
        "schemaVersion": 1,
        "kind": "candidate-ledger-archive-preflight",
        "fileCount": len(entries),
        "validFiles": sum(not item["errors"] for item in entries),
        "reconciledFiles": sum(item.get("reconciliation") == "matched" for item in entries),
        "unreconciledFiles": sum(item.get("reconciliation") == "not-reconciled" for item in entries),
        "totalBytes": sum(item.get("sizeBytes", 0) for item in entries),
        "passed": bool(entries) and all(not item["errors"] for item in entries),
        "files": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    try:
        result = inspect_archive(args.archive_dir)
        if args.manifest:
            target = private_ledger_path(args.manifest)
            if target.is_relative_to(args.archive_dir.resolve()):
                raise ValueError("manifest must be outside the inspected ledger directory")
            if target.exists():
                raise ValueError("manifest must use a new filename")
            write_private_ledger(target, result)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
