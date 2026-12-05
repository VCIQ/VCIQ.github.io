#!/usr/bin/env python3
"""Append a prepared candidate ledger to the dedicated private PostgreSQL archive.

Run as a module. Only stdlib and psql are required. Credentials are accepted only
through VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL; the PEM trust file is supplied through
VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT. Neither credentials nor SQL enter argv/logs.

Connection policy: one postgres/postgresql URI, database postgres, port 5432,
the fixed project direct endpoint or its Supabase session pooler, and the
vciq_archive_writer role. The only optional URI query is sslmode=verify-full.
Other libpq options are rejected rather than overriding security controls.

References:
https://supabase.com/docs/guides/database/psql
https://www.postgresql.org/docs/current/libpq-connect.html
https://www.postgresql.org/docs/current/libpq-ssl.html
https://www.postgresql.org/docs/current/app-psql.html
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Callable, Mapping
from urllib.parse import parse_qsl, unquote, urlsplit

from .article_candidate_ledger import private_ledger_path
from .inspect_candidate_ledger_archive import _owner_only, _read_private_file
from .private_candidate_archive_store import (
    MAX_BASE64_BYTES, MAX_COMPRESSED_BYTES, TABLE, ArchiveCapacityError, build_insert_sql, build_select_sql,
    measure_archive_capacity, prepare_archive_payload, restore_archive_row, restore_archive_to_file,
)

EXPECTED_ROLE = "vciq_archive_writer"
PROJECT_REF = "myittypubjaztfakecwc"
DATABASE_URL_ENV = "VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL"
ROOT_CERT_ENV = "VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT"
CONNECT_TIMEOUT_SECONDS = 8
PROCESS_TIMEOUT_SECONDS = 25
# The insert contains base64 plus fixed SQL, binding metadata and session guard.
# The readback contains the same base64 plus bounded JSON metadata.
MAX_SQL_BYTES = MAX_BASE64_BYTES + 64 * 1024
MAX_RESULT_BYTES = MAX_BASE64_BYTES + 16 * 1024
MAX_CERT_BYTES = 1024 * 1024
MAX_PREFLIGHT_DIAGNOSTIC_BYTES = 16384

# Conservative pilot ceiling below the Free Plan's 500 MB database quota.
# The dedicated role can measure its own database without broad catalog
# privileges. Reserve room for a maximum-sized archive and terminal rebind,
# plus overhead. Other database writers can still grow independently; this
# is a fail-closed safety margin, not a guarantee of the provider's quota.
PILOT_DATABASE_CEILING_BYTES = 400_000_000
PILOT_WRITE_RESERVE_BYTES = 32 * 1024 * 1024
STORAGE_HEADROOM_SQL = (
    "(pg_catalog.pg_database_size(pg_catalog.current_database()) + "
    f"{PILOT_WRITE_RESERVE_BYTES} <= {PILOT_DATABASE_CEILING_BYTES})"
)

# All values must be literal true. No database identifiers or credentials are
# taken from caller input. Check the actual login, not just an assumed SET ROLE.
AUTH_PREFLIGHT_SELECT = f"""
SELECT jsonb_build_object(
    'identity', current_user = '{EXPECTED_ROLE}' AND session_user = '{EXPECTED_ROLE}',
    'role_restricted', NOT (r.rolsuper OR r.rolinherit OR r.rolcreatedb
        OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls),
    'no_memberships', NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid),
    'schema_usage', pg_catalog.has_schema_privilege(current_user, 'vciq_private_audit', 'USAGE'),
    'no_schema_create', NOT pg_catalog.has_schema_privilege(current_user, 'vciq_private_audit', 'CREATE'),
    'read_insert', pg_catalog.has_table_privilege(current_user, c.oid, 'SELECT')
        AND pg_catalog.has_table_privilege(current_user, c.oid, 'INSERT'),
    'no_mutation_privileges', NOT (
        pg_catalog.has_table_privilege(current_user, c.oid, 'UPDATE')
        OR pg_catalog.has_table_privilege(current_user, c.oid, 'DELETE')
        OR pg_catalog.has_table_privilege(current_user, c.oid, 'TRUNCATE')
        OR pg_catalog.has_table_privilege(current_user, c.oid, 'REFERENCES')
        OR pg_catalog.has_table_privilege(current_user, c.oid, 'TRIGGER')),
    'not_owner', c.relowner <> r.oid,
    'forced_rls', c.relkind = 'r' AND c.relrowsecurity AND c.relforcerowsecurity,
    'capacity_constraint', EXISTS (
        SELECT 1 FROM pg_catalog.pg_constraint capacity
        WHERE capacity.conrelid = c.oid AND capacity.contype = 'c'
        AND capacity.conname = 'candidate_ledger_archive_compressed_size_bytes_check'
        AND capacity.convalidated
        AND pg_catalog.regexp_replace(
            pg_catalog.pg_get_expr(capacity.conbin, capacity.conrelid),
            '[[:space:]()]', '', 'g') =
            'compressed_size_bytes>=1ANDcompressed_size_bytes<={MAX_COMPRESSED_BYTES}'),
    'select_policy', EXISTS (
        SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid = c.oid
        AND p.polcmd = 'r' AND p.polpermissive AND p.polroles = ARRAY[r.oid]),
    'insert_policy', EXISTS (
        SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid = c.oid
        AND p.polcmd = 'a' AND p.polpermissive AND p.polroles = ARRAY[r.oid]),
    'mutation_triggers', (
        SELECT count(*) = 2 FROM pg_catalog.pg_trigger t
        JOIN pg_catalog.pg_proc f ON f.oid = t.tgfoid
        JOIN pg_catalog.pg_namespace n ON n.oid = f.pronamespace
        WHERE t.tgrelid = c.oid AND NOT t.tgisinternal AND t.tgenabled IN ('O', 'A')
        AND n.nspname = 'vciq_private_audit' AND f.proname = 'reject_archive_mutation'
        AND NOT f.prosecdef
        AND ((t.tgname = 'candidate_ledger_no_update_delete' AND t.tgtype = 27)
          OR (t.tgname = 'candidate_ledger_no_truncate' AND t.tgtype = 34))),
    'row_security_on', pg_catalog.current_setting('row_security') = 'on',
    'write_transaction', pg_catalog.current_setting('transaction_read_only') = 'off'
) AS checks
FROM pg_catalog.pg_roles r
JOIN pg_catalog.pg_class c ON c.oid = '{TABLE}'::pg_catalog.regclass
WHERE r.rolname = current_user
""".strip()
PREFLIGHT_SELECT = (
    "SELECT checked.checks || pg_catalog.jsonb_build_object("
    "'storage_headroom', " + STORAGE_HEADROOM_SQL + ") AS checks FROM (\n"
    + AUTH_PREFLIGHT_SELECT + "\n) checked"
)
PREFLIGHT_KEYS = {
    "identity", "role_restricted", "no_memberships", "schema_usage",
    "no_schema_create", "read_insert", "no_mutation_privileges", "not_owner",
    "forced_rls", "select_policy", "insert_policy", "mutation_triggers",
    "row_security_on", "write_transaction", "capacity_constraint", "storage_headroom",
}
# Recheck in the same database session before each write/read, so a separate
# preflight process cannot stand in for the identity that handles the payload.
def _session_guard_sql(checks_select: str) -> str:
    return """
DO $vciq_archive_guard$
DECLARE archive_checks jsonb;
BEGIN
    SELECT checked.checks INTO archive_checks FROM (
""" + checks_select + """
    ) checked;
    IF archive_checks IS NULL OR EXISTS (
        SELECT 1 FROM pg_catalog.jsonb_each(archive_checks) item
        WHERE item.value IS DISTINCT FROM 'true'::jsonb
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'archive preflight rejected';
    END IF;
END;
$vciq_archive_guard$;
"""


SESSION_GUARD_SQL = _session_guard_sql(AUTH_PREFLIGHT_SELECT)
# Keep every existing authorization check. Only the transaction-mode check
# differs: diagnostics must also work when the database is already read-only.
READ_ONLY_AUTH_SELECT = (
    "SELECT (checked.checks - 'write_transaction') || "
    "pg_catalog.jsonb_build_object('read_transaction', "
    "pg_catalog.current_setting('transaction_read_only') = 'on') AS checks FROM (\n"
    + AUTH_PREFLIGHT_SELECT + "\n) checked"
)
STORAGE_STATUS_SQL = (
    "BEGIN READ ONLY;\nSET LOCAL TIME ZONE 'UTC';\n"
    + _session_guard_sql(READ_ONLY_AUTH_SELECT)
    + f"""
SELECT pg_catalog.jsonb_build_object(
    'measuredAt', statement_timestamp(),
    'databaseBytes', pg_catalog.pg_database_size(pg_catalog.current_database()),
    'archiveRows', count(*),
    'archiveCompressedBytes', COALESCE(sum(compressed_size_bytes), 0),
    'archiveRawBytes', COALESCE(sum(raw_size_bytes), 0),
    'archiveTableBytes', pg_catalog.pg_table_size('{TABLE}'::pg_catalog.regclass),
    'archiveIndexBytes', pg_catalog.pg_indexes_size('{TABLE}'::pg_catalog.regclass),
    'oldestArchiveAt', min(created_at),
    'newestArchiveAt', max(created_at)
)
FROM {TABLE};
COMMIT;
"""
)
STORAGE_STATUS_INTEGER_KEYS = {
    "databaseBytes", "archiveRows", "archiveCompressedBytes", "archiveRawBytes",
    "archiveTableBytes", "archiveIndexBytes",
}
STORAGE_STATUS_KEYS = STORAGE_STATUS_INTEGER_KEYS | {
    "measuredAt", "oldestArchiveAt", "newestArchiveAt",
}

# Serialize cooperating archive writers and recheck immediately before INSERT.
# This uses a transaction-scoped advisory lock, not broader table privileges.
# The separate readback must remain possible even if a write used the reserve.
WRITE_HEADROOM_GUARD_SQL = f"""
BEGIN;
DO $vciq_archive_budget$
BEGIN
    PERFORM pg_catalog.pg_advisory_xact_lock(1447257425, 1095910216);
    IF {STORAGE_HEADROOM_SQL} IS DISTINCT FROM TRUE THEN
        RAISE EXCEPTION USING ERRCODE = '54000', MESSAGE = 'archive storage headroom insufficient';
    END IF;
END;
$vciq_archive_budget$;
"""


class ArchiveUploadError(ValueError):
    """A safe, fixed error message that never includes private tool output."""


def classify_preflight_failure(stderr: bytes, returncode: int) -> str:
    """Return only fixed labels from a bounded private preflight error sample.

    Never return or interpolate server text, SQL, paths, host, role or password.
    A category is a diagnostic hint, not a verified root cause.
    """
    if len(stderr) > MAX_PREFLIGHT_DIAGNOSTIC_BYTES:
        return "archive database command failed (diagnostic-size-limit)"
    sample = stderr.lower()
    categories = (
        ("authentication", (b"password authentication failed", b"no password supplied",
                            b"authentication failed", b"invalid password")),
        ("pooler-identity", (b"tenant or user not found", b"tenant not found",
                             b"user not found", b"role does not exist")),
        ("startup-parameter", (b"unsupported startup parameter", b"unsupported startup option",
                               b"invalid startup parameter", b"unrecognized configuration parameter")),
        ("certificate-or-tls", (b"certificate verify failed", b"certificate verification failed",
                                 b"root certificate", b"server certificate", b"ssl error",
                                 b"tls error", b"does not support ssl", b"ssl is required")),
        ("network", (b"could not translate host name", b"connection refused",
                     b"timeout expired", b"network is unreachable", b"no route to host",
                     b"could not connect to server", b"server closed the connection unexpectedly")),
        ("database-permission", (b"permission denied", b"archive preflight rejected")),
    )
    matched = {category for category, markers in categories
               if any(marker in sample for marker in markers)}
    if len(matched) == 1:
        return "archive database command failed (" + next(iter(matched)) + ")"
    if len(matched) > 1:
        return "archive database command failed (ambiguous-diagnostic)"
    if returncode == 3 and stderr:
        return "archive database command failed (database-query-rejected)"
    return "archive database command failed"


def _uri_part(value: str | None) -> str:
    if value is None or re.search(r"%(?![0-9a-fA-F]{2})", value):
        raise ArchiveUploadError("invalid archive connection configuration")
    try:
        decoded = unquote(value, encoding="utf-8", errors="strict")
    except UnicodeError:
        raise ArchiveUploadError("invalid archive connection configuration") from None
    if not decoded or any(ord(c) < 32 or ord(c) == 127 for c in decoded):
        raise ArchiveUploadError("invalid archive connection configuration")
    return decoded


def connection_environment(source: Mapping[str, str]) -> dict[str, str]:
    """Parse a narrow URI; never give libpq the caller's raw connection string."""
    uri = source.get(DATABASE_URL_ENV, "")
    if (not uri or len(uri) > 8192 or any(c.isspace() or ord(c) < 32 for c in uri)
            or uri.count("@") != 1):
        raise ArchiveUploadError("missing or invalid archive connection configuration")
    try:
        parsed = urlsplit(uri)
        host = parsed.hostname or ""
        port = 5432 if parsed.port is None else parsed.port
        username = _uri_part(parsed.username)
        password = _uri_part(parsed.password)
        database = _uri_part(parsed.path.removeprefix("/"))
        query = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
    except (ValueError, UnicodeError):
        raise ArchiveUploadError("invalid archive connection configuration") from None
    if (parsed.scheme not in {"postgres", "postgresql"} or parsed.fragment
            or database != "postgres" or port != 5432
            or query not in ([], [("sslmode", "verify-full")])):
        raise ArchiveUploadError("archive connection options are not permitted")
    direct = host == f"db.{PROJECT_REF}.supabase.co" and username == EXPECTED_ROLE
    pooler = (re.fullmatch(r"[a-z0-9][a-z0-9-]*\.pooler\.supabase\.com", host)
              and username == f"{EXPECTED_ROLE}.{PROJECT_REF}")
    if not (direct or pooler):
        raise ArchiveUploadError("archive endpoint or database role is not permitted")
    # Do not inherit PG*, SSL key logging, startup/loader hooks or other service
    # credentials. psql receives only a minimal process and libpq environment.
    return {
        "PATH": source.get("PATH", os.defpath),
        "LANG": "C", "LC_ALL": "C",
        "PGHOST": host, "PGPORT": str(port), "PGDATABASE": database,
        "PGUSER": username, "PGPASSWORD": password,
        "PGSSLMODE": "verify-full", "PGGSSENCMODE": "disable",
        "PGCONNECT_TIMEOUT": str(CONNECT_TIMEOUT_SECONDS),
        "PGAPPNAME": "vciq-private-candidate-archive",
        "PGCLIENTENCODING": "UTF8",
        "PGOPTIONS": (
            "-c statement_timeout=15000 -c lock_timeout=5000 "
            "-c idle_in_transaction_session_timeout=15000 "
            "-c row_security=on -c search_path=pg_catalog -c client_min_messages=warning"
        ),
    }


def _read_root_certificate(source: Mapping[str, str]) -> bytes:
    try:
        path = Path(source.get(ROOT_CERT_ENV, ""))
        if not path.is_absolute():
            raise ValueError
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            before = os.fstat(handle.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_mode & 0o022
                    or before.st_uid not in {0, os.geteuid()}
                    or not 0 < before.st_size <= MAX_CERT_BYTES):
                raise ValueError
            data = handle.read(MAX_CERT_BYTES + 1)
            after = os.fstat(handle.fileno())
            if ((before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                    != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                    or len(data) != before.st_size
                    or b"-----BEGIN CERTIFICATE-----" not in data
                    or b"-----END CERTIFICATE-----" not in data
                    or b"PRIVATE KEY" in data):
                raise ValueError
            return data
    except (OSError, ValueError):
        raise ArchiveUploadError("invalid archive root certificate file") from None


def _json_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ArchiveUploadError("invalid archive database response")
        obj[key] = value
    return obj


def decode_database_row(data: bytes) -> dict:
    """Accept exactly one bounded JSON object, with no duplicate keys/NaN."""
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_RESULT_BYTES:
        raise ArchiveUploadError("invalid archive database response")
    try:
        obj = json.loads(
            data, object_pairs_hook=_json_object,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()),
        )
    except (ValueError, UnicodeError, RecursionError):
        raise ArchiveUploadError("invalid archive database response") from None
    if not isinstance(obj, dict):
        raise ArchiveUploadError("invalid archive database response")
    return obj


class PsqlArchiveClient:
    """Bounded, noninteractive psql calls with no raw output in exceptions."""

    def __init__(self, source: Mapping[str, str] | None = None, *,
                 runner: Callable | None = None):
        source = os.environ if source is None else source
        self._env = connection_environment(source)
        self._certificate = _read_root_certificate(source)
        self._runner = subprocess.run if runner is None else runner
        self._psql = shutil.which("psql", path=self._env["PATH"])
        if not self._psql:
            raise ArchiveUploadError("PostgreSQL psql client is required")

    def query(self, sql: str, *, guarded: bool = False) -> dict:
        if guarded:
            sql = SESSION_GUARD_SQL + "\n" + sql
        data = (sql + "\n").encode("utf-8")
        if len(data) > MAX_SQL_BYTES:
            raise ArchiveUploadError("archive query exceeds the private payload limit")
        argv = [
            self._psql, "--no-psqlrc", "--no-password", "--no-readline",
            "--quiet", "--tuples-only", "--no-align",
            "--set=ON_ERROR_STOP=1", "--set=ECHO=none",
            "--set=ECHO_HIDDEN=off", "--set=VERBOSITY=terse",
            "--pset=pager=off",
        ]
        try:
            # Snapshot the trusted CA into a private directory so a caller's
            # mutable file cannot change the trust roots between connections.
            with tempfile.TemporaryDirectory(prefix="vciq-archive-client-") as directory:
                cert = Path(directory) / "root.crt"
                fd = os.open(cert, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(self._certificate)
                env = {**self._env, "PGSSLROOTCERT": str(cert)}
                # Disk-backed private output avoids unbounded subprocess PIPE
                # buffering. Only the fixed read-only preflight may classify a
                # bounded stderr sample; payload-bearing calls discard stderr.
                preflight_only = not guarded and sql == PREFLIGHT_SELECT + ";"
                with (tempfile.TemporaryFile(mode="w+b", dir=directory) as output,
                      tempfile.TemporaryFile(mode="w+b", dir=directory) as diagnostic):
                    result = self._runner(
                        argv, input=data, stdout=output,
                        stderr=diagnostic if preflight_only else subprocess.DEVNULL,
                        env=env, timeout=PROCESS_TIMEOUT_SECONDS, check=False,
                        shell=False,
                    )
                    if result.returncode != 0:
                        if preflight_only:
                            diagnostic.seek(0)
                            sample = diagnostic.read(MAX_PREFLIGHT_DIAGNOSTIC_BYTES + 1)
                            raise ArchiveUploadError(classify_preflight_failure(sample, result.returncode))
                        raise ArchiveUploadError("archive database command failed")
                    output.seek(0, os.SEEK_END)
                    if output.tell() > MAX_RESULT_BYTES:
                        raise ArchiveUploadError("archive database response exceeds the limit")
                    output.seek(0)
                    return decode_database_row(output.read(MAX_RESULT_BYTES + 1))
        except subprocess.TimeoutExpired:
            raise ArchiveUploadError("archive database command timed out") from None
        except OSError:
            raise ArchiveUploadError("archive database client could not run") from None

    def preflight(self) -> dict:
        checks = self.query(PREFLIGHT_SELECT + ";")
        if set(checks) == PREFLIGHT_KEYS and checks.get("capacity_constraint") is False:
            raise ArchiveUploadError("archive database capacity constraint does not match reviewed codec")
        if set(checks) == PREFLIGHT_KEYS and checks.get("storage_headroom") is False:
            raise ArchiveUploadError("archive database pilot storage headroom insufficient")
        if set(checks) != PREFLIGHT_KEYS or any(value is not True for value in checks.values()):
            raise ArchiveUploadError("archive database authorization preflight failed")
        return {
            "schemaVersion": 1, "kind": "private-candidate-archive-connection-check",
            "databaseRole": EXPECTED_ROLE, "tlsMode": "verify-full",
            "preflightPassed": True, "publicationVerified": False,
        }

    def insert(self, payload: dict) -> None:
        insert = build_insert_sql(payload).rstrip(";")
        row = self.query(
            WRITE_HEADROOM_GUARD_SQL + "\nWITH inserted AS (" + insert + ") "
            "SELECT json_build_object('inserted', count(*)) FROM inserted;\nCOMMIT;",
            guarded=True,
        )
        if (set(row) != {"inserted"} or type(row["inserted"]) is not int
                or row["inserted"] not in (0, 1)):
            raise ArchiveUploadError("invalid archive insert acknowledgement")

    def read(self, raw_sha256: str) -> dict:
        select = build_select_sql(raw_sha256).rstrip(";")
        return self.query("SELECT row_to_json(archived) FROM (" + select + ") archived;",
                          guarded=True)

    def storage_status(self) -> dict:
        # One fixed, read-only transaction checks the real login before reading
        # aggregate metadata. Do not call the write-capacity preflight here.
        row = self.query(STORAGE_STATUS_SQL)
        _validate_storage_status_row(row)
        headroom = (PILOT_DATABASE_CEILING_BYTES - PILOT_WRITE_RESERVE_BYTES
                    - row["databaseBytes"])
        return {
            **row, "schemaVersion": 1, "kind": "private-candidate-archive-storage-status",
            "archiveTotalBytes": row["archiveTableBytes"] + row["archiveIndexBytes"],
            "pilotDatabaseCeilingBytes": PILOT_DATABASE_CEILING_BYTES,
            "writeReserveBytes": PILOT_WRITE_RESERVE_BYTES,
            "remainingBeforeWriteGuardBytes": max(0, headroom),
            "writeGuardDeficitBytes": max(0, -headroom),
            "writeHeadroomSufficient": headroom >= 0,
            "authorizationPassed": True, "databaseContacted": True, "readOnly": True,
            "publicationVerified": False,
        }


def _validate_storage_status_row(row: dict) -> None:
    """Reject extra fields and non-aggregate values before anything is printed."""
    invalid = "invalid archive storage status response"
    if set(row) != STORAGE_STATUS_KEYS or any(
            type(row[key]) is not int or not 0 <= row[key] <= 2**63 - 1
            for key in STORAGE_STATUS_INTEGER_KEYS):
        raise ArchiveUploadError(invalid)
    dates = {}
    for key in ("measuredAt", "oldestArchiveAt", "newestArchiveAt"):
        value = row[key]
        if value is None and key != "measuredAt" and row["archiveRows"] == 0:
            continue
        if (not isinstance(value, str) or not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\+00:00", value)):
            raise ArchiveUploadError(invalid)
        try:
            dates[key] = datetime.fromisoformat(value)
        except ValueError:
            raise ArchiveUploadError(invalid) from None
    if row["archiveRows"] == 0:
        if (row["oldestArchiveAt"] is not None or row["newestArchiveAt"] is not None
                or row["archiveCompressedBytes"] != 0 or row["archiveRawBytes"] != 0):
            raise ArchiveUploadError(invalid)
    elif (dates["oldestArchiveAt"] > dates["newestArchiveAt"]
          or min(row["archiveCompressedBytes"], row["archiveRawBytes"]) < row["archiveRows"]):
        raise ArchiveUploadError(invalid)


def _private_output(path: Path) -> Path:
    target = private_ledger_path(path)
    info = target.parent.stat()
    if not stat.S_ISDIR(info.st_mode) or not _owner_only(info):
        raise ArchiveUploadError("archive output directory must be owner-only")
    return target


def _write_receipt(path: Path, receipt: dict) -> None:
    """Install an immutable 0600 receipt, preserving prior evidence on failure."""
    path = _private_output(path)
    data = (json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n").encode()
    directory_info = path.parent.stat()
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    staged = None
    try:
        opened = os.fstat(fd)
        if (not _owner_only(opened)
                or (directory_info.st_dev, directory_info.st_ino) != (opened.st_dev, opened.st_ino)):
            raise ArchiveUploadError("archive receipt directory changed")
        staged = ".upload-receipt-" + secrets.token_hex(16) + ".tmp"
        out = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                      0o600, dir_fd=fd)
        with os.fdopen(out, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        current = path.parent.stat()
        if (not _owner_only(current)
                or (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino)):
            raise ArchiveUploadError("archive receipt directory changed")
        try:
            os.link(staged, path.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        except FileExistsError:
            if _read_private_file(path.name, dir_fd=fd) != data:
                raise ArchiveUploadError("archive receipt conflicts with existing evidence")
        os.unlink(staged, dir_fd=fd)
        staged = None
        os.fsync(fd)
        if _read_private_file(path.name, dir_fd=fd) != data:
            raise ArchiveUploadError("archive receipt verification failed")
        current = path.parent.stat()
        if (not _owner_only(current)
                or (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino)):
            raise ArchiveUploadError("archive receipt directory changed")
    finally:
        if staged is not None:
            try:
                os.unlink(staged, dir_fd=fd)
            except FileNotFoundError:
                pass
        os.close(fd)


def upload_ledger(ledger: Path, restore_dir: Path, receipt_path: Path, *,
                  client: PsqlArchiveClient) -> dict:
    """Only a separately fetched, exact-byte restored ledger earns a receipt."""
    try:
        ledger = private_ledger_path(ledger)
        original = _read_private_file(ledger)
    except (OSError, ValueError, TypeError):
        raise ArchiveUploadError("archive ledger read or permissions failed") from None
    original_sha = hashlib.sha256(original).hexdigest()
    try:
        payload = prepare_archive_payload(original)
    except ArchiveCapacityError as exc:
        raise ArchiveUploadError(
            f"archive compressed capacity exceeded: rawBytes={exc.raw_size}, "
            f"compressedBytes={exc.compressed_size}, limitBytes={MAX_COMPRESSED_BYTES}"
        ) from None
    except (OSError, ValueError, KeyError, TypeError):
        raise ArchiveUploadError("archive prepared ledger validation failed") from None
    try:
        restore_path = _private_output(Path(restore_dir) / (original_sha + ".json"))
        receipt_path = _private_output(receipt_path)
    except ArchiveUploadError:
        raise
    except (OSError, ValueError, TypeError):
        raise ArchiveUploadError("archive private output configuration failed") from None
    if receipt_path in {ledger, restore_path}:
        raise ArchiveUploadError("archive receipt must be separate from ledger files")
    if payload["raw_sha256"] != original_sha:
        raise ArchiveUploadError("archive preparation changed the expected digest")
    client.preflight()
    client.insert(payload)
    # A distinct subprocess/connection must read the committed row, including
    # ON CONFLICT retries. An INSERT response is never used as restore evidence.
    readback = client.read(original_sha)
    try:
        restored = restore_archive_row(readback)
    except (OSError, ValueError, KeyError, TypeError):
        raise ArchiveUploadError("archive remote readback validation failed") from None
    if (readback["raw_sha256"] != original_sha
            or hashlib.sha256(restored).hexdigest() != original_sha
            or restored != original):
        raise ArchiveUploadError("archive readback differs from the original ledger")
    try:
        restore_archive_to_file(readback, restore_path)
        restored_file = _read_private_file(restore_path)
    except (OSError, ValueError, KeyError, TypeError):
        raise ArchiveUploadError("archive private restore failed") from None
    if restored_file != original:
        raise ArchiveUploadError("archive restored file differs from the original ledger")
    receipt = {
        "schemaVersion": 1, "kind": "private-candidate-archive-upload",
        "databaseRole": EXPECTED_ROLE, "tlsMode": "verify-full",
        "rawSha256": original_sha, "compressedSha256": readback["compressed_sha256"],
        "sizeBytes": len(original), "compressedSizeBytes": readback["compressed_size_bytes"],
        "articleCount": readback["article_count"],
        "publicationBinding": readback["publication_binding"],
        "remoteReadbackVerified": True, "exactBytesVerified": True,
        "publicationVerified": False,
    }
    _write_receipt(receipt_path, receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--restore-dir", type=Path)
    parser.add_argument("--receipt", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-connection", action="store_true")
    modes.add_argument("--measure-capacity", action="store_true")
    modes.add_argument("--storage-status", action="store_true",
                       help="Read aggregate database/archive sizes without uploading a ledger")
    args = parser.parse_args(argv)
    if args.measure_capacity:
        if not args.ledger or args.restore_dir or args.receipt:
            parser.error("--measure-capacity requires only --ledger")
        try:
            ledger = private_ledger_path(args.ledger)
            result = measure_archive_capacity(_read_private_file(ledger))
        except (OSError, ValueError, KeyError, TypeError):
            print(json.dumps({"kind": "private-archive-capacity-check",
                              "status": "invalid-prepared-ledger",
                              "publicationVerified": False}))
            return 1
        print(json.dumps({"kind": "private-archive-capacity-check", **result,
                          "databaseContacted": False, "publicationVerified": False},
                         sort_keys=True))
        return int(not result["fitsCompressedBudget"])
    if args.check_connection or args.storage_status:
        if any((args.ledger, args.restore_dir, args.receipt)):
            mode = "--storage-status" if args.storage_status else "--check-connection"
            parser.error(mode + " cannot be combined with upload paths")
    elif not all((args.ledger, args.restore_dir, args.receipt)):
        parser.error("--ledger, --restore-dir and --receipt are required")
    try:
        client = PsqlArchiveClient()
        if args.storage_status:
            result = client.storage_status()
        elif args.check_connection:
            result = client.preflight()
        else:
            result = upload_ledger(args.ledger, args.restore_dir, args.receipt, client=client)
    except ArchiveUploadError as exc:
        print("Private archive failed: " + str(exc), file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError):
        # Codec/filesystem exceptions can include private paths or data. Keep
        # the public error fixed and leave any prior receipt unchanged.
        print("Private archive failed: invalid private archive input or evidence", file=sys.stderr)
        return 1
    if args.storage_status:
        # Valid aggregate measurements only; insufficient headroom is a result,
        # not a failed diagnostic. Uploads still enforce their existing guard.
        print(json.dumps(result, sort_keys=True))
        return 0
    # Print only fixed status flags. The complete receipt remains private.
    print(json.dumps({
        "kind": result["kind"],
        "preflightPassed": True,
        "remoteReadbackVerified": result.get("remoteReadbackVerified", False),
        "exactBytesVerified": result.get("exactBytesVerified", False),
        "publicationVerified": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
