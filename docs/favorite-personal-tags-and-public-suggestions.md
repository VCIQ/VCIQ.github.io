# Favorite personal tags and public taxonomy suggestions

## User experience

- Personal tags are attached to an individual favorite and stored in the browser's existing `vciq:favorites:v1` localStorage payload.
- Users can add and remove their own tags without an account or network request.
- Personal tags are deliberately omitted from the existing favorite cloud-preference payload. They are not uploaded as a user's private notes or complete reading history.
- A separate, explicit action submits selected personal tags as public taxonomy suggestions. The payload contains only the tag text, favorite ID, public article URL and title.
- The user sees a clear message that personal tags remain local if the authenticated submission fails.

## Governance

The tracking-admin endpoint requires the existing Cloudflare Access identity and the public-site preference origin policy. Each tag suggestion is stored as an append-only `tracking_events` record with kind `favorite_tag_suggestion`, status `pending`, public article evidence and the submitting account. Duplicate suggestions from the same account for the same favorite/tag pair are ignored.

The workbench route `/favorite-tag-review` aggregates candidate tags, counts submissions and distinct submitters, and shows up to five public article examples. Review decisions are appended as separate `favorite_tag_review_decision` events; prior user submissions are not overwritten.

Available human decisions are:
- accept as a track candidate;
- accept as a technology candidate;
- merge into an existing label;
- reject.

A review decision is not itself a taxonomy mutation. The reviewer must create or merge the canonical sector/object-type/technology through the existing taxonomy management workflow. This ensures user-generated labels never enter public discovery, entity matching or tracking without human editorial approval.

## Privacy and limits

- Personal tags: max 30 per favorite, 80 characters per tag.
- Public suggestion batch: max 20 tags.
- No private notes or full local favorite collection is uploaded by the suggestion action.
- Public article URLs are restricted to HTTP(S).
- The queue is protected by Cloudflare Access and is not exposed on the public site.
- The feature reuses the existing preference event ledger; it does not grant new database privileges or require a new table/migration.
