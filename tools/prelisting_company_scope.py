"""Exact, bounded company attribution for the configured 42-company scope.

Title mentions describe discovery evidence only; they never establish entity
identity, financing truth, or eligibility for publication.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {"track-jq5v2n": ("拟上市重点企业", 20),
           "track-6l9y0y": ("拟上市观察企业", 22)}


def normalize(value: Any) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold() if isinstance(value, str) else ""


def companies_for(config: dict, registry: dict | None = None) -> list[dict]:
    tracks = config.get("tracks")
    if not isinstance(tracks, list):
        raise ValueError("missing-tracking-config")
    registry_rows = (registry or {}).get("companies", [])
    if not isinstance(registry_rows, list):
        raise ValueError("invalid-company-registry")
    result, seen = [], set()
    for slug, (label, count) in TARGETS.items():
        rows = [r for r in tracks if isinstance(r, dict) and r.get("slug") == slug]
        if len(rows) != 1 or rows[0].get("enabled", True) is False or rows[0].get("name") != label:
            raise ValueError("invalid-prelisting-track")
        names = rows[0].get("sampleCompanies")
        if not isinstance(names, list) or len(names) != count:
            raise ValueError("invalid-prelisting-company-count")
        for name in names:
            key = normalize(name)
            if not key or key in seen:
                raise ValueError("duplicate-or-invalid-prelisting-company")
            seen.add(key)
            matches = [r for r in registry_rows if isinstance(r, dict) and key in {
                normalize(r.get("name")), *[normalize(a) for a in r.get("aliases", [])
                                           if isinstance(a, str)]}]
            # Ambiguous registry matches cannot supply an identity or aliases.
            match = matches[0] if len(matches) == 1 else {}
            aliases = {name, *[a for a in match.get("aliases", []) if isinstance(a, str)]}
            company_slug = match.get("slug")
            if not isinstance(company_slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", company_slug):
                company_slug = None
            result.append({"company": name, "companySlug": company_slug,
                           "trackSlug": slug, "trackName": label,
                           "aliases": sorted(aliases, key=normalize)})
    return result


@lru_cache(maxsize=1)
def configured_companies() -> tuple[dict, ...]:
    config = json.loads((ROOT / "config/user_tracking.json").read_text(encoding="utf-8"))
    registry = json.loads((ROOT / "config/company_registry.json").read_text(encoding="utf-8"))
    return tuple(companies_for(config, registry))


def title_company_mentions(title: str, companies: list[dict] | tuple[dict, ...]) -> list[str]:
    """Record literal mentions, with ASCII word boundaries and no fuzzy match."""
    value = normalize(title)
    result = []
    for company in companies:
        for alias in company["aliases"]:
            term = normalize(alias)
            if not term or len(term) < 3:
                continue
            if term.isascii():
                # Short acronyms are unsafe discovery attributions.
                matched = len(term) >= 4 and re.search(
                    r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", value
                ) is not None
            else:
                matched = term in value
            if matched:
                result.append(company["company"])
                break
    return sorted(result)


def classified_company(row: dict, companies: list[dict] | tuple[dict, ...]) -> str | None:
    """Use exact structured identity only, not title or candidate entity guesses."""
    slug, name = row.get("companySlug"), normalize(row.get("company"))
    slug_matches = {r["company"] for r in companies if slug and r["companySlug"] == slug}
    name_matches = {r["company"] for r in companies
                    if name and name in {normalize(a) for a in r["aliases"]}}
    if slug and name_matches and any(r["company"] in name_matches
            and r["companySlug"] and r["companySlug"] != slug for r in companies):
        return None
    if slug_matches and name_matches and slug_matches != name_matches:
        return None
    matches = slug_matches or name_matches
    return next(iter(matches)) if len(matches) == 1 else None
