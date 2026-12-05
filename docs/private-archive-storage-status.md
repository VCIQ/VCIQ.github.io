# Private archive storage status

Run this diagnostic with the existing dedicated archive writer connection and
trusted CA file already configured:

```bash
python -m tools.upload_private_candidate_ledger --storage-status
```

It needs the same `VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL` and
`VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT` environment variables as the uploader.
Do not put their values in command arguments or logs. No new account, permission,
migration, provider or paid feature is required.

## Read-only behavior

The command starts one explicit `BEGIN READ ONLY` transaction, checks the actual
login, grants, RLS policies and immutable-table protections in that same session,
then reads only aggregate archive metadata. It reuses the uploader's authorization
checks and requires a read-only transaction in place of the write-mode check.
It does not call the write-capacity preflight, so the diagnostic still works when
headroom is exhausted or the database's default is read-only.

The query does not select compressed payloads, candidate content, hashes,
publication bindings or other application tables. It does not insert, restore,
delete, acquire the writer's advisory lock, change rollout or create a receipt.
Connection verification, statement/lock timeouts and bounded, redacted transport
remain the same as the uploader. The output accepts only the known aggregate
fields, nonnegative integers and valid UTC timestamps.

## Output and limits

| Field | Meaning |
| --- | --- |
| `measuredAt` | Database statement time, UTC |
| `databaseBytes` | Size of the current PostgreSQL database |
| `archiveRows` | Number of archive rows visible to the checked role |
| `archiveCompressedBytes`, `archiveRawBytes` | Sums of the archive's recorded compressed and original lengths |
| `archiveTableBytes` | Archive table storage, including TOAST and table overhead, excluding its indexes |
| `archiveIndexBytes` | Archive index storage |
| `archiveTotalBytes` | Sum of archive table and index storage |
| `oldestArchiveAt`, `newestArchiveAt` | Earliest/latest archive creation time; both null for an empty archive |
| `pilotDatabaseCeilingBytes`, `writeReserveBytes` | Existing uploader constants; currently 400,000,000 bytes and 32 MiB |
| `remainingBeforeWriteGuardBytes` | max(0, ceiling - reserve - database size) |
| `writeGuardDeficitBytes` | max(0, database size + reserve - ceiling) |
| `writeHeadroomSufficient` | Whether the measured size satisfies the existing inclusive write-capacity comparison |

Exit **0** means a valid diagnostic was obtained, including when
`writeHeadroomSufficient` is false. Exit **1** means connection, authorization,
query or response validation failed. Invalid CLI combinations exit **2** before
opening a database connection. This is a diagnostic, not a replacement upload gate.

These are measurements, not a growth forecast, provider quota or billing check.
Database size excludes WAL and other cluster disk usage. Physical sizes may
change during measurement; other writers can consume the reported headroom
immediately afterward. Recorded raw/compressed lengths are logical payload
sizes, not amounts that can be reclaimed from the disk.

The result explicitly reports `readOnly: true`, `authorizationPassed: true`,
`databaseContacted: true` and `publicationVerified: false`.
It does not establish backup coverage, exact-byte restore or publication
acceptance. No scheduled execution or production workflow is enabled by this
change.

## Local verification

```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_upload_private_candidate_ledger.py
```

Synthetic transport tests cover empty archives, numeric/date validation, response
redaction, upload-path exclusion, one read-only guarded query and the capacity
boundary on both sides. Existing upload, error/redaction, budget, exact-restore
and multi-MiB transport tests remain in the same suite. No production connection
or real private ledger is used by these tests.

The existing `validate-article-retention.yml` PR workflow watches both the uploader
and its test file, and explicitly runs `tests.test_upload_private_candidate_ledger`
in the private-storage regression step. This change does not need a new workflow.

References:
- [PostgreSQL 17 transaction modes](https://www.postgresql.org/docs/17/sql-set-transaction.html)
- [PostgreSQL 17 database object sizes](https://www.postgresql.org/docs/17/functions-admin.html#FUNCTIONS-ADMIN-DBSIZE)
- [Supabase database size and disk size](https://supabase.com/docs/guides/platform/database-size)
