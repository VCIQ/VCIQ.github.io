#!/usr/bin/env python3
"""Validate and atomically replace only the automatic RSS publication projection."""
from __future__ import annotations

import argparse
import base64
import json
import os
import tempfile
from pathlib import Path
from typing import Any

try:
    from .reviewed_rss_projection import (
        MAX_BYTES, MAX_ITEMS, ROOT_KEYS, ProjectionConflict, exact_keys, feed_hash,
        normalize_item, public_date, public_text, publication_identity_url, strict_json, valid_revision,
    )
except ImportError:
    from reviewed_rss_projection import (
        MAX_BYTES, MAX_ITEMS, ROOT_KEYS, ProjectionConflict, exact_keys, feed_hash,
        normalize_item, public_date, public_text, publication_identity_url, strict_json, valid_revision,
    )

SOURCE = "wechat-rss-automatic"
MAX_INPUT_BYTES = 45_000
MAX_BASE64_CHARS = 60_000


def enabled_tracks(path: Path = Path("config/user_tracking.json")) -> set[str]:
    value = strict_json(path.read_text(encoding="utf-8"))
    tracks = value.get("tracks") if isinstance(value, dict) else None
    if not isinstance(tracks, list):
        raise ValueError("enabled RSS track registry is unavailable")
    names = {public_text(row.get("name"), 80) for row in tracks
             if isinstance(row, dict) and row.get("enabled") is True}
    return names


def validate_feed(value: Any, tracks: set[str]) -> dict:
    exact_keys(value, ROOT_KEYS, "automatic RSS feed")
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != 1 or value["source"] != SOURCE:
        raise ValueError("unsupported automatic RSS feed contract")
    if not isinstance(value["items"], list) or len(value["items"]) > MAX_ITEMS or value["tombstones"] != []:
        raise ValueError("automatic RSS feed exceeds capacity or contains withdrawal history")
    # Catalog changes must not lock the writer out of removing an older item.
    # Stored historical names remain bounded public text; only new input below
    # must match the currently enabled registry. All other validation is shared.
    historical_tracks = tracks | {public_text(row.get("track"), 80) for row in value["items"] if isinstance(row, dict)}
    items = [normalize_item(row, published=True, allowed_tracks=historical_tracks) for row in value["items"]]
    if any(row["track"] == "商业" and row["innovation"] for row in items):
        raise ValueError("Business-only RSS must not be marked as innovation")
    if len({row["id"] for row in items}) != len(items) or len({publication_identity_url(row["href"]) for row in items}) != len(items):
        raise ValueError("automatic RSS feed contains duplicate article identities")
    if value["contentHash"] != feed_hash(items, []):
        raise ValueError("automatic RSS feed contentHash does not match its items")
    if value["generatedAt"]:
        if public_date(value["generatedAt"]) != value["generatedAt"]:
            raise ValueError("automatic RSS generatedAt is not canonical")
    elif value["generatedAt"] != "" or items:
        raise ValueError("only an empty automatic RSS seed may omit generatedAt")
    if len((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")) > MAX_BYTES:
        raise ValueError("automatic RSS feed exceeds its byte limit")
    return value


def apply_projection(current: Any, projection: Any, tracks: set[str]) -> tuple[dict, dict]:
    current = validate_feed(current, tracks)
    exact_keys(projection, {"schemaVersion", "source", "observedAt", "items"}, "automatic RSS input")
    if type(projection["schemaVersion"]) is not int or projection["schemaVersion"] != 1 or projection["source"] != SOURCE:
        raise ValueError("unsupported automatic RSS input contract")
    observed = public_date(projection["observedAt"])
    if observed != projection["observedAt"]:
        raise ValueError("automatic RSS observedAt must be a canonical UTC timestamp")
    if not isinstance(projection["items"], list) or len(projection["items"]) > MAX_ITEMS:
        raise ValueError("automatic RSS input exceeds item capacity")
    # Commercial editorial category is not a new research taxonomy entry.
    # It is available only while at least one commercial interest is enabled.
    allowed_tracks = tracks | ({"商业"} if tracks & {"商业模式创新", "新消费"} else set())
    requested = [normalize_item(row, allowed_tracks=allowed_tracks) for row in projection["items"]]
    if any(row["track"] == "商业" and row["innovation"] for row in requested):
        raise ValueError("Business-only RSS must not be marked as innovation")
    if len({publication_identity_url(row["href"]) for row in requested}) != len(requested):
        raise ValueError("automatic RSS input contains duplicate article identities")
    previous = {row["id"]: row for row in current["items"]}
    items = []
    for row in requested:
        old = previous.get(row["id"])
        unchanged = old is not None and {key: value for key, value in old.items() if key != "revision"} == row
        revision = old["revision"] if unchanged else valid_revision((old["revision"] if old else 0) + 1)
        items.append({**row, "revision": revision})
    items.sort(key=lambda row: (row["publishedAt"], row["id"]), reverse=True)
    digest = feed_hash(items, [])
    changed = digest != current["contentHash"]
    # A producer also persists its most recent processed round, including no-ops.
    # This public timestamp protects the last content-changing committed round.
    if current["generatedAt"] and observed < current["generatedAt"]:
        raise ProjectionConflict("automatic RSS observation is older than the committed projection")
    if changed and observed == current["generatedAt"]:
        raise ProjectionConflict("automatic RSS observation already has different committed content")
    result = validate_feed({
        "schemaVersion": 1, "source": SOURCE, "generatedAt": observed,
        "contentHash": digest, "items": items, "tombstones": [],
    }, tracks) if changed else current
    return result, {"ok": True, "changed": changed, "itemCount": len(result["items"]),
                    "contentHash": result["contentHash"], "generatedAt": result["generatedAt"], "observedAt": observed}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default="public/data/automatic-rss.json")
    parser.add_argument("--tracks-path", default="config/user_tracking.json")
    parser.add_argument("--projection-base64")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    try:
        path = Path(args.path)
        tracks = enabled_tracks(Path(args.tracks_path))
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("automatic RSS file exceeds its byte limit")
        before = path.read_bytes()
        if len(before) > MAX_BYTES:
            raise ValueError("automatic RSS file exceeds its byte limit")
        current = validate_feed(strict_json(before.decode("utf-8")), tracks)
        if args.check:
            if args.write or args.projection_base64:
                raise ValueError("feed check cannot apply a projection")
            print(json.dumps({"ok": True, "itemCount": len(current["items"]), "contentHash": current["contentHash"]}))
            return 0
        encoded = args.projection_base64
        if not encoded or len(encoded) > MAX_BASE64_CHARS:
            raise ValueError("automatic RSS projection is missing or exceeds its input budget")
        decoded = base64.b64decode(encoded, validate=True)
        if len(decoded) > MAX_INPUT_BYTES:
            raise ValueError("automatic RSS projection exceeds its decoded input budget")
        result, receipt = apply_projection(current, strict_json(decoded.decode("utf-8")), tracks)
        if args.write and receipt["changed"]:
            if path.read_bytes() != before:
                raise ProjectionConflict("automatic RSS feed changed locally while preparing the update")
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
                os.replace(temporary, path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        print(json.dumps(receipt, ensure_ascii=False))
        return 0
    except (OSError, UnicodeError, ValueError) as error:
        print(json.dumps({"ok": False, "changed": False,
                          "error": "rss_projection_conflict" if isinstance(error, ProjectionConflict) else "rss_projection_invalid",
                          "message": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
