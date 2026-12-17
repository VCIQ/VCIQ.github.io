"""Review-only comparison of two real historic snapshots and one governed run.

No source is fetched a second time. No old record is staged or restored.
A fresh match proves current re-observation, not a universal withdrawal clearance.
The earlier Pages deployment was 49491060059; this script is not a deployment receipt.
"""
from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime
import json
import os
from pathlib import Path
import subprocess

from tools import crawl_articles, prelisting_terminal_shadow as shadow
from tools import prelisting_direct_sources, tracking_quality
from tools.prelisting_company_scope import classified_company, configured_companies
from tools.prelisting_index_governance import governance_sha256
from tools.snapshot_retention import canonical_article_url

HISTORIC = "6adefe0b6e6208fcaf8ec0d20e55e3dd460195d4"
REFERENCE = "6baa974cd8cd8b2dd6db473620176446225df30e"


def identity(row):
    return (row.get("id"), row.get("sourceId"), canonical_article_url(row),
            row.get("publishedAt"))


def snapshot_at(ref):
    raw = subprocess.check_output(["git", "show", ref + ":public/data/articles.json"])
    obj = json.loads(raw)
    if (obj.get("qualityGate", {}).get("passed") is not True
            or obj.get("articleCount") != len(obj["articles"])):
        raise ValueError("historical comparison requires quality-passed snapshot")
    return obj


def material(row):
    evidence = row.get("collectionEvidence") or {}
    return row.get("title"), evidence.get("bodySha256")


def fresh_direct(row, observed, now):
    if not shadow._observed_at(row, observed):
        return False
    if not prelisting_direct_sources.verified_company_attribution(row):
        return False
    try:
        actual = datetime.fromisoformat(row["collectionEvidence"]["observedAt"].replace("Z", "+00:00"))
        return actual.tzinfo is not None and observed <= actual <= now
    except (KeyError, TypeError, ValueError):
        return False


def main():
    if (os.environ.get("GITHUB_EVENT_NAME") != "pull_request"
            or os.environ.get("GITHUB_HEAD_REF") != "feat/prelisting-independent-retention-20261217"):
        raise ValueError("review requires independent PR checkout")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    if event.get("number") != 908 or event["pull_request"]["head"]["repo"]["full_name"] != os.environ["GITHUB_REPOSITORY"]:
        raise ValueError("review is restricted to same-repository PR 908")

    old, reference = snapshot_at(HISTORIC), snapshot_at(REFERENCE)
    companies = configured_companies()
    reference_day = datetime.fromisoformat(reference["generatedAt"].replace("Z", "+00:00")).date()
    ids = {r["id"] for r in reference["articles"]}
    urls = {canonical_article_url(r) for r in reference["articles"]}
    candidates = [
        r for r in old["articles"]
        if classified_company(r, companies)
        and 0 <= (reference_day - date.fromisoformat(r["publishedAt"])).days <= 45
        and r["id"] not in ids and canonical_article_url(r) not in urls
    ]

    final_raw = crawl_articles.OUTPUT_PATH.read_bytes()
    final = json.loads(final_raw)
    directory = shadow.private_directory()
    envelope = json.loads((directory / "handoff.json").read_text(encoding="utf-8"))
    index_raw = (directory / "index-fullhistory.json").read_bytes()
    receipt = shadow.index_receipt(index_raw, final_raw, governance_sha256())
    index = json.loads(index_raw)
    observed = datetime.fromisoformat(envelope["capture"]["observedAt"].replace("Z", "+00:00"))
    now = datetime.now(UTC)
    blocked = {s["id"] for s in final.get("sourceStatus", [])
               if s.get("status") == "disabled" or s.get("publicationWithheld") is True}
    blocked |= shadow.source_health_runtime.load_publication_quarantine()
    current = {identity(x["article"]): x for x in index["rows"]}
    counts = Counter()
    decisions = []
    for old_row in candidates:
        entry = current.get(identity(old_row))
        source_id = old_row.get("sourceId", "")
        if not 0 <= (now.date() - date.fromisoformat(old_row["publishedAt"])).days <= 45:
            decision = "expired"
        elif source_id in blocked:
            decision = "source_withheld"
        elif not source_id.startswith(prelisting_direct_sources.PREFIX):
            decision = "other_source_held"
        elif entry and fresh_direct(entry["article"], observed, now):
            if material(old_row) == material(entry["article"]) and material(old_row)[1]:
                decision = "fresh_unchanged_" + entry["origin"]
            else:
                decision = "changed_material_held"
        elif entry:
            decision = "not_fresh_held"
        elif any(tracking_quality._same_event(old_row, r) for r in final["articles"]):
            decision = "possible_current_event_duplicate_held"
        else:
            decision = "not_reobserved_held"
        counts[decision] += 1
        decisions.append({"id": old_row["id"], "company": old_row["company"], "decision": decision})
    if crawl_articles.OUTPUT_PATH.read_bytes() != final_raw or (directory / "index-fullhistory.json").read_bytes() != index_raw:
        raise ValueError("review modified governed snapshot or private index")
    print(json.dumps({"reviewOnly": True, "restoredCount": 0,
                      "historicCommit": HISTORIC, "referenceCommit": REFERENCE,
                      "historicalCandidateCount": len(candidates),
                      "decisions": dict(counts), "rows": decisions,
                      "currentIndexReceipt": receipt}, ensure_ascii=False))


if __name__ == "__main__":
    main()
