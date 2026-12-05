# Passive candidate evidence for a full refresh

The full refresh keeps its existing requests, parser limits, replacement,
classification, clustering and retention behavior. `PASSIVE_ACTIVE` is an
independent recording context; neither `ACTIVE` nor `RAW_ACTIVE` is enabled by
this feature. In particular, RSS/JSON `maxItems` and early stopping remain in
force. Observed raw entries are a lower bound, not an exhaustive discovery count.

## Three private receipts

The workflow initializes an owner-only directory outside the checkout under
`RUNNER_TEMP`. The directory is tied to `GITHUB_RUN_ID` and
`GITHUB_RUN_ATTEMPT`; a fresh nonce and the baseline file digest bind each phase.

1. `baseline.json` records exact identities from the original article snapshot
   before `prepare_full_refresh.py` or any tracking filter runs. It is separate
   from the short-ID refresh-delta baseline that the existing finalizer deletes.
2. `core.json` observes the real `crawl_with_wechat_registry --source all` return.
3. `official.json` observes the real `eastmoney_transport` / official crawler
   return, with copied recording contexts in its existing thread pool.

Only these two online workflow steps receive `VCIQ_FULL_AUDIT_PHASE`.
Validation-only, offline, rolling-retention and partial-source invocations cannot
write a successful full phase. Recording exceptions invalidate the audit without
changing a producer return or turning a healthy source into a crawler error.

The current full writer chain was checked against main
`0dce04411229dd8766c69eb0a26e663406c86163`: CNINFO/exchange and US filing publishers
write `listed_company_disclosures.json`; regulatory finalization merges statuses,
not article identities. Market and people refreshes write their own datasets.
Article migration, refinement, enrichment and retention can change classification,
filter or reorder existing articles. The two article producers therefore cover
the current identity-creation boundary. A future producer inserted between them
must receive an explicit audit integration; it cannot be silently called baseline.

## Final reconciliation and count meanings

Both the initial publication and rebase retry combine only the original baseline
and the two producers' actual `crawl-accepted` rows. Phase-two baseline rows do
not become historical baseline or new candidates. Phase input/output identity
checks reject an unobserved producer between the two crawls.

The unchanged global finalizer validator still accepts only `baseline` and
`crawl-accepted` origins. Its existing explicit representative support accounts
for real legacy merge output, including a previous ID paired with a new source
identity. Those mappings are recorded at the actual merge operation, never
inferred afterward from a URL. Mappings are applied in producer order, starting
when each candidate entered the run. The official phase can therefore restore
an identity replaced by the core phase without creating a false static cycle;
a later candidate never replays an earlier phase. Conflicting or cyclic mappings
within either phase are rejected. Representatives explain deduplication; they
are not promoted to accepted rows.

The 42-company report retains its original definition: current retained count is
the intersection of accepted exact identities and final retained identities.
Current new identity count additionally excludes the original baseline. Raw
fetch/discovery counters require their own observed evidence. Missing details or
unobserved raw parser branches do not become a successful fetch count.

Missing, failed, mixed, stale or unreconciled evidence makes `currentRun` unknown
and supplies a controlled public reason. It does not abort an otherwise valid
production refresh. The public aggregate always uses the exact final article
bytes; prior display receipts are cleared. Existing data/schema failures still
fail their original validators. CI diagnostics expose only allowlisted reason
codes, never exception text, identity hashes, content, URLs or private paths.

## Validation and private storage boundary

The existing `Validate full-source refresh` CI uses the same passive setup around
its already configured network crawl. After the final snapshot it runs
`python -m tools.full_refresh_candidate_audit summary --require-current` so an
unconnected real pipeline fails before merge. This adds no network crawl. Its
artifact has an explicit public allowlist: `public/data/articles.json` and
`public/data/prelisting_collection_summary.json`. This lets reviewers reconcile
the 42 aggregate rows with the exact article hash; no private receipt is included.

Private files use mode 0600 in a mode-0700 directory. No raw candidate ledger is
uploaded to GitHub Actions artifacts or copied into public data. The full workflow
does not have the frequent writer's protected private-archive setup. This change
does not request or reuse those credentials, change environment protection, or
claim durable archive storage. Evidence is temporary for the runner's lifetime;
the public aggregate declares `privateLedgerStorage: runner-temporary-only`.

Tests compare the existing main entry points with observation disabled/enabled,
including request sequence, returned result and snapshot bytes. They also cover
parser limits, threaded raw recording, original-baseline accounting, exact final
retention, real merge representatives, audit failure degradation, run binding,
private permissions and the CI-only evidence requirement.
