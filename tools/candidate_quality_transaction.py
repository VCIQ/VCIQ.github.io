"""Checkpoint and reconcile a staged candidate batch before the Git writer commits.

Only the locked checkout's existing onboarding paths are eligible. The caller
must keep the existing writer lock, currentness checks, rebuild and final
validation; this script never commits, pushes, dispatches or bypasses a gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

from .isolate_company_profile_quality import (
    isolate_first_profile_quality, require, slug_rows, validate_staged_onboarding,
)

PATHS = {
    "candidates": "config/company_candidate_review_queue.json",
    "decisions": "config/company_candidate_decisions.json",
    "registry": "config/company_registry.json",
    "sources": "config/official_company_sources.json",
    "report": "config/company_candidate_onboarding_state.json",
    "snapshot": "public/data/venture_profiles.json",
}
STAGED_ALLOWED = {PATHS[k] for k in ("decisions", "registry", "sources", "report", "snapshot")}


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load(raw: bytes) -> dict:
    value = json.loads(raw)
    require(isinstance(value, dict), "expected JSON object")
    return value


def read(root: Path, key: str) -> bytes:
    path = root / PATHS[key]
    require(path.is_file() and not path.is_symlink(), f"invalid onboarding path: {key}")
    return path.read_bytes()


def validate_checkout(root: Path, base_sha: str, allowed: set[str]) -> None:
    require(git(root, "rev-parse", "HEAD").decode().strip() == base_sha,
            "locked checkout base changed")
    require(not git(root, "diff", "--cached", "--name-only", "-z"),
            "unexpected staged changes before final Git transaction")
    changed = {p.decode("utf-8") for p in git(root, "diff", "--name-only", "-z").split(b"\0") if p}
    require(changed <= allowed, f"unexpected tracked changes: {sorted(changed - allowed)}")


def checkpoint(root: Path, base_sha: str, path: Path) -> None:
    validate_checkout(root, base_sha, {PATHS["decisions"]})
    payload = {"baseSha": base_sha, "preparedDecisions": load(read(root, "decisions")),
               "candidateDigest": digest(read(root, "candidates")),
               "baseDigests": {}}
    for key in ("registry", "sources", "snapshot", "candidates", "report"):
        raw = read(root, key)
        require(raw == git(root, "show", f"{base_sha}:{PATHS[key]}"),
                f"preparation modified locked baseline: {key}")
        payload["baseDigests"][key] = digest(raw)
    # A checkpoint is single-use input from this job, not a mutable repository file.
    require(not path.resolve().is_relative_to(root.resolve()), "checkpoint must be outside checkout")
    with path.open("x", encoding="utf-8") as out:
        json.dump(payload, out, ensure_ascii=False)


def atomic_bytes(path: Path, payload: bytes) -> None:
    # Atomic replacement of each file. The repository-wide transaction is the
    # existing final Git commit, which must never run on failure here.
    temporary = None
    try:
        with NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as out:
            temporary = Path(out.name)
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(temporary, path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def reconcile(root: Path, base_sha: str, path: Path) -> dict:
    validate_checkout(root, base_sha, STAGED_ALLOWED)
    require(not path.resolve().is_relative_to(root.resolve()), "checkpoint must be outside checkout")
    saved = load(path.read_bytes())
    require(saved["baseSha"] == base_sha, "checkpoint belongs to another base")
    require(digest(read(root, "candidates")) == saved["candidateDigest"],
            "candidate queue changed after preparation")
    base = {}
    for key in ("registry", "sources", "snapshot", "candidates", "report"):
        raw = git(root, "show", f"{base_sha}:{PATHS[key]}")
        require(digest(raw) == saved["baseDigests"][key], f"checkpoint baseline mismatch: {key}")
        base[key] = load(raw)
    current = {key: load(read(root, key)) for key in PATHS}
    report = current["report"]
    require(report.get("failedCount") == 0, "original onboarding failed")
    # No profile candidates: retain the original merge/private-metadata path.
    if report.get("publishedCount") == 0:
        require(report.get("publishedSlugs") == [], "zero publication count mismatch")
        require(set(slug_rows(current["registry"])) == set(slug_rows(base["registry"])) ==
                set(slug_rows(current["sources"])), "zero-publication registry coverage mismatch")
        validate_staged_onboarding(
            current["candidates"], saved["preparedDecisions"], base["registry"], base["sources"],
            current["decisions"], current["registry"], current["sources"], report,
        )
        require(current["snapshot"] == base["snapshot"],
                "zero-publication snapshot changed without a profile crawl")
        return report
    result = isolate_first_profile_quality(
        candidates=current["candidates"], prepared_decisions=saved["preparedDecisions"],
        base_registry=base["registry"], base_sources=base["sources"], base_snapshot=base["snapshot"],
        staged_decisions=current["decisions"], staged_registry=current["registry"],
        staged_sources=current["sources"], staged_report=report, staged_snapshot=current["snapshot"],
    )
    holds = result["report"]["profileQualityHolds"]
    if not holds:
        return report
    # Keep existing report metadata not produced by the replay (e.g. seededShopify).
    final_report = {**report, **result["report"]}
    registry = {**result["registry"], "generatedAt": current["registry"].get("generatedAt", "")}
    # If all new slugs were held and no existing row changed, preserve baseline
    # public timestamps and bytes, rather than manufacture a public update.
    if registry["companies"] == base["registry"]["companies"]:
        registry = base["registry"]
    snapshot = result["snapshot"]
    if all(snapshot.get(k) == base["snapshot"].get(k) for k in ("companies", "institutions", "sourceStatus", "qualityGate")):
        snapshot = base["snapshot"]
    payloads = {"decisions": result["decisions"], "registry": registry,
                "sources": result["officialSources"], "snapshot": snapshot, "report": final_report}
    for key, value in payloads.items():
        if value == current[key]:
            continue
        if key in base and value == base[key]:
            # Preserve exact committed bytes when a component is fully rolled back.
            raw = git(root, "show", f"{base_sha}:{PATHS[key]}")
        else:
            raw = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        atomic_bytes(root / PATHS[key], raw)
    validate_checkout(root, base_sha, STAGED_ALLOWED)
    return final_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["checkpoint", "reconcile"])
    parser.add_argument("--base", required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd()
    if args.action == "checkpoint":
        checkpoint(root, args.base, args.checkpoint)
    else:
        print(json.dumps(reconcile(root, args.base, args.checkpoint), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
