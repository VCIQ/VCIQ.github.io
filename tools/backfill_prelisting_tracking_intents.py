#!/usr/bin/env python3
"""Prepare the previously authorized 42-company follow-intent backfill.

This command is read-only: it runs the existing authenticated manual writer on
copies and emits a reviewable JSON delta. It never writes a repository file or
adjudicates company publication, financing events, or Gold eligibility.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import manual_follow_decision as policy
from tools import manual_tracking as manual
from tools import manual_tracking_batch as batch
from tools.reconcile_entity_resolution import stabilize_payloads

SCOPE_REFERENCE_COMMIT = "cafc61dd59369f3939c5ff8707cb0d408785efd2"
CONFIRMATION_URL = "https://github.com/VCIQ/VCIQ.github.io/pull/692"
NOTE = (
    "依据用户已确认的42家公司追踪名单补齐持久关注关系，参见 "
    + CONFIRMATION_URL
    + "；仅表示持续关注，不表示公司身份或融资事实已核验，不构成Gold裁决。"
)
GROUPS = {
    "track-jq5v2n": (
        "拟上市重点企业",
        ("DeepSeek", "蓝点触控", "杉数科技", "艾利特机器人", "后摩智能", "趋境科技",
         "墨芯人工智能", "凌川科技", "亿铸科技", "微纳核芯", "辉羲智能", "芯联动力",
         "脑虎科技", "国测量子", "青禾晶元", "九天睿芯", "简智机器人", "共绩科技",
         "诺瓦聚变", "零一万物"),
    ),
    "track-6l9y0y": (
        "拟上市观察企业",
        ("开源中国", "原力无限", "知行机器人", "泉智博", "劢微机器人", "邦芯半导体",
         "聚时科技", "普莱信智能", "诺顶智能", "沐创集成电路", "速显微", "寒序科技",
         "光梓科技", "芯峰光电", "霖鼎光学", "北辰航天", "瑞启深空", "天链测控",
         "量晶科技", "中科卓尔", "仁烁光能", "欣旺达动力"),
    ),
}
SOURCE_IDS = (
    "source-manual-814ff35f231b01e5", "source-manual-f4ea52554ed07f4c",
    "source-manual-3cd364f46747a497", "source-manual-e10a0e7db2bbad1d",
    "source-manual-50545e3b9f035b27", "source-manual-0a0910e3da58cda9",
    "source-manual-faf0de93dde12081", "source-manual-646682ab6cf606f3",
    "source-manual-200bd3611d5cb54a",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def encode(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def git_blob_sha(content: str) -> str:
    raw = content.encode("utf-8")
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def requests_for(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Build only the explicitly confirmed scopes; never infer broader consent."""
    common = {"sourceCategory": "media", "region": "中国",
              "reasons": ["融资机会"], "note": NOTE, "origin": "manual"}
    requests: list[dict[str, Any]] = []
    for slug, (name, names) in GROUPS.items():
        matches = [t for t in config["tracks"] if t.get("slug") == slug]
        require(len(matches) == 1, f"expected one configured track: {slug}")
        track = matches[0]
        require(track.get("name") == name and track.get("enabled") is True,
                f"unexpected or disabled track: {slug}")
        require(track.get("sampleCompanies") == list(names),
                f"the confirmed company list changed: {slug}")
        requests.append({**common, "objectType": "track", "name": name,
                         "targetTracks": [], "keywords": list(track["keywords"]),
                         "sourceUrl": ""})
    for slug, (_, names) in GROUPS.items():
        requests.extend({**common, "objectType": "company", "name": name,
                         "targetTracks": [slug], "keywords": [], "sourceUrl": "",
                         "origin": "manual-confirmed"} for name in names)
    covered: list[str] = []
    for source_id in SOURCE_IDS:
        matches = [s for s in config["sources"] if s.get("id") == source_id]
        require(len(matches) == 1, f"expected one configured source: {source_id}")
        source = matches[0]
        slug = next((s for s, (name, _) in GROUPS.items() if name == source.get("sector")), "")
        require(bool(slug), f"source has an unexpected track: {source_id}")
        url = source.get("url", "")
        parsed = urlsplit(url)
        query = parse_qs(parsed.query)
        keywords = source.get("keywords", [])
        require(source.get("enabled") is True and source.get("sourceType") == "rss"
                and source.get("sourceCategory") == "media"
                and source.get("region") == "中国"
                and parsed.scheme == "https" and parsed.netloc == "www.bing.com"
                and parsed.path == "/search" and query.get("format") == ["rss"],
                f"unexpected discovery source contract: {source_id}")
        require(keywords and all(k in GROUPS[slug][1] for k in keywords)
                and all(f'"{k}"' in query.get("q", [""])[0] for k in keywords),
                f"source lacks its exact confirmed company terms: {source_id}")
        require(manual.stable_id("source-manual", url, slug, length=16) == source_id,
                f"source URL/identity changed: {source_id}")
        covered.extend(keywords)
        requests.append({**common, "objectType": "source", "name": source["name"],
                         "targetTracks": [slug], "keywords": list(keywords), "sourceUrl": url})
    expected = [name for _, names in GROUPS.values() for name in names]
    require(Counter(covered) == Counter(expected), "the nine RSS groups must cover each of the 42 names exactly once")
    require(len(requests) == 53, "expected exactly 53 scoped requests")
    return requests


def apply_strict(requests: list[dict[str, Any]], config: dict[str, Any],
                 inbox: dict[str, Any], intents: dict[str, Any], actor: str,
                 now: str) -> tuple[list[dict[str, Any]], list[dict[str, bool]]]:
    items: list[dict[str, Any]] = []
    flags: list[dict[str, bool]] = []
    for start in range(0, len(requests), batch.MAX_BATCH_SIZE):
        rows = batch.parse_batch(json.dumps(requests[start:start + batch.MAX_BATCH_SIZE], ensure_ascii=False))
        accepted, changed, skipped, repaired = batch.apply_batch(
            rows, config, inbox, intents, actor, now, invalid_policy="strict")
        require(not skipped and not repaired and len(accepted) == len(rows),
                "strict backfill must not skip or rewrite a confirmed request")
        items.extend(accepted)
        flags.append(changed)
    return items, flags


def append_only_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    delta: dict[str, Any] = {"metadata": {}, "entitiesAdded": [], "membershipsAdded": []}
    for key in ("entities", "memberships"):
        old = before[key]
        current = after[key]
        require(current[:len(old)] == old,
                f"backfill altered or reordered an existing {key} row; inspect before applying")
        require(len({r["id"] for r in current}) == len(current), f"duplicate IDs in {key}")
        delta[key + "Added"] = copy.deepcopy(current[len(old):])
    for key in set(before) | set(after):
        if key not in {"entities", "memberships"} and before.get(key) != after.get(key):
            require(key == "updatedAt", f"unexpected top-level change: {key}")
            delta["metadata"][key] = after[key]
    allowed_track_ids = {"track:" + s for s in GROUPS}
    for member in delta["membershipsAdded"]:
        require(member.get("trackId") in allowed_track_ids,
                "backfill added a relationship outside the confirmed tracks")
    return delta


def validate_scopes(config: dict[str, Any], intents: dict[str, Any], admins: dict[str, Any]) -> None:
    states = policy.scoped_follow_states(intents, admins)
    for slug, (_, names) in GROUPS.items():
        present = next(t for t in config["tracks"] if t["slug"] == slug)["sampleCompanies"]
        require(set(present) == set(names), f"reconciliation changed the confirmed names: {slug}")
        for name in names:
            require(states.get((slug, "sampleCompanies", policy.identity(name))) == "approved",
                    f"missing durable scoped follow decision: {slug}/{name}")
    track_ids = {"track:" + s for s in GROUPS}
    entities = {e["id"]: e for e in intents["entities"]}
    for slug in GROUPS:
        require(entities.get("track:" + slug, {}).get("kind") == "track", f"missing track intent: {slug}")
    anchors = [m for m in intents["memberships"] if m.get("trackId") in track_ids
               and m.get("role") == "source-anchor" and m.get("state") == "active"]
    require(len(anchors) == 9, "expected nine active source-anchor intents")
    expected_urls = {s["url"] for s in config["sources"] if s.get("id") in SOURCE_IDS}
    require({entities[m["entityId"]].get("url") for m in anchors} == expected_urls,
            "source-anchor URLs differ from the confirmed discovery sources")


def prepare(config: dict[str, Any], inbox: dict[str, Any], intents: dict[str, Any],
            actor: str, now: str, *, verify_reconciliation: bool = True) -> dict[str, Any]:
    actor, _ = manual.check_actor(actor, actor)
    require(datetime.fromisoformat(now).tzinfo is not None, "now must include a timezone")
    requests = requests_for(config)
    before = copy.deepcopy((config, inbox, intents))
    config, inbox, intents = copy.deepcopy(before)
    items, flags = apply_strict(requests, config, inbox, intents, actor, now)
    require(config == before[0], "backfill unexpectedly changed the runtime configuration")
    require(inbox == before[1], "backfill unexpectedly changed capture evidence")
    delta = append_only_delta(before[2], intents)
    admins = manual.load_json(manual.ADMINS_PATH, {})
    validate_scopes(config, intents, admins)
    before_states = policy.scoped_follow_states(before[2], admins)
    after_states = policy.scoped_follow_states(intents, admins)
    require(all(after_states.get(k) == v for k, v in before_states.items()),
            "backfill changed a pre-existing approval or veto")
    repeated = copy.deepcopy((config, inbox, intents))
    retry_time = (datetime.fromisoformat(now) + timedelta(days=1)).isoformat()
    _, retry_flags = apply_strict(requests, *repeated, actor, retry_time)
    require(repeated == (config, inbox, intents) and not any(f["changed"] for f in retry_flags),
            "repeating the same confirmed request is not idempotent")
    reconciliation: dict[str, Any] = {"performed": False}
    if verify_reconciliation:
        kwargs = {
            "decisions_payload": manual.load_json(ROOT / "config/entity_resolution_decisions.json", {}),
            "company_registry_payload": manual.load_json(manual.COMPANY_REGISTRY_PATH, {}),
            "people_payload": manual.load_json(manual.PEOPLE_PATH, {}),
            "auto_discovery_payload": manual.load_json(ROOT / "config/tracking_auto_discovery.json", {}),
            "intents_payload": intents, "admins_payload": admins,
        }
        ledger_before = copy.deepcopy(intents)
        first = stabilize_payloads(config, inbox, **kwargs)
        second = stabilize_payloads(first[0], first[1], **kwargs)
        require(first[:2] == second[:2], "reconciliation is not a fixed point")
        require(intents == ledger_before, "reconciliation altered durable follow decisions")
        validate_scopes(second[0], intents, admins)
        for (slug, field, normalized), state in before_states.items():
            if state == "blocked":
                track = next((t for t in second[0]["tracks"] if t.get("slug") == slug), None)
                if track is not None:
                    require(normalized not in {policy.identity(v, field) for v in track.get(field, [])},
                            f"reconciliation resurrected a prior veto: {slug}/{normalized}")
        reconciliation = {"performed": True, "firstRounds": first[2]["rounds"],
                          "secondRounds": second[2]["rounds"], "stable": True,
                          "all42FollowsPreserved": True, "priorVetoesPreserved": True}
    company_items = [x for x in items if x["request"]["kind"] == "company"]
    report = {
        "scopeReferenceCommit": SCOPE_REFERENCE_COMMIT,
        "baseIntentsBlob": git_blob_sha(encode(before[2])),
        "newIntentsBlob": git_blob_sha(encode(intents)), "actor": actor, "at": now,
        "scope": {"tracks": 2, "companies": 42, "sources": 9, "requests": 53},
        "batchSizes": [20, 20, 13], "flags": flags,
        "beforeCounts": {k: len(before[2][k]) for k in ("entities", "memberships")},
        "afterCounts": {k: len(intents[k]) for k in ("entities", "memberships")},
        "addedCounts": {k: len(delta[k + "Added"]) for k in ("entities", "memberships")},
        "existingRowsChanged": 0, "existingRowsRemoved": 0, "existingArrayOrderPreserved": True,
        "runtimeConfigurationChanged": False, "captureInboxChanged": False,
        "companyIdentityStates": dict(Counter(x["applied"]["identityState"] for x in company_items)),
        "idempotent": True, "reconciliation": reconciliation,
        "financingAdjudicationsWritten": 0,
    }
    return {"report": report, "delta": delta, "intents": intents}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--now", required=True, help="Actual preparation time with timezone; never backdate a decision")
    parser.add_argument("--intents", type=Path, default=manual.INTENTS_PATH)
    args = parser.parse_args()
    config, inbox, _ = manual.load_state()
    intents = json.loads(args.intents.read_text(encoding="utf-8"))
    prepared = prepare(config, inbox, intents, args.actor, args.now)
    print(encode({"report": prepared["report"], "delta": prepared["delta"]}), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
