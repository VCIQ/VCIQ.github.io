"""Private governed capture and deterministic post-core candidate preparation.

Nothing here publishes an index or changes the core snapshot. The result is
still provisional until the terminal snapshot, current withdrawal/source
rules and event deduplication have been independently checked.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy

from . import (
    article_publication_gate, crawl_articles, crawl_with_wechat_registry,
    enrich_tracking_snapshot, migrate_article_entities, source_evidence,
)
from .prelisting_company_scope import classified_company


def _identity(row: dict) -> tuple:
    return (row.get("id"), row.get("sourceId"), row.get("source", {}).get("url"),
            row.get("publishedAt"))


def _checked_core(capture: dict, snapshot_bytes: bytes) -> dict:
    if (capture.get("coreSnapshotSha256") != hashlib.sha256(snapshot_bytes).hexdigest()
            or not isinstance(capture.get("rows"), list)
            or not capture.get("observedAt")):
        raise ValueError("private capture does not match the core snapshot")
    payload = json.loads(snapshot_bytes)
    articles = payload.get("articles")
    if (not isinstance(articles, list) or payload.get("articleCount") != len(articles)
            or payload.get("qualityGate", {}).get("passed") is not True):
        raise ValueError("private capture requires a quality-passed core snapshot")
    return payload


def governed_entrypoint(mode: str):
    if mode == "full":
        return crawl_with_wechat_registry
    if mode == "frequent":
        from . import crawl_with_innovation_listing_watchlist
        return crawl_with_innovation_listing_watchlist
    raise ValueError("unknown governed refresh mode")


def capture_governed_refresh(mode: str, *, strict: bool = True) -> tuple[int, dict, bytes]:
    """Run the same entrypoint as the selected production refresh.

    Use package imports so that the context variable and the installed
    production wrappers refer to the very same crawler module. Existing CLI
    arguments remain authoritative. Call only from a dedicated refresh process.
    A failed crawl never returns candidate rows or a reusable digest.
    """
    entrypoint = governed_entrypoint(mode)
    with crawl_articles.capture_prelisting_capacity(strict=strict) as capture:
        code = entrypoint.main()
        if code != 0:
            capture.clear()
            return code, {}, b""
        try:
            snapshot_bytes = crawl_articles.OUTPUT_PATH.read_bytes()
            _checked_core(capture, snapshot_bytes)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            if strict:
                raise
            return code, {}, b""
        return code, deepcopy(capture), snapshot_bytes


def prepare_capacity_rows(capture: dict, core_bytes: bytes, *, tracking: dict,
                          company_route_slugs: set[str], companies) -> dict:
    """Reapply real migration/enrichment and ordinary publication gate.

    Current core rows can corroborate candidates, but no rejected raw
    discovery rows are accepted as evidence. Do not extend the historical
    signed-WeChat exception to the extra rows. Require original identity
    after correction. Do not attach a terminal digest or publish this object.
    """
    payload = _checked_core(capture, core_bytes)
    core_keys = {_identity(row) for row in payload["articles"]}
    candidates = [row for row in capture["rows"]
                  if _identity(row) not in core_keys
                  and classified_company(row, companies)]
    candidate_keys = {_identity(row) for row in candidates}
    combined = deepcopy(payload)
    combined["articles"].extend(deepcopy(candidates))
    combined["articleCount"] = len(combined["articles"])
    migrated, _ = migrate_article_entities.migrate(
        combined, tracking, company_route_slugs=company_route_slugs,
        remove_invalid_dates=True,
    )
    enriched = enrich_tracking_snapshot.enrich(migrated, tracking)
    eligible = [row for row in enriched["articles"]
                if crawl_with_wechat_registry._publishable_article(row)]
    eligible = source_evidence.enrich_article_sources(eligible)
    approved, _ = article_publication_gate.filter_publishable_articles(eligible)
    rows = [row for row in approved if _identity(row) in candidate_keys
            and classified_company(row, companies)]
    return {"coreSnapshotSha256": capture["coreSnapshotSha256"],
            "observedAt": capture["observedAt"], "rows": rows}
