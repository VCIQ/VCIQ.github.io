"""Bounded codec and SQL payloads for a private prepared-ledger archive.

These helpers do not connect to a database, manage credentials, or establish
publication/production acceptance. Always read the inserted or existing row
back and call restore_archive_row before accepting an upload receipt.
"""
from __future__ import annotations

import base64
import binascii
import copy
import gzip
import hashlib
import io
import json
import os
import re
import secrets
import stat
import zlib
from pathlib import Path
from typing import Any

from .article_candidate_ledger import private_ledger_path
from .inspect_candidate_ledger_archive import (
    MAX_PRIVATE_FILE_BYTES, _owner_only, _read_private_file, inspect_ledger_bytes,
)

# The reviewed production-sized sample exceeded the original 1 MiB cap.
# Keep this bounded and synchronized with the database constraint and the
# uploader's derived base64 transport budgets. Never discard ledger records.
MAX_COMPRESSED_BYTES = 8 * 1024 * 1024
MAX_BASE64_BYTES = 4 * ((MAX_COMPRESSED_BYTES + 2) // 3)
TABLE = "vciq_private_audit.candidate_ledger_archive"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
BINDING_KEYS = {
    "schemaVersion", "state", "commitSha", "treeSha", "snapshotPath",
    "snapshotGitBlobOid", "snapshotBytesSha256", "inputLedgerBytesSha256",
    "rawParserCoverageComplete",
}


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _digest(value: Any, pattern=HEX64) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError("invalid digest")
    return value


def _size(value: Any, maximum: int) -> int:
    if type(value) is not int or not 0 < value <= maximum:
        raise ValueError("invalid archive byte count")
    return value


def _validate_ledger(data: bytes) -> tuple[dict, int]:
    _size(len(data), MAX_PRIVATE_FILE_BYTES)
    try:
        ledger = json.loads(data, object_pairs_hook=_object)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError("invalid ledger JSON") from exc
    checked = inspect_ledger_bytes("prepared.json", data)
    if checked["errors"] or checked.get("reconciliation") != "matched":
        raise ValueError("archive requires a fully reconciled ledger")
    binding = ledger.get("publicationBinding")
    if (not isinstance(binding, dict) or set(binding) != BINDING_KEYS
            or type(binding.get("schemaVersion")) is not int or binding["schemaVersion"] != 1
            or binding.get("state") != "prepared"
            or binding.get("snapshotPath") != "public/data/articles.json"
            or type(binding.get("rawParserCoverageComplete")) is not bool):
        raise ValueError("invalid prepared publication binding")
    for key in ("commitSha", "treeSha", "snapshotGitBlobOid"):
        _digest(binding[key], HEX40)
    for key in ("snapshotBytesSha256", "inputLedgerBytesSha256"):
        _digest(binding[key])
    coverage = ledger.get("rawParserIdentityCoverage")
    keys = ("uniqueCrawlAcceptedIdentities", "matchedRawParserIdentities", "unmatchedRawParserIdentities")
    if (not isinstance(coverage, dict)
            or any(type(coverage.get(key)) is not int or coverage[key] < 0 for key in keys)
            or coverage[keys[1]] + coverage[keys[2]] != coverage[keys[0]]
            or binding["rawParserCoverageComplete"] != (coverage[keys[2]] == 0)):
        raise ValueError("inconsistent parser coverage binding")
    return copy.deepcopy(binding), checked["articleCount"]


class ArchiveCapacityError(ValueError):
    """Fixed-label capacity rejection; never includes private ledger content."""

    def __init__(self, raw_size: int, compressed_size: int):
        self.raw_size = raw_size
        self.compressed_size = compressed_size
        super().__init__("compressed archive exceeds capacity")


def _encode_prepared_ledger(ledger_bytes: bytes) -> tuple[dict, int, bytes]:
    """Validate and encode without dropping records or changing the format."""
    if not isinstance(ledger_bytes, bytes):
        raise ValueError("ledger input must be bytes")
    binding, article_count = _validate_ledger(ledger_bytes)
    buffer = io.BytesIO()
    # GzipFile fixes both the timestamp and filename without platform-dependent
    # gzip.compress header delegation. Identical ledger bytes have one encoding.
    with gzip.GzipFile(fileobj=buffer, mode="wb", compresslevel=9, mtime=0, filename="") as handle:
        handle.write(ledger_bytes)
    return binding, article_count, buffer.getvalue()


def measure_archive_capacity(ledger_bytes: bytes) -> dict:
    """Emit aggregate sizes only; measurement never uploads or publishes."""
    _, article_count, compressed = _encode_prepared_ledger(ledger_bytes)
    return {
        "rawSizeBytes": len(ledger_bytes),
        "compressedSizeBytes": len(compressed),
        "compressedLimitBytes": MAX_COMPRESSED_BYTES,
        "articleCount": article_count,
        "fitsCompressedBudget": 0 < len(compressed) <= MAX_COMPRESSED_BYTES,
    }


def prepare_archive_payload(ledger_bytes: bytes) -> dict:
    """Return validated, deterministic, bounded bytes and query metadata."""
    binding, article_count, compressed = _encode_prepared_ledger(ledger_bytes)
    if len(compressed) > MAX_COMPRESSED_BYTES:
        raise ArchiveCapacityError(len(ledger_bytes), len(compressed))
    _size(len(compressed), MAX_COMPRESSED_BYTES)
    return {
        "raw_sha256": hashlib.sha256(ledger_bytes).hexdigest(),
        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
        "raw_size_bytes": len(ledger_bytes),
        "compressed_size_bytes": len(compressed),
        "gzip_base64": base64.b64encode(compressed).decode("ascii"),
        "publication_binding": binding,
        "article_count": article_count,
    }


def restore_archive_row(row: dict) -> bytes:
    """Verify a downloaded row and recover the exact original ledger bytes."""
    if not isinstance(row, dict):
        raise ValueError("invalid archive row")
    raw_sha = _digest(row.get("raw_sha256"))
    compressed_sha = _digest(row.get("compressed_sha256"))
    raw_size = _size(row.get("raw_size_bytes"), MAX_PRIVATE_FILE_BYTES)
    compressed_size = _size(row.get("compressed_size_bytes"), MAX_COMPRESSED_BYTES)
    encoded = row.get("gzip_base64")
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_COMPRESSED_BYTES + 2) // 3):
        raise ValueError("invalid compressed payload")
    try:
        compressed = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("invalid compressed payload") from exc
    if (base64.b64encode(compressed).decode("ascii") != encoded
            or len(compressed) != compressed_size
            or hashlib.sha256(compressed).hexdigest() != compressed_sha):
        raise ValueError("compressed archive integrity mismatch")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(compressed), mode="rb") as handle:
            data = handle.read(raw_size + 1)
    except (OSError, EOFError, ValueError, zlib.error) as exc:
        raise ValueError("invalid gzip stream") from exc
    if len(data) != raw_size or hashlib.sha256(data).hexdigest() != raw_sha:
        raise ValueError("restored archive integrity mismatch")
    binding, article_count = _validate_ledger(data)
    stored_binding = row.get("publication_binding")
    # Python equality treats True, 1 and 1.0 alike. The independently stored
    # binding must preserve the validated ledger's JSON field types as well.
    if (not isinstance(stored_binding, dict) or set(stored_binding) != BINDING_KEYS
            or type(stored_binding.get("schemaVersion")) is not int
            or type(stored_binding.get("rawParserCoverageComplete")) is not bool
            or stored_binding != binding
            or type(row.get("article_count")) is not int or row["article_count"] != article_count):
        raise ValueError("archive metadata does not match restored ledger")
    return data


def restore_archive_to_file(row: dict, output: Path) -> dict:
    """Install verified exact bytes privately without replacing prior evidence."""
    data = restore_archive_row(row)
    output = private_ledger_path(Path(output))
    info = output.parent.stat()
    if not stat.S_ISDIR(info.st_mode) or not _owner_only(info):
        raise ValueError("restore directory must be owner-only")
    fd = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    staged = None
    try:
        opened = os.fstat(fd)
        if (not _owner_only(opened)
                or (info.st_dev, info.st_ino) != (opened.st_dev, opened.st_ino)):
            raise ValueError("restore directory changed during check")
        staged = ".restore-" + secrets.token_hex(16) + ".tmp"
        staged_fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                            0o600, dir_fd=fd)
        with os.fdopen(staged_fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        current = output.parent.stat()
        if (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("restore directory changed during write")
        try:
            os.link(staged, output.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            outcome = "restored"
        except FileExistsError:
            if _read_private_file(output.name, dir_fd=fd) != data:
                raise ValueError("restore output conflicts with existing evidence")
            outcome = "already-present"
        os.unlink(staged, dir_fd=fd)
        staged = None
        os.fsync(fd)
        if _read_private_file(output.name, dir_fd=fd) != data:
            raise ValueError("restored byte verification failed")
        current = output.parent.stat()
        if (not _owner_only(current)
                or (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino)):
            raise ValueError("restore directory changed during verification")
    finally:
        if staged is not None:
            try:
                os.unlink(staged, dir_fd=fd)
            except FileNotFoundError:
                pass
        os.close(fd)
    return {"kind": "private-candidate-archive-restore", "outcome": outcome,
            "rawSha256": row["raw_sha256"], "sizeBytes": len(data),
            "articleCount": row["article_count"], "exactBytesVerified": True,
            "publicationVerified": False, "productionCiConfigured": False}


def _sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def build_insert_sql(payload: dict) -> str:
    """Produce an INSERT-only statement; a separate readback is mandatory."""
    restore_archive_row(payload)
    binding = json.dumps(payload["publication_binding"], sort_keys=True, separators=(",", ":"))
    values = [
        _sql_string(payload["raw_sha256"]), _sql_string(payload["compressed_sha256"]),
        str(payload["raw_size_bytes"]), str(payload["compressed_size_bytes"]),
        "decode(" + _sql_string(payload["gzip_base64"]) + ", 'base64')",
        _sql_string(binding) + "::jsonb", str(payload["article_count"]),
    ]
    return (
        "INSERT INTO " + TABLE + " (raw_sha256, compressed_sha256, raw_size_bytes, "
        "compressed_size_bytes, compressed_payload, publication_binding, article_count)\nVALUES ("
        + ", ".join(values) + ")\nON CONFLICT (raw_sha256) DO NOTHING\n"
        "RETURNING raw_sha256, compressed_sha256, raw_size_bytes, compressed_size_bytes;"
    )


def build_select_sql(raw_sha256: str) -> str:
    """Read one immutable row with canonical base64, including all verify fields."""
    _digest(raw_sha256)
    return (
        "SELECT raw_sha256, compressed_sha256, raw_size_bytes, compressed_size_bytes, "
        "replace(encode(compressed_payload, 'base64'), chr(10), '') AS gzip_base64, "
        "publication_binding, article_count FROM " + TABLE
        + " WHERE raw_sha256 = " + _sql_string(raw_sha256) + ";"
    )
