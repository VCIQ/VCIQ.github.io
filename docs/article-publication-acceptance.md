# Article publication: three acceptance gates

This runbook connects final snapshot reconciliation, private persistence and
public-page verification for Draft PR #711. It distinguishes an immutable
prepared snapshot from a successfully pushed commit and a deployed Pages build.
The production refresh switch is not enabled by these tools.

## 1. Bind the ledger to the final commit

`tools.finalize_candidate_ledger` reads the exact committed
`public/data/articles.json` blob and requires identical working-file bytes.
It reconciles a copy of the original crawler ledger, checks article counts and
unique IDs, rejects every unaccounted final identity, and records:

- The full commit SHA, tree SHA and snapshot Git blob OID.
- The SHA-256 of the exact snapshot bytes and original crawler-ledger bytes.
- Final identity reconciliation and separate raw-parser identity coverage.

It archives the bound bytes before installing the final output filename.
Identical retries preserve the digest; conflicting evidence is never replaced.
Input and output are separate owner-only files outside the checkout. The
archive directory must already exist with owner-only access.

```sh
python -m tools.finalize_candidate_ledger \
  --ledger "$VCIQ_CANDIDATE_LEDGER" \
  --snapshot public/data/articles.json \
  --commit "$FINAL_COMMIT_SHA" \
  --output "$PRIVATE_FINAL_LEDGER" \
  --archive-dir "$PRIVATE_ARCHIVE_DIRECTORY"
```

For production integration, resolve `FINAL_COMMIT_SHA` **inside each push
retry**, after the last rebase, migration, enrichment, retention, validation and
commit amend. Finalize and persist that exact candidate before pushing it. A
failed push followed by a new rebase requires a new binding. An unmatched
identity introduced by the rebase must stop that candidate; it must not acquire
invented raw-parser provenance.

The binding reports `state=prepared`. Successful push and Pages deployment
remain separate observations. Incomplete raw-parser coverage is reported
separately from final identity reconciliation and must be assessed explicitly
for the claimed release scope.

## 2. Persist and restore privately

The reviewed schema specification is
[`private-candidate-archive-schema.sql`](private-candidate-archive-schema.sql).
It defines an isolated private table, forced row-level security, no application
access grants, compressed-byte digest constraints, and mutation guards against
update, deletion and truncation. The existing tracking-event data model is not
used for candidate payloads.

`tools.private_candidate_archive_store` provides this sequence:

1. `prepare_archive_payload(ledger_bytes)` validates the completed binding and
   reconciliation, then produces deterministic bounded gzip bytes and hashes.
2. `build_insert_sql(payload)` creates an append-only insert. A matching primary
   key does not overwrite its existing row.
3. `build_select_sql(raw_sha256)` retrieves the stored row in a separate request.
4. `restore_archive_to_file(row, output)` verifies compressed and original byte
   counts/hashes, binding metadata and reconciliation, then installs the exact
   original bytes privately without replacing existing evidence.
5. Compare the restored hash and length with the independently retained
   finalization receipt. An insert response alone is insufficient acceptance.

The pilot uses privileged operator access through the existing connected
database. Browser roles and the existing application service role have no
archive schema/table privileges. It does not establish a production CI identity.
Payloads, generated insert SQL, raw candidate rows and connection credentials
must remain outside public Git files, workflow logs and public artifacts.

The proposed production codec accepts at most 8 MiB compressed and 128 MiB uncompressed per
object and fails closed if either bound is exceeded. Pilot evidence is retained
append-only. A production retention policy, storage budget and independent
backup policy still need an explicit operational owner; reading the same cloud
database back is a restore test, not a separately administered backup test.

### Implemented dedicated production connection

[`private-candidate-archive-writer.sql`](private-candidate-archive-writer.sql)
provisions `vciq_archive_writer` with NOLOGIN, no password, no inheritance or
role memberships, no administrative attributes, and no archive mutation or
schema-creation privileges. Its grants are CONNECT, archive schema USAGE,
archive SELECT/INSERT and the digest constraint's extension usage. Both RLS
policies target only this role. The role and policies were applied to the
existing private archive on December 3; login has not been enabled.

Actual catalog inspection confirmed all 13 non-identity checks in the uploader
preflight, zero public business-table access, no public/extensions CREATE, and
two unchanged archive rows. The connected administrator's attempt to SET ROLE
was denied by existing access control; no membership was added to bypass it.
The real session remains `postgres`, so the uploader's dedicated-login identity
check correctly does not pass. This is authorization-configuration evidence,
not a successful dedicated TLS login or runner upload. The security check
reported only the two pre-existing warnings concerning `public.rls_auto_enable()`;
that unrelated function was not modified.

`tools.upload_private_candidate_ledger` now implements the complete connection,
append and readback path using stdlib and `psql`. It accepts only the dedicated
role in this fixed project, database `postgres`, port 5432 and verified TLS with
the supplied CA. It discards inherited libpq overrides, excludes credentials
and SQL from argv and logs, limits time/size, and rechecks authorization inside
each write and read session. An immutable private receipt is installed only
after independently fetched bytes exactly match the original ledger. The same
checks apply to insert-conflict retries.

```sh
python -m tools.upload_private_candidate_ledger --check-connection
python -m tools.upload_private_candidate_ledger \
  --ledger "$PRIVATE_FINAL_LEDGER" \
  --restore-dir "$PRIVATE_RESTORE_DIRECTORY" \
  --receipt "$PRIVATE_UPLOAD_RECEIPT"
```

Configure `VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL` and an absolute
`VCIQ_CANDIDATE_ARCHIVE_SSLROOTCERT` CA-file path in the caller's private process
environment. Do not place real credentials in these commands, Git or chat.

### Protected environment configuration and activation

These are the remaining operator steps; code and SQL authorization are prepared:

1. Configure a unique password privately for `vciq_archive_writer` and enable
   LOGIN using an authorized database administration channel. Preserve its
   existing limited grants and role attributes. Do not use the general database
   admin, browser or application service identity in the workflow.
2. Create GitHub Actions environment `candidate-ledger-production`, restrict
   deployment branches to selected branch `main`, and store two environment
   secrets: `VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL` and
   `VCIQ_CANDIDATE_ARCHIVE_CA_PEM`. The latter contains the trusted PEM CA from
   the project's connection settings. The connection URI uses either the direct
   project host with user `vciq_archive_writer`, or the project's Session pooler
   at port 5432 with user `vciq_archive_writer.myittypubjaztfakecwc`. URL-encode
   the password. The only optional URI query is `sslmode=verify-full`.
3. Keep `VCIQ_ROLLING_RETENTION_ENABLED` unset or false while reviewing and
   merging the approved code. The protected jobs use `deployment: false`, so
   archive access does not claim a Pages deployment. Use branch restrictions;
   required reviewers or wait timers would pause scheduled refreshes.
4. After the separate production activation is approved, set repository
   variable `VCIQ_ROLLING_RETENTION_ENABLED=true` and dispatch frequent refresh
   on `main` with `force_crawl=true` and `require_candidate_ledger=true`.
   The enabled job checks the dedicated login before crawling and refuses a
   missing credential, wrong identity, TLS failure or failed permission check.
5. Follow that run through discovery/onboarding to Pages. Verify the successful
   push digest, terminal archive job, deployment and public acceptance. Test
   affected site interactions against the resulting deployment. Do not infer
   this acceptance from the older privileged persistence pilot.

Current connected tools can edit repository code and database authorization,
but do not expose GitHub environment/secret administration; the available
coding shell has no authenticated `gh` session. Configure secrets directly in
the protected environment and report completion without sending their values.

### Read-only connection diagnostic after a failed first activation

The first explicitly enabled run, #1073 (47227621350), passed the new-mode
and crawler-entry checks but stopped in archive preflight with the generic
database-command failure. It performed no crawl or data commit. The operator
restored the rollout switch to false. The precise database failure remains
unverified.

Keep the switch false. After this follow-up is reviewed and merged, manually
dispatch `validate-private-archive-connection.yml` on main. This protected
read-only job uses the same credentials, verified TLS and authorization
preflight, with no archive insert, article crawl, repository write or deployment.
Only fixed diagnostic categories may be printed; original stderr and payload
data are never published. The category is a hint, not proof of a root cause.
Do not reset credentials or weaken TLS based on an unclassified error.
A successful connection check still does not certify archive write/readback
or website acceptance. Proceed to the separately approved forced audited
refresh only after the read-only preflight succeeds.

### Production retry and terminal publication chain

The enabled frequent job captures the starting article blob. Each push attempt
fetches `main` once and refuses to rebase if its article blob changed. It then
rebases the same fetched ref, repeats downstream processing, amends the commit,
finalizes its ledger, uploads and restores it, and only then attempts the push.
A successful push creates a separate private receipt and exposes only the
verified ledger digest. Failed attempts remain prepared evidence, not published
evidence. An ambiguous network failure after server acceptance stops safely on
the next baseline check; use a fresh forced crawl rather than infer success.

Discovery and onboarding preserve this digest through metadata-only changes.
A required article recrawl discards the old digest and passes
`require_candidate_ledger=true`; the receiving frequent workflow fails if the
rolling switch was disabled while that request queued. The fresh crawl must
supply a new successfully pushed ledger.

Pages compares the built article file with the committed file. For an audited
handoff, a separate protected archive job restores the source ledger by its
exact digest, proves its bound commit is an ancestor of the terminal commit,
and verifies that both commits contain identical article bytes. It then
re-finalizes, reuploads and independently restores a new ledger for exact
`github.sha`. Deployment is gated on that success. The post-deploy verifier
gets its expected commit/hash/count from the archive receipt and has six
bounded propagation attempts; failure prevents the Research Agent continuation.

Direct legacy publications and other refresh workflows without a ledger digest
retain their existing behavior. This is an opt-in audited frequent-refresh
chain, not a claim that every repository publication is already archived.
Setting the rolling variable false returns future frequent runs to legacy;
it is not an automatic rollback of an already deployed snapshot. Queued audited
recrawls deliberately fail closed rather than silently change mode.

## 3. Verify the deployed file and page

`tools.verify_article_publication` performs bounded read-only requests to the
fixed production provenance, canonical article JSON, homepage and optional
ranked-projection endpoints. Supply expectations from the committed snapshot
or its binding receipt, not from the live response being checked.

```sh
python -m tools.verify_article_publication \
  --expected-commit "$PUBLISHED_COMMIT_SHA" \
  --expected-snapshot-sha256 "$PUBLISHED_SNAPSHOT_SHA256" \
  --expected-article-count "$PUBLISHED_ARTICLE_COUNT" \
  --report "$PRIVATE_PAGE_ACCEPTANCE_REPORT"
```

The verifier requires the expected main-branch Pages deployment, identical
provenance before and after capture, exact article-file bytes, matching counts,
unique nonempty IDs/canonical URLs, and at least one actual static HTML article
link matching the snapshot. Script JSON alone does not count as a rendered link.

The homepage also loads a ranked projection. Its displayed combined total is
reported separately and is never required to equal the canonical ledger count.
An unavailable optional projection is reported separately. Browser interaction,
personalized filters and activation of rolling retention are not inferred from
this static smoke check.

## Evidence states

| Evidence | What it establishes | What remains separate |
| --- | --- | --- |
| Bound private rehearsal | Exact final identities, immutable Git bytes, deterministic binding | Push, production refresh and deployment |
| Remote archive readback and exact restore | The real cloud object can be recovered without changing its bytes | Production CI credentials, retention operations and independent backup |
| Existing deployment verification | Expected public bytes, stable provenance and matching static links | Deployment of the draft change and browser interaction |
| New production refresh acceptance | The approved new path ran and its final bytes reached the website | Broader source coverage outside the explicitly accepted rollout scope |

The configured feed/discovery comparison index remains a separate acceptance
dimension. Repeating a bounded YC fixture or exercising archive codecs does not
add new full-plan source coverage.

## December 3, 2026 evidence

The [sanitized acceptance receipt](article-publication-acceptance-20261203.json)
records the fresh run and its exact hashes. At 12:48 UTC, bounded YC collection
used the verified public baseline from commit
`d25d25af09734b1be5a8509dc277142b1758ca04`: 680 rows and byte SHA-256
`fec244dad8515c827a6ac0d2b81d6305e851542194719136ba0d3d2658d59c5f`.
It recorded 30 raw observations, two accepted source identities and one known
URL; no new unique URL was introduced.

After the primary-company preservation fix, rolling processing retained 676
rows. All four removed baseline URLs have retained same-company, same-date,
equal-title AMD representatives. The original cross-company title pair remains
intact. The same-input legacy path retained 675 rows. These are bounded shadow
results, not a deployed improvement or a full-source acceptance result.

The final shadow file is bound to private rehearsal commit
`be19951e1e6864697f22948aa1c34841f7adc1cb` and has snapshot SHA-256
`87f1986339aed1f62087a39138c2dd3b7d86e431f9e866ad9cca81cc00b064de`.
The bound ledger matches all 676 final identities, has complete 2/2 raw-parser
identity coverage, and preserves its original crawler ledger. It was actually
inserted into the private cloud database, downloaded through a separate query
and restored to a separate owner-only directory: **4,127,465 bytes**, SHA-256
`ee753938d9ad8d0f222090c5b6e126d971b022c3190f1c1796c97551587a74ce`.
Compressed size is 141,965 bytes. Identical finalization and restore retries
passed. The earlier pre-fix pilot also verified an insert retry added zero rows.

The existing public deployment passed the static verifier: 680 unique IDs and
canonical URLs, exact expected bytes, stable provenance and ten matching static
article links. The separate 36-item projection explains the homepage's 716
combined total. A live browser smoke also exercised the recommendation channel,
an OpenAI query, clearing that query and restoring the initial focus channel;
the expected UI changes were observed. The browser can additionally load its
existing incremental channel, so those results are not a new canonical count.
The static verifier's own `browserInteractionTested=false` remains accurate;
the separately recorded browser smoke provides that limited UI evidence.

All **384** tests in the shadow workflow's four configured groups passed locally
(290 + 23 + 47 + 24). Forty new tests exercise final binding, archive codecs and
public verification; three further tests cover the discovered attribution bug.
The deployed site still uses the prior production path. No public candidate
payload, new source registration, financing/Gold change or production rollout
is represented by this receipt.


### Production-scale archive capacity check (December 4)

Production run 1085 (47317658811) passed credential preflight, crawl,
deterministic retention and quality validation, then stopped before pushing
with a generic archive-input/evidence failure. The crawler reported 1,099
incoming occurrences and an intermediate 846-article snapshot. The failed
runner did not publish a recoverable ledger artifact. Database metadata
still showed only the two earlier pilot archives (compressed sizes
141,351–141,965 bytes). The application and database both cap each
compressed archive at 1,048,576 bytes. The failed run's actual size and
root cause are not known.

Keep the production switch false. The new nonpublishing capacity workflow
captures a fresh news batch on an isolated runner, applies the existing
retention and validation sequence, binds a local-only commit, and measures
the exact deterministic gzip size without connecting to PostgreSQL.
It emits only aggregate size/count/fit values and deletes temporary
evidence on exit. It does not use production archive secrets, publish
artifacts, push a commit, deploy Pages, or certify production readback.
A fresh sample cannot reconstruct the failed run.

The uploader now distinguishes size rejection, prepared-ledger validation,
local input/output and remote restore failures without printing raw data
or exceptions. Existing size, reconciliation, TLS, identity, and append-only
constraints remain unchanged. A capacity increase, if supported by the
measured evidence, must be reviewed together with the database limit and
transport budget; never omit evidence to make a ledger fit.

### Measured capacity and coordinated 8 MiB proposal

The isolated real capture in run 47322487039 completed preparation with
851 final articles, 22,301,382 raw ledger bytes and 2,245,063 deterministic
gzip bytes (2.14 MiB). The command correctly exited nonzero because the
original 1,048,576-byte compressed budget was exceeded. No database was
contacted. This proves a real production-sized capacity problem, but cannot
reconstruct the missing ledger from failed run 1085.

The proposed follow-up raises the bounded compressed limit to 8,388,608
bytes, derives the SQL and JSON readback budgets from base64 expansion, and
checks the actual validated database capacity constraint on every protected
session. The 128 MiB raw limit, exact-byte restoration, digest constraints,
dedicated identity and append-only guards remain unchanged.
The separate `private-candidate-archive-capacity-8mib.sql` is a reviewed
deployment specification, not an automatic CI migration. Keep the rollout
off; the new client rejects an unmigrated or unexpected database constraint.
No schema mutation has been executed by this proposal.

Capacity per object is not a storage retention budget. Read-only catalog
inspection measured 275,811,475 database bytes and 360,448 archive-relation
bytes (two historical pilot rows). At the measured 2,245,063 bytes and
twelve captures/day, payloads alone would add about 25.7 MiB/day, or 771 MiB
per 30 days, before terminal rebindings, retries, indexes and backups.
Confirm the actual plan quota, available headroom, approved archive retention
and independent backup policy before enabling continuous production use.
No historical evidence is deleted to meet a quota.

### Bounded Free Plan pilot (proposed December 4)

The organization plan was confirmed as Free via Supabase project/organization
metadata. Supabase documents a 500 MB database quota on that plan, with
read-only mode when exceeded. See the official database-size guide:
https://supabase.com/docs/guides/platform/database-size

The read-only catalog measurement returned 275,811,475 bytes for the current
database and 291,085,109 bytes for all databases in the cluster. The proposed
pilot checks the current database (which the archive writer can inspect)
against a conservative 400,000,000-byte ceiling, reserving 32 MiB before
each archive write. The first preflight fails before crawling if the reserve
does not fit. A second check runs under a transaction-scoped advisory lock
before each cooperating archive insert; the independently fetched readback
does not require new write headroom. Existing authorization and capacity
checks remain required. Other business writers do not acquire this lock,
so this is an early-stop margin, not an exact provider-quota enforcement or
guarantee against simultaneous external growth.

The current database passes this proposed headroom check. This is a bounded
pilot only: a 32 MiB reserve allows current database growth only up to
366,445,568 bytes before a new write is refused. At the measured sample size,
continuous archiving would exhaust even that margin within days, potentially
sooner with terminal copies, concurrent business growth or retries. Before
continuous activation, the operator must choose a funded capacity plan or a
separate private long-term archive with a reviewed retention/backup policy.
No billing upgrade, data deletion, grant change or production activation is
performed by this code change. The migration and dedicated-login live write
and readback acceptance are still outstanding.
