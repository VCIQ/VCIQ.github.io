"""Conservative event candidate clustering for pre-listing audit reports.

This module proposes duplicate groups; it never declares a financing event true.
Ambiguous rows remain singleton candidates. Source articles are retained per group.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from typing import Any


def normalize_text(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"[\s\W_]+", "", text, flags=re.UNICODE)


def extract_round(title: str) -> str | None:
    text = str(title or "").upper().replace("＋", "+")
    patterns = [
        (r"PRE[- ]?IPO", "PRE-IPO"),
        (r"PRE[- ]?A", "PRE-A"),
        (r"PRE[- ]?B", "PRE-B"),
        (r"天使\s*(?:轮|融资)?\s*(?:\+|PLUS)", "天使轮+"),
        (r"天使轮|天使融资", "天使轮"),
        (r"种子轮|种子融资", "种子轮"),
        (r"战略融资|战略投资", "战略融资"),
        (r"([A-F](?:\s*\d+)?)\s*(?:轮|ROUND)\s*(?:\+|PLUS)?", None),
        (r"([A-F](?:\s*\d+)?)\s*\+", None),
        (r"(?<![A-Z0-9])([A-F]\s*\d+)(?=\s*(?:融资|$))", None),
    ]
    for pattern, fixed in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            if fixed:
                return fixed
            token = re.sub(r"\s+", "", match.group(1))
            suffix = "+" if "+" in match.group(0) or "PLUS" in match.group(0) else ""
            return f"{token}轮{suffix}"
    return None


def extract_amount(title: str) -> str | None:
    text = str(title or "").replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*(亿元|亿人民币|亿美元|万元|万人民币|万美元)", text)
    if not match:
        return None
    return f"{match.group(1)}{match.group(2)}"


def extract_investors(title: str) -> list[str]:
    """Extract explicitly labelled investor names; never infer from co-mentions."""
    text = str(title or "")
    patterns = [
        r"(?:由|获)([\u4e00-\u9fffA-Za-z0-9·（）()]{2,24}?)(?:领投|联合领投)",
        r"([\u4e00-\u9fffA-Za-z0-9·（）()]{2,24}?)(?:领投|联合领投)",
        r"(?:投资方|投资机构)[:：]?([\u4e00-\u9fffA-Za-z0-9·（）()]{2,24}?)(?:参与|等|和|及|，|,|。|$)",
        r"由([\u4e00-\u9fffA-Za-z0-9·（）()]{2,24}?)(?:投资|战略投资)",
    ]
    found: list[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            name = match.group(1).strip(" ，,。及和")
            if name and name not in found:
                found.append(name)
    return found



def extract_investor_mentions(text: str, *, event_round: str | None = None, reference_date: str | date | None = None) -> list[dict[str, str]]:
    """Extract explicit investor clauses and suppress weaker unrelated list clauses.

    The body may contain market commentary, peer-company deals, and historical
    rounds. Keep evidence clause-level and, within each role, retain the largest
    explicit list (ties keep the earliest clause) rather than unioning every
    investor-like phrase on the page. When the caller supplies a target round,
    exclude explicitly different rounds and their roundless continuation
    sentences until the target round is explicitly named again. This may omit
    an ambiguous return to the current deal; the raw body remains reviewable.
    """
    content = str(text or "")
    generic_names = {
        "九大券商", "券商", "证券公司", "机构", "投资机构", "产业投资方",
        "投资方", "多家机构", "相关机构", "投资者", "金融机构",
        "知名海外基金", "等产业投资方",
    }
    found: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    target_round = extract_round(event_round) if event_round else None
    active_round = target_round
    reference_year = None
    if reference_date:
        try:
            reference_year = reference_date.year if isinstance(reference_date, date) else date.fromisoformat(str(reference_date)[:10]).year
        except (TypeError, ValueError):
            reference_year = None

    def add_names(raw: str, role: str, clause: str) -> None:
        raw = raw.strip(" \t\r\n\"'“”‘’「」『』《》〈〉【】:：，,。;；")
        # Separate old shareholders and financial advisers from the new-round
        # investor list. Their relationship to the deal is different.
        if role == "investor_label":
            raw = re.split(r"[，,]\s*(?:老股东|原有股东)", raw, maxsplit=1)[0]
        if role == "follow" and "老股东" in raw:
            raw = raw.rsplit("老股东", 1)[1]
        if role == "participant" and re.search(r"(?:全资子公司|旗下公司)\s*$", raw):
            # A generic subsidiary description is not a disclosed legal entity.
            return
        raw = re.sub(r"(?:[，,、]\s*)?[^，,、]{2,40}(?:担任|出任)(?:本轮)?(?:独家)?财务顾问.*$", "", raw)
        # Anchor role lists to the explicit financing clause, not a
        # preceding title, company name, amount qualifier, or publication date.
        # A name such as “乾融资本” contains the characters “融资” but is
        # not a financing-clause boundary. Keep that investor and its siblings.
        financing_markers = list(re.finditer(r"融资(?!本)", raw))
        if role in {"lead", "co_lead", "follow", "participant"} and financing_markers:
            after_financing = raw[financing_markers[-1].end():]
            introduced_by = re.match(r"\s*(?:并)?由\s*", after_financing)
            boundary = re.search(r"[，,]", after_financing)
            if role in {"lead", "co_lead"} and introduced_by:
                raw = after_financing[introduced_by.end():]
            elif boundary:
                # The first comma after “融资” closes the deal-description
                # prefix. Subsequent commas delimit the disclosed investor list.
                raw = after_financing[boundary.end():]
            else:
                raw = after_financing
        raw = re.sub(
            r"^(?:(?:以及|并由|由|其中|本轮融资由|本轮由|本轮融资|本轮|本次融资由|本次由|本次|融资由|投资方包括|投资机构包括|投资方为|投资机构为)\s*)+",
            "", raw,
        )
        # “及” is a list conjunction only after a common institution suffix.
        # Never split on “和”: it may be part of a legal institution name.
        parts = re.split(r"[、，,；;]|(?<=[资本基金投资])及", raw)
        for raw_name in parts:
            name = raw_name.strip(" \t\r\n\"'“”‘’「」『』《》〈〉【】:：")
            name = re.sub(r"^(?:以及\s*)+", "", name)
            # Remove open-ended list tails such as “等联合” and
            # “等产业基金与直接上市公司”; these are not part of the last name.
            name = re.sub(r"等.*$", "", name).strip()
            name = re.sub(r"(?:共同|联合)$", "", name).strip()
            if len(name) < 2 or len(name) > 60 or name in generic_names:
                continue
            # A reporting attribution or a descriptive headline prefix is not
            # an institution name. Keep a later explicit investor in the list.
            if re.search(r"(?:披露|表示|指出|透露|宣布)$", name) or re.search(
                r"(?:上市公司|企业|厂商)跨界(?:投资|布局)", name
            ):
                continue
            if any(token in name for token in (
                "可能通过", "还可能", "九大券商集体", "不能简单地",
                "多家", "CVC", "产业链", "等知名", "等机构",
            )):
                continue
            key = (name, role, clause)
            if key not in seen:
                found.append({
                    "name": name,
                    "role": role,
                    "extractionMethod": "explicit_role_clause",
                    "evidenceText": clause[:240],
                })
                seen.add(key)

    # Preserve commas inside explicit investor lists; add_names() splits those
    # list delimiters. Sentence boundaries, rather than every comma, delimit
    # evidence clauses so comma-separated names are not silently discarded.
    clauses = re.split(r"[。；;！!？?\n]+", content)
    for raw_clause in clauses:
        clause = re.sub(r"\s+", " ", raw_clause).strip()
        if target_round:
            round_mentions = [
                extract_round(match.group(0))
                for match in re.finditer(
                    r"PRE[- ]?(?:IPO|A|B)(?:轮)?|"
                    r"[A-F](?:\s*\d+)?\s*(?:\+|＋|PLUS)?\s*(?:轮|ROUND)\s*(?:\+|＋|PLUS)?|"
                    r"(?<![A-Z0-9])[A-F]\s*\d+\s*(?=融资)|"
                    r"天使\s*(?:\+|＋|PLUS)?\s*(?:轮|融资)\s*(?:\+|＋|PLUS)?|"
                    r"种子(?:轮|融资)|战略(?:融资|投资(?!方|者|人|机构|基金))",
                    clause, re.I,
                )
            ]
            if round_mentions:
                active_round = round_mentions[-1]
            # A clause naming multiple rounds is ambiguous. Do not attach its
            # investors to the target even when it also names that target.
            if active_round != target_round or any(
                round_name != target_round for round_name in round_mentions
            ):
                continue
        if not clause or len(clause) > 240:
            continue
        # Explicitly earlier rounds remain historical even when a multi-round
        # headline supplies no single target round. Do not let their longer
        # investor list displace the separately stated current-round list.
        if re.search(
            r"(?:此前|先前)(?:的)?(?:天使[+＋]?轮|种子[+＋]?轮|"
            r"PRE[- ]?(?:IPO|A|B)(?:轮)?|[A-F](?:\s*\d+)?\s*[+＋]?轮)",
            clause, re.I,
        ):
            continue
        # If the article gives an explicit older year for a financing clause,
        # do not attach that historical round to the current article event.
        # This is especially important when the title has no round marker.
        clause_years = [int(value) for value in re.findall(r"(?<!\d)(20\d{2})年?", clause)]
        if reference_year is not None and clause_years and max(clause_years) < reference_year:
            continue

        label = re.search(
            r"(?:参与投资的机构|参与投资机构|"
            r"(?:(?:本轮|本次)?(?:融资)?投资方|(?:本轮|本次)?投资机构))"
            r"\s*(?:包括|为|[:：])\s*(.{2,120})$",
            clause,
        )
        if label:
            add_names(label.group(1), "investor_label", clause)

        role_patterns = (
            ("co_lead", r"(?:联合领投|共同领投)"),
            ("lead", r"(?<!联合)(?<!共同)领投"),
            ("follow", r"(?:跟投|继续追加投资|追加投资)"),
            # “X参投的基金/合伙企业” describes X investing in a vehicle;
            # it does not name the vehicle-level investor in the target company.
            ("participant", r"(?:参投(?!的)|参与投资(?!的机构\s*(?:包括|为)))"),
        )
        role_matches = []
        for role, marker in role_patterns:
            role_matches.extend(
                (match.start(), match.end(), role)
                for match in re.finditer(marker, clause)
            )
        # Split the clause at role markers, not at every comma. This preserves
        # all co-leads before “联合领投” while assigning later comma-delimited
        # names to their own follow/participant roles.
        cursor = 0
        for start, end, role in sorted(role_matches):
            # In “国资领投能够强化政策支持”, the role phrase is the
            # subject of a general claim, not a disclosed investment fact.
            # Stop here so a later hypothetical follow/participant in the
            # same sentence is not treated as a separate factual role either.
            # A comma before the explanation preserves an explicit fact such
            # as “本轮由甲资本领投，能够……”.
            if re.match(r"\s*(?:能够|可以|有助于|有利于)", clause[end:]):
                break
            add_names(clause[cursor:start], role, clause)
            cursor = end

    # Avoid unioning every investor-like phrase on a long page. For each role,
    # retain the strongest explicit list by entity count; ties keep first.
    groups: dict[tuple[str, str], list[dict[str, str]]] = {}
    role_order: list[str] = []
    for item in found:
        key = (item["role"], item["evidenceText"])
        if item["role"] not in role_order:
            role_order.append(item["role"])
        groups.setdefault(key, []).append(item)
    selected: list[dict[str, str]] = []
    for role in role_order:
        candidates = [items for (group_role, _), items in groups.items() if group_role == role]
        if candidates:
            selected.extend(max(candidates, key=len))
    return selected


def normalize_amount(value: Any) -> str | None:
    """Normalize equivalent Chinese currency unit spellings without FX conversion."""
    raw = str(value or "").replace(" ", "").replace(",", "")
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(亿元|亿人民币|亿美元|万元|万人民币|万美元)", raw)
    if not match:
        return raw or None
    number, unit = match.groups()
    currency = "USD" if "美元" in unit else "CNY"
    scale = "100m" if unit.startswith("亿") else "10k"
    return f"{number}:{currency}:{scale}"



def parse_date(value: Any) -> date | None:
    raw = str(value or "")
    match = re.search(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})?", raw)
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3) or 1))
    except ValueError:
        return None


def event_fingerprint(company: str, event_type: str, round_name: str | None,
                      amount: str | None, event_date: str | None, title: str,
                      source_url: str | None = None) -> str:
    day = parse_date(event_date)
    month = day.strftime("%Y-%m") if day else "undated"
    # Stable business key: title wording is deliberately excluded. For rows
    # lacking date/round/amount, use URL to keep uncertain candidates singleton.
    core = "|".join((
        normalize_text(company), event_type, round_name or "unknown-round",
        amount or "unknown-amount", month
    ))
    if not (round_name and day):
        core += "|" + str(source_url or normalize_text(title))
    return hashlib.sha256(core.encode("utf-8")).hexdigest()[:16]


def cluster_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group only high-confidence same-company/same-round/same-month candidates."""
    groups: list[dict[str, Any]] = []
    seen_candidates: set[tuple[str, str, str]] = set()
    for row in rows:
        raw_company = str(row.get("company") or "")
        raw_title = str(row.get("title") or "")
        raw_url = str(row.get("publisherUrl") or row.get("googleNewsUrl") or row.get("url") or "")
        candidate_key = (
            normalize_text(raw_company),
            raw_url.strip().rstrip("/").casefold(),
            normalize_text(raw_title),
        )
        if candidate_key in seen_candidates:
            continue
        seen_candidates.add(candidate_key)
        company = str(row.get("company") or "")
        title = str(row.get("title") or "")
        role = str(row.get("subjectRole") or "unknown")
        event_type = str(row.get("eventType") or {
            "funding_subject": "financing",
            "investor": "investment",
            "investee": "investment_received",
            "partner": "partnership",
            "mentioned": "mention",
        }.get(role, "unclassified"))
        round_name = row.get("round") or (extract_round(title) if event_type == "financing" else None)
        amount = normalize_amount(row.get("amount") or (extract_amount(title) if event_type in {"financing", "investment", "investment_received"} else None))
        investors = row.get("investors") or extract_investors(title)
        event_date = str(row.get("eventDate") or "")
        parsed = parse_date(event_date)
        norm_title = normalize_text(title)

        matched = None
        if role == "funding_subject" and round_name and parsed:
            for group in groups:
                if (
                    group["companyKey"] == normalize_text(company)
                    and group["eventType"] == event_type
                    and group["round"] == round_name
                    and group["eventMonth"] == parsed.strftime("%Y-%m")
                    and amount == group["amount"]
                    and (
                        not investors or not group["investors"]
                        or set(investors) == set(group["investors"])
                    )
                    and SequenceMatcher(
                        None, norm_title, group["titleKey"]
                    ).ratio() >= 0.42
                ):
                    matched = group
                    break

        if matched is None:
            fingerprint = event_fingerprint(
                company, event_type, round_name, amount, event_date, title,
                str(row.get("publisherUrl") or row.get("googleNewsUrl") or row.get("url") or "")
            )
            matched = {
                "eventId": f"evt-{fingerprint}",
                "company": company,
                "companyKey": normalize_text(company),
                "eventType": event_type,
                "eventDate": event_date or None,
                "publishedAt": None,
                "round": round_name,
                "amount": amount,
                "investors": sorted(set(investors)),
                "eventMonth": parsed.strftime("%Y-%m") if parsed else None,
                "titleKey": norm_title,
                "candidateCount": 0,
                "sources": [],
                "dedupeConfidence": "proposed" if role == "funding_subject" and round_name and parsed else "singleton-unverified",
                "classificationConfidence": (
                    "high" if role == "funding_subject" and round_name and parsed
                    else "medium" if role in {"investor", "investee", "partner"}
                    else "low"
                ),
                "eventStatus": "DISCOVERED",
            }
            groups.append(matched)

        source_url = row.get("publisherUrl") or row.get("googleNewsUrl") or row.get("url")
        matched["sources"].append({
            "title": title,
            "publishedAt": row.get("publishedAt"),
            "url": source_url,
            "publisherDomain": row.get("publisherDomain"),
            "urlResolved": bool(row.get("publisherUrlResolved")),
            "subjectRole": role,
            "investorsExtracted": sorted(set(investors)),
            "investorMentions": row.get("investorMentions", []),
            "investorExtractionMethod": "body_explicit_role_clause" if row.get("investorMentions") else ("title_explicit_pattern" if investors else "not_found"),
            "investorExtractionSelectionPolicy": "largest_explicit_clause_per_role_ties_keep_first" if row.get("investorMentions") else "not_applicable",
            "investorEvidenceStatus": "DISCOVERED" if investors else "MISSING",
            "eventDate": row.get("eventDate"),
            "eventDateEvidence": row.get("eventDateEvidence"),
        })
        matched["candidateCount"] += 1
        source_published = row.get("publishedAt")
        if source_published:
            matched["publishedAt"] = source_published if not matched.get("publishedAt") else matched["publishedAt"]
        if investors:
            matched["investors"] = sorted(set(matched.get("investors", [])) | set(investors))

    # Resolve coarse-key collisions deterministically. Two distinct events can
    # share company/type/round/month when amount is missing or the company raises
    # multiple rounds in one month. Keep the coarse ID for a unique group; when
    # duplicated, derive a stable suffix from its sorted canonical source URLs.
    id_buckets: dict[str, list[dict[str, Any]]] = {}
    for group in groups:
        id_buckets.setdefault(group["eventId"], []).append(group)
    for base_id, bucket in id_buckets.items():
        if len(bucket) > 1:
            for group in bucket:
                urls = sorted({
                    str(source.get("url") or "")
                    for source in group["sources"]
                    if source.get("url")
                })
                discriminator = urls[0] if urls else "|".join(
                    sorted(normalize_text(source.get("title")) for source in group["sources"])
                )
                suffix = hashlib.sha256(discriminator.encode("utf-8")).hexdigest()[:8]
                group["eventId"] = f"{base_id}-{suffix}"

    for group in groups:
        group.pop("companyKey", None)
        group.pop("titleKey", None)
        group.pop("eventMonth", None)
    return groups
