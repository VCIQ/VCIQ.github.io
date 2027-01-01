#!/usr/bin/env python3
"""Load and validate the versioned venture taxonomy runtime projection."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY_PATH = ROOT / "config" / "venture_taxonomy.json"
RUNTIME_KIND_TO_ENTITY_TYPE = {"company": "company", "person": "person", "technology": "topic"}
ENTITY_TYPE_TO_RUNTIME_KIND = {value: key for key, value in RUNTIME_KIND_TO_ENTITY_TYPE.items()}


def clean(value: Any, limit: int = 160) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(value or ""))).strip()[:limit]


def normalize(value: Any) -> str:
    return re.sub(r"[^a-z0-9\u3400-\u9fff]+", "", clean(value, 240).casefold())


def unique(values: Any, limit: int = 240) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = clean(raw, 120)
        key = normalize(value)
        if not key or key in seen:
            continue
        result.append(value)
        seen.add(key)
        if len(result) >= limit:
            break
    return result


def load_taxonomy(path: Path = TAXONOMY_PATH) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"venture taxonomy is unreadable: {path}") from exc
    validate_taxonomy(payload)
    return payload


def validate_taxonomy(payload: Any) -> None:
    if not isinstance(payload, dict) or payload.get("schemaVersion") != 1:
        raise ValueError("venture taxonomy schemaVersion must be 1")
    sectors = payload.get("sectors")
    object_types = payload.get("objectTypes")
    relations = payload.get("relations")
    mappings = payload.get("trackMappings")
    if not all(isinstance(value, list) for value in (sectors, object_types, relations)) or not isinstance(mappings, dict):
        raise ValueError("venture taxonomy requires sectors, objectTypes, relations and trackMappings")
    sector_slugs: set[str] = set()
    type_slugs: set[str] = set()
    for row in sectors:
        if not isinstance(row, dict):
            raise ValueError("sector entries must be objects")
        slug, name = clean(row.get("slug"), 80), clean(row.get("name"), 120)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,71}", slug) or not name or slug in sector_slugs:
            raise ValueError(f"invalid or duplicate sector identity: {slug}")
        sector_slugs.add(slug)
        if not isinstance(row.get("aliases", []), list) or not isinstance(row.get("keywords", []), list):
            raise ValueError(f"sector {slug} aliases and keywords must be arrays")
    for row in object_types:
        if not isinstance(row, dict):
            raise ValueError("object type entries must be objects")
        slug, name = clean(row.get("slug"), 80), clean(row.get("name"), 120)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,71}", slug) or not name or slug in type_slugs:
            raise ValueError(f"invalid or duplicate object type identity: {slug}")
        if row.get("runtimeKind") not in RUNTIME_KIND_TO_ENTITY_TYPE:
            raise ValueError(f"object type {slug} has unsupported runtimeKind")
        type_slugs.add(slug)
    seen_relations: set[tuple[str, str]] = set()
    for row in relations:
        if not isinstance(row, dict):
            raise ValueError("relation entries must be objects")
        pair = (clean(row.get("sectorSlug"), 80), clean(row.get("objectTypeSlug"), 80))
        if pair[0] not in sector_slugs or pair[1] not in type_slugs or pair in seen_relations:
            raise ValueError(f"invalid or duplicate taxonomy relation: {pair}")
        seen_relations.add(pair)
    for track_slug, mapped in mappings.items():
        if not clean(track_slug, 80) or not isinstance(mapped, list):
            raise ValueError("trackMappings must map track slugs to arrays")
        if any(clean(slug, 80) not in sector_slugs for slug in mapped):
            raise ValueError(f"track mapping {track_slug} references an unknown sector")


def object_type_index(payload: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    config = payload or load_taxonomy()
    index: dict[str, dict[str, Any]] = {}
    for row in config["objectTypes"]:
        if row.get("enabled") is False:
            continue
        for value in [row.get("slug"), row.get("name"), *(row.get("aliases") or [])]:
            key = normalize(value)
            if key:
                index[key] = row
    return index


def resolve_object_type(value: Any, payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
    key = normalize(value)
    if not key:
        return None
    return object_type_index(payload).get(key)


def taxonomy_for_track(
    track_slug: str,
    payload: dict[str, Any] | None = None,
    track: dict[str, Any] | None = None,
) -> dict[str, Any]:
    config = payload or load_taxonomy()
    sector_slugs = list(config.get("trackMappings", {}).get(clean(track_slug, 80), []))
    # Exact normalized label/alias matches let a newly added admin sector attach
    # to an existing public track without editing Python code or guessing from
    # broad substring similarity. Explicit mappings remain authoritative.
    if isinstance(track, dict):
        track_names = {normalize(track.get("name"))}
        track_names.update(normalize(value) for value in (track.get("aliases") or []) if clean(value))
        track_keywords = {normalize(value) for value in (track.get("keywords") or []) if clean(value)}
        for sector in config["sectors"]:
            labels = [sector.get("name"), *(sector.get("aliases") or [])]
            label_keys = {normalize(value) for value in labels if clean(value)}
            if label_keys.intersection(track_names | track_keywords):
                sector_slugs.append(sector["slug"])
    sector_slugs = unique(sector_slugs, 80)
    selected = set(sector_slugs)
    sectors = [row for row in config["sectors"] if row.get("enabled") is not False and row["slug"] in selected]
    enabled_types = {row["slug"]: row for row in config["objectTypes"] if row.get("enabled") is not False}
    linked_types = {
        row["objectTypeSlug"]
        for row in config["relations"]
        if row.get("enabled") is not False and row["sectorSlug"] in selected and row["objectTypeSlug"] in enabled_types
    }
    object_types = [enabled_types[slug] for slug in sorted(linked_types)]
    sector_terms = [term for row in sectors for term in [row["name"], *(row.get("aliases") or []), *(row.get("keywords") or [])]]
    object_terms = [term for row in object_types for term in [row["name"], *(row.get("aliases") or []), *(row.get("keywords") or [])]]
    return {
        "sectors": sectors,
        "objectTypes": object_types,
        "sectorTerms": unique(sector_terms, 120),
        "objectTypeTerms": unique(object_terms, 120),
        "searchTerms": unique(sector_terms + object_terms, 200),
    }


def validate_taxonomy_type(taxonomy_type: Any, runtime_kind: str, payload: dict[str, Any] | None = None) -> tuple[str, str]:
    row = resolve_object_type(taxonomy_type, payload)
    if row is None:
        return "", ""
    expected = clean(row.get("runtimeKind"), 24)
    if expected != runtime_kind:
        raise ValueError(f"taxonomy type {row['slug']} requires runtimeKind {expected}, not {runtime_kind}")
    return clean(row.get("slug"), 80), RUNTIME_KIND_TO_ENTITY_TYPE[expected]


def main() -> int:
    payload = load_taxonomy()
    print(json.dumps({
        "valid": True,
        "sectorCount": len(payload["sectors"]),
        "objectTypeCount": len(payload["objectTypes"]),
        "relationCount": len(payload["relations"]),
        "trackMappingCount": len(payload["trackMappings"]),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
