"""Offline-testable private object archive contract; not a production backend.

The caller supplies a bucket-scoped S3 client and an append-only index.
No credentials, provider setup, network client creation or rollout wiring
are implemented here. An actual locked bucket and independent backup must
be validated separately before production use.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from typing import Protocol

from .private_candidate_archive_store import (
    MAX_COMPRESSED_BYTES, prepare_archive_payload, restore_archive_row,
)


PREFIX = "candidate-ledger/v1/"
DIGEST = re.compile(r"[0-9a-f]{64}")
BUCKET = re.compile(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]")
PAYLOAD_METADATA = frozenset({"raw_sha256", "compressed_sha256", "raw_size_bytes",
                              "compressed_size_bytes", "publication_binding", "article_count"})
MANIFEST_KEYS = PAYLOAD_METADATA | {"format_version", "object_key"}


class ObjectArchiveError(ValueError):
    """Only fixed diagnostic messages; never expose provider exceptions."""


def object_key(raw_sha: str, compressed_sha: str) -> str:
    if not all(isinstance(x, str) and DIGEST.fullmatch(x) for x in (raw_sha, compressed_sha)):
        raise ObjectArchiveError("invalid archive object digest")
    return f"{PREFIX}{raw_sha}/{compressed_sha}.json.gz"


def _validate_key(key: str) -> None:
    if not isinstance(key, str) or not re.fullmatch(
            re.escape(PREFIX) + r"[0-9a-f]{64}/[0-9a-f]{64}\.json\.gz", key):
        raise ObjectArchiveError("invalid archive object key")


class ObjectStore(Protocol):
    def create(self, key: str, data: bytes) -> str: ...
    def read(self, key: str, expected_size: int) -> bytes: ...


class ArchiveIndex(Protocol):
    """Implementations must enforce immutable create-or-existing semantics."""
    def create(self, manifest: dict) -> None: ...
    def read(self, raw_sha256: str) -> dict: ...


class S3ArchiveStore:
    """Adapter for an injected S3-compatible SDK client; no delete/list API.

    R2 returns 412/PreconditionFailed for existing keys, or the specific
    409/ObjectLockedByBucketPolicy for a protected key. Neither establishes
    content equality. The higher-level verifier always performs a full GET.
    Unknown/ambiguous results fail closed; a later retry uses the same key.
    """

    def __init__(self, client, bucket: str):
        if not isinstance(bucket, str) or not BUCKET.fullmatch(bucket):
            raise ObjectArchiveError("invalid private archive bucket")
        self._client = client
        self._bucket = bucket

    def create(self, key: str, data: bytes) -> str:
        _validate_key(key)
        if not isinstance(data, bytes) or not 0 < len(data) <= MAX_COMPRESSED_BYTES:
            raise ObjectArchiveError("invalid object byte count")
        if hashlib.sha256(data).hexdigest() != key.rsplit('/', 1)[1][:-8]:
            raise ObjectArchiveError("object key does not match compressed bytes")
        try:
            reply = self._client.put_object(Bucket=self._bucket, Key=key, Body=data,
                                            ContentType="application/gzip", IfNoneMatch="*")
        except Exception as exc:
            try:
                response = getattr(exc, "response", {})
                status = response["ResponseMetadata"]["HTTPStatusCode"]
                code = response["Error"]["Code"]
                if (status, code) in {(412, "PreconditionFailed"), (409, "ObjectLockedByBucketPolicy")}:
                    return "already-present"
            except (AttributeError, KeyError, TypeError):
                pass
            raise ObjectArchiveError("private object creation failed or ambiguous") from None
        if (not isinstance(reply, dict) or not isinstance(reply.get("ResponseMetadata"), dict)
                or reply["ResponseMetadata"].get("HTTPStatusCode") != 200):
            raise ObjectArchiveError("private object creation acknowledgement invalid")
        return "created"

    def read(self, key: str, expected_size: int) -> bytes:
        _validate_key(key)
        if type(expected_size) is not int or not 0 < expected_size <= MAX_COMPRESSED_BYTES:
            raise ObjectArchiveError("invalid expected object size")
        body = None
        try:
            reply = self._client.get_object(Bucket=self._bucket, Key=key)
            body = reply["Body"]
            if (reply["ResponseMetadata"]["HTTPStatusCode"] != 200
                    or type(reply.get("ContentLength")) is not int
                    or reply["ContentLength"] != expected_size
                    or reply.get("ContentEncoding") not in (None, "identity")):
                raise ObjectArchiveError("invalid object readback metadata")
            chunks = []
            remaining = expected_size
            while remaining:
                chunk = body.read(min(remaining, 65536))
                if not isinstance(chunk, bytes) or not 0 < len(chunk) <= remaining:
                    raise ObjectArchiveError("invalid object readback length")
                chunks.append(chunk)
                remaining -= len(chunk)
            if body.read(1) != b"":
                raise ObjectArchiveError("object readback exceeds declared length")
            return b"".join(chunks)
        except ObjectArchiveError:
            raise
        except Exception:
            raise ObjectArchiveError("private object readback failed") from None
        finally:
            if body is not None:
                try:
                    body.close()
                except Exception:
                    # Failure to release the response is not a content receipt.
                    raise ObjectArchiveError("private object response close failed") from None


def prepare_object_archive(raw: bytes) -> tuple[dict, bytes]:
    payload = prepare_archive_payload(raw)
    manifest = {k: payload[k] for k in PAYLOAD_METADATA}
    manifest.update(format_version=1, object_key=object_key(payload["raw_sha256"], payload["compressed_sha256"]))
    return manifest, base64.b64decode(payload["gzip_base64"], validate=True)


def restore_object_archive(manifest: dict, compressed: bytes) -> bytes:
    if (not isinstance(manifest, dict) or set(manifest) != MANIFEST_KEYS
            or type(manifest.get("format_version")) is not int or manifest["format_version"] != 1
            or manifest["object_key"] != object_key(manifest["raw_sha256"], manifest["compressed_sha256"])
            or not isinstance(compressed, bytes) or not 0 < len(compressed) <= MAX_COMPRESSED_BYTES):
        raise ObjectArchiveError("invalid object archive manifest")
    row = {k: manifest[k] for k in PAYLOAD_METADATA}
    row["gzip_base64"] = base64.b64encode(compressed).decode("ascii")
    try:
        return restore_archive_row(row)
    except (ValueError, TypeError, KeyError, OSError):
        raise ObjectArchiveError("object archive integrity validation failed") from None


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def archive_object(raw: bytes, *, store: ObjectStore, index: ArchiveIndex) -> dict:
    """No acceptance receipt until independent object and index reads match.

    A crash after object creation can leave an unindexed object. Retry with
    the same content key and independently restore it; never delete or
    overwrite it as part of recovery. The index must enforce immutability
    itself; this routine only verifies the returned record.
    """
    manifest, compressed = prepare_object_archive(raw)
    try:
        outcome = store.create(manifest["object_key"], compressed)
        if outcome not in ("created", "already-present"):
            raise ObjectArchiveError("invalid object creation outcome")
        returned = store.read(manifest["object_key"], manifest["compressed_size_bytes"])
        if returned != compressed or restore_object_archive(manifest, returned) != raw:
            raise ObjectArchiveError("object archive differs from original bytes")
    except ObjectArchiveError:
        raise
    except Exception:
        raise ObjectArchiveError("private object archive failed") from None
    try:
        # Canonical bytes distinguish booleans from integer fields; a mutable
        # index implementation is not allowed to alter the expected receipt.
        expected = _canonical(manifest)
        index.create(json.loads(expected))
        actual = index.read(manifest["raw_sha256"])
        if _canonical(actual) != expected:
            raise ObjectArchiveError("object archive index differs from verified manifest")
    except ObjectArchiveError:
        raise
    except Exception:
        raise ObjectArchiveError("private object archive index failed") from None
    return {"kind": "private-object-archive-prototype-receipt", "manifest": manifest,
            "objectOutcome": outcome, "objectReadbackVerified": True,
            "exactBytesVerified": True, "indexReadbackVerified": True,
            "independentBackupVerified": False, "bucketLockVerified": False,
            "publicationVerified": False, "productionConfigured": False}
