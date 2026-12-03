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
  owner-only atomic writes and content-addressed archive/restore tooling.
- Bounded source diagnostics, regression tests, and a machine-checked coverage
  index. Alternative routes and proposed news policies stay distinct from the
  configured production source policies.

Production is not enabled by this PR. The frequent-refresh workflow still runs
`crawl_with_innovation_listing_watchlist.py --source news` without
`--rolling-retention`. The validation workflow has read-only repository access
and does not publish its candidate ledgers.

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

The 674-row experimental baseline and any later public site article count are
different snapshots. They must not be presented as a before/after improvement.
Synthetic regression fixtures and bounded institutional diagnostics do not add
full-plan coverage credit.

## Production acceptance sequence

1. **Review the development package.** Confirm the exact proposed commit, its
   regression/CI results, changed source semantics and experiment limitations.
2. **Complete the activation integration.** Prepare the controlled production
   entrypoint with `--rolling-retention` and `VCIQ_CANDIDATE_LEDGER`, keeping a
   reviewable switch back to the default path. Test before enabling the schedule.
3. **Reconcile the final publishable snapshot.** The crawler's current
   `ledger.finish` runs before entity migration, tracking enrichment and final
   retention. Production also repeats these stages after a rebase. Reconcile
   the ledger after the final successful retry, retain exact identities and
   record the actual published version. A crawler intermediate result is not
   sufficient evidence of what reached the website.
4. **Deploy the private persistent sink.** Specify a real storage destination,
   service access, retention policy and failure reporting. Verify an independent
   restore. Local temporary files and CI runner temporary storage do not satisfy
   this requirement. Do not upload candidate details to a public artifact.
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
