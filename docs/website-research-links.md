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

