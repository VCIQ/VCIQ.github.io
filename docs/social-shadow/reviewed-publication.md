# Reviewed social records in company articles

This is the small publication bridge after the existing private shadow review.
An `accepted` lead remains a lead. A separate original-source, date, company and
event review is required before the read-only exporter prepares a public packet.
The packet must then pass the ordinary article gates and the existing repository
review / Pages publication process.

The initial `config/social_reviewed_publications.json` is deliberately empty.
The sealed batches and reports in the regression tests are synthetic offline
fixtures. They establish code behavior, not a successful live platform run. The
existing manually reviewed cross-platform case and the older WeChat innovation
feed release remain separate; neither is relabeled as worker production output.

## Evidence required before export

Use the current authorized private STATE and its existing verified interpreter.
This command neither starts a worker nor grants network access, changes platform
switches, moves credentials, changes ownership, accepts a lead, or writes STATE.

1. Complete a real bounded run using the existing
   [bounded acceptance procedure](bounded-acceptance.md). A worker export needs
   one search job, one search page, a one-record limit and at most 120 seconds,
   a successful non-replay live report, an intact sealed batch, a successful
   receipt, a reconciled checkpoint and the matching imported SignalStore rows.
   Existing WeChat `operator-html` batches can also be reviewed; their collection
   method stays `operator_html`, never `bounded_worker`.
2. Materialize and review the exact candidate using
   [the private review commands](review.md). Export requires an active accepted
   revision, its exact fingerprint, pinned signal/content evidence and unchanged
   current material. A stale acceptance cannot approve changed content. The
   separate publication review must occur after that acceptance.
3. Actually open the canonical original page, or examine the corresponding
   retained native platform response. Save the reviewed UTF-8 text under STATE
   with the existing private-file safeguards. It must include the real publisher,
   original title (or the source text from which a derived title was made), the
   explicit publication field, the named target company and the relevant event.
   Keep the original bytes and their SHA-256. HTML can be converted to readable
   text locally, but the reviewer must check the conversion against the captured
   original. A normalized `signal_observation`, queue item or a newly written
   explanation is **not** independent original-source evidence. Re-serializing
   the same standardized item does not satisfy this step.
4. In the private request, record the actual original field / selector and explain
   its interpretation in `publicationField`. Use the exact visible publication
   fragment as `publishedText`, preserving its raw time when present. A full date
   must agree with the stored observation. If the observation has second
   precision, the original field must also support that clock: an explicit
   timestamp or native 10/13-digit epoch. A day-only header cannot prove a stored
   second-level instant; use the real native field or hold the record. A raw
   minute is accepted only if the stored seconds are zero. Explicit offsets are
   compared as instants; absent offsets are not invented.
5. Confirm one of the configured 42 companies by exact name or registered alias
   in the original material. Supply a full event date and a short exact event
   locator of at least 12 characters. This is a publication review, not an
   assertion that a platform author is the company or that a media claim is true.
   New articles remain `D / discovery`, with originality unresolved.
6. If the snapshot already has the same event, select its exact article ID and
   separately review that representative's original. Both originals must contain
   the same company, event day and exact shared factual locator. Different dates,
   later progress or a merely similar subject must not be attached as a
   restatement. The bridge requires `same_event_restatement`, appends one
   `relatedSources` link and preserves the representative's title, summary,
   classification, evidence grade and first-seen time. It does not create a new
   event or call the extra source independent corroboration.

The local actor label and hashes provide traceability, not identity
authentication, electronic signatures or proof that a publisher's claim is true.
The publication request is an explicit reviewer attestation backed by retained
original evidence. Repository review is still the publishing authority.

## Private request

The request uses exact fields; unknown extra fields are rejected. Store it under
STATE, for example `publication-reviews/<request-id>.json`. All evidence and batch
paths below are **relative to STATE**. Use the real values, not these placeholders.

```json
{
  "schemaVersion": 1,
  "kind": "social_publication_review",
  "candidateKey": "<exact accepted candidate key>",
  "candidateFingerprint": "<exact accepted revision fingerprint>",
  "batch": "runs/<actual current run UUID>/batch",
  "firstSeenBatch": "runs/<actual earliest observation run UUID>/batch",
  "company": "<configured canonical company name>",
  "sourceEvidence": {
    "path": "review-evidence/<capture>.txt",
    "sha256": "<actual capture SHA-256>",
    "url": "<exact canonical platform URL>",
    "kind": "original_page_text",
    "checkedAt": "<actual absolute check time>",
    "companyText": "<exact company name or registered alias in original>",
    "eventDateText": "<exact original fragment with full event date>",
    "eventText": "<exact event fact locator, 12-350 characters>",
    "title": "<exact accepted observation title>",
    "publisher": "<actual publisher displayed in original>",
    "publishedText": "<exact original complete publication date/time field>",
    "publicationField": "<real original selector/native field and interpretation>"
  },
  "targetEvidence": null,
  "representativeArticleId": null,
  "eventDate": "<YYYY-MM-DD from original event>",
  "relationship": "originality_unresolved",
  "summary": "<bounded reviewed paraphrase; no original full text>",
  "type": "<existing publishable event type>",
  "region": "<existing valid region>",
  "sector": "<existing sector>",
  "reviewMethod": "project_authorized_assistant",
  "reviewedBy": "<actual reviewer label>",
  "reviewedAt": "<actual absolute review time>"
}
```

`kind` in source evidence can instead be `native_response_text`; this permits the
actual native epoch publication field. `reviewMethod` can be `human` or
`project_authorized_assistant`, according to who performed this review. It is
independent of how the item was collected.

For a restatement, use `relationship: same_event_restatement`, the existing
`representativeArticleId`, and a separate `targetEvidence` object containing
exactly `path`, `sha256`, `url`, `kind`, `checkedAt`, `companyText`,
`eventDateText`, `eventText`. Its event locator must match the source locator.
Keep `summary`, `type`, `region`, and `sector` equal to the existing article.

`firstSeenBatch` must prove the SignalStore's actual earliest observation, which
may be older than the reviewed current batch. The exporter does not substitute
the review time, file modification time or event date. Public provenance shows
per-source first discovery, current collection method and later review time
separately. It makes no claim about the earliest observation's collection method.

For an original day with no timezone, the future-date check uses the latest
possible civil day at the check instant (UTC+14 envelope). This prevents wrongly
rejecting an Asian publisher's current day while UTC is still on the previous
day. The output stays a day: no invented midnight or timezone is added. Absolute
second-level dates must be no later than the actual original-source check.

## Export a public packet without writes

Run from the intended code checkout containing the current public baseline. The
exporter always reads that checkout's `public/data/articles.json` and public
manifest. It opens both private databases read-only and rechecks the baseline
bytes before stdout. Keep the private request and captures on the private machine.

```sh
SOCIAL_ARTICLES_SHA="$("$SOCIAL_PYTHON" -c 'import hashlib,pathlib; print(hashlib.sha256(pathlib.Path("public/data/articles.json").read_bytes()).hexdigest())')"
"$SOCIAL_PYTHON" -B -m tools.social.reviewed_release_cli \
  --state-dir "$SOCIAL_STATE" \
  --request "publication-reviews/<actual request-id>.json" \
  --expected-articles-sha256 "$SOCIAL_ARTICLES_SHA" > "$SOCIAL_PACKET"
```

Set the task-specific variables to the already verified interpreter, authorized
STATE and an explicit output file. Check the exit code before using stdout. The
file is a small public change packet: SHA-bound baseline, one article upsert or
related-source update, any ordinary retention removals, one public review record
and reproducible snapshot metadata. It contains no private paths, candidate
queue payload, cookies, credentials or raw original body. Do not publish the
private request, captures, sealed batches, SQLite databases or worker report.

The packet explicitly says `productionChanged: false` and
`collectionCountsChanged: false`. It is not a publishing receipt. Repeating an
already applied exact release produces a no-op. If an old released article has
expired or its reviewed material changed, export holds it rather than silently
recreating it.

## Apply only in a clean isolated release branch

Root prepares a clean linked Git worktree on a review branch from the intended
latest main using the existing repository process. Keep the public packet outside
the tracked tree. Use the same reviewed code/configuration. The application
helper cannot run in the main checkout, on `main`/`master`, on a detached HEAD or
with tracked local edits. It checks the exact local HEAD, packet SHA, article SHA
and manifest SHA before any mutation.

```sh
SOCIAL_HEAD="$(git rev-parse HEAD)"
SOCIAL_PACKET_SHA="$("$SOCIAL_PYTHON" -c 'import hashlib,pathlib,sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())' "$SOCIAL_PACKET")"
"$SOCIAL_PYTHON" -B -m tools.apply_social_reviewed_release \
  --packet "$SOCIAL_PACKET" --expected-packet-sha256 "$SOCIAL_PACKET_SHA" \
  --expected-head "$SOCIAL_HEAD"

# After reviewing the dry-run result, use the same exact values once.
"$SOCIAL_PYTHON" -B -m tools.apply_social_reviewed_release \
  --packet "$SOCIAL_PACKET" --expected-packet-sha256 "$SOCIAL_PACKET_SHA" \
  --expected-head "$SOCIAL_HEAD" --apply
```

The helper recomputes the change through the existing source evidence,
publication, quality, exact company/track and ordinary retention rules. It does
not trust arbitrary packet metadata or permit a related source to rewrite its
representative. Existing unrelated title duplicates are not re-deduplicated as a
side effect of publishing one reviewed item.

Only these public files are staged as one review bundle:

- `public/data/articles.json`
- `config/social_reviewed_publications.json`
- `public/data/prelisting_collection_summary.json`

All new bytes are prepared first, then the clean HEAD and original bytes are
checked again. Each file replacement is atomic; ordinary write failures restore
the preceding bytes. This is **not a crash-atomic three-file filesystem
transaction**. A killed process can leave an uncommitted partial worktree; the
clean guard prevents reuse until the operator resolves it. The actual public
publication unit is the subsequent single reviewed Git commit / PR.

The helper never fetches, commits, pushes, dispatches Pages or approves its own
packet. Local HEAD validation does not establish remote freshness. If main or the
article/manifest baseline advances, reconcile the release branch through the
existing process and re-export against the new baseline. Do not blind-rebase an
old packet or hand-edit its hashes to force it through.

## Retention and 42-company reconciliation

New articles have a distinct reviewed social source ID, remain `D / discovery`,
and get the 42-company track only when every public-manifest identity field,
summary hash and actual first-seen instant matches. Ordinary media attribution,
financing correction, publication, quality, source-batch merging and capacity
retention still apply. There is no `curated` flag, official-source exemption or
promotion to primary/Gold. Existing source batches preserve this separate social
source; eventual ordinary retention can remove it. The manifest does not
re-inject removed articles.

If an ordinary successful source batch returns the same existing representative
without its reviewed `relatedSources`, enrichment restores only those public
links whose complete representative identity and material hash still match.
Changed title, summary, date, company, source or grade does not match. An expired
or absent representative is never recreated, and this projection changes no
article first-seen time, company, grade or classification.

The updated public summary measures the resulting retained snapshot. Since the
article SHA changed, old `currentRun` and display evidence are not reusable.
They stay unknown/pending until their respective real evidence is available.
The release cannot create raw discovered/fetched/accepted crawl counts. After
the existing Pages deployment, use its exact commit and the existing 42-page
verifier/observer to establish actual display. A restatement normally changes
provenance while leaving the event count unchanged.

Company/track cards show the checked original URL, publisher/platform, original
date field, original/restatement status, per-source first discovery and separate
collection/review methods. The old hand-curated case component is unchanged.

## Focused offline checks

```sh
python -m unittest tests.test_social_reviewed_release tests.test_full_refresh_input_guard
node --import tsx --test tests/social-reviewed-publications.test.ts
```

The new suite builds real-format sealed fixtures and real local SQLite stores,
then proves one synthetic D/discovery record survives ordinary postprocessing
with both its robotics and exact 42-company track. Rejection, original date/time,
pin/revision, live-receipt, first-seen, same-event, unchanged private bytes,
baseline race, isolated apply and rollback cases remain offline. Existing social
Linux/macOS CI discovers this suite; Pages unit tests discover the UI contract.
