#!/usr/bin/env python3
"""Bind a private candidate ledger to exact committed article bytes.

This prepares and archives evidence for a publication candidate. It does not
push a commit, verify a deployed website, or certify an independent backup.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
from pathlib import Path
from typing import Any

from .archive_candidate_ledger import archive_ledger
from .article_candidate_ledger import REPOSITORY_ROOT, identity, private_ledger_path, reconcile_snapshot
from .inspect_candidate_ledger_archive import MAX_PRIVATE_FILE_BYTES, _owner_only, _read_private_file

SNAPSHOT_PATH = "public/data/articles.json"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
FINAL_STATUSES = {"retained", "shared-identity-retained", "deduplicated",
                  "deduplicated-representative-not-retained", "not-retained"}


def _git(root: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", "--no-replace-objects", "-C", str(root), *arguments],
        check=True, capture_output=True, timeout=20,
    )
    return completed.stdout


def _private_path(path: Path, repository_root: Path) -> Path:
    result = private_ledger_path(path)
    if result.is_relative_to(repository_root):
        raise ValueError("private evidence must be outside the repository checkout")
    return result


def _private_directory(path: Path, repository_root: Path) -> Path:
    if path.is_symlink():
        raise ValueError("private directory must not be a symbolic link")
    directory = path.resolve()
    if directory.is_relative_to(repository_root) or directory.is_relative_to(REPOSITORY_ROOT):
        raise ValueError("private directory must be outside the repository checkout")
    info = directory.stat()
    if not stat.S_ISDIR(info.st_mode) or not _owner_only(info):
        raise ValueError("private directory must be owner-only")
    return directory


def _snapshot_bytes(path: Path) -> bytes:
    info = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_PRIVATE_FILE_BYTES:
        raise ValueError("invalid snapshot file")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if (not stat.S_ISREG(opened.st_mode)
                or (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino)
                or opened.st_size > MAX_PRIVATE_FILE_BYTES):
            raise ValueError("snapshot changed during open")
        data = handle.read(MAX_PRIVATE_FILE_BYTES + 1)
        final = os.fstat(handle.fileno())
        if (len(data) != opened.st_size or len(data) > MAX_PRIVATE_FILE_BYTES
                or (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns)
                != (final.st_size, final.st_mtime_ns, final.st_ctime_ns)):
            raise ValueError("snapshot changed during read")
    return data


def _committed_snapshot(root: Path, commit_sha: str) -> tuple[str, str, bytes]:
    if not isinstance(commit_sha, str) or not HEX40.fullmatch(commit_sha):
        raise ValueError("a full lowercase commit SHA is required")
    if _git(root, "rev-parse", "--show-toplevel").decode().strip() != str(root):
        raise ValueError("repository root must be the worktree root")
    if _git(root, "cat-file", "-t", commit_sha).strip() != b"commit":
        raise ValueError("snapshot reference must be a commit")
    tree = _git(root, "rev-parse", commit_sha + "^{tree}").decode().strip()
    entries = _git(root, "ls-tree", "-z", commit_sha, "--", SNAPSHOT_PATH).split(b"\0")
    if len(entries) != 2 or entries[-1]:
        raise ValueError("snapshot must be one committed file")
    header, name = entries[0].split(b"\t", 1)
    mode, kind, blob = header.decode().split()
    if mode != "100644" or kind != "blob" or name.decode() != SNAPSHOT_PATH:
        raise ValueError("snapshot must be a committed regular data file")
    if not HEX40.fullmatch(tree) or not HEX40.fullmatch(blob):
        raise ValueError("unexpected git object format")
    size = int(_git(root, "cat-file", "-s", blob))
    if not 0 < size <= MAX_PRIVATE_FILE_BYTES:
        raise ValueError("committed snapshot exceeds size budget")
    data = _git(root, "cat-file", "blob", blob)
    if len(data) != size:
        raise ValueError("committed snapshot byte count mismatch")
    return tree, blob, data


def _ledger_key(row: Any) -> tuple[str, str, str]:
    if (not isinstance(row, dict)
            or not isinstance(row.get("articleId"), str) or not row["articleId"].strip()
            or not isinstance(row.get("sourceId"), str)
            or not isinstance(row.get("urlSha256"), str)
            or not HEX64.fullmatch(row["urlSha256"])):
        raise ValueError("invalid candidate identity")
    return row["articleId"], row["sourceId"], row["urlSha256"]


def _validate_and_reconcile(source: dict, snapshot: dict) -> tuple[dict, dict]:
    if (not isinstance(source, dict) or source.get("schemaVersion") != 2
            or not isinstance(source.get("candidates"), list)
            or not isinstance(source.get("rawCandidates"), list)):
        raise ValueError("invalid candidate ledger schema")
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("articles"), list):
        raise ValueError("invalid snapshot schema")
    rows = snapshot["articles"]
    if type(snapshot.get("articleCount")) is not int or snapshot["articleCount"] != len(rows):
        raise ValueError("snapshot article count mismatch")
    article_ids = set()
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip()
                or not isinstance(row.get("source"), dict)
                or not isinstance(row["source"].get("url"), str) or not row["source"]["url"].strip()
                or not isinstance(row.get("sourceId", ""), str)):
            raise ValueError("invalid final article identity")
        if row["id"] in article_ids:
            raise ValueError("duplicate article IDs in final snapshot")
        article_ids.add(row["id"])
    if len({identity(row) for row in rows}) != len(rows):
        raise ValueError("duplicate identities in final snapshot")

    accepted, parser_accepted = set(), set()
    for row in source["candidates"]:
        key = _ledger_key(row)
        if row.get("origin") not in {"baseline", "crawl-accepted"}:
            raise ValueError("unsupported candidate origin")
        if row.get("finalStatus") not in FINAL_STATUSES:
            raise ValueError("invalid crawler candidate outcome")
        if "representative" in row:
            _ledger_key(row["representative"])
        if row.get("origin") == "crawl-accepted":
            accepted.add(key)
    for row in source["rawCandidates"]:
        if not isinstance(row, dict):
            raise ValueError("invalid raw candidate")
        if "acceptedIdentity" in row:
            parser_accepted.add(_ledger_key(row["acceptedIdentity"]))
    coverage = {
        "uniqueCrawlAcceptedIdentities": len(accepted),
        "matchedRawParserIdentities": len(accepted & parser_accepted),
        "unmatchedRawParserIdentities": len(accepted - parser_accepted),
    }
    bound = copy.deepcopy(source)
    # Recompute both derived summaries, never trust a cached reconciliation.
    bound["rawParserIdentityCoverage"] = coverage
    reconcile_snapshot(bound, snapshot, stage="final-committed-publication-candidate")
    if bound["snapshotReconciliation"]["unmatchedArticleCount"]:
        raise ValueError("unaccounted final snapshot identities")
    return bound, coverage


def _archive_and_install(data: bytes, output: Path, directory: Path) -> dict:
    """Archive before installing the final name, preserving existing evidence."""
    if output.exists() and _read_private_file(output) != data:
        raise ValueError("final ledger output conflicts with existing evidence")
    parent_info = output.parent.stat()
    fd = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    staged = None
    try:
        opened = os.fstat(fd)
        if ((parent_info.st_dev, parent_info.st_ino) != (opened.st_dev, opened.st_ino)
                or not stat.S_ISDIR(opened.st_mode) or not _owner_only(opened)):
            raise ValueError("output directory changed during check")
        staged = ".final-ledger-" + secrets.token_hex(16) + ".tmp"
        staged_fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                            0o600, dir_fd=fd)
        with os.fdopen(staged_fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        current = output.parent.stat()
        if (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("output directory changed before archive")
        receipt = archive_ledger(output.parent / staged, directory)
        try:
            os.link(staged, output.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        except FileExistsError:
            if _read_private_file(output.name, dir_fd=fd) != data:
                raise ValueError("final ledger output conflicts with existing evidence")
        os.unlink(staged, dir_fd=fd)
        staged = None
        os.fsync(fd)
        if _read_private_file(output.name, dir_fd=fd) != data:
            raise ValueError("final ledger output verification failed")
        current = output.parent.stat()
        if ((current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino)
                or not _owner_only(current)):
            raise ValueError("output directory changed during verification")
        return receipt
    finally:
        if staged is not None:
            try:
                os.unlink(staged, dir_fd=fd)
            except FileNotFoundError:
                pass
        os.close(fd)


def finalize_ledger(
    ledger_path: Path, snapshot_path: Path, commit_sha: str, output_path: Path,
    archive_dir: Path, *, repository_root: Path = REPOSITORY_ROOT,
) -> dict:
    root = Path(repository_root).resolve()
    requested_snapshot = Path(snapshot_path)
    if not requested_snapshot.is_absolute():
        requested_snapshot = root / requested_snapshot
    expected = root / SNAPSHOT_PATH
    if requested_snapshot.is_symlink() or requested_snapshot.resolve() != expected:
        raise ValueError("only the repository article snapshot can be bound")
    source = _private_path(Path(ledger_path), root)
    output = _private_path(Path(output_path), root)
    archive = _private_directory(Path(archive_dir), root)
    if source == output or source.is_relative_to(archive) or output.is_relative_to(archive):
        raise ValueError("source, output and archive must be separate")
    source_bytes = _read_private_file(source)
    tree_sha, blob_oid, committed_bytes = _committed_snapshot(root, commit_sha)
    snapshot_bytes = _snapshot_bytes(expected)
    if snapshot_bytes != committed_bytes:
        raise ValueError("working snapshot differs from the specified commit")
    bound, coverage = _validate_and_reconcile(json.loads(source_bytes), json.loads(snapshot_bytes))
    binding = {
        "schemaVersion": 1,
        "state": "prepared",
        "commitSha": commit_sha,
        "treeSha": tree_sha,
        "snapshotPath": SNAPSHOT_PATH,
        "snapshotGitBlobOid": blob_oid,
        "snapshotBytesSha256": hashlib.sha256(snapshot_bytes).hexdigest(),
        "inputLedgerBytesSha256": hashlib.sha256(source_bytes).hexdigest(),
        "rawParserCoverageComplete": coverage["unmatchedRawParserIdentities"] == 0,
    }
    bound["publicationBinding"] = binding
    data = (json.dumps(bound, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _private_directory(output.parent, root)
    archived = _archive_and_install(data, output, archive)
    return {
        "schemaVersion": 1,
        "kind": "final-candidate-ledger-receipt",
        "state": "prepared",
        "commitSha": commit_sha,
        "treeSha": tree_sha,
        "snapshotGitBlobOid": blob_oid,
        "snapshotBytesSha256": binding["snapshotBytesSha256"],
        "inputLedgerBytesSha256": binding["inputLedgerBytesSha256"],
        "ledgerBytesSha256": archived["sha256"],
        "sizeBytes": archived["sizeBytes"],
        "articleCount": bound["snapshotReconciliation"]["articleCount"],
        "unmatchedArticleCount": 0,
        "rawParserIdentityCoverage": coverage,
        "rawParserCoverageComplete": binding["rawParserCoverageComplete"],
        "archiveOutcome": archived["outcome"],
        "archiveVerified": True,
        "publicationVerified": False,
        "deploymentVerified": False,
        "productionStorageVerified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, default=REPOSITORY_ROOT / SNAPSHOT_PATH)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--archive-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = finalize_ledger(args.ledger, args.snapshot, args.commit, args.output, args.archive_dir)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        print(json.dumps({"kind": "final-candidate-ledger-receipt", "state": "failed",
                          "publicationVerified": False, "deploymentVerified": False}))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
