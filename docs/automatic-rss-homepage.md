# Automatic RSS publication

The private RSS automation selects public metadata with the existing quality,
tracking and explicit preference policies. It sends one bounded full automatic
projection per changed round. Raw subscription URLs, extracts, actor identities,
feedback, private snapshot identifiers and scoring explanations stay private.

## Contract

`publish-automatic-rss.yml` accepts `projection_base64`: UTF-8 JSON containing
exactly `{schemaVersion:1, source:"wechat-rss-automatic", observedAt, items}`.
Each input item contains exactly title, summary, href, source, publishedAt,
track, eventType and innovation. Dates are canonical UTC ISO timestamps. Summary
may be empty; a missing excerpt is never replaced with invented article text.
New input accepts only canonical WeChat article URLs and enabled names from
`config/user_tracking.json`. Existing public feeds retain bounded historical
track names after a track is disabled or removed, so the next batch can remove
those entries; field/hash checks remain strict. A request is at most 60,000 Base64
characters / 45,000 decoded bytes. The producer selects a bounded candidate
window and trims the lowest-ranked tail to this byte budget.

The writer emits `public/data/automatic-rss.json`, with the same strict public
RSS item fields as editorial publication. IDs are the first 24 hexadecimal
SHA-256 characters of the canonical URL, prefixed `rss-`. Existing unchanged
items keep their revision; changed metadata increments it. Automatic tombstones
are always empty. The full file is bounded to 500 items / 2 MiB.

Older observations cannot replace the last committed content round. Different
content at the same observation time conflicts. Identical content is a no-op
and retains the previous generatedAt, revisions and bytes. The private producer
must additionally serialize processing and persist the latest processed round,
including no-ops; generatedAt is a content-update time, not a last-poll receipt.

The workflow re-reads latest main on every push retry, stages only the automatic
file, and never force-pushes. The existing validated-data workflow hands a
successful writer to Pages; a queued command is not a deployment receipt.
Pages validates both automatic and editorial files before rendering.

## Manual precedence and display

`reviewed-rss.json` remains independently owned by the human editor. Its active
URL/ID overrides automatic metadata, and its withdrawal tombstones suppress
matching automatic entries. Automatic refresh cannot edit or erase that file.
The browser reads and verifies both feeds before advancing the combined view,
preventing a partial refresh from bypassing a current manual withdrawal.

RSS shows automatic and manual counts, with separate labels. Automatic articles
have no manual-curation bonus and do not fabricate tracked-term or company
matches. Both retain `待交叉验证`: an automatic quality decision is not proof of
the article's factual claims. RSS defaults to the existing personalized
recommendation weights and offers latest-first sorting. Innovation combines
only RSS articles classified for that channel, using the same public metadata.

The server serializes at most 24 combined articles plus counts and the small
enabled-track name list; it does not serialize the tracking registry or
withdrawal history. Active RSS/innovation tabs refresh every minute and on
focus/visibility return. A failed read preserves the previously loaded view.

## Existing behavior signals

The site already records article opens in browser-local `vciq:hotness:v1`, via
`intelligence-hotness-controls` and `recordArticleOpen`; this is an open, not a
completed read or a measured dwell time. Opens have no private synchronization
endpoint. Favorite, share, follow/dismiss and explicit tracking paths already
have their respective local/private preference handling. This change reuses
those signals and does not invent a completed-reading record or export browser
history. Private scheduled preference integration belongs to the producer.
