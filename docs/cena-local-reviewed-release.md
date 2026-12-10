# CENA official website RSS: local reviewed release

The production website already supports a separate official-website RSS display
projection. CENA is **not** part of the WeChat automatic feed. Cloud collection
was separately evaluated in #781; failure to retrieve robots.txt in the hosted
runner is not permission to scrape or to substitute another identity.

This local release route only admits the explicitly reviewed CENA publisher,
`https://www.cena.com.cn/index.rss`, with at most three candidates from a fresh
Mac collection. The source policy is separate from cloud feed configuration.
The tool reconstructs the canonical media article; it does not accept arbitrary
article or snapshot patches. It uses actual tracking and quarantine policy,
existing publisher evidence and publication gates, website/WeChat duplicate
checks, retention, coverage and snapshot quality checks.

A packet is a trusted operator's review attestation from the bounded collector,
not independently authenticated proof. Response hashes bind the observations
reported by that collector; the hashes do not establish the publisher facts or
grant permission to reproduce content. Keep the private packet on the authorized
machine. It contains metadata only, no page bodies, credentials or private
filesystem paths. Never accept a packet from a random upload, browser or public
request. No new API, token, server, self-hosted runner or paid resource is
introduced.

## Reviewed release procedure

Use an isolated linked Git worktree on a dedicated release branch at the current
reviewed main. Verify that the actual current remote main and checkout agree
and that the packet is a real fresh output of the known source collector.
A baseline mismatch or expired observation requires a fresh collection and
review, not editing the packet timestamps or digest.

The packet must bind the current article bytes (SHA-256), be no more than 24
hours old and contain only seven-day candidates with an explicit RSS timezone
and a consistent original-page local publication field. Only the RSS time
provides the timezone. The packet must have `publicationAllowed: false` even
when all checks pass. The approved repository review/commit is the authority.

The helper defaults to dry-run. Supply the actual local packet path, SHA-256 of
its exact **file bytes** and reviewed worktree HEAD:

```sh
python -B -m tools.apply_cena_local_release --packet "$LOCAL_PACKET" \
  --expected-packet-sha256 "$PACKET_FILE_SHA256" --expected-head "$REVIEW_HEAD"
```

After reviewing the returned report, the same arguments with `--apply` stage
only `public/data/articles.json` and
`public/data/prelisting_collection_summary.json` in the isolated worktree.
The tool checks the worktree and all input bytes again before staging. It
rejects unrelated row or source-status changes, any existing article eviction,
disabled tracks, source quarantine, invalid public RSS snapshots and duplicate
material. It keeps the old full/frequent refresh audit rather than claiming a
new global crawl. As with the existing reviewed social release, staged
multi-file updates are not crash-atomic; a clean worktree is required.

Commit the reviewed two-file bundle as one change, use the normal repository
PR/validation and Pages handoff, and verify the terminal public snapshot. If
main changes before publication, repeat the check against the latest baseline.
Do not use a direct Contents API overwrite of the live snapshot. The tool never
commits, pushes, deploys, approves its own output or triggers a recurring job.
The RSS and 科创 display projection will use the existing canonical archive ID
and separate website RSS label if the approved material is published.

The current release is a controlled bridge, not unattended Mac-to-cloud
automation. A future recurring integration must preserve these same gates and
use an explicitly authorized existing service identity. No new credentials or
unreviewed writer are enabled by this change.

## Tests

```sh
python -B -m unittest tests.test_cena_local_handoff tests.test_cena_local_release_bundle
```

These tests use synthetic metadata and the native article/retention/coverage
functions. They do not contact the publisher or stage a real production
snapshot. The repository's normal test:crawler entry includes both modules.
