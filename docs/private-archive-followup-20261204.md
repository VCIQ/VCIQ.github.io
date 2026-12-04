# Bounded production acceptance: follow-up gates

The 1086 refresh and 6020 terminal Pages deployment passed. The exact
791-article snapshot was independently verified at 12:31 UTC. Research
Agent 1013 and its subsequent Pages 6021 also passed; the article blob is
unchanged. The operator restored the rolling retention switch to false.
This is evidence of one bounded audited cycle, not continuous operation.

## Raw-parser evidence gaps

The production binding reports incomplete exact raw-parser identity
coverage. Five earlier local shadow samples have 215/215, 233/233, 6/6,
21/21 and 2/2 exact matches. They are separate, potentially overlapping
samples and do not establish production-wide coverage.

The manual `audit-private-archive-coverage.yml` uses the existing protected
main-only environment to read exactly one immutable archive, verify its
compressed and original bytes, recompute the original strict coverage
metric, and categorize missing identities. Explicit directed adapter
representative paths, same-source exact URL hashes with different article
IDs, adapter-only observations and no recorded evidence are separate
diagnostics. None counts as an exact parser match. The output contains
aggregate counts and source-ID hashes only, never raw candidate identities,
titles, URLs, ledger bytes or credentials. The workflow has no write,
crawl, deployment or artifact-upload step and works with rollout false.
Resolve source-ID hashes against known configured sources before planning
targeted instrumentation; do not invent missing original candidates.

## Long-term storage design proposal (not provisioned)

The first accepted cycle stored two compressed objects of 2,346,015 and
2,346,004 bytes, total 4,692,019 bytes. At 12 cycles per day this projects
56.3 MB/day, 1.69 GB/30 days and 5.07 GB/90 days for one copy, before
retries, metadata, independent backups, or changes in capture volume.

Supabase Free has 500 MB database and 1 GB object storage quota. The
existing database cannot sustain this load. Cloudflare R2 Standard has
10 GB-month included usage, conditional create-only S3 writes, and bucket
locks. It is a proposed separate provider, not an existing configured
account. See https://supabase.com/pricing and
https://developers.cloudflare.com/r2/pricing/,
https://developers.cloudflare.com/r2/api/s3/conditional-operations/,
https://developers.cloudflare.com/r2/buckets/bucket-locks/.

Recommended architecture:

1. Keep existing archive rows immutable. Introduce a separate private,
   append-only index with raw and compressed hashes, byte sizes, format
   version, object key, exact publication binding and verified readback.
   Do not change the existing table or move/delete pilot evidence yet.
2. Put complete deterministic gzip bytes at a content-addressed object key
   in a private bucket. Use HTTPS with verified TLS, a bucket-scoped data
   credential, separate administrative credentials, conditional creation
   and locked retention. An existing object must be read and verified, not
   blindly treated as a success. No public URL, credentials in Git, or
   browser access. Confirm the live lock/permissions contract first.
3. Independently GET the complete object with strict size bounds, verify
   compressed SHA-256, decompress with raw-size bounds, compare every byte
   and validate the prepared snapshot binding. Only then append the index
   and emit a private receipt. A timeout or missing/mismatched object fails
   closed before publish; do not use ETag as the content hash.
4. Preserve the existing source-to-terminal handoff and exact public
   snapshot check. Track a verified secondary copy separately; a second
   copy under the same account is not an independent backup. Test restores
   before any migration or deletion. Keep old Postgres read compatibility.
5. Require an explicit budget and retention decision. The projected
   90-day primary data volume is about 5.07 GB; two copies would already
   exceed 10 GB at that retention point before overhead. An indefinitely
   growing archive will exceed any free allowance. No automatic deletion,
   provider account creation, payment commitment or data export is approved
   by this design. Keep rollout false until storage and backup acceptance.
