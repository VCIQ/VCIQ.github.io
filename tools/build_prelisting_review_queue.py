#!/usr/bin/env python3
"""Consolidate preserved article observations into a reproducible review queue.

One article fetched in two runs remains two observations. This script never
adjudicates an event, resolves a publisher URL, or rewrites a source snapshot.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit


ARTICLE_FIXTURES = (
    "tests/fixtures/prelisting_all_fetched_article_review_20261128.json",
    "tests/fixtures/prelisting_all_fetched_article_review_20261128_run46155215392.json",
    "tests/fixtures/prelisting_all_fetched_article_review_20261128_run46162149052.json",
    "tests/fixtures/prelisting_all_fetched_article_review_20261130_run46333409304.json",
    "tests/fixtures/prelisting_all_fetched_article_review_20261130_run46341819255.json",
    "tests/fixtures/prelisting_all_fetched_article_review_20261130_run46343361628.json",
    "tests/fixtures/prelisting_all_fetched_article_review_20261130_run46389135919.json",
)
CROSS_MEDIA_FIXTURE = "tests/fixtures/prelisting_cross_media_event_review_20261128.json"
QUEUE_PATH = "tests/fixtures/prelisting_manual_adjudication_queue_20261128.json"
ARTICLE_TASK_TYPE = "article_relevance_and_investor_extraction_review"
CROSS_MEDIA_TASK_TYPE = "cross_media_event_identity_review"
# Preserve the IDs already used by reviewers and give restored observations
# their own run namespace. Full run IDs remain in every source reference.
TASK_PREFIXES = {
    46153116206: "run461531",
    46155215392: "run461552",
    46162149052: "run461621",
    46333409304: "run463334",
    46341819255: "run463418",
    46343361628: "run463433",
    46389135919: "run463891",
}


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _required_text(record: dict, key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing nonempty {key} in source record")
    return value


def _source_ref(source: dict, path: str, snapshot: dict, index: int, record_id) -> dict:
    return {
        "runId": source["runId"],
        "artifactId": source["artifactId"],
        "sourceHead": source.get("sourceHead"),
        # Older fixtures called the Actions checkout SHA extractorHead.
        "checkoutSha": source.get("checkoutSha", source.get("extractorHead")),
        "fixturePath": path,
        "recordIndex": index,
        "recordId": record_id,
        "snapshotGeneratedAt": snapshot["generatedAt"],
    }


def _investor_groups(record: dict) -> list[dict]:
    if "groups" in record or "proposedInvestorGroups" in record:
        groups = deepcopy(record.get("groups", record.get("proposedInvestorGroups")))
        for group in groups:
            _required_text(group, "role")
            _required_text(group, "evidence")
            if not isinstance(group.get("names"), list) or not group["names"]:
                raise ValueError("Investor group must contain disclosed names")
            for name in group["names"]:
                if not isinstance(name, str) or not name.strip():
                    raise ValueError("Investor group contains an empty name")
        return groups

    groups = []
    for mention in record["proposedInvestorMentions"]:
        name = _required_text(mention, "name")
        role = _required_text(mention, "role")
        evidence = _required_text(mention, "evidenceText")
        # Only adjacent equal evidence is grouped, preserving the original
        # order, duplicate mentions, exact names, and role labels.
        if groups and (groups[-1]["role"], groups[-1]["evidence"]) == (role, evidence):
            groups[-1]["names"].append(name)
        else:
            groups.append({"role": role, "evidence": evidence, "names": [name]})
    return groups


def _pending_adjudication(*fields: str) -> dict:
    return {
        "reviewer": None,
        "reviewedAt": None,
        "decision": "pending",
        **{field: None for field in fields},
        "reason": None,
    }


def _require_pending(record: dict) -> None:
    if record.get("goldEligible", False) or record.get("reviewDecision", "pending") != "pending":
        raise ValueError("Reviewed source records must be versioned, not regenerated as pending")
    if any(record.get(key) is not None for key in ("reviewer", "reviewedAt", "reviewNotes")):
        raise ValueError("Source contains review work that cannot be replaced by this generator")


def ensure_queue_has_no_review_work(queue: dict) -> None:
    """Refuse to overwrite human decisions or notes in an existing queue."""
    for collection in ("tasks", "articleReviewWorkItems"):
        for task in queue.get(collection, []):
            _require_pending(task)
            adjudication = task.get("adjudication", {})
            if adjudication.get("decision", "pending") != "pending" or any(
                value is not None for key, value in adjudication.items() if key != "decision"
            ):
                raise ValueError(f"Refusing to overwrite review work on {task.get('taskId')}")


def build_queue(repo_root: Path) -> dict:
    snapshots = [(path, _read_json(repo_root / path)) for path in ARTICLE_FIXTURES]
    cross = _read_json(repo_root / CROSS_MEDIA_FIXTURE)
    p0_companies = {group["company"] for group in cross["groups"]}
    articles = []
    sources = {}

    for path, snapshot in snapshots:
        source = snapshot["source"]
        source_key = (source["runId"], source["artifactId"])
        sources[source_key] = source
        prefix = TASK_PREFIXES.get(source["runId"], f"run{source['runId']}")
        for index, record in enumerate(snapshot["records"]):
            _require_pending(record)
            source_url = _required_text(record, "sourceUrl")
            parsed_url = urlsplit(source_url)
            if parsed_url.scheme not in {"http", "https"} or not parsed_url.hostname:
                raise ValueError("Source record must retain a publisher HTTP(S) URL")
            method_key = "bodyExtractionMethod" if "bodyExtractionMethod" in record else "bodyMethod"
            method = _required_text(record, method_key)
            groups = _investor_groups(record)
            task = {
                "taskId": f"{prefix}-article-{index + 1:02d}",
                "taskType": ARTICLE_TASK_TYPE,
                "priority": "P0" if record["company"] in p0_companies else "P1",
                "company": _required_text(record, "company"),
                "title": _required_text(record, "title"),
                "publisher": record.get("publisher") or parsed_url.hostname,
                "publisherBasis": "source_record" if record.get("publisher") else "source_url_hostname",
                "publishedAt": record.get("publishedAt"),
                "sourceUrl": source_url,
                "source": _source_ref(source, path, snapshot, index, record.get("taskId", record.get("id"))),
                "bodyExtractionMethod": method,
                "bodyFetchStatus": record.get("bodyFetchStatus", "fetched"),
                "bodyFetchStatusBasis": "source_record" if "bodyFetchStatus" in record else "all_fetched_snapshot_membership",
                "qualityFlags": deepcopy(record.get("qualityFlags", [])),
                "proposedInvestorGroups": groups,
                "eventDate": record.get("eventDate"),
                "annotationStatus": "pending_human_confirmation",
                "goldEligible": False,
                "adjudication": _pending_adjudication(
                    "articleRelevance", "companyRole", "correctedInvestorMentions",
                    "investorDisclosureStatus", "eventDate", "sourceIndependence",
                ),
            }
            # Additional raw fields may be supplied by later snapshot repairs;
            # preserve them without replacing historical display titles or URLs.
            for key in (
                "rawTitle", "resolvedPublisherUrl", "publisherCanonicalUrl",
                "artifactLocation", "reviewQuestions",
            ):
                if key in record:
                    task[key] = deepcopy(record[key])
            articles.append(task)

    # Preserve one observation per run above, but expose one human reading task
    # for each exact (company, publisher URL) pair. Do not canonicalize or strip
    # query parameters: suspicious URL variants must remain distinct evidence.
    observations_by_article = {}
    for article in articles:
        key = (article["company"], article["sourceUrl"])
        observations_by_article.setdefault(key, []).append(article)

    article_review_work_items = []
    observation_to_work_item = {}
    for (company, source_url), observations in sorted(observations_by_article.items()):
        identity = hashlib.sha256(f"{company}\0{source_url}".encode("utf-8")).hexdigest()[:16]
        work_item_id = f"article-review-{identity}"
        observation_ids = [item["taskId"] for item in observations]
        for observation_id in observation_ids:
            observation_to_work_item[observation_id] = work_item_id
        article_review_work_items.append({
            "taskId": work_item_id,
            "taskType": "unique_article_source_review",
            "priority": "P0" if any(item["priority"] == "P0" for item in observations) else "P1",
            "company": company,
            "sourceUrl": source_url,
            "sourceObservationTaskIds": observation_ids,
            "observations": [
                {
                    "taskId": item["taskId"],
                    "source": deepcopy(item["source"]),
                    "title": item["title"],
                    "publisher": item["publisher"],
                    "publishedAt": item["publishedAt"],
                    "bodyExtractionMethod": item["bodyExtractionMethod"],
                    "bodyFetchStatus": item["bodyFetchStatus"],
                    "qualityFlags": deepcopy(item["qualityFlags"]),
                    "proposedInvestorGroups": deepcopy(item["proposedInvestorGroups"]),
                }
                for item in observations
            ],
            "annotationStatus": "pending_human_confirmation",
            "goldEligible": False,
            "adjudication": _pending_adjudication(
                "articleRelevance", "companyRole", "correctedInvestorMentions",
                "investorDisclosureStatus", "eventDate", "sourceIndependence",
            ),
        })

    for article in articles:
        article["reviewWorkItemId"] = observation_to_work_item[article["taskId"]]

    cross_source_key = (cross["sourceRunId"], cross["sourceArtifactId"])
    if cross_source_key not in sources:
        raise ValueError("Cross-media source run is not represented by an article snapshot")
    cross_source = sources[cross_source_key]
    cross_tasks = []
    for index, group in enumerate(cross["groups"]):
        source_observations = []
        for publisher in group["sources"]:
            matches = [
                task["taskId"] for task in articles
                if task["company"] == group["company"]
                and task["sourceUrl"] == publisher["url"]
                and (task["source"]["runId"], task["source"]["artifactId"]) == cross_source_key
            ]
            if len(matches) != 1:
                raise ValueError(f"Cross-media source does not identify one observation: {group['id']}")
            source_observations.append(matches[0])
        cross_tasks.append({
            "taskId": group["id"],
            "taskType": CROSS_MEDIA_TASK_TYPE,
            "priority": "P0",
            "company": group["company"],
            "source": _source_ref(cross_source, CROSS_MEDIA_FIXTURE, cross, index, group["id"]),
            "sourceObservationTaskIds": source_observations,
            "sourceReviewWorkItemIds": [observation_to_work_item[item] for item in source_observations],
            "proposedRound": group["eventRound"],
            "proposedAmountText": group["amountText"],
            "sources": deepcopy(group["sources"]),
            "matchSignals": deepcopy(group["matchSignals"]),
            "unresolved": deepcopy(group["unresolved"]),
            "eventDate": None,
            "annotationStatus": "pending_human_event_identity_review",
            "goldEligible": False,
            "adjudication": _pending_adjudication("sameEvent", "sourceIndependence", "canonicalEventId"),
        })

    tasks = cross_tasks + articles
    if len({task["taskId"] for task in tasks}) != len(tasks):
        raise ValueError("Duplicate task IDs in source snapshots")
    return {
        "schemaVersion": 5,
        "dataset": "prelisting-manual-adjudication-queue",
        "generatedAt": max(snapshot["generatedAt"][:10] for _, snapshot in snapshots),
        "status": "pending_human_review",
        "sourceArtifacts": [
            {"runId": run_id, "artifactId": artifact_id}
            for run_id, artifact_id in sorted(sources)
        ],
        "policy": (
            "One article observation per source run; preserve all pending observations from all versioned source snapshots, "
            "including zero-extraction pages from every recorded run. A separate human work-item view groups only exact company + "
            "publisher-URL matches; it does not normalize URLs or erase run-level evidence. Counts are "
            "observations, unique source-review work items, and event-review work items, not financing events. "
            "Proposals are copied from versioned source fixtures, not human annotations. Do not merge runs, "
            "normalize source URLs, or promote to Gold without explicit human adjudication."
        ),
        "summary": {
            "articleReviewTasks": len(articles),
            "articleObservationCount": len(articles),
            "uniqueArticleReviewWorkItems": len(article_review_work_items),
            "duplicateObservationGroups": sum(len(item["sourceObservationTaskIds"]) > 1 for item in article_review_work_items),
            "humanReviewWorkItems": len(article_review_work_items) + len(cross_tasks),
            "humanReviewP0WorkItems": sum(item["priority"] == "P0" for item in article_review_work_items) + len(cross_tasks),
            "uniqueArticleP0WorkItems": sum(item["priority"] == "P0" for item in article_review_work_items),
            "articleObservationsByRun": {
                str(run_id): sum(task["source"]["runId"] == run_id for task in articles)
                for run_id in sorted({source["runId"] for source in sources.values()})
            },
            "crossMediaReviewTasks": len(cross_tasks),
            "totalTasks": len(tasks),
            "p0Tasks": sum(task["priority"] == "P0" for task in tasks),
            "zeroMentionArticleTasks": sum(not task["proposedInvestorGroups"] for task in articles),
            "proposedInvestorMentions": sum(
                len(group["names"]) for task in articles for group in task["proposedInvestorGroups"]
            ),
            "approvedTasks": 0,
            "goldEligibleTasks": 0,
        },
        "tasks": tasks,
        "articleReviewWorkItems": article_review_work_items,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, help="Default: versioned review queue fixture")
    parser.add_argument("--check", action="store_true", help="Check the committed queue without writing")
    args = parser.parse_args()
    output = args.output or args.repo_root / QUEUE_PATH
    if output.exists():
        ensure_queue_has_no_review_work(_read_json(output))
    queue = build_queue(args.repo_root)
    rendered = json.dumps(queue, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not output.exists() or output.read_text(encoding="utf-8") != rendered:
            parser.exit(1, "Review queue is stale; run tools/build_prelisting_review_queue.py\n")
    else:
        output.write_text(rendered, encoding="utf-8")
    print(json.dumps(queue["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
