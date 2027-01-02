#!/usr/bin/env python3
"""Apply a validated projection from the private tracking-admin taxonomy.

This is the only public-repository write boundary for taxonomy synchronization.
It preserves local track-to-sector mappings and rejects any upstream projection
that would orphan an existing mapping or introduce an invalid relationship.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from .venture_taxonomy import TAXONOMY_PATH, load_taxonomy, validate_taxonomy
except ImportError:
    from venture_taxonomy import TAXONOMY_PATH, load_taxonomy, validate_taxonomy

MAX_PAYLOAD_BYTES = 55_000


def _revision_time(value: Any) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _remap_track_mappings(
    current_mappings: Any,
    redirects: Any,
    active_sector_slugs: set[str],
) -> tuple[dict[str, list[str]], int]:
    if not isinstance(current_mappings, dict):
        raise ValueError("current public trackMappings must be an object")
    if redirects is None:
        redirects = []
    if not isinstance(redirects, list):
        raise ValueError("sectorRedirects must be an array")
    redirect_map: dict[str, str] = {}
    for row in redirects:
        if not isinstance(row, dict):
            raise ValueError("sectorRedirects entries must be objects")
        source = str(row.get("sourceSlug") or "").strip()
        target = str(row.get("targetSlug") or "").strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,71}", source):
            raise ValueError(f"invalid sector redirect source: {source}")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,71}", target):
            raise ValueError(f"invalid sector redirect target: {target}")
        if source == target:
            raise ValueError(f"invalid self-referential sector redirect for {source}")
        if source in active_sector_slugs:
            raise ValueError(f"sector redirect source is still active: {source}")
        prior = redirect_map.get(source)
        if prior and prior != target:
            raise ValueError(f"conflicting sector redirects for {source}")
        redirect_map[source] = target

    for source in redirect_map:
        slug = source
        visited: set[str] = set()
        while slug in redirect_map:
            if slug in visited:
                raise ValueError(f"cyclic sector redirects involving {slug}")
            visited.add(slug)
            slug = redirect_map[slug]
        if slug not in active_sector_slugs:
            raise ValueError(f"sector redirect {source} resolves to unknown sector {slug}")

    remapped: dict[str, list[str]] = {}
    changed = 0
    for track_slug, raw_slugs in current_mappings.items():
        if not isinstance(raw_slugs, list):
            raise ValueError(f"track mapping {track_slug} must be an array")
        values: list[str] = []
        seen: set[str] = set()
        for raw_slug in raw_slugs:
            slug = str(raw_slug or "").strip()
            visited: set[str] = set()
            while slug in redirect_map:
                if slug in visited:
                    raise ValueError(f"cyclic sector redirects involving {slug}")
                visited.add(slug)
                slug = redirect_map[slug]
            if slug not in active_sector_slugs:
                raise ValueError(f"track mapping {track_slug} references unknown sector {slug}")
            if slug not in seen:
                values.append(slug)
                seen.add(slug)
            if raw_slug != slug:
                changed += 1
        remapped[str(track_slug)] = values
    return remapped, changed


def normalize_projection(value: Any, current: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("schemaVersion") != 1:
        raise ValueError("incoming taxonomy projection must use schemaVersion 1")
    for key in ("sectors", "objectTypes", "relations"):
        if not isinstance(value.get(key), list):
            raise ValueError(f"incoming taxonomy projection requires {key} array")
    incoming_revision = str(value.get("revision") or "").strip()[:120]
    current_revision = str(current.get("revision") or "").strip()[:120]
    incoming_time = _revision_time(incoming_revision)
    current_time = _revision_time(current_revision)
    if incoming_time and current_time and incoming_time < current_time:
        raise ValueError("incoming taxonomy revision is older than the active public projection")
    incoming_sector_slugs = {
        str(row.get("slug") or "").strip()
        for row in value["sectors"]
        if isinstance(row, dict)
    }
    track_mappings, _ = _remap_track_mappings(
        current.get("trackMappings", {}),
        value.get("sectorRedirects", []),
        incoming_sector_slugs,
    )
    projection = {
        # Preserve every public-only field, not just trackMappings. The private
        # admin registry owns only sectors, objectTypes and relations.
        **current,
        "schemaVersion": 1,
        "revision": incoming_revision,
        "sectors": value["sectors"],
        "objectTypes": value["objectTypes"],
        "relations": value["relations"],
        "trackMappings": track_mappings,
    }
    validate_taxonomy(projection)
    return projection


def sync_projection(raw: str, *, apply: bool = False, path: Path = TAXONOMY_PATH) -> dict[str, Any]:
    encoded = raw.encode("utf-8")
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise ValueError(f"taxonomy payload exceeds {MAX_PAYLOAD_BYTES} bytes")
    incoming = json.loads(raw)
    current = load_taxonomy(path)
    projection = normalize_projection(incoming, current)
    changed = projection != current
    if apply and changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            json.dump(projection, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            temporary = Path(handle.name)
        temporary.replace(path)
    return {
        "ok": True,
        "changed": changed,
        "revision": projection["revision"],
        "sectorCount": len(projection["sectors"]),
        "objectTypeCount": len(projection["objectTypes"]),
        "relationCount": len(projection["relations"]),
        "trackMappingCount": len(projection["trackMappings"]),
        "sectorRedirectCount": len(incoming.get("sectorRedirects", [])),
        "applied": bool(apply and changed),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    raw = os.environ.get("TAXONOMY_JSON", "")
    if not raw:
        raise SystemExit("TAXONOMY_JSON is required")
    print(json.dumps(sync_projection(raw, apply=args.apply), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
