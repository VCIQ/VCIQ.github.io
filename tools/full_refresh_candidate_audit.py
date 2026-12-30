"""Observe a full refresh without selecting rolling retention or extra requests.

The baseline and two real article producers have separate owner-only receipts.
Only an initial identity or an actually returned candidate may account for the
final snapshot. Explicit merge representatives can explain deduplication; they
never become fabricated accepted candidates. Private data stays on the runner.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import secrets
import stat
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

try:
    from . import article_candidate_ledger as ledger_api
    from .inspect_candidate_ledger_archive import _owner_only, _read_private_file
except ImportError:
    import article_candidate_ledger as ledger_api
    from inspect_candidate_ledger_archive import _owner_only, _read_private_file

ROOT = Path(__file__).resolve().parents[1]
ARTICLES = ROOT / "public/data/articles.json"
PUBLIC_SUMMARY = ROOT / "public/data/prelisting_collection_summary.json"
MODE = "passive-full-refresh-v1"
FREQUENT_MODE = "passive-frequent-news-v1"
SCOPE_ENV = "VCIQ_PASSIVE_AUDIT_SCOPE"
FREQUENT_SCOPE = "frequent-news"
DIRECTORY_ENV = "VCIQ_FULL_AUDIT_DIR"
PHASE_ENV = "VCIQ_FULL_AUDIT_PHASE"
PHASES = ("core", "official")
ERROR_CODES = frozenset({
    "invalid-run-identity", "invalid-audit-scope", "unobserved-frequent-input-change",
    "unobserved-frequent-final-identity", "audit-directory-unavailable", "invalid-audit-directory",
    "invalid-audit-document", "invalid-audit-snapshot-path", "invalid-audit-snapshot",
    "ambiguous-audit-snapshot", "audit-already-initialized", "audit-disabled",
    "invalid-full-baseline", "phase-already-recorded", "phase-not-successful",
    "incompatible-observation-context", "invalid-phase-receipt",
    "unobserved-between-phase-identity-change", "invalid-initial-baseline-origin",
    "unsupported-phase-origin", "conflicting-observed-representative",
    "cyclic-observed-representative", "unaccounted-phase-output",
    "raw-ledger-is-not-a-current-successful-crawl",
})
ERROR_ALIASES = {
    "invalid candidate identity": "invalid-candidate-identity",
    "invalid candidate ledger schema": "invalid-candidate-ledger-schema",
    "unsupported candidate origin": "unsupported-candidate-origin",
    "invalid crawler candidate outcome": "invalid-crawler-candidate-outcome",
    "invalid raw candidate": "invalid-raw-candidate",
    "unaccounted final snapshot identities": "unaccounted-final-snapshot-identities",
}


def utc_now():
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def audit_scope():
    scope = os.environ.get(SCOPE_ENV, "full")
    if scope not in {"full", FREQUENT_SCOPE}:
        raise ValueError("invalid-audit-scope")
    return scope


def audit_mode():
    return FREQUENT_MODE if audit_scope() == FREQUENT_SCOPE else MODE


def audit_phases():
    return ("core",) if audit_scope() == FREQUENT_SCOPE else PHASES


def diagnostic_key():
    return ("frequentRefreshCandidateAudit" if os.environ.get(SCOPE_ENV) == FREQUENT_SCOPE
            else "fullRefreshCandidateAudit")


def run_key():
    run, attempt = os.environ.get("GITHUB_RUN_ID", ""), os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if not run.isdecimal() or not attempt.isdecimal() or int(run) < 1 or int(attempt) < 1:
        raise ValueError("invalid-run-identity")
    suffix = "frequent-news-refresh" if audit_scope() == FREQUENT_SCOPE else "full-refresh"
    return f"gha:{run}:{attempt}:{suffix}"


def directory():
    value = os.environ.get(DIRECTORY_ENV)
    if not value:
        raise ValueError("audit-directory-unavailable")
    path = Path(value)
    if path.is_symlink():
        raise ValueError("invalid-audit-directory")
    resolved = ledger_api.private_ledger_path(path / "baseline.json").parent
    resolved.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = resolved.stat()
    if not stat.S_ISDIR(info.st_mode) or not _owner_only(info):
        raise ValueError("invalid-audit-directory")
    return resolved


def read_document(path):
    value = json.loads(_read_private_file(path))
    if not isinstance(value, dict):
        raise ValueError("invalid-audit-document")
    return value


def read_snapshot(path):
    if Path(path).is_symlink():
        raise ValueError("invalid-audit-snapshot-path")
    data = Path(path).read_bytes()
    value = json.loads(data)
    rows = value.get("articles") if isinstance(value, dict) else None
    if (not isinstance(rows, list) or type(value.get("articleCount")) is not int
            or value["articleCount"] != len(rows)
            or any(not isinstance(row, dict) or not isinstance(row.get("id"), str)
                   or not row["id"] or not isinstance(row.get("source"), dict)
                   or not isinstance(row["source"].get("url"), str)
                   or not row["source"]["url"] for row in rows)):
        raise ValueError("invalid-audit-snapshot")
    keys = [ledger_api.identity(row) for row in rows]
    if len(set(keys)) != len(keys) or len({key[0] for key in keys}) != len(keys):
        raise ValueError("ambiguous-audit-snapshot")
    return value, data, sorted(keys)


def error_code(error):
    """Translate known validation failures without exposing exception text."""
    if isinstance(error, FileNotFoundError):
        return "audit-evidence-missing"
    if isinstance(error, PermissionError):
        return "audit-evidence-inaccessible"
    if isinstance(error, OSError):
        return "audit-evidence-unavailable"
    if isinstance(error, ValueError):
        message = error.args[0] if error.args and type(error.args[0]) is str else None
        if message in ERROR_CODES:
            return message
        return ERROR_ALIASES.get(message, "audit-validation-error")
    return "unexpected-audit-error"


def diagnostic(code, *, reason=None):
    # Never print an exception, raw ledger, content, URL or private local path.
    value = {diagnostic_key(): code}
    if reason is not None:
        value["reason"] = reason
    print(json.dumps(value), file=sys.stderr)


def invalidate(code, *, reason=None):
    diagnostic(code, reason=reason)
    try:
        ledger_api.write_private_ledger(directory() / "disabled.json", {"code": code})
    except Exception:
        pass


class PassiveLedger(ledger_api.CandidateLedger):
    """Recording failures invalidate evidence, without becoming crawl failures."""
    failed = False

    def record(self, method, *args, **kwargs):
        if self.failed:
            return
        try:
            getattr(super(), method)(*args, **kwargs)
        except Exception:
            self.failed = True

    def finish(self, articles, status, **kwargs):
        # A producer can restore an earlier exact identity during a later
        # merge in the same phase. Its observed output is an authoritative
        # stopping point; a stale outgoing edge must not take us past it.
        self._phase_output_identities = frozenset(
            ledger_api.identity(article) for article in articles)
        try:
            self._resolve_capacity_cycles(articles)
            return super().finish(articles, status, **kwargs)
        finally:
            self._phase_output_identities = frozenset()

    def _resolve_capacity_cycles(self, articles):
        # A restored winner may subsequently be evicted. Only accept an
        # observed, unique winner in the final capacity input, never an
        # arbitrary member of a cycle or an identity inferred from a URL.
        evidence = getattr(self, "_capacity_evidence", None)
        if not evidence or evidence[1] != tuple(map(ledger_api.identity, articles)):
            return
        dropped = evidence[0]
        for start in dropped.intersection(self.representatives):
            path = set()
            key = start
            while key in self.representatives and key not in path:
                if key in evidence[1]:
                    break
                path.add(key)
                key = self.representatives[key]
            if key == start and path.intersection(dropped) == {start}:
                del self.representatives[start]

    def representative(self, key):
        visited = set()
        retained = getattr(self, "_phase_output_identities", frozenset())
        while key in self.representatives and key not in retained:
            if key in visited:
                # Without an observed output anchor, a cycle is ambiguous.
                # Phase.complete invalidates the private evidence; it never
                # changes the producer output or pretends the audit is bound.
                raise ValueError("cyclic-observed-representative")
            visited.add(key)
            key = self.representatives[key]
        return key

    def raw(self, *args, **kwargs):
        self.record("raw", *args, **kwargs)

    def add(self, *args, **kwargs):
        self.record("add", *args, **kwargs)

    def stage(self, name, before, after):
        self._capacity_evidence = None
        self.record("stage", name, before, after)
        try:
            previous = getattr(self, "_prior_winners", None)
            self._prior_winners = None
            if name in {"title-dedup", "adaptive-source-retention"}:
                self._prior_winners = frozenset(map(ledger_api.identity, after))
            elif name == "capacity-retention" and previous:
                inputs = tuple(map(ledger_api.identity, before))
                outputs = tuple(map(ledger_api.identity, after))
                if (len(previous) == len(inputs) and previous == frozenset(inputs)
                        and outputs == inputs[:len(outputs)]):
                    self._capacity_evidence = (previous.difference(outputs), outputs)
        except Exception:
            self.failed = True

    def adapter(self, *args, **kwargs):
        self.record("adapter", *args, **kwargs)

    def duplicate(self, *args, **kwargs):
        self._prior_winners = self._capacity_evidence = None
        self.record("duplicate", *args, **kwargs)

    def quality(self, *args, **kwargs):
        self.record("quality", *args, **kwargs)


def initialize(snapshot_path=ARTICLES):
    target = directory()
    if any((target / name).exists() for name in ("baseline.json", "core.json", "official.json", "disabled.json")):
        raise ValueError("audit-already-initialized")
    snapshot, data, keys = read_snapshot(snapshot_path)
    metadata = {"mode": audit_mode(), "phase": "baseline", "runKey": run_key(),
                "nonce": secrets.token_hex(16), "inputSnapshotSha256": digest(data),
                "inputIdentities": keys, "storage": "runner-temporary-only"}
    ledger = ledger_api.CandidateLedger(utc_now())
    ledger.add(snapshot["articles"], "baseline")
    ledger.finish(snapshot["articles"], "full-baseline-captured",
                  output_path=target / "baseline.json", passive_audit=metadata)


def load_baseline():
    target = directory()
    if (target / "disabled.json").exists():
        raise ValueError("audit-disabled")
    raw = _read_private_file(target / "baseline.json")
    baseline = json.loads(raw)
    metadata = baseline.get("passiveAudit", {})
    if (metadata.get("mode") != audit_mode() or metadata.get("phase") != "baseline"
            or metadata.get("runKey") != run_key() or not metadata.get("nonce")
            or baseline.get("snapshotStatus") != "full-baseline-captured"):
        raise ValueError("invalid-full-baseline")
    return baseline, digest(raw)


class Phase:
    def __init__(self, name, snapshot_path):
        if name not in audit_phases():
            raise ValueError("invalid-phase-receipt")
        self.name, self.snapshot_path = name, snapshot_path
        self.target = directory() / f"{name}.json"
        if self.target.exists():
            raise ValueError("phase-already-recorded")
        self.baseline, baseline_sha = load_baseline()
        metadata = self.baseline["passiveAudit"]
        snapshot, data, keys = read_snapshot(snapshot_path)
        if name == "core":
            expected = metadata["inputIdentities"]
        else:
            core = read_document(directory() / "core.json")
            validate_phase(core, "core", self.baseline, baseline_sha)
            expected = core["passiveAudit"]["outputIdentities"]
        if keys != [tuple(key) for key in expected]:
            raise ValueError("unobserved-between-phase-identity-change")
        if (audit_scope() == FREQUENT_SCOPE
                and digest(data) != metadata["inputSnapshotSha256"]):
            raise ValueError("unobserved-frequent-input-change")
        self.metadata = {"mode": audit_mode(), "phase": name, "runKey": run_key(),
            "nonce": metadata["nonce"], "baselineLedgerSha256": baseline_sha,
            "inputSnapshotSha256": digest(data), "inputIdentities": keys,
            "startedAt": utc_now(), "storage": "runner-temporary-only"}
        self.ledger = PassiveLedger(self.baseline["observedAt"])
        self.ledger.add(snapshot["articles"], "baseline")
        self.completed = False

    def complete(self, return_code):
        try:
            if return_code != 0 or self.ledger.failed:
                raise ValueError("phase-not-successful")
            snapshot, data, keys = read_snapshot(self.snapshot_path)
            self.metadata.update(completedAt=utc_now(), outputSnapshotSha256=digest(data),
                                 outputIdentities=keys, returnCode=0)
            self.ledger.finish(snapshot["articles"], "crawler-snapshot-written",
                              output_path=self.target, passive_audit=self.metadata)
            self.completed = True
        except Exception as error:
            invalidate("phase-recording-unavailable", reason=error_code(error))


class DisabledPhase:
    def complete(self, _return_code):
        pass


@contextmanager
def observe_phase(name, snapshot_path, *, enabled=True):
    if (not enabled or name not in PHASES or os.environ.get(PHASE_ENV) != name
            or not os.environ.get(DIRECTORY_ENV)):
        yield DisabledPhase()
        return
    observer, token = None, None
    try:
        if ledger_api.ACTIVE.get() is not None or ledger_api.RAW_ACTIVE.get() is not None:
            raise ValueError("incompatible-observation-context")
        observer = Phase(name, snapshot_path)
        token = ledger_api.PASSIVE_ACTIVE.set(observer.ledger)
    except Exception as error:
        invalidate("phase-start-unavailable", reason=error_code(error))
    try:
        yield observer or DisabledPhase()
    finally:
        if token is not None:
            ledger_api.PASSIVE_ACTIVE.reset(token)
        if observer is not None and not observer.completed:
            invalidate("phase-not-completed")


def validate_phase(phase, name, baseline, baseline_sha):
    meta, initial = phase.get("passiveAudit", {}), baseline["passiveAudit"]
    if (phase.get("schemaVersion") != 2 or phase.get("snapshotStatus") != "crawler-snapshot-written"
            or name not in audit_phases()
            or meta.get("mode") != audit_mode() or meta.get("phase") != name
            or meta.get("runKey") != run_key() or meta.get("nonce") != initial["nonce"]
            or meta.get("baselineLedgerSha256") != baseline_sha or meta.get("returnCode") != 0
            or phase.get("observedAt") != baseline.get("observedAt")
            or not isinstance(meta.get("outputIdentities"), list)
            or (audit_scope() == FREQUENT_SCOPE
                and meta.get("inputSnapshotSha256") != initial.get("inputSnapshotSha256"))):
        raise ValueError("invalid-phase-receipt")


def _phase_target(key, mappings):
    target, visited = key, set()
    while target in mappings:
        if target in visited:
            raise ValueError("cyclic-observed-representative")
        visited.add(target)
        target = mappings[target]
    return target


def combine(snapshot):
    # Use the same exact-identity validator as committed and frequent ledgers.
    # No additional origin/status is admitted, and no final row is backfilled.
    from .finalize_candidate_ledger import _validate_and_reconcile, _ledger_key
    baseline, baseline_sha = load_baseline()
    result = copy.deepcopy(baseline)
    result.update(snapshotStatus="crawler-snapshot-written", rawCandidates=[], adapterDecisions=[], stages=[])
    candidates = result["candidates"]
    introduced_in = [0] * len(candidates)
    if any(row.get("origin") != "baseline" for row in candidates):
        raise ValueError("invalid-initial-baseline-origin")
    phase_mappings, phase_receipts = [], []
    expected_input = baseline["passiveAudit"]["inputIdentities"]
    for phase_index, name in enumerate(audit_phases()):
        phase = read_document(directory() / f"{name}.json")
        validate_phase(phase, name, baseline, baseline_sha)
        meta = phase["passiveAudit"]
        if meta.get("inputIdentities") != expected_input:
            raise ValueError("unobserved-between-phase-identity-change")
        expected_input = meta["outputIdentities"]
        allowed, mappings = set(), {}
        for row in phase["candidates"]:
            key = _ledger_key(row)
            if row.get("origin") not in {"baseline", "crawl-accepted"}:
                raise ValueError("unsupported-phase-origin")
            allowed.add(key)
            representative = row.get("representative")
            if representative:
                target = _ledger_key(representative)
                if key in mappings and mappings[key] != target:
                    raise ValueError("conflicting-observed-representative")
                mappings[key] = target
                allowed.add(target)
            if row["origin"] == "crawl-accepted":
                candidates.append(copy.deepcopy(row))
                introduced_in.append(phase_index)
        # A producer's own conflicting or cyclic evidence is invalid. A later
        # producer may legitimately restore an identity that an earlier one
        # replaced; it is a separate transition, not a global static cycle.
        for key in mappings:
            _phase_target(key, mappings)
        phase_mappings.append(mappings)
        if not {tuple(key) for key in meta["outputIdentities"]} <= allowed:
            raise ValueError("unaccounted-phase-output")
        result["rawCandidates"].extend(phase["rawCandidates"])
        result["adapterDecisions"].extend(phase.get("adapterDecisions", []))
        result["stages"].extend(phase.get("stages", []))
        phase_receipts.append({k: meta[k] for k in
            ("phase", "inputSnapshotSha256", "outputSnapshotSha256", "completedAt")})
    if audit_scope() == FREQUENT_SCOPE:
        final_keys = {ledger_api.identity(row) for row in snapshot["articles"]}
        if not final_keys <= {tuple(key) for key in expected_input}:
            raise ValueError("unobserved-frequent-final-identity")
    for ordinal, (row, first_phase) in enumerate(zip(candidates, introduced_in), 1):
        row["candidate"] = ordinal
        key = _ledger_key(row)
        target = key
        for mappings in phase_mappings[first_phase:]:
            target = _phase_target(target, mappings)
        if target != key:
            row["representative"] = dict(zip(("articleId", "sourceId", "urlSha256"), target))
        else:
            row.pop("representative", None)
    result["passiveAudit"] = {"mode": audit_mode(), "phase": "combined", "runKey": run_key(),
        "nonce": baseline["passiveAudit"]["nonce"], "baselineLedgerSha256": baseline_sha,
        "producerPhases": phase_receipts, "storage": "runner-temporary-only",
        "rawScope": "observed-under-unchanged-production-parser-limits"}
    # Phase-two baseline rows were used only to verify real merge mappings.
    # They are never reclassified as original baseline or incoming candidates.
    bound, _ = _validate_and_reconcile(result, snapshot)
    return bound


def refresh_summary(snapshot_path=ARTICLES, output_path=PUBLIC_SUMMARY):
    from . import prelisting_collection_report as reporting
    snapshot, data, _ = read_snapshot(snapshot_path)
    config_bytes = (ROOT / "config/user_tracking.json").read_bytes()
    registry_bytes = (ROOT / "config/company_registry.json").read_bytes()
    config, registry = json.loads(config_bytes), json.loads(registry_bytes)
    provenance = {"config_sha256": digest(config_bytes), "registry_sha256": digest(registry_bytes)}
    # The full-refresh writer calls build_report directly, unlike the
    # frequent-refresh CLI. Both must project the identical reviewed
    # snapshot-local source receipts independently of private ledger status.
    direct_specs = reporting.read_direct_source_specs(ROOT)
    reason, combined = None, None
    try:
        combined = combine(snapshot)
        combined_bytes = (json.dumps(combined, ensure_ascii=False, indent=2) + "\n").encode()
        report = reporting.build_report(config, registry, data, raw_ledger=combined,
                                        direct_source_specs=direct_specs,
                                        ledger_sha256=digest(combined_bytes), **provenance)
        ledger_api.write_private_ledger(directory() / "combined.json", combined)
    except Exception as error:
        reason = ("frequent-candidate-audit-unavailable"
                  if os.environ.get(SCOPE_ENV) == FREQUENT_SCOPE else "full-candidate-audit-unavailable")
        report = reporting.build_report(config, registry, data,
                                        direct_source_specs=direct_specs, **provenance)
        diagnostic(reason, reason=error_code(error))
    public = reporting.public_summary(report)
    public["evidence"]["privateLedgerStorage"] = "runner-temporary-only"
    if reason:
        public["evidence"]["currentRunUnavailableReason"] = reason
    if (Path(output_path).is_symlink()
            or Path(output_path).resolve() != ROOT / "public/data/prelisting_collection_summary.json"):
        raise ValueError("unsupported-public-output")
    Path(output_path).write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return public


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "summary"))
    parser.add_argument("--require-current", action="store_true",
                        help="CI-only gate: fail when final current-run evidence is unavailable")
    args = parser.parse_args(argv)
    if args.require_current and args.action != "summary":
        parser.error("--require-current requires summary")
    if args.action == "init":
        try:
            initialize()
        except Exception as error:
            invalidate("initial-baseline-unavailable", reason=error_code(error))
    else:
        summary = refresh_summary()
        bound = bool(summary.get("summary", {}).get("currentRunLedgerBound"))
        print(json.dumps({diagnostic_key(): "available" if bound else "unavailable",
            "companyCount": summary.get("summary", {}).get("companyCount"),
            "snapshotArticleCount": summary.get("summary", {}).get("snapshotArticleCount"),
            "privateLedgerStorage": "runner-temporary-only"}))
        if args.require_current and not bound:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
