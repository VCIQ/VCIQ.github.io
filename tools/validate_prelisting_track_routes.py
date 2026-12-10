#!/usr/bin/env python3
"""Validate the dedicated discovery-route contract for the 42-company watchlist.

This is a deterministic configuration check. It does not fetch articles, promote
candidate events, or write to the public snapshot.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from urllib.parse import parse_qs, urlsplit
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import crawl_with_tracking as tracking
from tools import tracking_taxonomy
from tools.prelisting_company_scope import TARGETS


def validate(config: dict[str, Any]) -> dict[str, Any]:
    tracks = [
        row for row in config.get("tracks", [])
        if isinstance(row, dict) and row.get("slug") in TARGETS
        and row.get("enabled", True) is not False
    ]
    by_slug = {str(row.get("slug")): row for row in tracks}
    errors: list[str] = []
    if set(by_slug) != set(TARGETS):
        errors.append(f"expected target slugs {sorted(TARGETS)}, found {sorted(by_slug)}")

    companies: list[str] = []
    for slug, (expected_name, expected_count) in TARGETS.items():
        row = by_slug.get(slug)
        if not row:
            continue
        if row.get("name") != expected_name:
            errors.append(f"{slug}: unexpected track name {row.get('name')!r}")
        sample = row.get("sampleCompanies") if isinstance(row.get("sampleCompanies"), list) else []
        normalized = {tracking_taxonomy.normalize_term(value) for value in sample}
        normalized.discard("")
        if len(normalized) != expected_count:
            errors.append(f"{slug}: expected {expected_count} unique companies, found {len(normalized)}")
        companies.extend(str(value).strip() for value in sample if str(value).strip())

    if len({tracking_taxonomy.normalize_term(value) for value in companies}) != 42:
        errors.append("the combined pre-listing watchlist must contain exactly 42 unique companies")

    if errors:
        raise ValueError("; ".join(errors))

    # Exercise the actual production enabled-track set, not just the two
    # watchlists. Cross-sector actor suppression otherwise goes undetected.
    generated = tracking_taxonomy.generated_track_sources(
        tracking._enabled_tracks(config), tracking
    )
    generated_by_id = {str(row.get("id")): row for row in generated}
    route_report = {}
    for slug in TARGETS:
        expected_ids = {
            f"user-track-{slug}-{suffix}"
            for suffix in tracking_taxonomy.TRACK_SOURCE_SUFFIXES
        }
        present = expected_ids.intersection(generated_by_id)
        missing = sorted(expected_ids - present)
        route_report[slug] = {
            "expectedRoutes": len(expected_ids),
            "presentRoutes": len(present),
            "missingRoutes": missing,
            "platforms": sorted({
                str(generated_by_id[source_id].get("platform") or "")
                for source_id in present
            }),
        }
        if missing:
            errors.append(f"{slug}: missing generated routes {missing}")
        expected_names = {
            tracking_taxonomy.normalize_term(name)
            for name in by_slug.get(slug, {}).get("sampleCompanies", [])
        }
        query_counts: Counter[str] = Counter()
        for source_id in present:
            spec = generated_by_id[source_id]
            suffix = source_id.rsplit("-", 1)[-1]
            expected_adapter = "toutiao_feed" if suffix == "toutiao" else "rss"
            if not spec.get("url") or spec.get("adapter") != expected_adapter:
                errors.append(f"{source_id}: expected {expected_adapter} route")
            keyword_names = {
                tracking_taxonomy.normalize_term(name) for name in spec.get("keywords", [])
            }
            if keyword_names != expected_names:
                errors.append(f"{source_id}: exact watchlist keyword coverage mismatch")
            if suffix != "toutiao":
                query = parse_qs(urlsplit(spec.get("url") or "").query).get("q", [""])[0]
                names = [
                    tracking_taxonomy.normalize_term(name)
                    for name in re.findall(r'"([^"]+)"', query)
                ]
                if (not 1 <= len(names) <= 16 or len(set(names)) != len(names)
                        or not set(names).issubset(expected_names)):
                    errors.append(f"{source_id}: unbounded or out-of-scope query terms")
                query_counts.update(set(names))
        if any(query_counts[name] != 2 for name in expected_names):
            errors.append(f"{slug}: each company must appear in exactly two search routes")
        route_report[slug]["queryCompanyCoverage"] = sum(
            query_counts[name] > 0 for name in expected_names
        )
        route_report[slug]["minimumQueryRoutesPerCompany"] = min(
            (query_counts[name] for name in expected_names), default=0
        )

    if errors:
        raise ValueError("; ".join(errors))
    return {
        "trackCount": len(TARGETS),
        "companyCount": 42,
        "routeCount": sum(row["presentRoutes"] for row in route_report.values()),
        "routes": route_report,
    }


def main() -> int:
    config = tracking.load_tracking()
    report = validate(config)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
