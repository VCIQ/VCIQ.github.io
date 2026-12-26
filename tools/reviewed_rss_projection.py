#!/usr/bin/env python3
"""Publish one editorial RSS metadata change without replacing unrelated items."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote_plus, urlsplit

SOURCE = "wechat-rss-editorial"
MAX_ITEMS = 500
MAX_TOMBSTONES = 5000
MAX_BYTES = 2 * 1024 * 1024
MAX_CHANGE_BYTES = 16 * 1024
TRACKS = {"AI / AGI", "机器人", "半导体", "AI网络通信", "风险投资", "金融科技",
          "量子计算", "生物科技", "新能源", "商业航天", "跨赛道精选", "商业"}
EVENT_TYPES = {"", "Product", "Technology", "Research", "Funding", "M&A", "IPO",
               "Policy", "Personnel", "Partnership", "Production", "Order", "Market"}
ROOT_KEYS = {"schemaVersion", "source", "generatedAt", "contentHash", "items", "tombstones"}
ITEM_KEYS = {"id", "revision", "title", "summary", "href", "source", "publishedAt", "track", "eventType", "innovation"}
HASH = re.compile(r"[a-f0-9]{64}")
PRIVATE_TEXT = re.compile(r"(?:/(?:Users|home|workspace|tmp|private)/|file://|(?:cookie|token|password|authorization)\s*[:=])", re.I)


class ProjectionConflict(ValueError):
    pass


def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def strict_json(value: str) -> Any:
    def object_pairs(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise ValueError("duplicate JSON object field")
            result[key] = item
        return result
    def invalid_constant(_):
        raise ValueError("non-finite JSON value")
    return json.loads(value, object_pairs_hook=object_pairs, parse_constant=invalid_constant)


def public_hash(value: Any) -> str:
    return hashlib.sha256(stable_json(value).encode("utf-8")).hexdigest()


def exact_keys(value: Any, keys: set[str], label: str) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"{label} must contain only its exact public fields")
    return value


def public_text(value: Any, limit: int, *, empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError("public text must be a string")
    if re.search(r"[<>\x00-\x1f\x7f-\x9f\ud800-\udfff]", value):
        raise ValueError("public text contains markup, control characters or invalid Unicode")
    # ECMAScript trim/\s treats FEFF as whitespace; keep the cloud producer and
    # browser validator canonicalization identical for this otherwise invisible character.
    normalized = " ".join(value.replace("\ufeff", " ").split())
    if (not empty and not normalized) or len(normalized) > limit:
        raise ValueError("public text is empty or exceeds its limit")
    if PRIVATE_TEXT.search(normalized):
        raise ValueError("public text contains markup or private material")
    return normalized


def public_url(value: Any) -> str:
    url = public_text(value, 1600)
    if re.search(r"[\s\\]", url) or "#" in url or not url.startswith("https://mp.weixin.qq.com/"):
        raise ValueError("RSS href must be a canonical public WeChat article URL")
    parts = urlsplit(url)
    if parts.netloc != "mp.weixin.qq.com":
        raise ValueError("RSS href must use the exact public WeChat host")
    if re.fullmatch(r"/s/[A-Za-z0-9_-]+", parts.path):
        if url != "https://mp.weixin.qq.com" + parts.path:
            raise ValueError("short WeChat article URLs must not have query parameters")
        return url
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    # Legacy unsigned links remain readable; new publisher-signed originals
    # must preserve a bounded 32-hex sn. All tracking and unknown fields fail.
    names = [key for key, _ in pairs]
    if parts.path != "/s" or names not in (["__biz", "mid", "idx"], ["__biz", "mid", "idx", "sn"]):
        raise ValueError("long WeChat article URL must use canonical identity fields and optional sn")
    if any(not text or re.search(r"[\s\\\x00-\x1f\x7f-\x9f\ufeff]", text) for _, text in pairs):
        raise ValueError("invalid WeChat article identity")
    if re.fullmatch(r"[0-9]+", pairs[1][1]) is None or re.fullmatch(r"[0-9]+", pairs[2][1]) is None:
        raise ValueError("invalid WeChat article identity")
    if len(pairs) == 4 and re.fullmatch(r"[a-f0-9]{32}", pairs[3][1]) is None:
        raise ValueError("invalid WeChat article signature")
    canonical = "&".join(key + "=" + quote_plus(text, safe="*-._").replace("~", "%7E") for key, text in pairs)
    if url != "https://mp.weixin.qq.com/s?" + canonical:
        raise ValueError("WeChat article URL encoding is not canonical")
    return url


def public_date(value: Any) -> str:
    text = public_text(value, 80)
    try:
        date = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("publishedAt must be an ISO timestamp") from error
    if date.tzinfo is None:
        raise ValueError("publishedAt must include an explicit timezone")
    return date.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def publication_identity_url(href: str) -> str:
    # Identity comparison only: the original clickable href retains its sn.
    # The caller must first validate the canonical WeChat URL via public_url.
    return href.split("&sn=", 1)[0] if "&sn=" in href and "/s?" in href else href


def item_id(href: str) -> str:
    # Keep public article IDs and existing preference references stable while
    # upgrading navigable hrefs from unsigned to publisher-signed originals.
    return "rss-" + hashlib.sha256(publication_identity_url(href).encode("utf-8")).hexdigest()[:24]


def normalize_item(value: Any, *, published: bool = False, allowed_tracks: set[str] | None = None) -> dict:
    exact_keys(value, ITEM_KEYS if published else ITEM_KEYS - {"id", "revision"}, "RSS item")
    href = public_url(value["href"])
    track = public_text(value["track"], 80)
    event_type = public_text(value["eventType"], 40, empty=True)
    if track not in (TRACKS if allowed_tracks is None else allowed_tracks) or event_type not in EVENT_TYPES or type(value["innovation"]) is not bool:
        raise ValueError("RSS editorial track, eventType or innovation selection is invalid")
    if track == "商业" and value["innovation"]:
        raise ValueError("Business-only RSS must not be marked as innovation")
    item = {
        "id": item_id(href), "title": public_text(value["title"], 240),
        "summary": public_text(value["summary"], 700, empty=True), "href": href,
        "source": public_text(value["source"], 160), "publishedAt": public_date(value["publishedAt"]),
        "track": track, "eventType": event_type, "innovation": value["innovation"],
    }
    if published:
        item["revision"] = valid_revision(value["revision"])
        if value != item:
            raise ValueError("stored RSS item is not canonical public metadata")
    return item


def valid_revision(value: Any) -> int:
    if type(value) is not int or not 1 <= value <= 2_147_483_647:
        raise ValueError("RSS revision must be a bounded positive integer")
    return value


def feed_hash(items: list, tombstones: list) -> str:
    return public_hash({"items": items, "tombstones": tombstones})


def validate_feed(value: Any) -> dict:
    exact_keys(value, ROOT_KEYS, "RSS feed")
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != 1 or value["source"] != SOURCE:
        raise ValueError("unsupported RSS feed contract")
    if not isinstance(value["items"], list) or len(value["items"]) > MAX_ITEMS:
        raise ValueError("RSS feed exceeds its item limit")
    items = [normalize_item(item, published=True) for item in value["items"]]
    if len({publication_identity_url(item["href"]) for item in items}) != len(items) or len({item["id"] for item in items}) != len(items):
        raise ValueError("RSS feed contains duplicate article identities")
    tombstones = value["tombstones"]
    if not isinstance(tombstones, list) or len(tombstones) > MAX_TOMBSTONES:
        raise ValueError("RSS feed exceeds its withdrawal history limit")
    identities = {item["id"] for item in items}
    for tombstone in tombstones:
        exact_keys(tombstone, {"id", "revision", "withdrawn"}, "RSS withdrawal history")
        if (not isinstance(tombstone["id"], str) or re.fullmatch(r"rss-[a-f0-9]{24}", tombstone["id"]) is None
                or tombstone["withdrawn"] is not True or tombstone["id"] in identities):
            raise ValueError("RSS withdrawal identity is invalid or repeated")
        valid_revision(tombstone["revision"])
        identities.add(tombstone["id"])
    if value["contentHash"] != feed_hash(items, tombstones):
        raise ValueError("RSS feed contentHash does not match its actual items")
    if value["generatedAt"]:
        if public_date(value["generatedAt"]) != value["generatedAt"]:
            raise ValueError("RSS generatedAt is not canonical")
    elif value["generatedAt"] != "" or items or tombstones:
        raise ValueError("only an empty unpublished RSS seed may omit generatedAt")
    if len((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")) > MAX_BYTES:
        raise ValueError("RSS feed exceeds its byte limit")
    return value


def apply_change(current: Any, change: Any, expected_item_hash: str, *, now: datetime | None = None) -> tuple[dict, dict]:
    current = validate_feed(current)
    exact_keys(change, {"schemaVersion", "action", "item"}, "RSS change")
    if type(change["schemaVersion"]) is not int or change["schemaVersion"] != 1:
        raise ValueError("unsupported RSS change contract")
    if expected_item_hash != "absent" and HASH.fullmatch(expected_item_hash) is None:
        raise ValueError("expected_item_hash must be absent or 64 lowercase hexadecimal characters")
    action = change["action"]
    if action == "upsert":
        requested = normalize_item(change["item"])
        href = requested["href"]
    elif action == "withdraw":
        exact_keys(change["item"], {"href"}, "RSS withdrawal")
        href = public_url(change["item"]["href"])
        requested = None
    else:
        raise ValueError("RSS action must be upsert or withdraw")
    existing = next((item for item in current["items"] if item["href"] == href), None)
    identity = item_id(href)
    tombstone = next((row for row in current["tombstones"] if row["id"] == identity), None)
    previous = existing if existing is not None else tombstone
    actual = public_hash(previous) if previous is not None else "absent"
    # Retrying the exact outcome is safe even after the original response was lost.
    unchanged = (action == "withdraw" and existing is None) or (
        existing is not None and requested is not None
        and {key: value for key, value in existing.items() if key != "revision"} == requested
    )
    if not unchanged and actual != expected_item_hash:
        raise ProjectionConflict("RSS article changed; reload and review this article before submitting again")
    result = current
    changed_item = existing if existing is not None else tombstone
    if not unchanged:
        clock = now or datetime.now(timezone.utc)
        items = [item for item in current["items"] if item["href"] != href]
        tombstones = [row for row in current["tombstones"] if row["id"] != identity]
        revision = valid_revision((previous["revision"] if previous is not None else 0) + 1)
        if requested is not None:
            if requested["track"] == "商业":
                published_at = datetime.fromisoformat(requested["publishedAt"].replace("Z", "+00:00"))
                if existing is not None and existing["track"] == "商业":
                    if requested["publishedAt"] != existing["publishedAt"]:
                        raise ValueError("An archived Business article must preserve its original publication time")
                elif not timedelta(0) <= clock - published_at <= timedelta(days=7):
                    raise ValueError("New Business articles must have been published within the last seven days")
            changed_item = {**requested, "revision": revision}
            items.append(changed_item)
        else:
            changed_item = {"id": identity, "revision": revision, "withdrawn": True}
            tombstones.append(changed_item)
        items.sort(key=lambda item: (item["publishedAt"], item["id"]), reverse=True)
        tombstones.sort(key=lambda row: row["id"])
        result = validate_feed({
            "schemaVersion": 1, "source": SOURCE,
            "generatedAt": clock.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "contentHash": feed_hash(items, tombstones), "items": items, "tombstones": tombstones,
        })
    return result, {"ok": True, "changed": not unchanged, "action": action,
                    "itemId": identity, "itemHash": public_hash(changed_item) if changed_item is not None else "absent",
                    "contentHash": result["contentHash"], "itemCount": len(result["items"])}


def read_feed(path: Path) -> dict:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("RSS feed exceeds its byte limit")
    return validate_feed(strict_json(path.read_text(encoding="utf-8")))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default="public/data/reviewed-rss.json")
    parser.add_argument("--change-base64")
    parser.add_argument("--expected-item-hash")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    try:
        path = Path(args.path)
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("RSS feed exceeds its byte limit")
        before = path.read_bytes()
        if len(before) > MAX_BYTES:
            raise ValueError("RSS feed exceeds its byte limit")
        current = validate_feed(strict_json(before.decode("utf-8")))
        if args.check:
            if args.write or args.change_base64:
                raise ValueError("feed check cannot apply a change")
            print(json.dumps({"ok": True, "itemCount": len(current["items"]), "contentHash": current["contentHash"]}))
            return 0
        if not args.change_base64 or not args.expected_item_hash:
            raise ValueError("change_base64 and expected_item_hash are required")
        if len(args.change_base64) > MAX_CHANGE_BYTES * 2:
            raise ValueError("RSS change exceeds its byte limit")
        decoded = base64.b64decode(args.change_base64, validate=True)
        if len(decoded) > MAX_CHANGE_BYTES:
            raise ValueError("RSS change exceeds its byte limit")
        result, receipt = apply_change(current, strict_json(decoded.decode("utf-8")), args.expected_item_hash)
        if args.write and receipt["changed"]:
            if path.read_bytes() != before:
                raise ProjectionConflict("RSS feed changed locally while preparing the update")
            content = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(content)
                os.replace(temporary, path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        print(json.dumps(receipt, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, ValueError) as error:
        print(json.dumps({"ok": False, "changed": False,
                          "error": "rss_item_conflict" if isinstance(error, ProjectionConflict) else "rss_projection_invalid",
                          "message": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
