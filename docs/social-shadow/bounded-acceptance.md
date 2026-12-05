# Bounded collection and continuous evidence

`tools.social.bounded_acceptance` runs a single registered search query on one
platform, seals its receipts, imports its observations, and materializes the
private review queue. It uses the existing dedicated profiles and pinned source
checkout. It does not publish a candidate or accept a cross-platform event.

This entry point replaces the operational dependence on dated, machine-specific
one-off acceptance scripts. It does not replace the existing source/runtime
configuration, relocate private state, or initialize a new browser session.

## Before the first real sample

Use the integrated commit in an isolated checkout. Select an existing private
state directory and its **disabled** runtime file explicitly. The file must
disable all five platforms, and the state directory must contain the canonical
`shadow.stop` marker. Run as the existing private state's owner (the ordinary
desktop user on macOS), without `sudo`. Owner mismatch is rejected before
reading runtime data or clearing the stop; do not change the state ownership to
make an elevated connector pass. All existing authentication pauses, backoff, leases and
query due dates remain in effect. If recovery is required, run the existing
storage-only recovery command before collecting again.

The runtime points to the installed, pinned MediaCrawler source and to dedicated
profiles. The command reads those paths; an operator/connector must have access
to them. A connector confined to Desktop must not invoke it when those paths
are in Application Support. Do not copy credentials into a second directory to
work around that boundary.

The keyword must already occur in `config/user_tracking.json` (or an explicitly
selected `--config`). Its registered track references are preserved. The command
does not deactivate other registered queries on that platform.

Preview, using explicit paths available to the operator:

```bash
python -m tools.social.bounded_acceptance run \
  --state-dir "$VCIQ_STATE_DIR" \
  --runtime-config "$VCIQ_RUNTIME_FILE" \
  --python "$VCIQ_WORKER_PYTHON" \
  --campaign media-continuity-20261205 \
  --platform xhs \
  --keyword '具身智能'
```

Preview performs no network calls, writes, login, state reset, or collection. It
checks the paths and pinned source, reports whether the query is due, and leaves
authentication to the worker on each real run. A valid preview does not prove
that an account session is still authenticated.

## One real sample, then a repeat

Add `--live` to the preview command. The maximum is one job, one search page,
one retained record, at most 120 seconds of worker time, and 150 seconds of run
budget. The existing platform adapters also bound authentication/search/detail
requests. Interactive authentication is disabled in the temporary runtime.

`--platform` accepts `xhs`, `wb`, `bili`, `zhihu`, and `wechat`. WeChat additionally
requires an explicit current `--budget-file` whose shared production reservation
and usage are enforced by the existing quota ledger. The command never creates
or expands a WeChat request grant. Do not reuse an expired grant.

The default acceptance cadence is one hour after a successful sample. A second
invocation before an existing `nextDueAt` returns `idle`, keeps the stop marker,
and contributes **no** successful collection sample. It does not shorten an
older due date. `--cadence-hours 24` selects daily future samples; changing this
argument does not reset the previous due date. Failed requests retain their
existing error backoff; authentication or verification pauses require the
existing explicit recovery workflow and are never automatically resumed.

For a successful run, the coordinator acquires its exclusive lock, temporarily
clears the canonical stop marker, executes the one bounded job, completes
storage/review, and restores the marker before releasing the lock. The source
runtime stays disabled and byte-for-byte unchanged. The unique temporary
runtime is disabled on exit. An exception also restores the stop marker; an OS
kill or power loss still requires checking stop/recovery before the next run.

The invocation result names a private `receiptPath`. Each invocation gets a new
UUID directory under `acceptance/<campaign>/`; original receipts are never
overwritten. The underlying orchestration run, sealed batch, SQLite import,
review queue version and actual worker status remain available for inspection.
Preflight failures and idle invocations are retained separately from successful
collections. Article text and authentication state are not printed to stdout.

## Observe without overstating the result

Invoke the same bounded command at the chosen cadence through a separately
authorized finite schedule. This module installs no scheduler and starts no
background service. Record actual schedule provenance separately: manual calls
are not scheduled samples, even when their times happen to be regular.

Read and verify the retained evidence:

```bash
python -m tools.social.bounded_acceptance summary \
  --state-dir "$VCIQ_STATE_DIR" \
  --campaign media-continuity-20261205 \
  --days 7
```

The summary rechecks checksummed journals and sealed batch payloads. It rejects
duplicate run/attempt identities, modified reports and future-dated samples.
Each platform reports actual invocation counts, successful stored runs, runs
with content, empty runs, failures, idle runs, interrupted runs, timestamps,
observed span, and covered daily slots. A daily slot is a 24-hour interval from
that platform's first invocation, not an invented scheduled success.

Two runs an hour apart show an observed span of one hour. Seven sampled calendar
dates do not prove seven elapsed days. `dailyWindowComplete` requires the full
requested window to have elapsed and every daily slot to contain a successful
stored sample. `stabilityPass` also requires no failed or interrupted invocation
in the campaign. Missing days stay missing. `scheduledSamplesAttested` stays
false because this command cannot establish that an external schedule ran.

Successful storage with zero observations is an empty sample. It is not a
content-discovery success. A retained article is also not automatically a
verified investment event. Cross-platform examples still need original URLs,
publication times, event/entity agreement, and the private review decision.

## Validation scope

The offline tests inject collectors and exercise actual private journals,
SQLite checkpoints, sealed batches and review materialization. They verify
read-only preview, budget bounds, lock/stop restoration, cadence and pause
preservation, other-query preservation, immutable receipts, honest timing, and
missing-day reporting. These tests are not evidence of a real authenticated
platform collection; only subsequent real run receipts can supply that evidence.

The integration deliberately preserves current-main WeChat media configuration,
stable-link normalization and page rendering. The old draft stack's historical
public projection is not substituted for newer main behavior.
