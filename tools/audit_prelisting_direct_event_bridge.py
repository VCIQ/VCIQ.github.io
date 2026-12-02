#!/usr/bin/env python3
"""Targeted research-only bridge from direct capital-news receipts to frozen reviews.

This is a four-company reviewed rule set, not a general event classifier.
A candidate relation never assigns an event ID, expands a prior owner approval,
or treats publication time as closing time. Keep URL origin and event identity separate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

FLAGS = {"reviewOnly": True, "notForAutomatedIngestion": True}
ZERO = {"productionWrites": 0, "canonicalEventIdsAssigned": 0, "goldPromotions": 0,
        "newFrozenTasks": 0, "automaticEventMerges": 0, "newOwnerApprovals": 0}
PATHS = {
    "ledger": "docs/prelisting-direct-fifteen-shadow-20261202.json",
    "catalog": "docs/prelisting-company-event-review-20261130.json",
    "cards": "docs/prelisting-company-evidence-cards-20261130.json",
    "relations": "docs/prelisting-relation-review-20261202.json",
    "supplemental": "docs/prelisting-source-research-secondpass-20261130.json",
    "historical": "docs/prelisting-uncovered-company-research-20261130.json",
    "live": "docs/prelisting-direct-event-bridge-live-20261202.json",
}
EXPECTED = {
    "杉数科技": ("https://www.cardopt.com/news/detail?id=545", "financing_report",
               ("数亿元人民币D轮融资", "国家绿色发展基金", "上海集成电路产业投资基金", "普陀资本", "以下为钛媒体原文")),
    "脑虎科技": ("https://www.neuroxess.com/news/naohukejiwancheng7yiyuanblunrongziguotoujulishenchuangtouyuqinzhizibenlingtou/", "financing_report",
               ("2026年10月28日", "7亿元人民币B轮融资", "国投聚力、深创投、勤智资本联合领投", "盛大、中平资本等机构持续支持")),
    "原力无限": ("https://infiforce.cn/news-detail?id=2119626622465462273", "financing_report",
               ("浙江省创业投资集团有限公司", "近亿元投资", "此前完成近10亿元A轮及A+轮融资")),
    "微纳核芯": ("https://www.nanocorechip.com/index/news/detail/index?id=66", "capital_progress",
               ("2026年11月10日", "杭州微纳核芯电子科技有限公司", "杭州微纳核芯电子科技股份有限公司", "股份制改造正式收官")),
}
# These IDs are the existing source catalog, not newly adjudicated transactions.
RULES = (
    ("杉数科技", "fixed-25", "same_reported_financing_candidate", "different_url_origin_unresolved"),
    ("杉数科技", "fixed-27", "same_reported_financing_candidate", "different_url_origin_unresolved"),
    ("杉数科技", "fixed-26", "held_original_body_unavailable", "origin_unresolved"),
    ("杉数科技", "remaining-five-shanshu-cenr", "same_reported_financing_candidate", "existing_source_attributed_beijing_business_today"),
    ("杉数科技", "remaining-five-shanshu-tmt", "same_reported_financing_candidate", "verified_reprint_containment"),
    ("脑虎科技", "fixed-37", "same_reported_financing_candidate", "different_url_origin_unresolved"),
    ("脑虎科技", "fixed-38", "historical_financing_background", "different_url_origin_unresolved"),
    ("原力无限", "fixed-13", "keep_separate_reported_financing", "different_url_origin_unresolved"),
    ("原力无限", "fixed-14", "keep_separate_reported_financing", "different_url_origin_unresolved"),
    ("微纳核芯", "ncc_b3_b4", "separate_nonfinancing_capital_progress", "same_issuer_different_disclosure"),
    ("微纳核芯", "ncc_c1", "separate_nonfinancing_capital_progress", "same_issuer_different_disclosure"),
    ("微纳核芯", "ncc_c2", "separate_nonfinancing_capital_progress", "same_issuer_different_disclosure"),
)
CLAIMS = {
    "杉数科技": {"roundAsReported": "D轮", "amountAsReported": "数亿元人民币",
               "amountScope": "single_reported_round", "publisherRole": "issuer_hosted_media_reprint",
               "reportedInvestors": ["国家绿色发展基金", "上海集成电路产业投资基金", "普陀资本"],
               "investorRole": "未明确领投或跟投"},
    "脑虎科技": {"roundAsReported": "B轮", "amountAsReported": "7亿元人民币",
               "amountScope": "single_reported_round", "publisherRole": "issuer_announcement",
               "reportedAnnouncementDate": "2026-10-28",
               "reportedCoLeads": ["国投聚力", "深创投", "勤智资本"],
               "supportOnlyNotNewSubscription": ["盛大", "中平资本"]},
    "原力无限": {"roundAsReported": None, "amountAsReported": "近亿元",
               "amountScope": "reported_investment_amount_not_round_total",
               "publisherRole": "issuer_announcement",
               "reportedInvestor": "浙江省创业投资集团有限公司",
               "historicalSeriesAmount": "近10亿元A轮及A+轮合计",
               "exactClosingDate": None},
    "微纳核芯": {"roundAsReported": None, "amountAsReported": None,
               "amountScope": "not_applicable", "publisherRole": "issuer_announcement",
               "reportedRegistrationDate": "2026-11-10",
               "reportedFormerName": "杭州微纳核芯电子科技有限公司",
               "reportedNewName": "杭州微纳核芯电子科技股份有限公司"},
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(rows, field):
    result = {}
    for row in rows:
        require(row[field] not in result, "duplicate " + field)
        result[row[field]] = row
    return result


def source_company(source, company):
    value = source.get("company")
    return company in value if isinstance(value, list) else company == value


def read_direct(ledger, live):
    require(all(ledger.get(k) is v and live.get(k) is v for k, v in FLAGS.items()), "research boundary missing")
    require(ledger.get("asOf") == live.get("asOf") == "2026-12-02", "receipt date mismatch")
    state = ledger["state"]
    require(state.get("schemaVersion") == 6, "unexpected fifteen-site ledger")
    sites = state["baseState"]["articleState"]["sites"]
    candidates = [row for site in sites.values() for row in site["entries"].values()]
    candidates += list(state["gongState"]["entries"].values())
    require(len(candidates) == 25, "unexpected frozen candidate count")
    targets = unique([r for r in candidates if r["categoryHint"] in {"financing_report", "capital_progress"}], "company")
    verified = unique(live["receipts"], "company")
    require(set(targets) == set(verified) == set(EXPECTED), "capital article scope changed")
    result = {}
    for c, (url, kind, markers) in EXPECTED.items():
        saved, actual = targets[c], verified[c]
        require(saved["url"] == actual["url"] == url and saved["categoryHint"] == kind, "unexpected direct article")
        require(actual["fetch"]["status"] == "ok" and str(actual["fetch"]["http"]) == "200"
                and actual["status"] == "review_candidate" and actual["bodyMatches"] is True,
                "no verified live article")
        require(all(actual[k] == saved[k] for k in ("title", "publishedAt", "bodyLength", "bodySha256"))
                and actual["expectedBodySha256"] == saved["bodySha256"], "body or metadata differs from baseline")
        require(set(markers) <= set(actual["observedClaimMarkers"]), "required claim marker missing")
        result[c] = {"sourceId": "direct-" + hashlib.sha256(url.encode()).hexdigest()[:16],
                     "company": c, "url": url, "title": saved["title"], "publishedAt": saved["publishedAt"],
                     "categoryHint": kind, "bodySha256": saved["bodySha256"], "bodyLength": saved["bodyLength"],
                     "claimsAsReported": CLAIMS[c], "observedClaimMarkers": list(markers),
                     "actualClosingDate": None, "canonicalEventId": None, "goldEligible": False,
                     "financingFactsAdjudicated": False}
    return result


def validate_reprint(comparison, direct, target):
    rows = unique(comparison["sources"], "url")
    require(set(rows) == {direct["url"], target["url"]}, "unexpected reprint sources")
    require(all(x["fetch"]["status"] == "ok" and str(x["fetch"]["http"]) == "200" for x in rows.values()),
            "publisher or reprint unavailable")
    require(rows[direct["url"]]["bodySha256"] == direct["bodySha256"], "reprint body changed")
    c = comparison["comparison"]
    require(comparison["explicitReprintMarker"] is True and c["publisherContainedInReprint"] is True
            and c["publisherArticleLength"] >= 80
            and c["matchedChars"] == c["longestMatchingBlock"] == c["publisherArticleLength"]
            and c["reprintArticleLength"] >= c["publisherArticleLength"]
            and 0.98 <= c["sequenceRatio"] <= 1, "insufficient same-origin evidence")
    return {k: c[k] for k in ("publisherArticleLength", "reprintArticleLength", "matchedChars",
                             "sequenceRatio", "publisherContainedInReprint")}


def check_card(card, expected_round, amount):
    facts = card["bodySupportedFieldCandidates"]
    require(card["exactOriginalUrlBodyEvidenceAvailable"] is True and facts is not None, "prior original body unavailable")
    require(facts["roundText"] == expected_round and any(amount in x["text"] for x in facts["amountClaims"]),
            "prior reported round/amount mismatch")
    require(facts.get("exactClosingDate") is None, "closing-date evidence changed; review again")


def build(ledger, catalog, cards, relations, live, supplemental, historical):
    direct = read_direct(ledger, live)
    require(catalog.get("researchOnly") is True and catalog.get("notForAutomatedIngestion") is True,
            "catalog research boundary missing")
    sources = unique(catalog["sources"], "sourceId")
    card_by_index = unique(cards["cards"], "queueIndex")
    scopes = unique(relations["ownerRelationScopes"], "scopeId")
    # Existing decisions only apply to their exact old source sets.
    old_scope_ids = {"杉数科技": "review-sugarscience-d-202611",
                     "脑虎科技": "review-4538c1785cc59b1a1ac9ac3e",
                     "原力无限": "review-b2acac4ed26b86181e8e010c"}
    old_sets = {"杉数科技": {"fixed-25", "fixed-27"}, "脑虎科技": {"fixed-37", "fixed-38"},
                "原力无限": {"fixed-13", "fixed-14"}}
    for c, sid in old_scope_ids.items():
        require(scopes[sid]["company"] == c and set(scopes[sid]["sourceIds"]) == old_sets[c],
                "owner scope changed")
    require(scopes[old_scope_ids["杉数科技"]]["recordedDecision"] == "same_event"
            and scopes[old_scope_ids["杉数科技"]]["frozenPairApproval"] is True,
            "frozen owner pair scope changed")
    require(scopes[old_scope_ids["脑虎科技"]]["recordedDecision"] == "historical_background_of_october_round_not_new_financing"
            and scopes[old_scope_ids["原力无限"]]["recordedDecision"] == "same_financing_candidate_for_review",
            "supplemental owner scope changed")
    for i in (25, 27):
        check_card(card_by_index[i], "D轮", "数亿元人民币")
    for i in (37, 38):
        check_card(card_by_index[i], "B轮", "7亿元")
    require(any(x["scope"] == "historical_round_in_background_paragraph"
                for x in card_by_index[38]["bodySupportedFieldCandidates"]["amountClaims"]), "background evidence changed")
    for i in (13, 14):
        check_card(card_by_index[i], "Pre-B", "数千万元")
        require(any("10月" in x and "近亿元" in x for x in card_by_index[i]["gapsAndBoundaries"]),
                "earlier investment distinction missing")
    require(card_by_index[26]["exactOriginalUrlBodyEvidenceAvailable"] is False
            and card_by_index[26]["bodySupportedFieldCandidates"] is None, "unavailable source status changed")
    topics = unique([t for company in catalog["companies"] for t in company["researchTopics"]], "researchTopicId")
    for tid, src, round_name, amount_scope in (
        ("research-ncc-b3-b4", "ncc_b3_b4", "B3、B4", "series_total"),
        ("research-ncc-c1", "ncc_c1", "C1", "single_round"),
        ("research-ncc-c2", "ncc_c2", "C2", "single_round"),
    ):
        t = topics[tid]
        require(t["roundAsReported"] == round_name and t["amountScope"] == amount_scope
                and src in t["sourceIds"], "historical financing topic changed")
    sugar_topic = topics["research-fixed-02-00"]
    require(sugar_topic["roundAsReported"] == "D" and sugar_topic["amountAsReported"] == "数亿元人民币"
            and {"remaining-five-shanshu-cenr", "remaining-five-shanshu-tmt"} <= set(sugar_topic["sourceIds"]),
            "supplemental topic facts changed")
    supplement = unique(supplemental["supplementalSources"], "evidenceId")
    for sid in ("remaining-five-shanshu-cenr", "remaining-five-shanshu-tmt"):
        row = supplement[sid]
        require(row["url"] == sources[sid]["url"] and row["articleBodyDirectlyAccessible"] is True
                and row["amountScope"]["text"] == "数亿元人民币"
                and row["amountScope"]["scope"] == "reported_D_round"
                and row["independentOriginVerified"] is False,
                "supplemental source evidence changed")
    require(supplement["remaining-five-shanshu-cenr"]["bylineSource"] == "北京商报",
            "existing source attribution changed")
    historical_rows = unique(historical["tenCompanyResearch"]["sources"], "sourceId")
    for sid in ("ncc_b3_b4", "ncc_c1", "ncc_c2"):
        row = historical_rows[sid]
        require(row["url"] == sources[sid]["url"] and row["sourceKind"] == "issuer_announcement"
                and row["access"] == "live_body_available", "historical issuer evidence changed")
    reprint = validate_reprint(live["publisherComparison"], direct["杉数科技"], sources["remaining-five-shanshu-tmt"])
    rows = []
    for company, source_id, event_relation, source_relation in RULES:
        old = sources[source_id]
        new = direct[company]
        require(source_company(old, company) and old["url"] != new["url"], "source/company mismatch")
        if source_id.startswith("fixed-"):
            card = card_by_index[int(source_id.split("-")[1])]
            require(card["sourceUrl"] == old["url"] and card["taskId"] == old["taskId"], "frozen source identity changed")
        pair_id = hashlib.sha256((company + "|" + new["url"] + "|" + old["url"]).encode()).hexdigest()[:20]
        basis = {
            "same_reported_financing_candidate": "Same reported company, round and amount; prior source field evidence and current direct claim markers.",
            "held_original_body_unavailable": "Original fixed source lacks readable body; headline alone cannot establish event relation.",
            "historical_financing_background": "Prior source explicitly recalls the October B round in a later technical report, not a November closing.",
            "keep_separate_reported_financing": "Direct article reports Zhejiang investment and earlier A/A+ aggregate; prior November 19 reports specify Pre-B, tens of millions and Hangzhou Capital.",
            "separate_nonfinancing_capital_progress": "Direct article reports registration/shareholding-form change, not a financing amount or round.",
        }[event_relation]
        row = {"reviewId": "direct-bridge-" + pair_id, "company": company,
               "directSourceId": new["sourceId"], "directUrl": new["url"], "existingSourceId": source_id,
               "existingUrl": old["url"], "existingEvidenceRef": old["recordRef"] if "recordRef" in old else old.get("sourceRef"),
               "eventRelationProposal": event_relation, "sourceOriginRelation": source_relation,
               "basis": basis, "existingOwnerScopeRef": old_scope_ids.get(company),
               "newPairOwnerApproval": False, "sourceIndependence": "not_adjudicated",
               "amountAdditionPermitted": False, "canonicalEventId": None, "eventDate": None,
               "goldEligible": False, "fullyAdjudicated": False}
        if source_relation == "verified_reprint_containment":
            row["contentComparison"] = reprint
            row["sourceIndependence"] = "same_content_republication_not_independent"
        rows.append(row)
    require(len({r["reviewId"] for r in rows}) == len(rows), "duplicate review ID")
    counts = {}
    for r in rows:
        key = r["eventRelationProposal"]
        counts[key] = counts.get(key, 0) + 1
    return {"schemaVersion": 1, **FLAGS, **ZERO, "asOf": live["asOf"],
            "scope": "Four direct capital-related articles bridged to existing source catalog; targeted rules only.",
            "directArticles": list(direct.values()), "pairReviews": rows,
            "summary": {"frozenArticleReceipts": 25, "capitalArticlesReverified": 4,
                        "financingArticleReceipts": 3, "capitalProgressReceipts": 1,
                        "pairReviews": len(rows), "eventRelationCounts": counts,
                        "verifiedReprintChains": 1, "actualTransactionCount": None, "actualFinancingAmount": None},
            "limits": ["Do not expand old owner approval scopes to new pairs.",
                       "Pair relations are review proposals, not confirmed transactions or production merges.",
                       "Published dates are not actual closing dates.",
                       "Same-origin evidence only for the measured reprint; other independence remains unknown."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = p.parse_args()
    data = {k: json.loads((args.root / path).read_text(encoding="utf-8")) for k, path in PATHS.items()}
    print(json.dumps(build(**data), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
