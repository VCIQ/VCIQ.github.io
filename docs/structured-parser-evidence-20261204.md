# OpenAlex and SEC source parsing evidence

This change records observations when future OpenAlex and SEC responses are
parsed. It does not modify or backfill any existing ledger. It does not identify
which sources caused the incomplete production coverage in refresh 1086; that
still requires the read-only archive coverage diagnostic.

The frequent refresh workflow selects `--source news`, whose source groups do
not include `papers` or `sec`. These two omissions therefore must not be offered
as an explanation or remedy for that workflow's historical coverage gap.

## Reproduced omission

Two offline fixtures each returned one article with no `rawCandidates` entry:
one OpenAlex result and one supported SEC filing. The two acceptance tests failed
before the implementation change (`0 != 1`). Both parsers now record the actual
article identity immediately after appending the accepted article.

## Identity and filtering contract

| Field or behavior | OpenAlex | SEC submissions |
| --- | --- | --- |
| Parser label | `openalex-json` | `sec-submissions-json` |
| Source ID | Configured source ID | `sec`, matching generated articles |
| Ordinal | One-based position in `results` | One-based position in each issuer's original `form` array |
| Raw title | Cleaned source title/display name, stored as SHA-256 only | Empty, because submissions supply no article title |
| Raw URL | Landing page, then DOI, then OpenAlex ID, stored as SHA-256 only | EDGAR URL derived from accession/document, or empty if those fields are unavailable; stored as SHA-256 only |
| Accepted identity | Exact generated article ID, source ID and SHA-256 of its source URL | Same; the actual appended article supplies all three values |
| Rejections | Missing title/URL/date and keyword mismatch | Unsupported form, invalid/missing date, missing filing field |
| Capacity | Preserve the original accepted-count limit; audit mode observes the remaining rows as `source-item-cap-not-evaluated` | Preserve form/date/field filtering before the existing slice; valid rows outside the slice are `source-item-cap-not-selected` |

The OpenAlex audit tail reads only safe title/URL fields. It does not evaluate
dates or authors after capacity, so malformed tail data cannot discard a result
that the ordinary parser had already returned. Existing nonpositive `maxItems`
behavior is preserved rather than changed as part of instrumentation.

SEC source ordinals restart for each issuer. They are observations, not unique
candidate identities; distinct EDGAR URLs remain bound through their hashes.
The existing `_filing_arrays` helper remains available with its prior filtered
dictionary interface. Filing field filters and Python slice semantics are
preserved. Company financial facts, returned article contents, status handling,
and request counts are unchanged.

Empty responses create no invented candidate. A response that cannot be parsed
does not acquire an accepted identity. If SEC financial-facts retrieval fails
after a filing was accepted, its real filing evidence remains, as do the existing
returned article and partial status. Candidate titles, URLs and response bodies
are not added to public logs or repository artifacts.

## Verification and deployment boundary

The new offline regression suite covers exact identity binding, filters, source
ordinals, cap tails, empty/malformed/failed responses, multiple issuers, and the
existing SEC partial-success behavior. No test fetches a live source. The normal
retention validation workflow runs it without cloud credentials.

These observations are active only while `RAW_ACTIVE` holds the current private
ledger. This patch neither changes the rollout switch nor dispatches a refresh.
It cannot repair missing historical observations or prove complete production
coverage; a later protected diagnostic and bounded refresh must supply that
evidence.
