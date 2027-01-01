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
    projection = {
        "schemaVersion": 1,
        "revision": incoming_revision,
        "description": current.get("description", ""),
        "sectors": value["sectors"],
        "objectTypes": value["objectTypes"],
        "relations": value["relations"],
        # Track mappings are public-pipeline policy, not owned by the private
        # taxonomy registry. Never replace them from an upstream taxonomy push.
        "trackMappings": current.get("trackMappings", {}),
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
