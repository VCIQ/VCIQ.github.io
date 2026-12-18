"""Runner-private proof of prior deployment, never a restoration decision."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess

from .prelisting_company_scope import ROOT, companies_for
from .prelisting_index_governance import governance_sha256_from_reader
from .verify_article_publication import VerificationError, _json, _provenance, _snapshot
from .verify_prelisting_company_display import (
    ARTICLES, INDEX, PROVENANCE, _index_expectations, fetch_site_bytes,
)

ARTICLES_PATH = "public/data/articles.json"
INDEX_PATH = "public/data/prelisting_independent_index.json"


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          check=True, timeout=10).stdout


def _read(ref, path):
    return _git("show", f"{ref}:{path}")


def _blob(ref, path):
    return _git("rev-parse", "--verify", f"{ref}:{path}").decode("ascii").strip()


def _ancestor(commit):
    return subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"],
                          cwd=ROOT, capture_output=True, timeout=10).returncode == 0


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def prior_publication_matches_baseline(proof, baseline, baseline_ref, *, read=_read, blob=_blob):
    """Recheck prior proof against an immutable pre-write Git commit.

    A rebase may preserve articles.json while changing the independent index.
    Never treat the rebased local HEAD (which includes this run's staged index)
    as evidence of the prior publication. Missing or changed inputs hold history.
    """
    if (not isinstance(proof, dict)
            or not isinstance(baseline_ref, str)
            or not re.fullmatch(r"[0-9a-f]{40}", baseline_ref)
            or proof.get("baselineBlob") != baseline):
        return False
    try:
        return (blob(baseline_ref, ARTICLES_PATH) == baseline
                and blob(baseline_ref, INDEX_PATH) == proof["indexBlob"]
                and _sha(read(baseline_ref, ARTICLES_PATH)) == proof["snapshotSha256"]
                and _sha(read(baseline_ref, INDEX_PATH)) == proof["indexSha256"])
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def capture_prior_publication(baseline, *, fetch=fetch_site_bytes,
                              read=_read, blob=_blob, ancestor=_ancestor):
    """Require stable public bytes and the exact tracked pre-crawl baseline.

    No tracked index means no network requests. Missing evidence never
    authorizes carryover. Current withdrawal and publication checks are
    independently required, and this receipt does not publish any row.
    """
    if not isinstance(baseline, str) or not re.fullmatch(r"[0-9a-f]{40}", baseline):
        raise VerificationError("invalid-prior-baseline")
    try:
        index_blob = blob("HEAD", INDEX_PATH)
    except subprocess.CalledProcessError:
        return None
    if (not re.fullmatch(r"[0-9a-f]{40}", index_blob)
            or blob("HEAD", ARTICLES_PATH) != baseline):
        raise VerificationError("prior-baseline-changed")
    expected_index = read("HEAD", INDEX_PATH)
    expected_articles = read("HEAD", ARTICLES_PATH)
    before = fetch(PROVENANCE)
    provenance = _json(before)
    commit = provenance.get("sourceSha")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise VerificationError("invalid-prior-deployment-commit")
    deployment = _provenance(provenance, commit)
    if not ancestor(commit):
        raise VerificationError("prior-deployment-not-in-local-main-history")
    if (blob(commit, ARTICLES_PATH) != baseline or blob(commit, INDEX_PATH) != index_blob
            or read(commit, ARTICLES_PATH) != expected_articles
            or read(commit, INDEX_PATH) != expected_index):
        raise VerificationError("prior-deployment-does-not-match-baseline")
    snapshot = _json(expected_articles)
    if snapshot.get("qualityGate", {}).get("passed") is not True:
        raise VerificationError("prior-snapshot-quality-failed")
    _snapshot(snapshot, snapshot.get("articleCount"))
    policy = governance_sha256_from_reader(lambda path: read(commit, path))
    companies = companies_for(json.loads(read(commit, "config/user_tracking.json")),
                              json.loads(read(commit, "config/company_registry.json")))
    _index_expectations(expected_index, snapshot, _sha(expected_articles), policy, companies)
    if (fetch(ARTICLES) != expected_articles or fetch(INDEX) != expected_index
            or fetch(ARTICLES) != expected_articles or fetch(INDEX) != expected_index
            or fetch(PROVENANCE) != before):
        raise VerificationError("prior-public-deployment-changed-or-mismatched")
    if blob("HEAD", ARTICLES_PATH) != baseline or blob("HEAD", INDEX_PATH) != index_blob:
        raise VerificationError("prior-baseline-changed")
    return {"sourceSha": commit, "runId": deployment["runId"],
            "baselineBlob": baseline, "indexBlob": index_blob,
            "snapshotSha256": _sha(expected_articles), "indexSha256": _sha(expected_index),
            "governanceSha256": policy, "rows": _json(expected_index)["rows"]}
