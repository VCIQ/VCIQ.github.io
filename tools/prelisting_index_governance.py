"""Bind an index to exact governance inputs, not just its article snapshot.

This is a version check, not a publication decision. The terminal publisher
must still independently apply the current rules before writing the index.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "config/prelisting_index_governance.json"


def governance_sha256(root: Path = ROOT, *, include_health: bool = True) -> str:
    return governance_sha256_from_reader(lambda path: (root / path).read_bytes(),
                                         include_health=include_health)


def governance_sha256_from_reader(read_bytes, *, include_health: bool = True) -> str:
    """Hash exact versioned bytes, including a previously deployed Git tree."""
    manifest = read_bytes(MANIFEST)
    paths = json.loads(manifest)
    if (not isinstance(paths, list) or not paths or paths != sorted(set(paths))
            or any(not isinstance(path, str) or not (
                path.startswith("config/") or path == "public/data/source_health.json"
            ) or not path.endswith(".json") or ".." in path.split("/")
                   for path in paths)):
        raise ValueError("invalid governance input manifest")
    h = hashlib.sha256()
    for path in [MANIFEST, *paths]:
        if not include_health and path == "public/data/source_health.json":
            continue
        digest = hashlib.sha256(read_bytes(path)).hexdigest()
        h.update(f"{path}:{digest}\n".encode("utf-8"))
    return h.hexdigest()
