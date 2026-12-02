"""Review-only financing relation matrix over the frozen research catalog.

No automatic event identity, source independence, investor union or amount
aggregation is inferred. Pair IDs identify review work only, not transactions.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_index(rows, key):
    result = {}
    for row in rows:
        value = row.get(key)
        require(isinstance(value, str) and value and value not in result,
                f"missing or repeated {key}: {value}")
        result[value] = row
    return result


def single_round(value):
    """Normalize only explicit single round labels, preserving all pluses."""
    if not isinstance(value, str):
        return None
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).upper())
    if s == "PRE-B(战略融资)":
        s = "PRE-B"
    s = s.replace("轮", "")
    if re.fullmatch(r"(?:[A-F][0-9]*|PRE-[AB]|PRE-IPO|天使|种子)\+*", s):
        return s
    return None


def amount_scope_class(value):
    s = str(value or "")
    if any(x in s for x in ("series", "cumulative", "multiple_rounds")):
        return "aggregate_or_series"
    if "single_investor" in s:
        return "single_investor"
    if "proposed" in s:
        return "proposed_amount"
    if s == "not_applicable":
        return "not_applicable"
    if s in {"single_round", "single_reported_financing",
             "single_round_with_later_background_mention",
             "single_transaction_cash_subscription_total"}:
        return "reported_single_transaction_scope"
    return "other_or_unknown"


def stable_id(kind, *items):
    encoded = json.dumps([kind, *items], ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    return "review-" + hashlib.sha256(encoded).hexdigest()[:24]


def source_companies(source):
    v = source.get("company")
    return v if isinstance(v, list) else [v]


def scope_records(overlay, source_by_task):
    scopes = []
    candidates = [(x, True) for x in overlay["records"]
                  if x.get("taskType") == "cross_media_event_identity_review"]
    candidates += [(x, False) for x in overlay["supplementalOwnerRelationNotes"]]
    for record, frozen in candidates:
        tasks = record["sourceReviewWorkItemIds"]
        require(len(tasks) >= 2 and len(tasks) == len(set(tasks)),
                "invalid owner relation scope")
        require(all(t in source_by_task for t in tasks), "unknown owner source task")
        company = record["company"]
        require(all(company in source_companies(source_by_task[t]) for t in tasks),
                "owner relation company mismatch")
        require(record.get("canonicalEventId") is None, "unexpected canonical event")
        decision = record.get("sameEventDecision") if frozen else record["decision"]
        if frozen:
            require(len(tasks) == 2 and decision == "same_event" and
                    record.get("scopeStatus") == "owner_comment_same_event_accepted" and
                    record.get("fullyAdjudicated") is False and record.get("goldEligible") is False,
                    "invalid frozen pair approval")
        ids = sorted(source_by_task[t]["sourceId"] for t in tasks)
        owner = record["ownerReview"]
        scopes.append({
            "scopeId": record["taskId"] if frozen else stable_id("owner-scope", company, *ids),
            "company": company, "sourceIds": ids, "sourceReviewWorkItemIds": sorted(tasks),
            "frozenPairApproval": frozen, "recordedDecision": decision,
            "scopeText": record["scope"], "ownerCommentUrl": owner["commentUrl"],
            "ownerCommentId": owner["commentId"], "canonicalEventId": None,
            "fullyAdjudicated": False, "goldEligible": False,
        })
    unique_index(scopes, "scopeId")
    return sorted(scopes, key=lambda x: x["scopeId"])


def within_topic(topic, left, right, scopes):
    ids = sorted((left["sourceId"], right["sourceId"]))
    exact = [s for s in scopes if s["sourceIds"] == ids]
    groups = [s for s in scopes if len(s["sourceIds"]) > 2 and set(ids) < set(s["sourceIds"])]
    approved = [s for s in exact if s["frozenPairApproval"]]
    require(len(approved) <= 1, "ambiguous frozen pair approvals")
    same_url = bool(left.get("url") and left.get("url") == right.get("url"))
    if approved:
        status = "owner_scoped_same_event_pair"
    elif exact:
        status = "owner_supplemental_relation_only"
    elif groups:
        status = "owner_group_scope_not_pair_approval"
    elif same_url:
        status = "same_exact_url_not_independent"
    else:
        status = "same_research_topic_requires_review"
    return {
        "reviewId": stable_id("source-pair", topic["researchTopicId"], *ids),
        "company": topic["company"], "researchTopicId": topic["researchTopicId"],
        "sourceIds": ids, "reviewStatus": status,
        "exactUrlEqual": same_url,
        "ownerExactScopeIds": [s["scopeId"] for s in exact],
        "ownerContainingGroupIds": [s["scopeId"] for s in groups],
        "sourceIndependence": "same_exact_resource" if same_url else "not_adjudicated",
        "canonicalEventId": None, "goldEligible": False,
    }


def between_topics(a, b, scopes):
    require(a["company"] == b["company"], "cross-company topic comparison")
    ids = sorted((a["researchTopicId"], b["researchTopicId"]))
    shared = sorted(set(a["sourceIds"]) & set(b["sourceIds"]))
    ra, rb = single_round(a.get("roundAsReported")), single_round(b.get("roundAsReported"))
    ca, cb = amount_scope_class(a.get("amountScope")), amount_scope_class(b.get("amountScope"))
    applicable = []
    for s in scopes:
        if len(s["sourceIds"]) != 2 or s["company"] != a["company"]:
            continue
        x, y = s["sourceIds"]
        if ((x in a["sourceIds"] and y in b["sourceIds"]) or
                (y in a["sourceIds"] and x in b["sourceIds"])):
            applicable.append(s["scopeId"])
    reasons = []
    if ra and rb and ra != rb:
        reasons.append("distinct_reported_round_labels_keep_separate")
    if "aggregate_or_series" in {ca, cb}:
        reasons.append("aggregate_or_series_not_additive")
    if ca != cb:
        reasons.append("different_amount_scopes")
    if "not_applicable" in {ca, cb}:
        reasons.append("non_financing_or_non_applicable_scope")
    if shared:
        reasons.append("shared_source_does_not_establish_event_identity")
    if not reasons:
        reasons.append("event_identity_unresolved")
    return {
        "reviewId": stable_id("topic-pair", a["company"], *ids),
        "company": a["company"], "researchTopicIds": ids,
        "topics": [{"researchTopicId": t["researchTopicId"], "label": t["label"],
                    "roundAsReported": t.get("roundAsReported"),
                    "singleRoundLabel": single_round(t.get("roundAsReported")),
                    "amountAsReported": t.get("amountAsReported"),
                    "amountScope": t.get("amountScope"),
                    "disclosedDates": t.get("disclosedDates", []),
                    "exactClosingDate": t.get("exactClosingDate")}
                   for t in (a, b)],
        "sharedSourceIds": shared, "relatedOwnerPairScopeIds": sorted(applicable),
        "reviewReasons": reasons, "reviewStatus": "keep_separate_pending_review",
        "amountAdditionPermitted": False, "canonicalEventId": None, "goldEligible": False,
    }


def build_relation_review(catalog, overlay):
    require(catalog.get("researchOnly") is True and catalog.get("notForAutomatedIngestion") is True,
            "catalog is not research-only")
    require(overlay["summary"].get("goldPromotions") == 0 and
            overlay["summary"].get("canonicalEventIdsAssigned") == 0,
            "overlay has unexpected promotions")
    sources = unique_index(catalog["sources"], "sourceId")
    task_sources = unique_index([s for s in sources.values() if s.get("taskId")], "taskId")
    companies = unique_index(catalog["companies"], "company")
    scopes = scope_records(overlay, task_sources)
    topics = []
    source_pairs = []
    topic_pairs = []
    for name, company in sorted(companies.items()):
        own = []
        for raw in company["researchTopics"]:
            require(raw.get("canonicalEventId") is None, "unexpected topic event ID")
            t = {**raw, "company": name}
            ids = t["sourceIds"]
            require(len(ids) == len(set(ids)) and all(
                i in sources and name in source_companies(sources[i]) for i in ids),
                "invalid topic source links")
            own.append(t)
        own.sort(key=lambda x: x["researchTopicId"])
        topics.extend(own)
        for t in own:
            for l, r in itertools.combinations(sorted(t["sourceIds"]), 2):
                source_pairs.append(within_topic(t, sources[l], sources[r], scopes))
        for a, b in itertools.combinations(own, 2):
            topic_pairs.append(between_topics(a, b, scopes))
    unique_index(topics, "researchTopicId")
    unique_index(source_pairs + topic_pairs, "reviewId")
    summary = {
        "companies": len(companies), "researchTopicsNotTransactions": len(topics),
        "sourceCatalogRecords": len(sources), "sourcePairReviewRows": len(source_pairs),
        "crossTopicReviewRows": len(topic_pairs),
        "ownerExactFrozenPairApprovals": sum(s["frozenPairApproval"] for s in scopes),
        "ownerSupplementalRelationScopes": sum(not s["frozenPairApproval"] for s in scopes),
        "sourcePairStatuses": dict(sorted(Counter(p["reviewStatus"] for p in source_pairs).items())),
        "crossTopicReasons": dict(sorted(Counter(r for p in topic_pairs for r in p["reviewReasons"]).items())),
        "actualTransactionCount": None, "actualFinancingAmount": None,
        "productionWrites": 0, "newFrozenTasks": 0, "goldPromotions": 0,
        "canonicalEventIdsAssigned": 0, "approvedAliasesAdded": 0,
    }
    return {
        "schemaVersion": 1, "reviewOnly": True, "notForAutomatedIngestion": True,
        "summary": summary, "ownerRelationScopes": scopes,
        "sourcePairReviews": source_pairs, "crossTopicReviews": topic_pairs,
        "limits": ["Existing topic membership is research context, not a transaction identity.",
                   "Owner approvals apply only to their original exact scope; no transitive expansion.",
                   "Group notes are not expanded into pair approvals.",
                   "Publication dates are not closing dates; amounts are never added."],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, required=True)
    p.add_argument("--overlay", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(build_relation_review(
        json.loads(args.catalog.read_text(encoding="utf-8")),
        json.loads(args.overlay.read_text(encoding="utf-8"))),
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
