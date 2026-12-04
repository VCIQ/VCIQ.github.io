# Private object archive: isolated prototype

This follow-up addresses storage growth identified during bounded production
acceptance of refresh 1086. It does not change the existing Postgres archive,
production workflows, rollout switch or the published website.

The shared restore validator is also hardened: the independently stored
publication binding must retain the original integer schema version and
boolean parser-coverage flag. Python's equality between `true`, `1` and `1.0`
must not allow altered metadata to pass. Existing correctly typed archives,
including those explicitly reporting incomplete parser coverage, remain valid.

The first accepted production cycle stored 4,692,019 compressed bytes across
its source and terminal archive. At twelve cycles per day, primary storage
alone grows by about 1.69 GB per thirty days. A private object store and small
immutable index are preferable to retaining every compressed payload in the
application database. The actual budget, retention period and independent
backup policy still require operator agreement.

## Implemented contract

`tools/private_candidate_object_archive.py` reuses the existing prepared
ledger codec and bounds. It separates binary gzip bytes from an index manifest
containing exact hashes, lengths and publication binding. The object key
includes both the original and compressed SHA-256. The S3 adapter takes an
already configured client; it does not read or create credentials.

- PUT uses `IfNoneMatch="*"`; a recognized existing-object or bucket-lock
  response is not accepted until a separate GET has returned the full exact
  bytes. Unknown responses or timeouts fail closed; retry the same content key.
- GET requires the expected length and raw gzip bytes, rejects partial or
  excess responses, verifies compressed/original hashes and binding through
  the existing bounded restoration codec, and closes the response stream.
- The index is written only after object restoration succeeds. It must itself
  enforce immutable create-or-existing behavior. Its independent readback must
  match the original canonical manifest. A failed index write can leave an
  unindexed object; retry without deleting or overwriting the original object.
- The prototype receipt explicitly marks production configuration, bucket
  lock verification, independent backup, and publication as false.

The tests use an injected in-memory S3 and index implementation, including a
multi-MiB synthetic ledger and injected failures. They do not authenticate to
or establish interoperability with a real provider. The abstract index is
not yet a database migration or production implementation.

## Proposed live acceptance gates (not authorized or performed here)

1. Confirm the chosen provider/account, budget and retention policy. R2
   Standard currently includes 10 GB-month of storage; free allowance does
   not imply an unlimited free archive. Review the current pricing and plan
   separate backup capacity.
2. Configure a private test bucket with no public access and a retention lock.
   Use separate administrative and bucket-scoped data credentials; validate
   the real SDK, verified TLS endpoint, bounded timeouts and credentials.
3. Run synthetic-object tests of conditional creation, protected overwrite,
   exact readback and recovery. Verify provider-side lock settings separately;
   a conditional response alone does not prove the bucket is locked.
4. Implement and review a separate append-only index in the private database,
   with narrowly scoped permissions. Verify index conflicts, ambiguous writes
   and recovery. Keep the existing Postgres archive readable.
5. Establish and test an independently controlled backup. Only after the
   complete live acceptance should a separately reviewed change connect the
   object backend to the refresh and terminal publication workflows.

No provider account, paid service, bucket, secret, database schema, archive
transfer, deletion or production activation is included in this proposal.

Provider references (checked December 4, 2026):
- https://developers.cloudflare.com/r2/api/s3/conditional-operations/
- https://developers.cloudflare.com/r2/buckets/bucket-locks/
- https://developers.cloudflare.com/r2/pricing/
