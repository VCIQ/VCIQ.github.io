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
import re
import stat
from pathlib import Path
from typing import Any

try:
    from .article_candidate_ledger import REPOSITORY_ROOT, private_ledger_path, write_private_ledger
except ImportError:
    from article_candidate_ledger import REPOSITORY_ROOT, private_ledger_path, write_private_ledger


def _owner_only(info: os.stat_result) -> bool:
    return info.st_uid == os.geteuid() and not (stat.S_IMODE(info.st_mode) & 0o077)


MAX_PRIVATE_FILE_BYTES = 128 * 1024 * 1024


def _read_private_file(path: Path | str, *, dir_fd: int | None = None) -> bytes:
    info = os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or not _owner_only(info) or info.st_nlink != 1:
        raise ValueError("not-owner-only-regular-file")
    # O_NONBLOCK prevents a substituted FIFO from blocking the recheck.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, dir_fd=dir_fd), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if (not stat.S_ISREG(opened.st_mode) or not _owner_only(opened)
                or opened.st_nlink != 1):
            raise ValueError("not-owner-only-regular-file")
        if (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("file-changed-during-check")
        if opened.st_size > MAX_PRIVATE_FILE_BYTES:
            raise ValueError("file-exceeds-check-budget")
        data = handle.read(MAX_PRIVATE_FILE_BYTES + 1)
        final = os.fstat(handle.fileno())
        if len(data) > MAX_PRIVATE_FILE_BYTES:
            raise ValueError("file-exceeds-check-budget")
        if (len(data) != opened.st_size or
                (final.st_size, final.st_mtime_ns, final.st_ctime_ns, final.st_nlink)
                != (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns, opened.st_nlink)):
            raise ValueError("file-changed-during-check")
    return data


def _inspect_file(path: Path) -> dict[str, Any]:
    try:
        data = _read_private_file(path)
    except ValueError as exc:
        return {"name": path.name, "errors": [str(exc)]}
    return inspect_ledger_bytes(path.name, data)


def inspect_ledger_bytes(name: str, data: bytes) -> dict[str, Any]:
    """Validate one captured byte sequence; callers enforce filesystem checks."""
    entry: dict[str, Any] = {"name": name, "errors": []}
    errors = entry["errors"]
    if len(data) > MAX_PRIVATE_FILE_BYTES:
        errors.append("file-exceeds-check-budget")
        return entry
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
        identities = reconciliation["unmatchedIdentities"]
        outcomes = reconciliation["candidateOutcomes"]
        if (any(type(n) is not int or n < 0 for n in (total, matched, unmatched))
                or matched + unmatched != total
                or not isinstance(identities, list)
                or len(identities) != unmatched
                or not isinstance(outcomes, dict)
                or any(type(n) is not int or n < 0 for n in outcomes.values())
                or sum(outcomes.values()) != len(candidates)):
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
        "unmatchedFiles": sum(item.get("reconciliation") == "unmatched" for item in entries),
        "fullyReconciled": bool(entries) and all(item.get("reconciliation") == "matched" for item in entries),
        "totalBytes": sum(item.get("sizeBytes", 0) for item in entries),
        "passed": bool(entries) and all(not item["errors"] for item in entries),
        "files": entries,
    }


def manifest_entries(manifest: dict[str, Any]) -> dict[str, tuple[int, str]]:
    """Validate a separately trusted preflight manifest, not a self-made restore claim."""
    if (not isinstance(manifest, dict)
            or manifest.get("schemaVersion") != 1
            or manifest.get("kind") != "candidate-ledger-archive-preflight"
            or manifest.get("passed") is not True):
        raise ValueError("expected a successful preflight manifest")
    rows = manifest.get("files")
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty-or-invalid-manifest")
    expected = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid-manifest-entry")
        name, size, digest = row.get("name"), row.get("sizeBytes"), row.get("sha256")
        if (not isinstance(name, str) or not name.endswith(".json")
                or Path(name).name != name or "\\" in name or "\x00" in name or name == ".json"
                or name in expected or row.get("errors") != []
                or type(size) is not int or not 0 < size <= MAX_PRIVATE_FILE_BYTES
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("invalid-manifest-entry")
        expected[name] = size, digest
    if (manifest.get("fileCount") != len(expected)
            or manifest.get("validFiles") != len(expected)
            or manifest.get("totalBytes") != sum(size for size, _ in expected.values())):
        raise ValueError("inconsistent-manifest-totals")
    return expected


def verify_restored_archive(directory: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Verify an independently restored directory without changing any bytes."""
    expected = manifest_entries(manifest)
    actual = inspect_archive(directory)
    rows = {row["name"]: row for row in actual["files"]}
    missing = sorted(expected.keys() - rows.keys())
    unexpected = sorted(rows.keys() - expected.keys())
    mismatched = []
    matched = 0
    for name in sorted(expected.keys() & rows.keys()):
        row = rows[name]
        if row["errors"] or (row.get("sizeBytes"), row.get("sha256")) != expected[name]:
            mismatched.append(name)
        else:
            matched += 1
    return {
        "schemaVersion": 1,
        "kind": "candidate-ledger-restore-verification",
        "expectedFiles": len(expected), "restoredFiles": len(rows),
        "matchedFiles": matched, "missingFiles": len(missing),
        "unexpectedFiles": len(unexpected), "mismatchedFiles": len(mismatched),
        "restoredReconciledFiles": actual["reconciledFiles"],
        "restoredUnreconciledFiles": actual["unreconciledFiles"],
        "restoredUnmatchedFiles": actual["unmatchedFiles"],
        "fullyReconciled": actual["fullyReconciled"],
        "passed": bool(actual["passed"] and not missing and not unexpected and not mismatched),
        "details": {"missing": missing, "unexpected": unexpected, "mismatched": mismatched},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--manifest", type=Path, help="Write a new preflight manifest")
    mode.add_argument("--verify-manifest", type=Path,
                      help="Compare a restored directory to a separately trusted private manifest")
    args = parser.parse_args()
    try:
        if args.verify_manifest:
            manifest_path = private_ledger_path(args.verify_manifest)
            if manifest_path.is_relative_to(args.archive_dir.resolve()):
                raise ValueError("trusted manifest must be outside the inspected archive")
            manifest = json.loads(_read_private_file(manifest_path))
            result = verify_restored_archive(args.archive_dir, manifest)
        else:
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
    print(json.dumps({k: v for k, v in result.items() if k not in {"files", "details"}}, indent=2))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
