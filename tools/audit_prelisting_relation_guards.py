#!/usr/bin/env python3
"""Reusable, conservative review guards for the pre-listing evidence catalog.

Three distinct objects: source-resource identity, a research topic, and a
proposed relation. No inferred event identity or transitive owner approval.
Dates and amount semantics are preserved, not adjudicated or aggregated.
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

from . import prelisting_relation_review as previous

FLAGS = {"reviewOnly": True, "notForAutomatedIngestion": True}
ZERO = {"productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0,
        "newFrozenTasks": 0, "automaticEventMerges": 0, "newOwnerApprovals": 0}
PATHS = {
    "catalog": "docs/prelisting-company-event-review-20261130.json",
    "overlay": "docs/prelisting-owner-review-overlay-20261130.json",
    "cards": "docs/prelisting-company-evidence-cards-20261130.json",
    "relations": "docs/prelisting-relation-review-20261202.json",
    "bridge": "docs/prelisting-direct-event-bridge-review-20261202.json",
}
require = previous.require
unique = previous.unique_index
round_label = previous.single_round

# A readable document is not necessarily an original article, or independent
# evidence. Unknown statuses fail closed. Frozen exactness is a separate gate.
READABLE = {
    "live_body_available", "indexed_body_and_raw_html_available", "pdf_body_available",
    "supplemental_body_recorded_in_followup", "direct_body_available", "readable_text",
    "direct_readable_text", "readable_html_filing_mirror_and_pdf_extracted_text",
    "official_pdf_readable_text_available", "official_announcement_mirror_readable_text",
    "live_parsed_pdf_text", "official_pdf_readable_text_and_local_render_reviewed",
    "official_pdf_full_text_checked", "filing_pdf_mirror_full_text_checked",
    "issuer_original_pdf_full_text_checked", "readable_pdf_text", "direct_body_read",
    "direct_html_document_mirror_read", "readable_text_with_stale_crawl_warning",
}
DERIVED = re.compile(r"republication|reprint|mirror|same_text|syndicated|alternative_host|database_derived|aggregat|rewritten|based_on_financing_database|tianyancha", re.I)
CURRENT_AMOUNT_SCOPES = {"single_round", "reported_financing", "single_reported_financing"}


def access_class(source):
    raw = source.get("accessEvidence")
    if source.get("sourceKind") == "frozen_source_task":
        if (source.get("exactOriginalBodyAvailable") is True and
                source.get("actuallyInspectedBodyUrl") == source.get("url") and
                raw in ("baseline_exact", "live_exact", "ci_exact")):
            return "retained_exact_original_body"
        if raw == "canonical_related":
            return "related_body_not_exact_original"
        return "original_body_unverified"
    if isinstance(raw, dict):
        if raw.get("directBodyAvailable") is True:
            return "retained_readable_document"
        return "lead_or_inaccessible"
    if raw in READABLE:
        return "retained_readable_document"
    if isinstance(raw, str) and ("indexed" in raw or "search" in raw or "rewritten" in raw):
        return "lead_or_index_only"
    return "unverified_or_unclassified_access"


def source_profile(source):
    return {
        "sourceId": source["sourceId"], "companies": previous.source_companies(source),
        "accessClass": access_class(source), "sourceKind": source.get("sourceKind"),
        "derivedSourceHint": bool(DERIVED.search(str(source.get("sourceKind") or ""))),
        "sourceIndependence": "not_adjudicated", "evidenceRef": source.get("recordRef"),
    }


def amount_scope_flags(value):
    scope = str(value or "")
    flags = []
    if any(x in scope for x in ("series", "cumulative", "multiple_rounds")):
        flags.append("aggregate_or_series")
    if "single_investor" in scope:
        flags.append("single_investor_not_round_total")
    if "proposed" in scope:
        flags.append("proposed_amount_not_payment_evidence")
    if scope == "not_applicable":
        flags.append("nonfinancing")
    if scope in ("not_disclosed", "round_amount_not_disclosed", ""):
        flags.append("amount_unknown")
    if "claim" in scope or "lead" in scope or "not_confirmed" in scope:
        flags.append("unverified_claim")
    return flags


def topic_profile(topic, company):
    kind = str(topic.get("topicKind") or "")
    flags = amount_scope_flags(topic.get("amountScope"))
    if kind.startswith("non_financing") or kind in {
            "outbound_investment_not_own_financing", "indirect_holding_disclosure",
            "managed_fund_investment", "investment_cooperation"}:
        flags.append("not_established_as_own_financing")
    if kind == "single_investor_investment" or "pending_conditions" in kind:
        flags.append("transaction_or_payment_scope_limited")
    if "historical" in kind or topic.get("windowStatus") == "outside_window":
        flags.append("historical_or_outside_window")
    if kind == "reported_financing_with_background":
        flags.append("later_background_not_new_round")
    state = str(topic.get("evidenceState") or "")
    if kind in {"research_lead_or_report", "unverified_financing_report",
                "supplemental_unverified_financing_report"} or "primary_not_found" in state:
        flags.append("primary_or_round_evidence_unresolved")
    if topic.get("roundLabelUnresolved") is True:
        flags.append("round_label_conflict")
    if topic.get("roundLabelFromAggregatorOnly"):
        flags.append("round_label_lead_only")
    if topic.get("overlapStatus") or topic.get("doNotAggregateAcrossRelatedTopics") is True:
        flags.append("overlap_unresolved")
    if "ambiguous" in str(topic.get("windowStatus") or ""):
        flags.append("timing_ambiguous")
    # Explicit subscriber-level progress cannot certify all-round payment.
    if any(k in topic for k in ("investorProgress", "subscriberLegalName",
                                "paymentEvidenceScope", "allSubscribersPaymentConfirmedByDate",
                                "sungrowPaymentConfirmedByDate", "allRoundPaidAmountCNY")):
        flags.append("payment_evidence_scope_limited")
    return {
        "company": company, "researchTopicId": topic["researchTopicId"], "label": topic["label"],
        "roundAsReported": topic.get("roundAsReported"), "singleRoundLabel": round_label(topic.get("roundAsReported")),
        "amountAsReported": topic.get("amountAsReported"), "amountScope": topic.get("amountScope"),
        "topicKind": topic.get("topicKind"), "disclosedDates": topic.get("disclosedDates", []),
        "exactClosingDate": topic.get("exactClosingDate"), "stageAsReported": topic.get("stageAsReported"),
        "paymentEvidenceScope": topic.get("paymentEvidenceScope"),
        "sourceIds": sorted(topic["sourceIds"]), "guardFlags": sorted(set(flags)),
        "amountAdditionPermitted": False, "canonicalEventId": None, "goldEligible": False,
    }


def normalized_amount_text(text):
    """Comparison of explicit report wording, not an exact numeric amount.

    Preserve currency, qualifiers, and units; don't convert 'near' or
    'several' into a number, or infer equivalent currencies or amount scopes.
    """
    if not isinstance(text, str):
        return None
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))
    text = re.sub(r"^(?:本轮|本次)", "", text)
    return text or None


def current_amount_claims(card):
    facts = card.get("bodySupportedFieldCandidates") or {}
    return {normalized_amount_text(a.get("text")) for a in facts.get("amountClaims", [])
            if a.get("scope") in CURRENT_AMOUNT_SCOPES and normalized_amount_text(a.get("text"))}


def explicit_current_fields(source, card):
    if not card or access_class(source) != "retained_exact_original_body":
        return None
    if (card.get("sourceUrl") != source.get("url") or card.get("taskId") != source.get("taskId")
            or card.get("exactOriginalUrlBodyEvidenceAvailable") is not True
            or card.get("classificationResearchSuggestion", {}).get("category") != "当轮融资"):
        return None
    fields = card.get("bodySupportedFieldCandidates") or {}
    labels = round_label(fields.get("roundText"))
    amounts = current_amount_claims(card)
    # We do not infer transaction date from publication date. This is a
    # two-field reported-match signal only, not sufficient to merge.
    if not labels or len(amounts) != 1:
        return None
    return labels, next(iter(amounts))


def resource_relation(a, b):
    # No query removal, URL decoding, domain equivalence or guessed redirects.
    if a.get("url") and a["url"] == b.get("url"):
        return "same_exact_url"
    for x, y in ((a, b), (b, a)):
        if (x.get("accessEvidence") == "canonical_related"
                and x.get("actuallyInspectedBodyUrl") == y.get("url")
                and access_class(y) == "retained_exact_original_body"):
            return "retained_related_body_points_to_other_exact_resource"
    if any(DERIVED.search(str(x.get("sourceKind") or "")) for x in (a, b)):
        return "derived_source_hint_requires_origin_review"
    return "origin_unresolved"


def guard_source_pair(pair, topic, sources, cards, scopes):
    a, b = [sources[i] for i in pair["sourceIds"]]
    require(all(pair["company"] in previous.source_companies(s) for s in (a,b)), "pair company mismatch")
    origins = resource_relation(a,b)
    access = [access_class(s) for s in (a,b)]
    exact = [scopes[i] for i in pair["ownerExactScopeIds"]]
    group = [scopes[i] for i in pair["ownerContainingGroupIds"]]
    require(all(s["company"] == pair["company"] and s["sourceIds"] == pair["sourceIds"] for s in exact),
            "owner exact scope mismatch")
    require(all(s["company"] == pair["company"] and set(pair["sourceIds"]) < set(s["sourceIds"]) for s in group),
            "owner containing scope mismatch")
    fields = [explicit_current_fields(s, cards.get(s.get("taskId"))) for s in (a,b)]
    same_fields = bool(fields[0] and fields[1] and fields[0] == fields[1])
    flags = list(topic["guardFlags"])
    if not all(x in {"retained_exact_original_body", "retained_readable_document"} for x in access):
        flags.append("not_two_directly_readable_sources")
    if origins != "origin_unresolved":
        flags.append(origins)
    if group:
        flags.append("owner_group_not_pair_approval")
    decisions = {s["recordedDecision"] for s in exact}
    frozen = any(s["frozenPairApproval"] for s in exact)
    require(not frozen or decisions == {"same_event"}, "conflicting frozen approval")
    if frozen:
        disposition = "preserve_exact_owner_approved_pair"
    elif "historical_background_of_october_round_not_new_financing" in decisions:
        disposition = "historical_background_only"
    elif origins in {"same_exact_url", "retained_related_body_points_to_other_exact_resource"} or \
            "same_publisher_resource_associated_evidence" in decisions:
        disposition = "same_resource_or_related_body_not_independent"
    elif "separate_rounds_for_review" in decisions:
        disposition = "keep_separate_owner_scope"
    elif "same_financing_candidate_for_review" in decisions:
        disposition = "preserve_owner_candidate_only"
    elif "round_label_conflict" in flags or "timing_ambiguous" in flags or "overlap_unresolved" in flags:
        disposition = "resolve_round_date_or_overlap_before_relation"
    elif "not_two_directly_readable_sources" in flags:
        disposition = "resolve_source_access_before_relation"
    elif any(x in flags for x in ("aggregate_or_series", "single_investor_not_round_total",
                                 "proposed_amount_not_payment_evidence", "nonfinancing", "not_established_as_own_financing",
                                 "transaction_or_payment_scope_limited", "payment_evidence_scope_limited",
                                 "historical_or_outside_window", "later_background_not_new_round",
                                 "primary_or_round_evidence_unresolved", "unverified_claim")):
        disposition = "resolve_amount_role_or_stage_scope"
    elif same_fields:
        disposition = "reported_round_and_amount_match_candidate_only"
    else:
        disposition = "source_level_event_evidence_required"
    return {
        "reviewId": pair["reviewId"], "company": pair["company"], "researchTopicId": pair["researchTopicId"],
        "sourceIds": pair["sourceIds"], "priorReviewStatus": pair["reviewStatus"],
        "disposition": disposition, "sourceAccessClasses": access, "sourceOriginRelation": origins,
        "reportedFieldMatch": same_fields,
        "matchedRoundLabel": fields[0][0] if same_fields else None,
        "matchedAmountWording": fields[0][1] if same_fields else None,
        "guardFlags": sorted(set(flags)), "ownerExactScopeIds": pair["ownerExactScopeIds"],
        "ownerContainingGroupIds": pair["ownerContainingGroupIds"],
        "preservedExactOwnerApproval": frozen, "newPairOwnerApproval": False,
        "sourceIndependence": "not_independent_same_resource" if origins in {
            "same_exact_url", "retained_related_body_points_to_other_exact_resource"} else "not_adjudicated",
        "amountAdditionPermitted": False, "canonicalEventId": None, "goldEligible": False,
    }


def guard_topic_pair(pair, topics):
    a,b = [topics[i] for i in pair["researchTopicIds"]]
    require(a["company"] == b["company"] == pair["company"], "topic company mismatch")
    flags = sorted(set(a["guardFlags"]) | set(b["guardFlags"]))
    different = bool(a["singleRoundLabel"] and b["singleRoundLabel"]
                     and a["singleRoundLabel"] != b["singleRoundLabel"])
    reasons = list(pair["reviewReasons"])
    if different:
        reasons.append("distinct_round_labels_no_merge")
    if a["amountScope"] != b["amountScope"]:
        reasons.append("amount_scope_mismatch")
    if set(a["sourceIds"]) & set(b["sourceIds"]):
        reasons.append("shared_document_not_transaction_identity")
    # Different rounds are not proof of distinct completed transactions:
    # a label conflict, aggregate and proposal can coexist.
    disposition = ("resolve_label_or_overlap_keep_separate" if any(f in flags for f in
                    ("round_label_conflict","overlap_unresolved","timing_ambiguous"))
                   else "distinct_round_labels_keep_separate" if different
                   else "scope_or_stage_keep_separate" if flags or a["amountScope"] != b["amountScope"]
                   else "event_identity_unresolved_keep_separate")
    return {
        "reviewId": pair["reviewId"], "company": pair["company"], "researchTopicIds": pair["researchTopicIds"],
        "disposition": disposition, "guardFlags": flags, "reasons": sorted(set(reasons)),
        "sharedSourceIds": pair["sharedSourceIds"], "relatedOwnerPairScopeIds": pair["relatedOwnerPairScopeIds"],
        "amountAdditionPermitted": False, "canonicalEventId": None, "goldEligible": False,
    }


def build(catalog, overlay, cards, relations, bridge):
    # Rebuild from source inputs to ensure the old matrix hasn't been silently
    # modified. Preserve all previous relation IDs and exact scopes.
    rebuilt = previous.build_relation_review(catalog, overlay)
    require(set(relations) - set(rebuilt) <= {"inputRefs"}
            and all(relations.get(k) == v for k,v in rebuilt.items()),
            "prior relation matrix differs from source inputs")
    require(all(bridge.get(k) is v for k,v in FLAGS.items()) and
            all(bridge.get(k) == 0 for k in ZERO), "bridge boundary mismatch")
    sources = unique(catalog["sources"], "sourceId")
    card_map = unique(cards["cards"], "taskId")
    scope_map = unique(relations["ownerRelationScopes"], "scopeId")
    topics = unique([topic_profile(t,c["company"]) for c in catalog["companies"]
                     for t in c["researchTopics"]], "researchTopicId")
    source_rows = [guard_source_pair(p,topics[p["researchTopicId"]],sources,card_map,scope_map)
                   for p in relations["sourcePairReviews"]]
    topic_rows = [guard_topic_pair(p,topics) for p in relations["crossTopicReviews"]]

    # Keep each company's task separate even for the exact same URL.
    urls = {}
    for s in sources.values():
        require(isinstance(s.get("url"),str) and bool(s["url"]), "missing source URL")
        urls.setdefault(s["url"],[]).append(s)
    shared_rows = []
    for members in urls.values():
        for a,b in itertools.combinations(sorted(members,key=lambda s:s["sourceId"]),2):
            ca,cb = set(previous.source_companies(a)),set(previous.source_companies(b))
            if ca != cb:
                ids = [a["sourceId"],b["sourceId"]]
                shared_rows.append({"reviewId":previous.stable_id("shared-url-distinct-company-tasks",*ids),
                    "sourceIds":ids,"companiesBySource":[sorted(ca),sorted(cb)],
                    "disposition":"same_exact_resource_distinct_company_tasks",
                    "sourceIndependence":"not_independent_same_resource",
                    "amountAdditionPermitted":False,"canonicalEventId":None,"goldEligible":False})

    direct = unique(bridge["directArticles"], "sourceId")
    bridge_rows = []
    for p in bridge["pairReviews"]:
        a,b = direct[p["directSourceId"]],sources[p["existingSourceId"]]
        require(p["company"] == a["company"] and p["company"] in previous.source_companies(b)
                and p["directUrl"] == a["url"] and p["existingUrl"] == b["url"]
                and p.get("newPairOwnerApproval") is False and p.get("canonicalEventId") is None
                and p.get("amountAdditionPermitted") is False and p.get("goldEligible") is False,
                "direct bridge pair invalid")
        if p.get("existingOwnerScopeRef"):
            s=scope_map[p["existingOwnerScopeRef"]]
            require(s["company"] == p["company"],"direct bridge scope company mismatch")
        require(a.get("canonicalEventId") is None and a.get("goldEligible") is False,
                "direct bridge article promoted")
        bridge_rows.append({"reviewId":p["reviewId"],"company":p["company"],
            "sourceIds":[p["directSourceId"],p["existingSourceId"]],
            "disposition":p["eventRelationProposal"],"sourceOriginRelation":p["sourceOriginRelation"],
            "sourceIndependence":p["sourceIndependence"],"priorOwnerScopeRef":p.get("existingOwnerScopeRef"),
            "newPairOwnerApproval":False,"amountAdditionPermitted":False,"canonicalEventId":None,"goldEligible":False})
    unique(source_rows+topic_rows+shared_rows+bridge_rows,"reviewId")
    inventory = sorted([source_profile(s) for s in sources.values()],key=lambda s:s["sourceId"])
    # A separate inventory of the direct receipts: no change to the source catalog.
    inventory += [{"sourceId":s["sourceId"],"companies":[s["company"]],
        "accessClass":"retained_reverified_direct_body","sourceKind":s["claimsAsReported"]["publisherRole"],
        "derivedSourceHint":s["claimsAsReported"]["publisherRole"]=="issuer_hosted_media_reprint",
        "sourceIndependence":"not_adjudicated",
        "evidenceRef":PATHS["bridge"]+"#/directArticles/"+str(i)}
        for i,s in enumerate(bridge["directArticles"])]
    unique(inventory,"sourceId")
    return {
        "schemaVersion":1,**FLAGS,**ZERO,
        "summary":{"companies":len(catalog["companies"]),"researchTopicsNotTransactions":len(topics),
            "existingCatalogSources":len(sources),"directBridgeReceipts":len(direct),"sourceInventoryRows":len(inventory),
            "sourcePairRows":len(source_rows),"crossTopicRows":len(topic_rows),"directBridgeRows":len(bridge_rows),
            "crossCompanySharedResourceRows":len(shared_rows),
            "relationRows":len(source_rows)+len(topic_rows)+len(bridge_rows)+len(shared_rows),
            "preservedExactOwnerPairApprovals":sum(p["preservedExactOwnerApproval"] for p in source_rows),
            "sourceAccessCounts":dict(sorted(Counter(s["accessClass"] for s in inventory).items())),
            "sourcePairDispositions":dict(sorted(Counter(p["disposition"] for p in source_rows).items())),
            "topicPairDispositions":dict(sorted(Counter(p["disposition"] for p in topic_rows).items())),
            "topicGuardCounts":dict(sorted(Counter(f for t in topics.values() for f in t["guardFlags"]).items())),
            "actualTransactionCount":None,"actualFinancingAmount":None},
        "topicProfiles":sorted(topics.values(),key=lambda t:t["researchTopicId"]),
        "sourceInventory":inventory,"sourcePairReviews":source_rows,"crossTopicReviews":topic_rows,
        "directBridgeReviews":bridge_rows,"sharedResourceReviews":shared_rows,
        "limits":["No transaction classifier from headlines; source-level current-round/amount matches are review signals only.",
                  "Previously retained documents are not a fresh crawl or independent source confirmation.",
                  "No transitive owner approval, canonical event identity, participant union or amount addition.",
                  "Disclosed dates remain as recorded; no inferred closing or payment date.",
                  "This rule layer is tested on the existing research catalog; not production ingestion."],
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    a=p.parse_args()
    data={k:json.loads((a.root/v).read_text(encoding="utf-8")) for k,v in PATHS.items()}
    print(json.dumps(build(**data),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
