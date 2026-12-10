# 42-company collection evidence

`python -m tools.prelisting_collection_report` is a read-only projection. The
company scope comes from the enabled `track-jq5v2n` and `track-6l9y0y` entries in
`config/user_tracking.json`; it must contain exactly 20 + 22 distinct companies.
It never edits that scope, financing events, publication decisions, or Gold.

## Generate a report

```sh
python -m tools.prelisting_collection_report \
  --articles public/data/articles.json \
  --ledger "$VCIQ_PRIVATE_ROOT/final-bound-ledger.json" \
  --display-receipt "$VCIQ_PRIVATE_ROOT/company-pages.json" \
  --output "$VCIQ_PRIVATE_ROOT/company-output.json"
```

Use an owner-only directory outside the repository. `--ledger` and
`--display-receipt` are optional. Without them, affected current-run and display
counts remain `null`. Stdout contains provenance and aggregate counts; use
`--print-rows` only when intentionally inspecting the 42 detailed rows.

The report records exact SHA-256 hashes of its inputs. A current-run ledger must
be schema v2 with `publicationBinding.snapshotBytesSha256` matching the article
file bytes and a full committed `commitSha`. Reusing an old sample does not populate current-run counts. The
ledger's original `observedAt` and bound commit are preserved in the report.

## Automatic refresh and runtime evidence

Both full and frequent publication writers regenerate the public summary after
the final article writer and again after each successful rebase. The summary is
staged with the article and health snapshot in the same commit. Full refreshes
use [passive producer evidence](full-refresh-candidate-audit.md) without changing
collection or retention behavior. Successful same-run receipts are reconciled
against the final bytes; unavailable evidence retains exact snapshot totals and
sets current-run fields to `null`. Display fields always require a separate new
page receipt; a missing receipt never carries a previous displayed count forward.

When rolling retention supplies `VCIQ_CANDIDATE_LEDGER`, the frequent writer uses
the separate, explicit runtime mode:

```sh
python -m tools.prelisting_collection_report \
  --raw-ledger "$VCIQ_CANDIDATE_LEDGER" \
  --public-output public/data/prelisting_collection_summary.json
```

The raw ledger must be a successful crawler snapshot from within two hours of
the final snapshot's completed refresh clock (or generation clock when no
completed refresh exists). The normal job timeout is one hour. Failed, stale,
future or already-bound ledgers are rejected. The command copies and reconciles
candidate identities against the actual current article bytes; an unaccounted
final identity aborts publication. It neither rewrites the raw ledger nor changes
the subsequent private finalizer, archive, parser-coverage or successful-push
receipt process.

Runtime evidence has `stage: "runtime-final-snapshot"`, `commitSha: null` and
`publicationVerified: false`. It cannot be supplied as an ordinary `--ledger`.
The public summary exposes `snapshotArticlesSha256` for exact byte matching and
`evidence.currentRunKind` as `runtime-final-snapshot`, `committed-snapshot` or
`unavailable`. The false publication/deployment flags apply only to
`evidence.scope: "current-run-ledger"`: a ledger alone does not verify a push or
a deployed page. Independently valid company-page receipts still support
`displayedCount`, `displayObservedAt` and `verification.companyPageObserved`.

### Display reconciliation after Pages deployment

`Observe Pages deployment` reuses its existing completed-run and half-hour
reconciliation triggers to fetch the actual company pages. Its expected source
commit is the observed Pages run's `headSha`, not a newer diagnostic commit in
the checkout. It passes the freshly captured private receipt to:

```sh
python -m tools.prelisting_collection_report \
  --display-receipt "$VCIQ_PRIVATE_ROOT/company-pages.json" \
  --expected-commit "$DEPLOYED_COMMIT" --update-display-only \
  --public-output public/data/prelisting_collection_summary.json
```

This separate mode requires the existing summary's exact article hash, company
scope and retained counts to match. It also binds the receipt to the current
tracking/registry hashes and stable deployment provenance. It changes only
display counts, page-observation flags and display coverage; all current-run
statistics and their batch clock remain intact. Automatic publication requires
`passed: true` and all 42 company pages verified. Any missing page, timeout or
global snapshot/provenance mismatch leaves the public summary and its old
observation clock untouched; without previous evidence it remains pending.
Private reports can still describe partial coverage without publishing it.

The observer keeps the shared repository-writer lock. If main advances during
capture, the display write is skipped. A rejected push never rebases the page
receipt over newer inputs, and advancement after a successful push suppresses
its Pages dispatch. Diagnostic-only writes retain their existing rebase behavior. A
successful semantic display update explicitly dispatches Pages once because
`GITHUB_TOKEN` pushes do not trigger that workflow. Equal counts and coverage
leave the file bytes and observation clock unchanged, so the resulting Pages
completion does not create another deployment. A timestamp or run-ID change
alone never triggers publication or Research Agent execution.

## Count meanings

For a public website projection, additionally pass
`--public-output public/data/prelisting_collection_summary.json`. This uses the
pure `public_summary(report)` allowlist: company names, counts, batch/snapshot
dates, public source counters and verification flags only. Private ledger hashes,
paths, raw URL hashes, evidence records and article identities are excluded.
Run the command after each final article writer, including rebase retries.
Without an exact bound ledger or explicit current runtime ledger, current-run fields are reset to `null`; old run
evidence is never carried to a new snapshot. Add the new summary path to the
writer's staged data files. A caller may instead use the pure projection and
render snapshot totals directly from its current article snapshot.

| Field | Meaning |
|---|---|
| `currentRun.discoveredCount` | Unique URL hashes in recorded raw candidates attributed by exact title mention or an explicit single-company adapter scope. Unknown for legacy raw attribution. This is observed coverage, not exhaustive discovery. |
| `currentRun.fetchSucceededCount` | Unique observed URLs with explicit successful article-body requests, only when all attributed records carry a fetch result. RSS parsing alone leaves this unknown. |
| `currentRun.parsedAcceptedCount` | Unique raw parser identities accepted for an attributed company. Title mentions do not establish company relevance. |
| `currentRun.crawlAcceptedCount` | Distinct identities returned by the current crawler, attributed by structured identity or recorded raw evidence. |
| `currentRun.retainedCount` | Current crawler identities also present in the exact final snapshot with an exact structured company identity. |
| `currentRun.retainedNewIdentityCount` | The preceding count after excluding identities already in the crawl baseline. |
| `snapshotRetainedCount` | All final snapshot rows with an exact company name/alias or canonical slug, including retained history. |
| `snapshotTitleMentionOnlyCount` | Other snapshot rows mentioning a company without the structured identity required for retained coverage. |
| `displayedCount` | Snapshot identities actually listed in a valid supplied company-page receipt; missing, failed or mismatched receipts leave it unknown. |

`currentRun.sourceStageCounters` is a separate source-attempt measure. It accepts
explicit single-company `discovered`, `detailAttempted`, `detailFetchSucceeded`
and `detailParsedAccepted` counts only when `lastAttemptAt` lies between the bound
ledger's start and this snapshot's completion. Source totals can include eligible
URLs beyond a detail-fetch limit; they are not deduplicated URL/event counts.
Stale or malformed counters are excluded. `articleEligible: false` changelogs
stay in `nonArticleSources` with `datedSectionCount`, outside article totals.
Public source rows preserve the controlled `status`, `indexFetchSucceeded`,
`discoveryComplete` and `scanScope` fields so a failed or incomplete index cannot
be mistaken for an exhaustively observed zero. Private errors and index URLs
are not projected.

Exact identities are `(articleId, sourceId, sha256(source.url))`. Parser and
adapter identity changes are kept separate. URL count, identity count and
financing-event count are not interchangeable.

## Raw parser contract

Existing `record_raw` calls continue to work. They add hashed title/URL evidence
and a conservative literal title `companyMatches` list; no private raw title or
body is stored. ASCII names require word boundaries and short acronyms are not
used. A dedicated source adapter can provide stronger route attribution:

```python
record_raw(source_id, ordinal, title, url, decision, article,
           parser="prelisting-direct",
           company_matches=[canonical_company_name],
           detail_fetch_succeeded=True)
```

Only pass `detail_fetch_succeeded` for an actual article-body request. A fetched
page rejected by the parser may correctly have `True` and no accepted article.
Pass `False` on a failed body request. All supplied company names must belong to
the configured 42-name scope. Invalid attribution remains unknown.

The private raw record also accepts optional `detail_fetch_attempted`. Its
`detailFetchAttempted` / `detailFetchSucceeded` fields distinguish:

| Attempted | Succeeded | Evidence |
|---|---|---|
| `false` | absent | This parser operation did not request the detail page. |
| `true` | `true` | The detail request returned, including a later parser rejection or error. |
| `true` | `false` | The detail request failed. |
| absent or `true` | absent | No known request outcome; legacy records remain unknown. |

A supplied boolean result implies an attempt for existing adapters. Supplying a
result together with `detail_fetch_attempted=False` is rejected. Native company
HTML requests now record their result independently of parsing. The pure
`parse_feed_items` RSS/Atom parser marks only its own operation as not attempted;
it cannot prove what a later adapter does. Other legacy or specialized paths
remain unknown until instrumented at their actual request. No raw placeholder
is created for an empty or failed index, and uncaught producer errors still
propagate. Titleless failed/rejected records keep the existing attribution rules.
These private fields do not change the public count contract: a missing body
result, including an unattempted RSS detail, leaves the exact fetch count
unknown while preserving any independently observed successful lower bound.

## Company-page receipt contract

The report consumes a receipt captured by a separate public-site verifier:

```json
{
  "schemaVersion": 1,
  "kind": "prelisting-company-display",
  "deployedArticlesSha256": "sha256 of the exact deployed articles bytes",
  "deploymentRunId": "gha:123:1:pages-deploy",
  "canonicalSnapshotVerified": true,
  "stableDeploymentVerified": true,
  "observedAt": "2026-12-05T07:00:00Z",
  "perCompany": [
    {
      "company": "DeepSeek",
      "companySlug": "deepseek",
      "pageUrl": "https://vciq.github.io/companies/deepseek/",
      "pageKind": "company-profile",
      "companyVisible": true,
      "fetchedAt": "2026-12-05T06:59:00Z",
      "status": 200,
      "pageSha256": "sha256 of the fetched HTML bytes",
      "observedArticleIds": [],
      "observedArticleUrls": []
    }
  ]
}
```

Capture visible article links from the actual page, not embedded preload JSON.
Use one receipt per canonical company.
Company-profile receipts must use the registered `/companies/<slug>/` route.
Companies without a registered profile may use their exact configured
`/technology/<trackSlug>/` route with `pageKind: "watchlist-track"`; this proves
watchlist-page display, not a standalone company profile. `companyVisible` must
be observed in the page. Neither arbitrary same-host paths nor hidden JSON count.

The verifier must capture deployment
provenance before and after its reads to establish a stable deployment; retain
those records with the receipt. The report itself performs no network requests
and does not independently authenticate a supplied receipt. A successful page
with no matching article link is an observed zero, unlike a missing page.

## Final retained source counts

Create the page receipt with the bounded read-only verifier:

```sh
python -m tools.verify_prelisting_company_display \
  --expected-commit "$DEPLOYED_COMMIT" \
  --articles public/data/articles.json \
  --output "$VCIQ_PRIVATE_ROOT/company-pages.json"
```

It requires matching article bytes and unchanged deployment provenance before
and after the capture. Shared watchlist pages are fetched once each, with at
most four concurrent requests. Scripts, templates, preload JSON and explicitly
hidden elements are excluded from static anchor evidence. It does not claim
browser interaction or that every configured company has new articles.

`update_health`, `finalize_full_refresh` and `finalize_frequent_refresh` project
the exact snapshot's `sourceId` membership into `retainedCount`. Finalizers read
the neighbouring `source_health.json` only when present, so isolated replays do
not touch another checkout. They preserve published-stage counts, health history,
quarantine and recovery counters. Rebase/final-writer gates can explicitly use:

```sh
python tools/source_health_summary.py --articles public/data/articles.json
python tools/source_health_summary.py --check --articles public/data/articles.json
```

`retainedSnapshotSourceFingerprint` fingerprints the source count map, not all
article bytes. Per-company evidence uses the full article byte hash instead.

### Current-run candidate identity outcomes

`currentRun.candidateOutcomeCounts` partitions the existing unique `crawlAcceptedCount` for each company: retained with matching structured company identity; exact identity retained without matching company attribution; explicitly deduplicated with or without a surviving exact representative; not retained by the crawler; missing downstream or identity changed; and unknown/conflicting evidence. These are observed identity dispositions, not inferred editorial rejection causes. Raw mentions do not establish company attribution, and the same identity can contribute to several companies' counts. The seven fixed numeric buckets sum to `crawlAcceptedCount`; the first equals `retainedCount`. Missing/stale ledger evidence remains unknown, not zero. No candidate IDs, links, titles, arbitrary reason strings or raw ledger rows are added to the public summary. Older snapshots cannot be retroactively reconstructed from aggregate counts.
