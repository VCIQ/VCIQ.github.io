# Article rolling retention: shadow rollout

The frequent refresh could replace an entire historical source batch before
quality gates and global capacity were applied. The experimental
`--rolling-retention` option preserves eligible history, applies source
quarantine/link policy and classification/publication checks first, selects
stronger whole records during URL/title/event deduplication, and applies the
existing adaptive source limits and global capacity (1200) last.

Production scheduling and the default crawler path remain unchanged.

For the deliverable boundary, website impact and remaining activation steps,
see [release readiness](article-retention-release-readiness.md).

## Verification

```sh
python -m unittest tests.test_article_candidate_retention
python -m tools.audit_article_retention_replay --before c72afedc --after 49940d46 --ledger /tmp/vciq-retention-shadow.json
```

The replay uses a real historical baseline and only the newly published rows
visible in the later snapshot. It is not a raw historical crawl reconstruction;
rejected candidates and repeat observations are unavailable, and the later
source statuses are proxy inputs. Current configuration is used.

The optional live shadow workflow runs on an isolated checkout with read-only
repository permissions. It cannot push data or deploy Pages. It captures the
configured feed/discovery candidates once and runs both algorithms on deep
copies of the same input, including identical postprocessing. For a bounded
pilot, select specific enabled source IDs:

```sh
python -m tools.audit_article_retention_live --source-id openai-newsroom --source-id leiphone --source-id sina-finance --source-id mittrchina-public-news --ledger /tmp/vciq-retention-live.json
```

Raw RSS/Atom, Sina JSON and MITTR China JSON parser entries record reason
codes and hashed title/URL identities. Professional media also records bounded
HTML detail candidates (fetch failure, combined detail-parse rejection,
accepted or not evaluated after the source item cap), RSS registry attribution,
and final adapter selection, including duplicates and registry exclusions.
Discovery-tier media remain search-only. Adapter decisions are separate from
raw parser occurrences: the same candidate can pass several stages, and the
counts must not be summed as distinct articles. Raw-parser identity coverage
compares unique accepted crawler identities to exact parser-accepted identities;
it does not assert coverage of every fetched page link or every occurrence.
Generic and professional-media HTML link discovery now records the existing
link filters, score selection and discovery budget; generic HTML parsing records
missing title/date and keyword mismatch. Primary and second-stage detail attempts,
generic/adaptive final selection and strict publisher handoffs are separate adapter
events. The detailed parser record and the professional-media detail outcome may
describe the same fetched page; do not add their counts as distinct articles.
Structured-data extraction, sitemap row/index screening and native-search
destination extraction now record separate link-selection events, including
duplicates, out-of-scope destinations, score exclusions and exhausted budgets.
These are occurrence-level observations, not distinct published articles.
The dedicated official-company, X and other specialized adapters still need
further raw-parser coverage.
Existing allowlisted Google News RSS redirect processing now records its
wrapper-to-destination decision using URL hashes, without increasing its
resolution budget or relaxing its destination allowlist. A resolved URL is
not proof of original publication date or event validity. Unrestricted
search feeds are not automatically promoted to verified publisher evidence.
Indistinguishable
repeated identities are recorded as occurrences, not falsely assigned a unique
winner. Post-processing reconciliation uses exact identities and explicitly
reports downstream removals or identity changes. The detailed ledger is not
committed or uploaded to a public artifact. Ledger writes require a path outside
the repository checkout, use owner-only file permissions (0600), and atomically
replace the last complete ledger after flushing its contents. Keep a persistent
private directory under operator control for successive runs, use distinct run
filenames, and restrict access to that directory. CI's runner temporary storage
is intentionally ephemeral, not a long-term archive. Production provisioning
of a persistent private sink and parser-level coverage of the other adapters
remain rollout requirements. Tracking-quality decisions now record relevance,
score, threshold, gate applicability, and stable rejection reason codes; repeated
identities carry grouped evaluation counts rather than invented occurrence-level
attributions. Reasons can overlap and are not mutually exclusive.

## Institution newsroom repair pilot

Run the explicitly bounded direct-newsroom diagnostic on Qiming or Matrix:

```sh
python -m tools.audit_institution_news_live --source qiming --limit 5 --report /path/to/private/pilots/qiming.json
```

Qiming uses its actual newsroom index and scoped detail publication-date
container, with separate Chinese year-first and English day-first formats.
The explicit date span is read separately from an adjacent republication
credit; conflicting date containers still fail closed.
Matrix uses its numeric HTML detail links, not pagination. Both paths compare
the existing and proposed parser on the same fetched detail body, retaining
existing keyword screening. Store these diagnostic reports separately from
the candidate-ledger archive. Parser acceptance is not full publication
acceptance. To exercise the captured proposed batch through the retention
and publication gates, add `--ledger /path/to/private/ledgers/qiming.json`.
This registers a separate user-source newsroom spec only in the shadow
process's runtime configuration, conservatively labels the source as media
reporting, and runs both retention paths against the same proposed batch.
It does not modify the team-page routes, tracking list, published snapshot
or event ledger. A passing comparison does not establish truth of each
article's underlying event or the source's production reliability.
Integration as dedicated news sources requires separate validation and approval.
The optional `--retry-transient` shadow probe permits one retry for
502/503/504 or timeout, never 403 or 429. It caps total attempted requests
at 12 and stops starting requests after 45 seconds (an in-flight request
may finish later). Per-attempt outcomes are retained; production transport
and scheduling remain unchanged.

## Prelisting direct-evidence pilot

```sh
python -m tools.audit_prelisting_direct_evidence --report /path/to/private/pilots/prelisting-evidence-run.json
```

The pilot uses twenty-six explicitly selected public documents, scoped
publisher date containers and event/entity markers. A repository update
date is a different evidence type from an article publication date. Requests
are bounded and unexpected cross-document redirects are rejected. Exact
name/alias matches in the existing official-company news registry are only
configuration leads, not confirmed live coverage. A positive evidence
observation does not prove an RSS redirect succeeded, a financing event is
true, or an article should be published. Extend this selection only after
verifying each additional source and keep reports separate from candidate
ledgers. No production registry writes or event promotion.

For an explicitly read-only, bounded recheck with no persistent report:

```sh
python -m tools.audit_prelisting_direct_evidence --stdout-only --company 蓝点触控 --company 墨芯人工智能
```

A stdout-only observation is not a completed archive write. The prior
private-store permission blocker remains in effect.

### Cross-branch coverage reconciliation (2026-12-02)

Reuse the independent #693 research rather than treating the remaining
watchlist as unresearched. The pinned fifteen-company report
[`1053348305ce2f85d6890a1117a724aa9cb316ec`](https://github.com/VCIQ/VCIQ.github.io/blob/1053348305ce2f85d6890a1117a724aa9cb316ec/docs/prelisting-direct-fifteen-shadow-20261202.json)
(blob `37c993218d798d7423907e47702cdad16f7efdbb`) documents 14 article
routes and one official changelog route, 25 retained article receipts and
one dated changelog section. Four article routes completed bounded scans
without retained article receipts. This is not production coverage.

The separate #711 selected-document pilot now covers six companies.
DeepSeek and 仁烁光能 overlap the fifteen-company cohort. The union is
19 of 42 names; 23 names are outside these two specific cohorts, not
necessarily outside the existing research catalog. By the stricter
retained-receipt/observed-dated-document measure, 16 companies have evidence
across the two cohorts. Counts refer to companies, not transactions.

Additional selected documents reuse source IDs from the pinned
[relation-guard inventory](https://github.com/VCIQ/VCIQ.github.io/blob/35162b54328963c36441d2be64940bf7fb23c8db/docs/prelisting-relation-guards-review-20261202.json):

| Company | Re-observed source | Date as displayed | Evidence boundary |
| --- | --- | --- | --- |
| 北辰航天 | [Transaction adviser](https://deheheng.com/zhCN/dynamic/news/2124702525044858881), beichen_legal | 2026-11-21 | Reported financing; not exact closing date |
| 诺瓦聚变 | [Investor visit](https://www.thcapital.com.cn/article/371.html), remaining-five-nova-huacontrol | 2026-11-04 | Historical cumulative financing context; not a new round |
| 芯联动力 | [Investor report](https://www.zjfh.cn/newsDetail_6_1410), xin_zhejiang | 2026-11-04 | Existing reported C round; no new investor-participation decision |

All six selected documents were observed in bounded live checks, including
the final scoped-heading retry for 芯联动力. The private detailed report
was not persisted in this run. No original RSS wrapper was resolved by
these direct observations. No evidence is duplicated as a new financing
event or transferred into the #693 frozen research ledger.

### Professional-media recheck extension

Re-observed five previously retained #693 source records from
[`docs/prelisting-company-evidence-cards-20261130.json`](https://github.com/VCIQ/VCIQ.github.io/blob/35162b54328963c36441d2be64940bf7fb23c8db/docs/prelisting-company-evidence-cards-20261130.json).
All five passed live scoped-heading, explicit publication-time and
article-body marker checks. The new parser ignores the AI-generated
subject/summary blocks, which can contain conflicting years and rounds.
These are direct observations of professional-media pages, not five new
issuer-official routes or independent transaction confirmations.

| Company | Existing source ID | Publication date | Scope |
| --- | --- | --- | --- |
| 蓝点触控 | fixed-45 | 2026-11-17 | D3 reported round, not half-year total |
| 趋境科技 | fixed-51 | 2026-10-26 | B reported round, not annual total |
| 九天睿芯 | fixed-02 | 2026-01-13 | B+ reported round, amount undisclosed |
| 墨芯人工智能 | fixed-19 | 2026-11-03 | C+ separate from earlier C and cumulative total |
| 零一万物 | fixed-58 | 2026-10-30 | Reported investment cooperation, closing and round unverified |

Updated cumulative crosswalk: fifteen-company #693 route cohort and
eleven-company #711 selected-document cohort, two overlapping names
(DeepSeek and 仁烁光能), giving 24 distinct names. Across both cohorts,
21 have retained dated receipts or observed dated documents; three have
bounded routes but no retained receipt in those specific cohorts.
The remaining 18 names outside these cohorts are 中科卓尔、亿铸科技、
光梓科技、天链测控、寒序科技、开源中国、普莱信智能、欣旺达动力、
沐创集成电路、泉智博、瑞启深空、知行机器人、聚时科技、芯峰光电、
诺顶智能、辉羲智能、量晶科技、霖鼎光学. These counts do not indicate
exhaustive or current production source coverage. Earlier cohorts are
retained prior observations, not freshly revalidated by this five-document run.

### Formal disclosure evidence extension

Six exact CNINFO document URLs from the existing #693 source catalog were
revisited on 2026-12-02: five Sunwoda disclosures and one Sanmu Group
disclosure concerning Xinfeng Optoelectronics. The relevant pages, amounts,
dates and transaction direction were reviewed through the web PDF viewer.
A separate bounded Mac fetch obtained all six PDF byte streams and SHA-256
fingerprints. These separate requests do not prove byte identity between
the web rendering and the Mac fetch. No PDF text extractor is available
on the current Mac; no automatic body verification is claimed.

```sh
python -m tools.audit_prelisting_disclosure_evidence --stdout-only
```

This read-only fingerprint recheck matched all six pinned documents.
Changed bytes, invalid headers, oversized PDFs and request failures are
held. Prior page-reviewed facts are not attached to changed documents.
Use `--report /path/to/private/pilots/disclosure-run.json` only in an authorized
private store. This run did not persist a private report.

| Existing source ID | Document | Disclosure-path date | Document signature date | Scope |
| --- | --- | --- | --- | --- |
| sunwoda_c | 2026-040 | 2026-05-27 | 2026-05-26 | Proposed C capital contribution |
| sunwoda_cplus | 2026-068 | 2026-07-24 | 2026-07-24 | Proposed C+ capital contribution |
| sunwoda_cpp | 2026-087 | 2026-09-05 | 2026-09-04 | Proposed C++ capital contribution |
| sunwoda_cppp | 2026-099 | 2026-10-30 | 2026-10-30 | C+++ signed agreement, shareholder approval pending at disclosure |
| sunwoda_progress | 2026-114 | 2026-11-27 | 2026-11-27 | Subsequent C+++ payment-received and registration progress, not another round |
| xinfeng_outbound_restructuring_primary | 2026-129 | 2026-11-11 | 2026-11-11 | Outbound restructuring investment agreement, not Xinfeng's own financing |

Keep disclosure-path, signature, agreement, registration and exact payment
or closing dates distinct. No actual aggregate financing amount is calculated.
No approval, canonical event ID or Gold record is changed.

The cumulative crosswalk adds two distinct companies through page-reviewed
formal disclosures: 26 of 42 names across the three cohorts, with 23 having
retained dated receipts or observed dated documents (including these two
page-reviewed PDF companies), three route-only, and 16 outside these
specific cohorts. Neither PDF company is a newly verified automated official
newsroom route. Remaining names: 中科卓尔、亿铸科技、光梓科技、天链测控、
寒序科技、开源中国、普莱信智能、沐创集成电路、泉智博、瑞启深空、
知行机器人、聚时科技、诺顶智能、辉羲智能、量晶科技、霖鼎光学。
Earlier cohorts were not freshly revalidated.

### Additional publisher and university evidence recheck

Six more existing #693 source records were fetched on 2026-12-02.
Five passed scoped heading, publication date and body marker checks;
one is explicitly held for conflicting publication dates.

| Company | Existing source ID | Publication date | Observation |
| --- | --- | --- | --- |
| 天链测控 | tianlian_bplus | 2026-11-02 | Passed; B+ reported, amount undisclosed |
| 泉智博 | fixed-28 | 2026-09-05 | Passed; B round separate from earlier investors |
| 寒序科技 | hanxu_pku_20260317_date_ambiguity | 2026-03-17 | Passed source-date check; possible historical retelling, event date unresolved |
| 亿铸科技 | fixed-04 | 2026-10-23 | Passed; reported amount, round and current investors undisclosed |
| 聚时科技 | fixed-35 | 2026-11-05 | Passed; C round in body, not prior B round |
| 瑞启深空 | ruiqi_angelplus | displayed 2026-10-23, metadata 2026-12-02 | Held for date-metadata conflict |

Peking University's displayed date must agree with its publication metadata;
DoNews and mobile ChinaVenture use their explicit article date containers.
The 36Kr case has a stable displayed timestamp (2026-10-23 18:24) but
changing publication metadata timestamps on successive live fetches on
2026-12-02. A conflict is retained with both dates and a scoped body hash,
without issuing an accepted sourceDate. Do not treat this as a new financing.
This diagnostic does not alter the production generic parser.

Updated cumulative crosswalk: 28 companies with retained dated receipts or
observed dated documents, three route-only, one held for date conflict, and
10 outside these specific cohorts (42 total). Thus 31/42 have passed at least
one of the defined evidence/route checks, while 32/42 have been attempted.
The remaining ten are 中科卓尔、光梓科技、开源中国、普莱信智能、
沐创集成电路、知行机器人、诺顶智能、辉羲智能、量晶科技、霖鼎光学.
Earlier cohorts were not freshly revalidated. All six new results were
observed via stdout-only; no private report persisted. No event adjudication
or production registry changes.

### Final watchlist evidence cohort (2026-12-02)

The remaining ten company names were investigated using existing #693
research references and exact public pages. Nine dated documents passed
source-heading, publication-date and scoped body-marker checks. The
中科卓尔 official detail returned HTTP 429; no further immediate retry or
access-policy bypass was attempted. For 开源中国, the HTTPS page was
observed, not the historical HTTP URL itself; for 诺顶智能, the detail URL
was discovered from the previously reviewed official news index. Neither
is asserted to be byte-identical to the prior resource.

| Company | Existing evidence reference | Publication date | Scope |
| --- | --- | --- | --- |
| 开源中国 | fixed-22, HTTPS recheck | 2026-08-22 | Reprinted nonfinancing cooperation; shared source with 共绩科技 |
| 普莱信智能 | fixed-24 | 2024-05-29 | Historical database-derived report outside the 365-day window |
| 沐创集成电路 | mucse_b_report | 2026-08-26 | Reported B round, not the B+ lead |
| 知行机器人 | fixed-31 | 2026-11-24 | Single investor contribution, not total round amount |
| 辉羲智能 | prior-supplement-13 | 2026-10-26 | Managed fund report, not parent company's direct subscription |
| 量晶科技 | liangjing_ssn | 2026-10-28 | Reprinted cumulative multiple-round report |
| 霖鼎光学 | linding_cplus_database_derived_story | 2026-11-02 | Derived database context only |
| 光梓科技 | guangzi_20261103_zhangtong_weekly_e | 2026-11-03 | Derived weekly report; E versus D+ unresolved, no inferred amount |
| 诺顶智能 | nuoding_official_news_202611_checked, discovered detail | 2026-11-20 | Issuer technical background, not financing |
| 中科卓尔 | zeit_bplus | Unverified | HTTP 429; stop and defer |

New parsers retain explicit publication fields and scope, not the
modification timestamp or unrelated summaries. A readable database-derived
document is not upgraded to independent or first-party transaction evidence.
All nine successful checks ran in stdout-only mode; no detailed private
report persisted.

Cumulative reconciliation of the defined research cohorts:
42/42 names attempted, 37 with retained dated receipts or observed dated
documents (including historical, contextual, derivative and manually
page-reviewed PDF evidence), three bounded-route-only, one conflicting-date
hold (瑞启深空), and one access-blocked (中科卓尔). Earlier cohorts are
retained observations, not a new full watchlist live scan. None of these
counts is the production coverage rate, confirmed financing count,
or an independently approved publication decision.

## Bounded live feed inventory and sharding

The actual nested watchlist entry point previously installed the STAR VC
generator twice: 893 enabled feed/discovery entries, 877 unique source IDs,
and 16 exact duplicate entries. The candidate patch preserves wrapper
installation markers via functools.wraps. The runtime inventory now contains
627 feeds and 250 discovery entries (877 unique, zero duplicate entries).
No source is removed from the official registry.

Before a live run, inspect a stable plan:

```sh
python -m tools.audit_article_retention_live --all-feeds --plan-only --shard-size 20 --shard-index 0
```

This plan requires no network requests. It sorts unique enabled source IDs,
coalesces only completely identical duplicate specs, rejects conflicting
IDs, and fingerprints complete source specifications. A 20-source shard
size currently yields 44 shards. Use the returned planSha256 when running
an authorized private-ledger capture:

```sh
python -m tools.audit_article_retention_live --all-feeds --shard-size 20 --shard-index 0 --expected-plan-sha256 PLAN_SHA256 --ledger /path/to/private/shard-00.json
```

If the plan changes, capture stops before requesting any source. Each
shard records missing, unexpected and duplicate source-status IDs.
A passing retention comparison does not establish that every source
was healthy, nor that every crawler identity has a raw parser receipt.
The 877-source inventory excludes 17 enabled X profiles, one enabled
paper source and separate company/SEC groups. Shards run at different
times are not a single simultaneous full-source batch; do not aggregate
their individual final article counts as one production snapshot.
Complete coverage still requires every shard, separate group capture,
private persistence, and a combined same-input retention comparison.

### Built-in company and X group trials

Inspect or select the built-in newsroom and configured X groups separately:

```sh
python -m tools.audit_article_retention_live --group company --all-group --plan-only
python -m tools.audit_article_retention_live --group x --all-group --plan-only
```

Use explicit `--source-id` selections or bounded shards for live trials
and an authorized private ledger path. The built-in newsroom group has
20 sources; it is not the separate registry-driven official-company crawl.
The X group has 17 source IDs and 13 distinct handles (four shared-handle
groups). Different tracking IDs are not collapsed merely because a handle
matches. The report distinguishes status completeness, source health,
raw-parser identity coverage and successful same-input retention comparison.
Empty or failed groups retain an explicit nonpassing comparison status,
even when every selected source has a status row.

The default newsroom HTML detail parser and X JSON/HTML parser paths record
observed parser outcomes and propagate the audit context into worker threads.
These receipts cover attempted/examined candidates, not every possible
index link or post after the existing item cap. X's legacy HTML heuristic
is labelled separately; a matched identity does not validate the association
of a post URL with its text/date, nor establish independent evidence.
Specialized company adapters, registry-wide official collection, papers
and SEC still need separate scope/coverage validation.

DeepMind's existing RSS returned valid XML (100 items, ten accepted)
on a bounded recheck after the earlier parse error. The configured
DeepSeek built-in newsroom returned HTTP 404; no alternative endpoint
was silently substituted. Its dated official changelog requires a
distinct, reviewed integration contract.

### DeepSeek dated changelog trial

The actual first-party [API changelog](https://api-docs.deepseek.com/updates/)
is readable. On 2026-12-02 the bounded shadow parser observed 25 dated
sections with distinct, publisher-supplied self-link anchors; all 25
passed section-date and nonempty-body checks. Latest section date
was 2026-11-13. This is a page-wide historical inventory, not 25 recent
articles. The existing #693 bounded dated-changelog research remains
separate and unchanged.

```sh
python -m tools.audit_deepseek_changelog --stdout-only
```

Both crawler.normalize_url and snapshot_retention.canonical_article_url
remove fragments, reducing the 25 observed section URLs to one key each.
The shadow parser therefore keeps date/anchor/body fingerprints as
section receipts without exporting any ordinary articles. Do not invent
query parameters to manufacture uniqueness. A reviewed section identity
and downstream deduplication contract is required before registration
or replacement of the broken newsroom. No official registry or production
normalizer was changed. The stdout-only report is not a private archive.

The separate incremental section receipt contract now derives a stable ID
from the exact reviewed document URL and observed anchor (not date or body).
The date, heading and body fingerprints remain evidence fields. Same-capture
replay is idempotent; missing sections do not delete prior receipts. Changed
date/title/body and identical-evidence anchor aliases are held, with distinct
pending fingerprints retained across in-memory merges. An unapproved
pending anchor cannot become a new receipt merely by changing its body.
Incomplete parser scans add no receipts. This is an isolated evidence
history contract, not a production article normalizer or approved event
ledger.

```sh
python -m tools.audit_deepseek_changelog --stdout-only --rehearse-history
```

The 2026-12-02 real-page rehearsal retained 25 unique section IDs, replayed
all 25 as unchanged and added zero receipts. A synthetic changed-body
fingerprint was held while all 25 original receipts were preserved.
These are same-capture and simulated-change checks, not independent
multi-day or durable private storage acceptance.

## Retention comparison performance

The 674-row checked-out snapshot and 30 enabled tracking tracks were
profiled offline. With profiling enabled, assignment took 55.64 seconds
and clustering took 14.77 seconds; term normalization was called about
1.87 million times and event matching about 226,801 times.
Track-side aliases and unique match terms are now precomputed once per
assignment call. Event features are precomputed once per article and
representatives are indexed by sector, preserving ranked first-match
order, the existing date filter, similarity thresholds and winner policy.
No thresholds, source authority, track definitions or publication
rules were changed.

A separate unprofiled same-machine comparison loaded the previous
implementation directly from Git and compared complete results on that
same snapshot. Track assignment: 12.986 s to 0.229 s (56.8x);
event clustering: 5.037 s to 1.543 s (3.26x). Article fields, ordering,
track counters and cluster results matched exactly. These are local
single-run component measurements, not production end-to-end timings.
The regression suite also checks shared terms, direct/name/person
matches, invalid date handling, winner order and audit representative
links. Live comparison now reports elapsed seconds per completed stage
without exposing candidate contents.

The subsequent fresh third-shard recheck (six sources, shard index 2,
unchanged plan fingerprint) completed in 48.106 seconds. All six sources
returned accepted candidates; 245 raw entries produced 46 accepted
identities, all traced. All 46 new discoveries were held by the publication
gate. The legacy result retained 670 of 674 baseline URLs and rolling
retention preserved all 674; final reconciliation matched 674/674.
This is a fresh capture, not a replay of the earlier timed-out 44-candidate
batch. Migration remained the largest measured stage (16.487 s legacy,
6.274 s rolling); track enrichment took 0.744 s and 0.621 s.
The temporary ledger is not durable production evidence.

### Entity migration performance

The current 674-row snapshot has 104 registry entities and 230 alias
keys. Profiling the old resolver identified approximately 401,393
identity normalizations and 125,392 text-alias checks. The optimized
resolver precomputes unambiguous, allowed, safe alias matching rules
once per payload; Latin token boundaries and case-sensitive CJK
substring semantics remain unchanged. No process-global registry cache,
source authority changes or new entity admission rules were introduced.
Unprofiled comparisons against the previous Git implementation on the
same snapshot: entity resolution 4.575 to 1.136 seconds (4.03x),
complete migration 5.064 to 1.346 seconds (3.76x). Complete payloads and
report fields were equal, with the migration-generated timestamp fixed
for the comparison. These are local component timings, not production
end-to-end timings.

The first expanded trial selected the next 18 previously untested source
IDs (positions 18–35 in the same 877-source fingerprinted plan, shard
size 18/index 1). It completed in 16.865 seconds: 15 sources returned
accepted candidates, three were empty, zero errors. All 18 status IDs
were accounted for; 818 raw entries yielded 127 accepted identities
and 121 unique URLs. Raw identity coverage was 127/127. All 127
candidate occurrences were held at the publication gate. Legacy
retained 670/674 baseline URLs; rolling retained 674/674, with full
reconciliation. Entity migration took 0.933 and 0.909 seconds in
the two paths. The cumulative indexed trials now cover 36/877 source
IDs, not all-source health or complete recall. The trial was temporary,
not durable production evidence. Different live batches and network
conditions prevent interpreting the 16.865 versus prior 48.106 seconds
as a controlled end-to-end speedup.

### Per-source empty output and baseline-loss diagnosis

Live capture reports per-source raw parser decisions, reported RSS volume
(unknown remains unknown), accepted counts, and final outcomes where a
completed comparison provides them. Missing or duplicated status rows
are explicit. Empty output is not a transport success guarantee or
proof that a publisher has no news. Missing baseline URL counts now
distinguish exact surviving deduplication representatives from recorded
removal stages and unresolved cases. Reports expose counts rather than
raw titles or URLs.

On the existing plan fingerprint, the next 36 IDs (positions 36–71,
shard size 36/index 1) completed in 22.315 seconds: 18 ok, 18 empty,
zero errors, 2,023 raw receipts, 122 accepted identities all traced,
116 distinct URLs, 85 new URLs. Rolling retained 673 old URLs plus
13 new URLs (686/686 final reconciliation), versus 658 old plus 12
new in legacy. Of 18 empty sources, 11 reported zero RSS entries,
three rejected all 108 entries by host restrictions, three rejected
all 100 entries by keyword matching, and one lacked raw volume
evidence. The one missing baseline URL was not specifically diagnosed
before the temporary ledger was removed; do not infer its cause.
A separate bounded recheck of portfolio-17/-19/-21 returned 199 raw
entries, all keyword mismatches, no accepted output.

The following 18 professional-media IDs (positions 72–89, shard size
18/index 4) completed in 79.236 seconds: five ok and 13 empty, zero
errors. 562 raw receipts, 17 accepted unique identities (17/17 traced),
eight new URLs. Rolling retained 673 baseline URLs and eight new URLs,
with 681/681 reconciliation; the one missing baseline URL has an exact
surviving ledger representative. Legacy retained 666 old and seven
new URLs. Ten empty sources have raw receipts but no accepted output;
three have unknown raw volume. No aggregate cross-shard snapshot or
production persistence is implied. Cumulative indexed comparisons:
90/877 distinct planned IDs completed.

The next two professional-media shards (size 18, indices 5 and 6,
positions 90–125 in the same fingerprinted plan) completed:

- Index 5: 18 statuses, four ok/14 empty, no error statuses; 354 raw
  receipts, 13/13 accepted identities traced; legacy retained 665 old
  URLs + eight new, rolling retained 674 old + eight new, 682/682
  reconciled, 57.471 seconds.
- Index 6: 18 statuses, seven ok/ten empty/one error (PCMag);
  964 raw receipts, 28/28 accepted identities traced; legacy retained
  649 old URLs + 21 new, rolling retained 674 old + 21 new, 695/695
  reconciled, 39.949 seconds. The collection exception list was empty
  despite the adapter-reported source error; the source health check
  correctly failed. These independent comparisons are not a combined
  full-source snapshot. Indexed comparison coverage is now 126/877.

Per-source diagnostics now retain adapter-stage decision counts and
available transport/candidate/failure counts and strategies without
exposing candidate URLs. Adapter-reported error/partial status counts
are separate from collection exceptions. The discovery-only media
adapter now preserves its measured RSS volume (including zero) instead
of dropping that field; unknown remains unknown. On a bounded recheck,
IoT For All and MacRumors each returned zero raw RSS entries and zero
accepted candidates. This is search-route evidence, not publisher-wide
absence of news. The existing discovery-only budget and source roles
remain unchanged. No durable production archive has been verified.

### Cross-shard coverage index

The next 42 professional-media IDs (positions 126–167, shard size
42/index 3) completed in 67.208 seconds on the unchanged plan:
six ok, 34 empty, two error statuses (Techdirt and TechSpot), zero
collection exceptions. There were 2,355 raw parser receipts, 21/21
accepted identities traced, 16 newly observed URLs retained, and
690/690 final reconciliation. The legacy path retained 653 old
URLs and 16 new; rolling retained all 674 old URLs and 16 new.
Among the empty sources, 19 reported zero RSS entries and 15 had
raw receipts but no accepted output. This trial is not evidence of
all-source health. It used the previously tested feature tree
fa953bb2818b5b9e34bf579d7774a77c1100877e.

`docs/feed-shadow-coverage-20261203.json` records earlier reviewed
summary ranges separately from the new detailed, sanitized comparison
receipt. The receipt contains ordered source IDs/status counts and
input/plan/tree fingerprints, not raw articles or private ledger bytes.
The index verifier checks the current complete plan, non-overlapping
ranges, exact selected-source fingerprints and status rows, and final
identity reconciliation. A changed plan or duplicated range fails
closed. Historical summary references are not reconstructed receipts.

```sh
python -m tools.audit_retention_coverage --index docs/feed-shadow-coverage-20261203.json
```

The index records 168/877 distinct compared IDs (126 historical
summary IDs and 42 detailed receipt IDs). Even full indexed coverage
would not establish a simultaneous full-source snapshot, healthy
publishers, or a durable private archive. The verifier checks
internal consistency, not independent authenticity of the observations.

The following mixed 42-source attempt (positions 168–209) reached the
240-second command timeout and did not produce a completed comparison.
No coverage receipt was credited for that attempt. A separate 21-source
capture of positions 168–188 (size 21/index 8) completed in 22.998 seconds:
six ok, 15 empty, zero error statuses or collection exceptions; 303 raw
receipts, 23/23 accepted identities traced, ten newly observed URLs,
eight retained. Legacy retained 663 old URLs plus eight new (671);
rolling retained all 674 old URLs plus eight new (682), with 682/682
reconciliation. Ten empty sources reported zero RSS entries, five had
raw receipts but no accepted output. Only two of the 16 STAR VC Google
News routes accepted candidates; the remaining 14 were empty. This
does not establish absence of institution activity.

The index now covers 189/877 distinct IDs (126 historical summaries
and 63 detailed receipt IDs). Positions 189–209 remain uncredited.
The previous feature tree 74ad7ef0e0600bd29014db41f7e628b09f468f1d
also passed a detached integration rehearsal against pinned main
ad00ceb2c936fe2e4bacf7d44d52fe81167c6e97: exact main article blob
(681 articles), 260/260 tests and coverage verification passed.
The integration worktree was removed. The new receipt is a separate
live comparison on the feature baseline, not the pinned-main snapshot.

### Cost-aware bounded ranges and source progress

Use a half-open index range when adjacent sources have different adapter
costs. The range uses the same full-plan fingerprint as the original
indexed shards; the coverage verifier still checks exact selected IDs
and rejects overlaps. For example, positions 189–203 are RSS while
204–209 are generic web routes, so they should not share a diagnostic
timeout budget.

```sh
python -m tools.audit_article_retention_live --all-feeds --plan-only --position-range 189 204
```

The shadow collector emits a flushed start and finish event per configured
source (ID, adapter, elapsed time, accepted count and status, or exception
type). It delegates to the installed production adapter and does not alter
its source policies, concurrency or request limits. These logs support
timeout diagnosis; they do not reconstruct lost candidate inputs or earn
a completed comparison receipt by themselves. Raw ledgers still require
authorized private storage. No hard per-source deadline is imposed by
this progress wrapper.

On the unchanged plan, the explicit range [189, 204) completed in
24.150 seconds on tree d36a6226d5ecdbb1f5326bc53e2f8ec40a896f59:
15/15 source statuses, four ok and 11 empty, zero errors; 139 raw
RSS receipts, 20/20 accepted identities traced, 16 new observed URLs
and seven new retained URLs. Legacy retained 661 baseline URLs plus
seven new (668), rolling retained 673 baseline URLs plus seven new
(680), with 680/680 final reconciliation and one missing baseline URL
accounted for by an exact surviving representative. Start/finish logs
were emitted for all 15 sources. The indexed comparison count is
204/877 (126 historical summary IDs and 78 detailed receipt IDs).

Two separate additional RSS-only diagnostic ranges completed without
accepted candidates: [211, 219) in 4.882 seconds (eight empty,
seven zero RSS and one host-filtered; ten raw receipts) and
[220, 231) in 5.223 seconds (11 empty, eight zero RSS and three
host-filtered; 70 raw receipts). Both had complete status coverage and
zero errors. These 19 distinct IDs have collection diagnostics but
no completed retention comparison and earn no coverage receipt.
The intervening generic-web ranges are intentionally not included in
these RSS runs. The earlier mixed-batch timeout is not a proven
individual source timeout; individual slow-source isolation remains
necessary.

### Opt-in source-process deadline

The bounded feed shadow collector supports an optional independent
subprocess per source, at most two workers concurrently and 42 sources
per diagnostic run. Each child installs the standard runtime adapters
and checks the exact selected specification before collecting. The parent
receives the completed candidate rows and hashed parser/adapter audit
records in memory; it kills and reaps a worker on its configured process
timeout. Failed or interrupted workers contribute explicit error statuses,
not fabricated candidates. There are no automatic retries. The result
size check is after subprocess output collection, not a hard memory cap.
This is an opt-in shadow mode, not a production scheduling change.

```sh
python -m tools.audit_article_retention_live --all-feeds --position-range 200 205 --expected-plan-sha256 PLAN_SHA256 --source-deadline-seconds 25 --ledger /path/to/private/pilot.json
```

Use a fresh invocation for each plan inspection or capture. An attempted
in-process plan inspection followed by a second entry initialization
triggered conflicting professional-media source IDs before collection;
the existing conflict check remains enforced. Repeated initialization
of the entire entry stack still requires investigation.

The actual [200,205) trial on the unchanged plan completed four workers
in 3.951–4.622 seconds and stopped the remaining generic-web worker
(`user-source-source-auto-institution-team-01c16fcd4581`) at 25.023
seconds. The four completed workers produced ten accepted identities
(10/10 matched raw receipts), 30 raw receipts, three empty statuses
and one nonempty status. The interrupted worker produced an explicit
error, not an empty success. Total elapsed 42.962 seconds; legacy 671,
rolling 678, final reconciliation 678/678. Rolling retained 673
baseline URLs and five new ones; the missing baseline URL had an exact
surviving representative. The comparison passed on completed input,
but isolated collection was incomplete and must not earn a coverage
receipt; the CLI now exits nonzero for incomplete isolation. The four
completed IDs were previously credited. Indexed coverage remains
204/877 until additional completed comparisons are recorded.

The timeout applies to the child invocation, including adapter setup;
it does not enforce a hard outer-batch deadline or provide durable
checkpoint recovery after parent termination. The parent remains
dependent on authorized private storage. No raw candidate bodies or
private ledgers are written to tracked documentation.

### Reentrant initialization and continued bounded coverage

The tracking entry now scopes merged configuration, article attribution,
quality, source dispatch, batch replacement and SEC overrides to its
invocation, restoring the original objects in a finally block. Nested
WeChat, Toutiao, generic and governance installers preserve inherited
installation markers; the professional-media RSS wrapper preserves the
redirect installer marker, and the empty-SEC guard is idempotent.
Three successive complete plan inspections in one process returned
877 unique enabled feed/discovery IDs, zero duplicate entries, and the
same full-plan SHA256 (8ead0365a85218da6755b10f8f3297d9fc20411f6e9080adc32d0063cbc41f96).
A separate regression test checks repeated initialization and recovery
after a synthetic exception. The exact targeted suite passed 272 tests.
This is sequential reentry, not a guarantee of thread-safe concurrent
entry installation.

The next ordinary RSS range [232,274) completed in 18.383 seconds:
42/42 source statuses, two ok and 40 empty, no errors. 307 raw receipts
included 293 host-filtered, one keyword-filtered and 13 accepted
identities (Databricks seven, DeepSeek six). Raw identity coverage
13/13; all 13 observed URLs were new but none entered the final
snapshot. Legacy retained 670 of 674 baseline URLs; rolling retained
all 674, with final reconciliation 674/674. Eleven empty routes
reported zero RSS entries and 29 had raw receipts but no accepted
output. The sanitized comparison receipt credits 42 additional IDs.
Indexed coverage is now 246/877 distinct IDs, with 126 historical
summary IDs and 120 detailed receipt IDs. Earlier uncredited positions
remain uncredited.

An independent isolated generic-web trial of [205,209) used a 25-second
per-child deadline. The team routes ending 0bc8339d9659 and
kleiner-perkins timed out at 25.027 seconds each; the team route ending
131095855545 returned eight accepted candidates with a partial status
in 18.364 seconds (five failed requests reported); Founders Fund
returned five in 15.081 seconds with an ok status. There were 55 raw
receipts, 13/13 accepted identities traced and ten new retained URLs.
Legacy retained 670 old plus ten new (680), rolling retained all 674
old plus ten new (684), with 684/684 final reconciliation. Total elapsed
63.366 seconds. The comparison passed on completed input, but
sourceIsolation.complete was false and the group earns no coverage
receipt. The slow routes need targeted diagnosis rather than automatic
retries. Neither trial validates production publication or durable
private archive recovery.

### Site-bounded search recall diagnosis

On the unchanged feed plan, the RSS range [274,315) completed in
6.578 seconds: all 41 statuses were empty, no errors, 13 zero-RSS
sources and 28 sources with raw receipts but no accepted output.
The 280 raw receipts contained 268 host rejections and 12 keyword
mismatches. No same-input comparison was performed, so the range
does not earn coverage credit.

A bounded search-route probe compared the existing Bing query and a
Chinese Google News RSS query using the same search expression:

| Target (plan position) | Bing raw / allowed link | Google raw / allowed link |
| --- | ---: | ---: |
| AMD newsroom (243) | 10 / 0 | 0 / 0 |
| NVIDIA news (244) | 0 / 0 | 0 / 0 |
| Qiming (247) | 10 / 0 | 59 / 0 |
| CNET (260) | 10 / 0 | 80 / 0 |

The three nonempty Bing probes had identical link-host histograms, not
proven identical full URLs. Google Qiming had 59 qimingvc.com source
metadata values, of which 57 entries matched existing keywords; CNET
had 80 download.cnet.com metadata values and six keyword matches.
All Google result links remained wrappers, not verified publisher URLs.
This is no basis for bypassing the allowlist, treating metadata as
publisher confirmation, or automatically switching search engines.

The new cross-source diagnostic groups only exact multisets of hashed
raw links from empty, site-bounded Bing RSS sources with at least three
fully recorded entries, all rejected by the host rule, and distinct
allowlists. It does not change candidate acceptance. A new independent
range [331,360) returned 29/29 empty statuses, zero errors, 192 raw
receipts all host-rejected, in 6.790 seconds. Nine sources formed
three exact rejected-link groups of sizes three, four and two, each
with ten raw occurrences per source. Fingerprints:
063e1352215aae58877f96f77e25cc1b374ac94fe3bebeb68d2f72c4c333bec3,
0aab52716687c387b9f5e6e7361edc50c07a467c4be6ffee603d3933fe340b9c,
d30a2a13a3a1932142990cb74c69312a5de2ba82b43d21af0a16e8e90944039b.
Nine empty sources reported zero RSS; twenty had raw receipts. These
70 additional distinct IDs have collection diagnostics but no
completed comparison; indexed coverage remains 246/877. Prioritize
verified direct publisher routes and targeted query improvements
without changing source identities or promoting unresolved wrappers.
No raw URLs or private archive bytes are committed.

### Paired publisher-route and existing-policy recall

Added a read-only paired route pilot for the reviewed AMD RSS and
Qiming newsroom endpoints. It uses exact HTTPS documents, a 4 MiB
response limit and a bounded detail-page sample. For AMD it replays
the same native RSS bytes under the original AI/AGI search policy
and the existing official RSS policy. For Qiming it replays the
same captured index and five details under the separate existing
AI/AGI and institution policies, without refetching the documents.
The institution comparison uses the proposed shadow newsroom
identity, not an alteration of the current team route.

On the first live comparison AMD had zero accepted Bing candidates
(10 missing/invalid dates), versus ten eligible native-RSS candidates;
the existing native policy accepted 16. Qiming had zero accepted
Bing candidates (seven missing/invalid dates) and zero under its
AI/AGI policy despite five successfully fetched dated articles.
The follow-up paired run on the same feature baseline confirmed:

- AMD: seven Bing entries, all invalid/missing-date; 25 native RSS
  entries, ten eligible under the AI policy and 16 under the native
  policy. All ten AI-policy URLs are already covered by the existing
  native route. Of the 16 native URLs, 15 are already in the checked
  out baseline and one is new relative to it. Native document SHA256
  6a6088d93358929f54415f7e4b15eab6a73d84e0c102d2d7fae6672d92d31cc6.
- Qiming: seven Bing entries, all invalid/missing-date; 60 newsroom
  detail links discovered, five attempted/fetched. All five dated
  pages fail the unchanged AI keyword policy, while the separate
  institution policy accepts all five with the publisher-specific
  date parser (legacy date parser accepted two). Two URLs already
  occur in the feature baseline and three are new relative to it.
  The five publisher dates were December 2 and November 30, 25,
  24 and 23, 2026. The two policies share no accepted URLs in this
  bounded sample.

Recommendation: reuse AMD's existing native route rather than
registering a duplicate. Review the proposed Qiming newsroom as a
separate institution source, not an AI feed and not a financing
event assertion. A same-document paired test is not a complete
publisher recall measurement. Baseline comparisons use normalized
URLs in the feature snapshot, not a current production snapshot.
Neither candidate set has been newly authorized for publication.
The pilot does not change the source registry, credit new indexed
coverage or archive raw document contents.

### Institution newsroom evidence-level sensitivity

The Qiming newsroom full-retention pilot used exact HTTPS documents
and the proposed separate newsroom identity. Five of 60 discovered
details were selected and fetched; all five accepted under the
institution keyword policy (two accepted by the legacy date parser).
Two URLs already existed in the 674-article feature baseline.
The normal media-level rolling comparison retained all 674 baseline
URLs plus three new URLs (677/677 reconciliation), versus 670 plus
three in legacy. The two previously observed URLs had exact surviving
deduplication representatives. The three new rows were classified in
the venture-capital sector, not as confirmed financing transactions.

The ordinary tracking-quality minimum applies to the
待交叉验证 tier, not the media-report tier. All five normal newsroom
rows were marked policy-exempt. A separate same-capture replay changes
only their evidence envelope to discovery/待交叉验证, preserving
source identity, URL, content, dates, and keyword policy. The scores
were 26, 20, 28, 26 and 20 (minimum 31); all five were rejected at
tracking-quality, despite relevance signals. Strict rolling retained
all 674 baseline URLs, zero new URLs, and reconciled 674/674.
Both paths traced 5/5 accepted identities to raw receipts. A
counterfactual lower source level affects the authority score itself;
this is policy sensitivity, not independent proof of false content.

The optional repeatable audit writes separate private ledgers:

```sh
python -m tools.audit_institution_news_live --source qiming --limit 5 --exact-documents --report /path/to/private/report.json --ledger /path/to/private/normal.json --strict-ledger /path/to/private/strict.json
```

The new CLI was exercised on a fresh actual capture, with normal
input SHA256 c542132611149f0f622da37daab13f739b7100e0beea0219239ce9e056222e85
and strict input SHA256 3727bf11353f2acb129b2e20d257d3efe50f18d8ba41ad4cecee8b5202a80fad.
It reproduced the 677/674 final counts and the five strict rejections.
Separate paths are required before network collection; the strict
ledger is derived from copied captured audit records. Reports explicitly
state publicationAuthorized=false and manualReviewRequired=true.
An exit code of zero means the diagnostic comparison completed, not
that the newsroom is approved. These temporary ledgers are not a
durable production archive. No automatic source promotion, quality
threshold change, financing ledger update, or new indexed-feed credit
is authorized by this experiment. Coverage remains 246/877.

A separate Matrix newsroom exact-document pilot discovered ten detail
links; three were attempted, all three timed out (6.289, 6.274 and
6.257 seconds). The index fetched in 0.441 seconds. No retry was
requested. Zero accepted candidates means neither normal nor strict
retention comparison was performed; the audit exited nonzero.
The Matrix newsroom remains a blocked candidate route, not a
validated empty publisher or a completed publication acceptance.

Follow-up on December 3: the exact-document Matrix index probe
failed before any detail request, with a TLS-class URLError after
0.418 seconds. No HTTP response code was available; no candidates
were accepted and the diagnostic exited nonzero. This identifies
the failure category for this run, not the root cause of the
earlier detail timeouts. No TLS validation was weakened.
The shadow tool now emits sanitized DNS/TLS/timeout/connection/HTTP
failure categories, distinguishes missing index templates from
recognized empty lists, and marks incomplete detail batches as
partial or detail-error. An incomplete capture exits nonzero even
if a comparison on its accepted subset passes. Thirty-two focused
regression tests passed, including the new failure classification
and missing-template cases. This does not add indexed coverage or
authorize a publisher route.

### RSS range [360, 400): local certificate environment recovery

On December 3, the initial same-plan run returned all 40 source
statuses as errors, with 40 certificate verification failures and no
accepted input; no comparison credit was granted. The local Python
3.14.7 runtime reported missing default CA paths and zero loaded CA
certificates. The operating-system CA bundle at `/etc/ssl/cert.pem`
loaded 123 CA certificates with certificate and hostname verification
enabled. A process-scoped `SSL_CERT_FILE` override selected this
existing trust bundle; no global settings or security checks changed.

The same 40-source range was rerun under the unchanged plan fingerprint.
All 40 status rows returned (39 empty, one ok), with zero collection
exceptions. The 281 raw receipts comprised 260 host rejections,
19 keyword mismatches, one invalid/missing date and one parser-accepted
identity. Raw identity coverage was 1/1. Legacy retained 670 baseline
URLs; rolling retained all 674, no new URL and reconciled 674/674.
The comparison passed and the sanitized index now validates 286/877
distinct source IDs (126 historical summary, 160 detailed receipts).
The local override does not establish recovery of production TLS or
prove full publisher recall. CNET direct-route evidence remains pending.

### Matrix partial recovery and RSS ranges [400, 450)

With the process-scoped system CA bundle, the Matrix newsroom index
returned ten detail links after one timeout and one successful retry.
One of three selected details was fetched and accepted; the other two
timed out on both attempts. The accepted URL was already represented
in the baseline. Normal rolling retention reconciled 674/674 and
deduplicated the candidate; the strict evidence policy rejected the
same identity at tracking-quality (score 30, minimum 31). Strict
rolling retention also reconciled 674/674. Both comparisons passed
on the accepted subset, but captureComplete=false and the overall
command exited nonzero. No source approval or new coverage credit.

The next 50 indexed sources were split into [400, 442) and [442, 450)
to respect the 42-source isolated diagnostic limit. All 50 workers
returned within their individual deadlines. The first batch returned
42 empty statuses and the second seven empty and one error. Together
they produced 378 raw receipts (368 host rejections and ten keyword
mismatches), zero accepted candidates, and no retention comparison.
No coverage receipt was added: the verified index remains 286/877.

The read-only `python -m tools.audit_tls_preflight` checks default CA
availability and preserves certificate and hostname verification.
It reports directory-only lazy-loading as unverified rather than
misclassifying it as an empty trust store. The local default runtime
returned no-trust-anchors (exit 2); the scoped system CA bundle
returned ready with 123 loaded CA certificates (exit 0). The optional
live shadow validation workflow now invokes the preflight before
collection. Its unit tests are included in that workflow; 43 focused
regression tests passed locally. This is not a publisher TLS probe,
and production scheduled collection has not been changed or verified.

### Paired query recall and existing native TechCrunch route

On December 3 the bounded search-query diagnostic compared six configured
Bing RSS sources with their respective site-only queries, keeping the
parser filters unchanged. All 12 responses returned recognizable feed
documents: CNET, MiniMax and Huxiu each returned 7/10 raw entries;
TechCrunch, SiliconANGLE and Rocket Lab each returned 10/10. All 111
entries failed date validation; 109 links were outside the target host
and two were invalid or missing. None matched the target publisher host
or the recognized Bing/Google News wrapper shapes. The three configured
queries for CNET, MiniMax and Huxiu shared the exact seven-link multiset
fingerprint 0c25f0afeacc329cd783ae1ed0859041f496c553c49bef3e95c4dc4ab491c922.
This is evidence of observed search-route failure, not proof of the
engine's internal cause. Site-only simplification did not restore recall.

The existing TechCrunch venture RSS returned 20 entries from one
exact-document fetch. The existing native policy accepted 11 distinct
publisher URLs and rejected nine on keywords; the manual TechCrunch
source's new-materials-oriented policy rejected all 20 on keywords.
Both used the identical body SHA-256
beaab9e6c0b1820c27a476fd0ea8aa03d10178fe63c1e778a09ae2a31bb70253.
Reuse the existing native route rather than registering a duplicate;
do not merge differently scoped source policies or claim that the
native sample fixes the manual source's recall. No source policy or
publication state was changed. These diagnostic results add no retention
coverage credit. The new diagnostic and its tests are wired into the
shadow validation workflow; 47 focused regression tests passed locally.

### Existing direct RSS batch and candidate reuse inventory

The December 3 full configured-plan inventory identified nine non-search
HTTPS RSS endpoints. Eight previously indexed native sources were captured
together with the ordinary configured adapters and existing policies:
AMD 16, DeepMind 10, Google AI 9, Leiphone 12, OpenAI 16, PR Newswire 7,
TechCrunch Venture 11, and TMTPost 4 accepted occurrences (85 total).
All eight statuses were ok, with raw identity coverage 85/85. Of 1663
raw parser receipts, 1484 were recorded but not evaluated after each
source's item cap; 94 were keyword mismatches. Do not infer publisher
recall from capped output.

The explicit eight-source selection uses its own plan fingerprint
f3bdf461726a1b9b4ecd8a55f66effbcfc8e3f7e2e79d17245912ead6c751624;
using the full-plan fingerprint for that selection correctly failed closed.
The successful same-input comparison observed at 2026-12-03T10:30:52Z
had input fingerprint
5c167511fb1753ea3bed448d5adabb5a4421c51b4dc324058545b2a3213c6e8c.
Legacy retained 651 baseline URLs and 25 new URLs (676 total).
Rolling retained 673 baseline URLs and all 26 new observed URLs (699
total). The single missing baseline URL had a surviving deduplication
representative; reconciliation was 699/699 and quality checks passed.
No production snapshot was changed. All eight IDs were already indexed.
The separate VentureBeat range [876, 877) returned a worker error in
isolated mode; the ordinary diagnostic identified HTTP 429. No further
retry, route promotion, or additional coverage credit was granted.

The new read-only `python -m tools.audit_native_route_inventory` maps
existing RSS endpoint hosts to search-source host allowlists. On the
unchanged 877-source plan, 604 search routes had host scopes, 40 had a
candidate match to one of nine native routes, and 564 had no such match.
Counts by native source: AMD 1, DeepMind 1, Google AI 2, Leiphone 9,
OpenAI 1, PR Newswire 8, TechCrunch 9, TMTPost 7, VentureBeat 3.
Host overlap alone is neither article-path coverage nor policy equivalence;
each candidate requires same-document scoped review, and no source IDs
or source policies may be merged automatically. The new inventory tests
are wired into the shadow workflow; 50 focused tests passed locally.
The full comparison index remains 286/877.

### Same-document native route reuse review

On December 3, `tools.audit_native_route_reuse` fetched the eight
previously successful native RSS endpoints once each. The full plan
fingerprint was unchanged. VentureBeat was excluded from this run after
the earlier HTTP 429; of the 40 distinct matched search-source IDs,
38 received at least one same-document parser replay and two remain
unchecked. There were 38 completed policy replays, with 25 producing
eligible URLs, 13 producing none. Eleven positive policies had only
URLs already selected by the corresponding native policy, while 14
selected additional URLs. Thirteen distinct additional URLs were
outside both the corresponding native selection and the local baseline.

| Native source | Replayed | Adds URLs | Covered in sample | No eligible URL |
| --- | ---: | ---: | ---: | ---: |
| AMD | 1 | 0 | 1 | 0 |
| DeepMind | 1 | 0 | 1 | 0 |
| Google AI | 2 | 0 | 1 | 1 |
| Leiphone | 9 | 5 | 4 | 0 |
| OpenAI | 1 | 1 | 0 | 0 |
| PR Newswire | 8 | 3 | 0 | 5 |
| TechCrunch | 9 | 3 | 2 | 4 |
| TMTPost | 7 | 2 | 2 | 3 |

The local per-policy receipt records document hashes, parser rejection reasons and sample overlap
counts without raw article URLs. Shared content must retain independent
source policies and caps. Parser replay is not complete adapter execution
(in particular, professional-media discovery and attribution require
separate full-route review), and no observed subset establishes policy
equivalence. The 13 additional URLs still require downstream retention,
quality and independent publication review. No coverage credit, source
switch, automatic merge or production publication is authorized.
The new tests are included in the shadow validation workflow; 53 focused
regressions passed locally.

### Shared native RSS retention comparison

The December 3 fresh capture used the same configured plan and eight
selected native endpoints. Seven documents parsed successfully; the
DeepMind response failed XML parsing. Four successful document hashes
matched the preceding sample, and three differed, so the 13 additional
URLs in the fresh sample cannot be asserted to be the exact earlier
13-URL cohort. VentureBeat remained outside this run. The replay
covered 37 search-source policies, excluding the professional-media
adapter from the downstream RSS-only comparison. The synthetic batch
contained 43 source statuses and 215 accepted source identities across
92 distinct URLs, including 39 URLs outside the baseline.

Legacy retained 634 baseline URLs and eight new URLs (642 total).
Rolling retained 673 baseline URLs and 27 new URLs (700 total), with
the one missing baseline URL represented by a retained deduplication
representative. The available-input quality checks passed, raw identity
coverage was 215/215, and reconciliation was 700/700. The full run
returned nonzero because one selected capture failed. Of 13 additional
canonical URLs relative to the corresponding native policy and baseline,
one was retained and twelve were not. Across their 17 source-policy
occurrences, 16 were removed: seven at article-publication-gate, six
at source-quarantine, and three at tracking-quality. No gate was relaxed.

The detailed receipt remains local and is excluded from the PR.
The XML error code is now reported separately from HTTP status. Detailed
candidate accounting is stored in the local private ledger. The shared
RSS tool is shadow-only; its synthetic statuses must not be used for
production source health, replacement, or publication. No indexed
coverage credit was added, and independent review is still required.

### Native reuse gate review and gzip recovery

The historical private ledger was available for exact URL-hash and
occurrence-count reconciliation. All 13 extra URLs and 17 occurrences
matched, including seven publication-gate removals, six source-quarantine
removals, three tracking-quality removals and one retained occurrence.
The six quarantine occurrences corresponded to C-grade sources still
quarantined in the checked-out health snapshot. This is a review-time
state check, not reconstructed historical source health. The three
tracking scores were 15, 25 and 27 against the unchanged minimum of 31.
The historical receipt did not contain all publication-gate inputs.

A bounded DeepMind probe identified gzip-compressed XML (HTTP 200,
17,825 compressed bytes; 66,644 expanded bytes; 100 RSS entries).
The exact-document fetch helper now honors gzip content encoding with
both compressed and expanded byte limits; it rejects encoding mismatches
and unsupported encodings. TLS and exact-document redirect checks remain
unchanged. This fixes the shadow fetch helper, not a demonstrated
production crawler defect.

The next fresh eight-endpoint run parsed all eight documents, including
DeepMind, and completed 38 search-source parser replays. The downstream
RSS-only batch excluded the professional-media adapter, used 45 synthetic
source statuses and had 233 accepted identities across 102 distinct URLs.
All 233 were traced; the rolling final snapshot reconciled 700/700.
Legacy retained 624 baseline URLs and seven new URLs (631 total);
rolling retained 673 baseline URLs and 27 new URLs (700 total). The one
missing baseline URL had a surviving deduplication representative.

The fresh additional set contained all 13 previous URL hashes and one
additional hash, with one retained and 13 unretained URLs. At occurrence
level, eight were quarantined, three failed tracking quality, and seven
were held by the publication gate. The shadow-only gate observer recorded
the actual rolling gate predicates: three missing explicit event alone,
three missing both concrete entity and explicit event, and one missing
concrete entity alone. These observations explain the current gate; they
are not independent proof that every article was correctly classified.
No gate or source policy was changed. The detailed gate-review and
gzip-validation receipts remain local and are excluded from the PR. All 73 focused tests
passed locally. No production publication, durable archive certification
or additional full-plan coverage credit is implied.

## Private archive preflight

Inspect an owner-only local directory without modifying its ledgers:

```sh
python -m tools.inspect_candidate_ledger_archive --archive-dir /path/to/private/ledgers --manifest /path/to/private/manifest-run.json
```

The manifest records file sizes, SHA-256 fingerprints, schema and reconciliation
arithmetic; an unreconciled run remains explicitly unreconciled. A passing
preflight is not proof that collection succeeded, that hashes were authenticated,
or that a production backup exists. Use a new manifest filename each run.

### Verify a separately restored archive

After restoring a backup into a separate owner-only directory, compare
it with a preflight manifest saved and authenticated separately from the backup:

```sh
python -m tools.inspect_candidate_ledger_archive --archive-dir /path/to/private/restored-ledgers --verify-manifest /path/to/private/trusted-manifest.json
```

The comparison requires the exact set of top-level JSON ledger filenames,
sizes, SHA-256 hashes and valid ledger structures. Missing, unexpected or
mismatched files fail the comparison; symlinks, hardlinks, non-owner-only
files and files exceeding the 128 MiB per-file inspection budget are rejected.
Unreconciled and unmatched snapshots are counted separately from successful
byte restoration. Do not interpret a passing restore comparison as fully
reconciled data. Use a quiescent operator-controlled directory and a trusted
manifest from the intended backup generation; this check does not authenticate
the manifest, implement remote storage, or defend against every concurrent
directory replacement. No files are restored, overwritten or deleted by the
verification command.

The regression suite rehearses copying two synthetic ledgers into a separate
temporary directory, verifies exact restoration and retained incomplete status,
then demonstrates rejection of altered, missing, unexpected and hardlinked
files and malformed manifests. This is a local rehearsal, not an actual
production backup/restore test.

### Native reuse boundary review and real-ledger restore rehearsal (December 3)

The shared RSS retention shadow now rejects ambiguous assignments in which
one configured RSS policy would be replayed against multiple selected native
documents. Until a cross-document ranking and quota contract is reviewed,
these assignments remain diagnostic-only. Per-policy candidate caps and
single replay are checked explicitly, and raw parser and adapter receipts
record the originating native source ID. No publication gate or production
source policy was relaxed. All 75 targeted regression tests passed locally.
The full local unit-test commands in the shadow CI workflow also passed:
287 retention, crawler and publication tests, plus 23 diagnostic tests
(310 total). Remote CI for the new increment remains a separate gate.

Two real private ledgers from the native reuse and gzip/gate pilots were
copied into an owner-only temporary archive and independently copied into a
separate restore directory. The archive preflight validated both files
(12,383,255 bytes in total), each reconciled 700/700 articles, and the
restore verifier matched both SHA-256 fingerprints with no missing,
unexpected, mismatched or unreconciled files. This demonstrates local
byte-preserving restoration of real pilot evidence. The temporary rehearsal
directories were removed on completion; no persistent production archive,
external backup, authenticated manifest or production publication was created.

### Content-addressed private archive writer

The opt-in archive utility accepts an existing private ledger and a separately
provisioned, owner-only archive directory outside the checkout:

```sh
python -m tools.archive_candidate_ledger --ledger /path/to/private/run.json --archive-dir /path/to/private/archive
```

It validates the source bytes, uses the SHA-256 digest as the JSON filename,
writes a private staging file, fsyncs the file and directory, installs without
overwriting an existing name, and verifies the archived bytes. Repeated input
is idempotent; a conflicting digest filename fails closed. Different inputs
retain separate generations. The existing preflight and restore verifier
continue to work with the resulting archive. Unreconciled evidence is preserved
as such, not promoted to a successful comparison. The command reports a
nonzero exit code on failure without printing candidate content or paths.

Seven new writer tests cover idempotence, multiple generations, collision,
unsafe permissions/symlinks, invalid data, simulated write failure and hardlinks.
Together with the existing archive tests, 14 tests passed. A local rehearsal
archived both real pilot ledgers (12,383,255 bytes), repeated both writes
without creating extra files, and verified 2/2 restored byte fingerprints;
each ledger reconciled 700/700 final articles. The rehearsal directories were
temporary. This is not a power-loss test, WORM certification, an authenticated
backup, or a deployed production sink. Interrupted staging files require
operator inspection; no automatic deletion of archive contents is implemented.

### Additional feed-range comparison and direct-route inventory (December 3)

The unchanged 877-source plan was exercised in two new bounded ranges on
the committed tree dfcd0130bf57bfe5e8b8ba6a93f9304b2a84f7fd. Range
[274, 306) completed all 32 isolated workers (30 empty, two ok), with
six accepted identities, all six traced to raw parser receipts. The rolling
snapshot retained all 674 baseline URLs, no new URLs, and reconciled 674/674;
legacy retained 670 baseline URLs. The validated comparison receipt was
added to the index: 318/877 distinct sources compared, 559 remaining.

Range [204, 232) returned five errors, three partial statuses, five ok and
15 empty. Five institutional workers exceeded their 30-second deadlines.
The completed subset supplied 21 accepted identities with 21/21 raw
identity coverage. Rolling preserved all 674 baseline URLs and retained
11 new URLs, reconciling 685/685; legacy preserved 669 baseline URLs and
11 new URLs. The command exited nonzero because isolated capture was
incomplete. No coverage credit was granted for this range, and no
production publication was authorized.

A configuration-only inventory found that the 564 search-source IDs
without existing native RSS host matches refer to 265 distinct allowlist
hostnames (including aggregator hostnames, not 265 verified publishers).
Seventeen non-search HTTPS generic-web endpoints already exist in the
plan; seven unmatched search IDs have host overlap with three of them.
These are review candidates only: no endpoint or policy equivalence,
new direct route, or full source health is asserted. The full-plan
fingerprint remained unchanged.

### Bounded configured direct-entry diagnostics (December 3)

The seven existing host-overlap reuse candidates map to three direct
routes: Qiming (three search policies), Matrix (one), and Y Combinator
(three). The configured Qiming entry is a single news detail and the
Y Combinator entry is a people page, not a verified recurring newsroom.
Host overlap therefore remains insufficient for policy reuse.

The new `tools.audit_direct_route_index` diagnostic fetches only the
selected configured HTTPS document, using the existing exact-document
redirect and byte guards, with at most two concurrent requests. It reports
HTML and embedded-link selection counts, discovered feed-link counts,
and reviewed newsroom-template matches without fetching discovered URLs.
No raw response, URL, article body or candidate-level record is emitted.

Of seven institutional entries checked, four returned parseable content.
Matrix returned 46 HTML links, 12 same-host selected HTML links, and ten
links matching the reviewed newsroom-detail template. Legend Capital's
about page returned 11 HTML links but zero selected HTML links. Qiming's
configured detail returned seven selected HTML links. Y Combinator's
people page returned 25 selected HTML links and one same-host discovered
feed link. The latter has not been fetched or verified as an RSS route.
Embedded candidates are not independently verified structured news or
dated articles. No article details were fetched by this diagnostic.

Kleiner Perkins, Lightspeed and Founders Fund returned ValueError in the
first probe. A subsequent diagnostic with explicit failure-stage and fixed
guard classification confirmed all three were rejected during fetching
by the exact-document redirect guard (not an HTTP denial or a timeout).
No redirects to other documents were followed, and no guard was relaxed.
Among the five previously timed-out institutions, Matrix, Legend and YC
now returned the configured index quickly; Kleiner and Lightspeed failed
the redirect guard. This does not establish the root cause of the earlier
whole-worker timeouts. The normal generic adapter can sequentially request
multiple seeds, feeds, details, sitemap documents and search fallbacks;
the bounded index result cannot certify complete adapter execution.

Six new diagnostic tests plus the existing relevant suites passed 30/30.
The test workflow now includes the diagnostic suite. The comparison index
remains 318/877; none of these single-document probes qualifies for new
complete comparison credit. No production source or publication changed.

### Publisher-declared YC RSS and reviewed institutional entry points

The configured YC people page explicitly declared the HTTPS feed
https://www.ycombinator.com/blog/feed. The new YC-only shadow tool
requires the exact reviewed index and feed declaration, checks the full
configured plan fingerprint, fetches the feed once and preserves both
existing RSS source policies. It excludes the professional-media adapter
from downstream acceptance and restricts eligible articles to the blog
path. It never changes a configured route or publishes articles.

The December 3 capture at 11:28:03 UTC had 15 feed entries. Each of the
two RSS policies accepted one occurrence, with one unique blog URL already
in the baseline; both had 14 keyword mismatches. Raw identity coverage was
2/2. Legacy retained 669 baseline URLs; rolling retained all 674 and
reconciled 674/674. The comparison passed, with zero new URLs. This tests
RSS parser dates, not independent verification of article claims or a
complete professional-media adapter. The feed body SHA-256 was
cd97b0103aa15b907a1df9d1a83ab24f18bf4367924e4e57f2099f029a39064f.
The same feed document produced zero candidates when separately replayed
under the professional-media parser policy; no full adapter result is
inferred from that replay. The shadow result is not new full-plan coverage.

Independent public review identified two relevant publisher-owned entry
points, then bounded exact-document local fetches verified their index
content without following the previously rejected redirects:

- Kleiner Perkins: https://www.kleinerperkins.com/perspectives/category/perspectives/
  returned 39 HTML links, including six distinct same-host perspectives
  detail candidates.
- Lightspeed: https://www.lsvp.com/stories.md (declared from the official
  homepage) returned 874 distinct dated story links, latest listed date
  2026-11-19. This is a discovery index, not 874 verified articles or
  confirmed financing events. A dedicated bounded Markdown adapter and
  detail-date/canonical-URL review are still required.
- Founders Fund: https://foundersfund.com/ returned 11 HTML links and no
  same-host path matching the narrow news/blog/press/insights index check.
  No recurring news endpoint is established by this probe.

The earlier redirect guard and configured institution team-page routes
remain unchanged. No direct index above is automatically registered or
granted source authority. YC reuse and bounded entry diagnostics have
unit tests in the shadow-only workflow. The 318/877 full-plan comparison
index remains unchanged.

### Lightspeed and Kleiner Perkins detail-metadata pilot (December 3)

The new `tools.audit_institution_story_routes` pilot reads the two reviewed
publisher-owned indices without changing the configured team-source routes.
It selects at most six details per publisher, requires exact HTTPS host/path
scope, rejects invalid/future dates and conflicting index records, and
stops starting new details after a 30-second soft source budget. Existing
per-request limits remain in force; this is not a hard whole-worker deadline.
The Lightspeed detail must independently repeat the index title and explicit
publication date. The Kleiner detail must declare article type, a matching
publisher OG URL and unique canonical link, an unambiguous publication
timestamp and sufficient content.
Markdown URLs are not assumed to be canonical HTML article URLs.

The real run at 11:35:30 UTC completed both selected cohorts. Lightspeed
had 874 Markdown link rows; six were outside the strictly reviewed URL
grammar, leaving 868 distinct eligible detail URLs and no conflicts. The
five newest selected Markdown details all matched the index title and
publication date, with dates 2026-11-19, 11-17, 11-11, 11-09 and 10-29.
None matched the current team's localized keyword policy on the bounded
content sample. The remaining 863 eligible detail links were not fetched.
Kleiner had six detail candidates; all six passed article-type, publisher
OG-URL and explicit publication-date checks, one matched the existing
localized keyword policy, and five did not. Selected-cohort elapsed times
were 3.974 and 4.049 seconds respectively. This distinguishes content
availability from current policy relevance. It does not demonstrate that
the policies are editorially correct or that the complete generic adapters
have recovered. The diagnostic emits only hashes, counts and dates, not
article titles or bodies. No accepted articles, publication statuses or
Gold records were created. No indexed comparison credit was added.

Route tests exercise URL scope, conflicts/future dates, explicit
publication metadata, detail budgets, failure receipts and independent
keyword conditions. The new suite is included in the shadow CI workflow.

### Separate proposed institutional-news policy (December 3)

The institution-story diagnostic now supports a shadow-only verified-detail
callback. The new `tools.audit_institution_news_policy` prototype keeps
team, company-news, investment-event, investment-relationship, commentary
and unclassified editorial review queues separate from the configured team
source policies. Financing text and explicit investor-action/round cues
are screening hints, not confirmed financing facts. Negation, speculation
and debt-related cues enter a held review queue before either the investment
event or company-news fallback can accept a candidate.
The proposed news source identities are separate, use discovery role and
the existing `待交叉验证` evidence level, and cannot replace registered
team-source batches. Only scoped canonical HTML event candidates may enter
the unchanged downstream retention comparison. Markdown-only links remain
held. No source configuration, authority, or production gate was changed.

The fresh stricter run at 11:41:21 UTC completed all 11 selected details.
Both index fingerprints matched the preceding sample. Lightspeed's five
details yielded one investment-event review hint, one investment-relationship
hint and three unclassified editorial records. Kleiner's six yielded one
investment-relationship hint and five unclassified records. All 11 passed
metadata checks. Two separately probed Lightspeed HTML URL hypotheses were
rejected by the existing exact-document redirect guard; redirects were not
followed. Consequently the one event hint was held for canonical-HTML review,
the other ten were editorial-review-only, and zero candidates entered
retention comparison. The command exited nonzero with `no canonical event
candidates`, preserving a private diagnostic ledger rather than claiming a
successful retention comparison. This is not a claim that every review-queue
assignment is editorially correct or that the institution has no other news.
No new full-plan coverage credit or publication approval was granted.

Independent code review reproduced two issues in the draft prototype:
OG metadata could disagree with an ignored canonical link, and speculative
financing could fall through to the accepting company-news queue. Both were
corrected. Regression tests require a unique same-publisher canonical link
agreeing with the fetched URL and OG URL, and prove that uncertain financing
creates no accepted article, source status or raw accepted identity.

The corrected live run at 11:56:06 UTC again completed all 11 selected
details. All six Kleiner pages passed the explicit canonical-link check;
the review queues and zero-retention-candidate outcome were unchanged.
Separate no-follow HEAD observations of the two Lightspeed HTML hypotheses
returned 301 locations pointing back to their original Markdown documents.
These observations did not establish canonical HTML pages. The private
diagnostic therefore remains non-passing as a retention comparison.

A separate, network-free synthetic product fixture now exercises the complete
installed runtime in an isolated subprocess: capture, publication/quality
checks, both retention algorithms, migration, tracking enrichment and final
identity reconciliation. It retains its single eligible synthetic candidate,
preserves exactly the baseline URLs that survive a no-new-candidate control,
matches the raw accepted identity, and reconciles every final identity.
This tests the acceptance path without promoting a real event
or increasing the live-source coverage index. The 15 institution story/policy
tests passed locally after the review fixes. The complete four-group shadow
workflow regression subsequently passed 341 tests (287 + 23 + 7 + 24), and
the coverage-index verifier and whitespace checks passed.

The first merged-head CI run exposed a fixture assumption: the changing main
snapshot had 680 baseline rows but 679 surviving baseline URLs. The test had
incorrectly required every raw baseline row to survive. Its corrected control
now runs identical postprocessing on the same current snapshot with no new
candidates and compares exact canonical baseline URL sets. Existing legitimate
quality removals or deduplication therefore do not create a false failure, while
any loss of a control-eligible URL after adding the fixture still fails.

For production, provision a separately authorized private persistent store,
least-privilege service identity, encrypted transport/storage and independent
backup/restore verification. Set a reviewed retention policy and an alert for
failed writes; do not auto-delete ledgers or enable public artifact uploads.

Before production activation: independently review source authority and
retention semantics; extend the same-input live pilot to the full configured
feed/discovery set, official company and X sources; verify full-refresh and
publication/rebase interactions; approve the private ledger sink and the
separate activation change.
