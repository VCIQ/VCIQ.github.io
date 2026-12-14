# Website research links — independent admission prototype (offline Draft)

This change supplies an isolated website-research link contract and a business-channel preview adapter. It is not connected to a production reader or writer. No actual publisher or BCG source has been activated; the tests use synthetic example.org links. The live WeChat automatic/reviewed writers, homepage, publication gate, and preference weights remain untouched.

## Trust boundary

A separately authenticated operator process must supply current allowed origins, the expected snapshot content hash, per-item review receipts bound to item hash/revision and the applicable existing quality-policy version, expiry, and current withdrawal information. These are caller trust inputs, NOT permissions asserted by the candidate feed. The prototype cannot prove the real-world legal scope of a receipt; no production approval ledger, signing or writer is added. Missing, held, revoked or expired approval fails closed. Source terms and permitted use, original date/identity and factual/editorial quality require real review. No new quality threshold or recommendation weights are introduced; numerical values in tests are synthetic.

The independently typed snapshot uses a separate source and URL-derived ID prefix, bounded fields, strict HTTPS publisher article paths, stable SHA-256 content/identity checks, day-precision publication dates, and explicit withdrawal tombstones. Its original-link contract does not admit WeChat URLs, title/summary/body imports or arbitrary fields. The preview checks exact material URL, approved source-title fingerprint, existing archive, automatic and reviewed RSS layers, active business tracks, withdrawal ID/URL, and explicit homepage dismissal. The current trusted hash prevents stale snapshots from reviving removed items. Exact overlap is not cross-language semantic deduplication; a future writer must retain event/alias deduplication evidence. Date-only records are conservatively held at seven-day/future boundaries. They are not stamped with a fictitious minute.

Only already-authorized rows may be mapped into a business-only preview using the existing homepage recommendation scorer and latest-first comparator. This does not add any special publisher bonus, tracking matches, fabricated company or corroboration, or verified-fact claim. Existing WeChat rows stay intact. Do not persist or publish the preview as an RSS payload.

## Before live integration

1. Verify the operator's intended display and automatic collection scope with each publisher; separate a link-only permission from collection, titles, excerpts and body rights.
2. Implement authenticated approval/revocation and monotonic snapshot writer with replay/conflict protection, immutable approval bindings, separate public-feed validation and bounded read, and preservation of tombstones across refreshes. Do not expose private approval evidence or private preference records.
3. Wire the verified reader into the business channel only, with source labels, manual precedence, existing preference and feedback interfaces, source identity, region/query filters, and counts. Check failure/withdrawal and stale snapshots before allowing display.
4. Perform full CI and actual authorized-source/Pages/browser acceptance. Do not alter automatic or reviewed WeChat URL schemas or add any unverified sample article.


## Independent signed local writer (second stage)

The Node-only private journal validates Ed25519-signed operator commands against independently provisioned public keys, ledger ID, sequence, prior command hash, expected item revision, exact evidence digests and signed timestamps. The local operator must maintain a current trusted checkpoint outside the journal; an old journal plus an old checkpoint cannot be distinguished from a legitimate historical state. No key or real permission is provisioned here. Signed evidence is an operator attestation, not proof of publisher consent. A withdrawn ID cannot be reactivated by this implementation. Current policy/origin restrictions and approval expiry suppress staged items. The staged bundle is private, not a public website payload.

Local usage (only with independently authorized config and signed command files):

```sh
node --import tsx scripts/website-research-writer.ts apply CONFIG JOURNAL EXPECTED_HEAD SIGNED_COMMAND
node --import tsx scripts/website-research-writer.ts stage CONFIG JOURNAL EXPECTED_HEAD NEW_PRIVATE_STAGE_FILE
````

Both commands acquire a journal lock, use current system time and check the supplied external checkpoint. Apply replaces the journal atomically with restricted permissions. Stage creates a separate new local file and never publishes. Store configuration, journal, checkpoint, signing keys and private stage outside the public repository; a future authenticated production writer must persist the checkpoint transactionally and supply a verified reader to the business channel. No network writer or automatic collection is enabled.

Private release staging also filters stale day-precision records even if their permission receipt has not expired. The stage timestamp is the actual staging time, not an article publication timestamp; the ledger head remains the signed journal checkpoint. Stage files are created atomically without overwrite. The external checkpoint is still an operator responsibility; production transactionality and a public monotonic writer are not implemented.

## Independently pinned release and default-disabled business page (third stage)

A Node staging adapter replays the private journal at an external checkpoint, verifies complete public archive and both RSS layers, applies original-title/URL overlap and existing homepage quality gates, and returns a public-safe release plus a separate proposed deployment pin. Neither is automatically written or published. The envelope has no approval receipts, private hashes of permission/quality evidence, original title, keys or private feedback. A deployment must separately review and commit the exact release hash and trusted current journal checkpoint; a remote release cannot approve itself. Activation is **disabled** (pin is null). The release expires within 24 hours at most; each item retains its own expiry and conservative publication-date boundary. The reader only requests same-origin bounded files when the business channel is active and a reviewed pin exists. It verifies all three complete source snapshot byte hashes; changed data, revoked/changed pin, failed verification or timeout suppresses the independent website section. This deliberately conservative first route requires restaging and a new reviewed deployment when any bound snapshot changes. It is not a continuous production checkpoint or autonomous publishing system. Existing webpage ranking, follow/favorite/dismiss/share and RSS link rules remain unchanged; website-only rows do not enter RSS or other channels. The page uses the existing ranking comparator and displays day precision and source label, with no automatic deep research or tracking intake. Tests use only synthetic receipts and links. Production activation still requires genuine permissions, real approval/semantic dedup evidence, a trusted transactionally maintained checkpoint, deployment and browser acceptance.
