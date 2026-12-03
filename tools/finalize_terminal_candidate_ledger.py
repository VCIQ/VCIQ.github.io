#!/usr/bin/env python3
"""Restore a private ledger and archive its binding to the terminal Pages commit.

The source digest must come from the preceding authorized workflow handoff.
The source commit must be an ancestor of the checked-out target, and both
commits must contain exactly the same article snapshot bytes. This prepares
private evidence; website publication and deployment are verified separately.

Uses the uploader's VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL and
VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT configuration. Git history must be complete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from .article_candidate_ledger import REPOSITORY_ROOT
from .finalize_candidate_ledger import (
    HEX40, HEX64, SNAPSHOT_PATH, _committed_snapshot, _git,
    _private_directory, _private_path, finalize_ledger,
)
from .inspect_candidate_ledger_archive import _read_private_file
from .private_candidate_archive_store import restore_archive_row, restore_archive_to_file
from .upload_private_candidate_ledger import (
    PsqlArchiveClient, _write_receipt, upload_ledger,
)


class TerminalFinalizeError(ValueError):
    """Safe terminal-chain validation failure."""


def _child_directory(parent: Path, name: str, root: Path) -> Path:
    child = parent / name
    child.mkdir(mode=0o700, exist_ok=True)
    return _private_directory(child, root)


def finalize_terminal_ledger(
    source_ledger_sha256: str, commit_sha: str, private_dir: Path, receipt_path: Path,
    *, repository_root: Path = REPOSITORY_ROOT, client: PsqlArchiveClient | None = None,
) -> dict:
    """Rebind only a proven unchanged snapshot, then verify a separate upload."""
    if not isinstance(source_ledger_sha256, str) or not HEX64.fullmatch(source_ledger_sha256):
        raise TerminalFinalizeError("a full lowercase source ledger digest is required")
    if not isinstance(commit_sha, str) or not HEX40.fullmatch(commit_sha):
        raise TerminalFinalizeError("a full lowercase target commit is required")
    root = Path(repository_root).resolve()
    private = _private_directory(Path(private_dir), root)
    receipt_path = _private_path(Path(receipt_path), root)
    if not receipt_path.is_relative_to(private):
        raise TerminalFinalizeError("terminal receipt must remain in the private directory")
    _private_directory(receipt_path.parent, root)

    # The subsequent Pages build is associated with this exact checkout.
    if _git(root, "rev-parse", "HEAD").decode().strip() != commit_sha:
        raise TerminalFinalizeError("target commit is not the checked-out commit")
    target_tree, target_blob, target_bytes = _committed_snapshot(root, commit_sha)
    target_snapshot_sha = hashlib.sha256(target_bytes).hexdigest()

    source_path = private / ("source-" + source_ledger_sha256 + ".json")
    stem = "terminal-" + commit_sha + "-" + source_ledger_sha256
    final_path = private / (stem + ".json")
    upload_receipt_path = private / (stem + "-upload.json")
    if receipt_path in {source_path, final_path, upload_receipt_path}:
        raise TerminalFinalizeError("terminal receipt must be separate from ledger evidence")
    local_archive = _child_directory(private, "terminal-local-archive", root)
    remote_restore = _child_directory(private, "terminal-remote-restore", root)

    client = PsqlArchiveClient() if client is None else client
    client.preflight()
    archived_source = client.read(source_ledger_sha256)
    source_bytes = restore_archive_row(archived_source)
    if (archived_source["raw_sha256"] != source_ledger_sha256
            or hashlib.sha256(source_bytes).hexdigest() != source_ledger_sha256):
        raise TerminalFinalizeError("source archive differs from the handoff digest")
    restore_archive_to_file(archived_source, source_path)
    if _read_private_file(source_path) != source_bytes:
        raise TerminalFinalizeError("source archive file verification failed")

    binding = archived_source["publication_binding"]
    source_commit = binding["commitSha"]
    # No replace objects are allowed by the shared Git helper. A shallow or
    # unrelated history fails closed rather than assuming a missing ancestor.
    try:
        _git(root, "merge-base", "--is-ancestor", source_commit, commit_sha)
    except subprocess.CalledProcessError:
        raise TerminalFinalizeError("source commit ancestry was not verified") from None
    source_tree, source_blob, committed_source = _committed_snapshot(root, source_commit)
    if (binding["treeSha"] != source_tree
            or binding["snapshotGitBlobOid"] != source_blob
            or binding["snapshotBytesSha256"] != hashlib.sha256(committed_source).hexdigest()):
        raise TerminalFinalizeError("source ledger binding differs from its committed snapshot")
    if committed_source != target_bytes:
        raise TerminalFinalizeError("terminal article snapshot changed after source archival")

    # Reconciliation is recomputed against the target's working and committed
    # bytes; its input hash becomes the independently verified source digest.
    finalized = finalize_ledger(
        source_path, root / SNAPSHOT_PATH, commit_sha, final_path, local_archive,
        repository_root=root,
    )
    if (finalized["commitSha"] != commit_sha
            or finalized["treeSha"] != target_tree
            or finalized["snapshotGitBlobOid"] != target_blob
            or finalized["snapshotBytesSha256"] != target_snapshot_sha
            or finalized["inputLedgerBytesSha256"] != source_ledger_sha256
            or finalized["unmatchedArticleCount"] != 0):
        raise TerminalFinalizeError("terminal finalizer receipt does not match the target")

    uploaded = upload_ledger(
        final_path, remote_restore, upload_receipt_path, client=client,
    )
    uploaded_binding = uploaded["publicationBinding"]
    if (uploaded["rawSha256"] != finalized["ledgerBytesSha256"]
            or uploaded_binding["commitSha"] != commit_sha
            or uploaded_binding["snapshotBytesSha256"] != target_snapshot_sha
            or uploaded_binding["inputLedgerBytesSha256"] != source_ledger_sha256
            or uploaded["articleCount"] != finalized["articleCount"]
            or uploaded.get("remoteReadbackVerified") is not True
            or uploaded.get("exactBytesVerified") is not True
            or uploaded.get("publicationVerified") is not False):
        raise TerminalFinalizeError("terminal upload receipt does not match finalized evidence")

    receipt = {
        "schemaVersion": 1,
        "kind": "terminal-candidate-ledger-receipt",
        "state": "prepared",
        "sourceLedgerBytesSha256": source_ledger_sha256,
        "sourceCommitSha": source_commit,
        "commitSha": commit_sha,
        "treeSha": target_tree,
        "snapshotBytesSha256": target_snapshot_sha,
        "articleCount": finalized["articleCount"],
        "ledgerBytesSha256": uploaded["rawSha256"],
        "rawParserCoverageComplete": finalized["rawParserCoverageComplete"],
        "archiveVerified": True,
        "remoteReadbackVerified": True,
        "exactBytesVerified": True,
        "publicationVerified": False,
        "deploymentVerified": False,
    }
    # The shared installer is immutable, owner-only and atomic. No success
    # receipt exists before both independent database reads and local restores.
    _write_receipt(receipt_path, receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-ledger-sha256", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--private-dir", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = finalize_terminal_ledger(
            args.source_ledger_sha256, args.commit, args.private_dir, args.receipt,
        )
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        # Git, codec and filesystem exceptions may carry private paths or
        # captured subprocess data. Emit a fixed failure summary only.
        print(json.dumps({
            "kind": "terminal-candidate-ledger-receipt", "state": "failed",
            "archiveVerified": False, "publicationVerified": False,
            "deploymentVerified": False,
        }, sort_keys=True))
        return 1
    # This receipt contains checksums, counts and verification flags only.
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
