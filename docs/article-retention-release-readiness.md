# Article retention: delivery and production acceptance

This is the release boundary for Draft PR #711. The change improves article
retention and evidence accounting; it is not a site redesign or an approval
of the underlying news claims. This page is a concise entry point to the
experiment history in [the shadow report](article-rolling-retention-shadow.md).

## Deliverable and current boundary

The development package provides:

- An opt-in rolling-retention path that combines eligible history and incoming
  observations, applies source/link/publication checks, deduplicates, and then
  applies the existing source limits and global capacity of 1200.
- Same-input comparison of legacy and rolling paths, including downstream
  entity migration, tracking enrichment and final snapshot retention.
- Private candidate decisions and exact identity reconciliation, plus
  owner-only atomic writes, immutable commit/blob binding, private cloud archive
  codecs and exact-byte restore tooling.
- Bounded source diagnostics, regression tests, and a machine-checked coverage
  index. Alternative routes and proposed news policies stay distinct from the
  configured production source policies.

Production is not enabled by this PR. An unset or false repository variable
`VCIQ_ROLLING_RETENTION_ENABLED` keeps the existing frequent-refresh path.
The opt-in path is now implemented behind that switch: it uses the protected
`candidate-ledger-production` environment, binds and restores each candidate
before push, and carries its digest through the terminal Pages publication.
The validation workflow has read-only repository access and does not publish
its candidate ledgers.

## Three-gate acceptance update

See the [operational runbook](article-publication-acceptance.md) and
[sanitized machine-readable receipt](article-publication-acceptance-20261203.json).
The [production-integration record](article-retention-production-integration-20261203.json)
separately records the implemented workflow and inspected database authorization.
The current package passed **482 distinct local tests**, extending the prior
384-test acceptance with uploader, terminal binding, push retry, handoff and
deployment-gate checks. The configured groups now contain 292 + 23 + 143 + 24
cases. Two real Git rehearsals verify a metadata-only concurrent push retry and
an article-changing concurrent push rejection. Their cloud transport is a local
adapter; they are not evidence of a dedicated production database login.

The complete frontend CI exposed an older blanket rule forbidding checkout in
the deploy job. Its test now permits only the audited verifier checkout pinned
to the exact archived SHA and requires successful public acceptance before the
Research Agent. It explicitly forbids new crawling, data processing, Git writes
or refresh dispatches during deployment. The ten Pages contract tests are now
also included in this focused validation workflow.

| Gate | Evidence obtained | Remaining production work |
| --- | --- | --- |
| Final snapshot reconciliation | Fresh YC shadow reconciled 676/676 final identities; every enabled push attempt now binds its last amended commit; terminal Pages rebinding requires ancestor history and identical article bytes | Run the implemented chain on the approved production refresh and verify its successful deployed commit |
| Private persistent storage | Real 4,127,465-byte cloud object restored exactly; dedicated restricted NOLOGIN role and RLS policies provisioned; verified-TLS uploader and independent readback implemented | Configure dedicated login and protected environment secrets, then pass real CI authentication, upload and restore |
| Real refresh and page acceptance | Existing public snapshot and live homepage smoke passed; new Pages artifact byte comparison, archive-before-deploy gate and post-deploy commit/hash/count verification implemented | Activate the approved rolling path and repeat acceptance on its actual new production refresh |

The fresh run found an authored-company preservation bug: primary rows with a
legacy media-level label could lose their company slug before title deduplication.
The existing primary-source guard now preserves that attribution, with three
regression tests and independent review. Both affected primary-company records
survive the corrected run. The remaining four merged baseline records are AMD
same-company, same-date, equal-title pairs with retained representatives, in
accordance with the existing title policy. No unexplained final loss was found.

This capture observed one already-known URL under two source identities and
introduced zero new unique URLs. The 676-row result is a private shadow snapshot,
not a change to the 680-row canonical file verified at 12:32 UTC on December 3,
2026. The recorded homepage's 716 total included its separate 36-item projection; these
counts must not be used as a before/after retention gain.

## What the website can gain after activation

| Existing consumer | Improvement from the shared article data | Further integration needed |
| --- | --- | --- |
| Home feed, updates and following feed | Eligible historical articles are less likely to disappear when a source returns a smaller replacement batch | Activate the production data path and verify a published refresh |
| Company, people and sector research | More stable related-article and evidence history | Validate entity attribution; this PR does not fix every classification error |
| Search and research briefs | A more stable article pool for existing indices and evidence selection | Rebuild or refresh the relevant consumers; ranking/UI changes are separate |
| Missing-item diagnostics | Maintainers can trace observed candidates through parser, quality, deduplication and retention decisions | Project reviewed aggregate reasons into a public schema before adding a UI; never serve the private candidate ledger |
| Source-health display | Reviewable capture, parse and exclusion summaries | Integrate a sanitized summary with the existing source-health pipeline |

Current homepage recommendation diagnostics describe selection and rendering
in the browser. The new private ledger describes earlier collection and
publication stages. These two views are not yet connected.

Retention remains bounded by quality, source policy, deduplication and capacity.
It is not an unlimited news archive. A publisher's claim, a review-queue hint,
and a confirmed financing event remain different evidence states.

## Verified scope as of December 3, 2026

The current feed/discovery plan contains 877 unique enabled sources. The
coverage index records 318 distinct compared sources: 126 from historical
summaries and 192 from detailed receipts. Another 559 remain. This 36.3% is
comparison coverage, not collection success or percentage of engineering work
completed. The plan excludes separately handled official-company, SEC, X and
paper groups.

The following acceptance flags are still false:

- All configured feed/discovery sources compared.
- One simultaneous full-source snapshot verified.
- Durable private production archive verified.

The privileged cloud persistence/restore pilot has passed. The scheduled
workflow now has an implemented upload/readback path and a prepared restricted
database role, but its login and protected environment credentials remain
unconfigured. Catalog inspection is not a successful dedicated-client login.

The 674-row experimental baseline and any later public site article count are
different snapshots. They must not be presented as a before/after improvement.
Synthetic regression fixtures and bounded institutional diagnostics do not add
full-plan coverage credit.

## Production acceptance sequence

1. **Review the development package.** Confirm the exact proposed commit, its
   regression/CI results, changed source semantics and experiment limitations.
2. **Configure the implemented integration.** Follow the operational runbook to
   configure the dedicated login and the two protected environment secrets.
   Keep the repository switch off until the approved rollout. No general
   migration or application service credential is accepted by the uploader.
3. **Reconcile the final publishable snapshot.** The crawler's current
   `ledger.finish` runs before entity migration, tracking enrichment and final
   retention. Production also repeats these stages after a rebase. The finalizer
   now runs inside each retry after the last commit amend and before
   push. Concurrent article-baseline changes stop that run. Successful push
   supplies the digest for metadata-only handoffs; a recrawl supplies a new
   digest. Pages rebinds and restores the ledger for its exact terminal commit
   before deployment. Push, archive and deployment remain separate evidence.
4. **Verify the configured private sink from CI.** The isolated cloud archive,
   restricted authorization and real operator persistence/restore pilot are
   complete. Verify the dedicated runner login and exact-byte upload/readback;
   assign an owner for storage budget, retention and independent backup.
   Temporary runner files are not the persistent sink. Candidate details must
   not enter a public artifact.
5. **Complete the agreed source and concurrency gates.** Extend same-input
   coverage, verify full-refresh and rebase interactions, and review the separate
   official-company/X adapters. Explicitly describe any accepted phased scope;
   do not label partial source validation as full-source approval.
6. **Activate and verify the website.** After the separate production change is
   approved, inspect a real refresh: eligible old articles remain according to
   policy, eligible new articles reach the shared snapshot, final identities
   reconcile, the private archive restores, and affected pages expose the same
   published data. Verify the rollback route before declaring rollout complete.

Development delivery, production activation, and full-source acceptance are
separate milestones. Completion requires evidence for the milestone being
claimed; passing a diagnostic or CI run cannot substitute for the remaining
production work.
