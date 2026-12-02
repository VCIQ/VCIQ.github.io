#!/usr/bin/env python3
"""Read-only replay from two git snapshots, with the production wrapper stack.

Published new rows are only a lower bound on the original input candidates.
This is a snapshot-derived replay, not a reconstruction of a historical crawl.
No network source is fetched and no tracked snapshot is written.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

try:
    from . import crawl_articles as crawler
    from . import crawl_with_innovation_listing_watchlist as entry
    from . import article_candidate_ledger, migrate_article_entities
    from . import enrich_tracking_snapshot, snapshot_retention
except ImportError:
    import crawl_articles as crawler
    import crawl_with_innovation_listing_watchlist as entry
    import article_candidate_ledger
    import migrate_article_entities
    import enrich_tracking_snapshot
    import snapshot_retention


def load_snapshot(rev: str) -> dict:
    if not rev or rev.startswith("-"):
        raise ValueError("invalid git revision")
    return json.loads(subprocess.check_output(
        ["git", "show", f"{rev}:public/data/articles.json"], cwd=crawler.ROOT
    ))


def url_key(article: dict) -> str:
    return crawler.normalize_url(article["source"]["url"])


def replay(before: dict, after: dict, ledger_path: Path) -> dict:
    ledger_path = article_candidate_ledger.private_ledger_path(ledger_path)
    initial = {url_key(row) for row in before["articles"]}
    actual = {url_key(row) for row in after["articles"]}
    lost = initial - actual
    new = [row for row in after["articles"] if url_key(row) not in initial]
    observed_at = after.get("refreshAudit", {}).get("lastNewsCrawlAt") or after["generatedAt"]
    result = {}

    def run() -> int:
        existing = crawler.prepare_existing_articles(
            crawler.load_existing_payload()["articles"], before.get("generatedAt")
        )
        statuses = copy.deepcopy(after["sourceStatus"])
        retained, ledger = crawler.process_refresh_candidates(
            existing, copy.deepcopy(new), statuses, observed_at
        )
        ledger.finish(retained, "snapshot-derived-shadow-not-published")
        payload = {
            **copy.deepcopy(before), "articles": retained, "articleCount": len(retained),
            "sourceStatus": statuses,
        }
        tracking = json.loads(migrate_article_entities.TRACKING_PATH.read_text())
        migrated, migration_report = migrate_article_entities.migrate(
            payload, tracking,
            company_route_slugs=migrate_article_entities.load_company_route_slugs(),
            remove_invalid_dates=True,
        )
        enriched = enrich_tracking_snapshot.enrich(migrated, tracking)
        final, _ = snapshot_retention.apply_retention(enriched)
        audit = json.loads(ledger_path.read_text())
        article_candidate_ledger.reconcile_snapshot(audit, final, stage="shadow-postprocessing")
        article_candidate_ledger.write_private_ledger(ledger_path, audit)
        final_keys = {url_key(row) for row in final["articles"]}
        quality = crawler.evaluate_quality(
            final["articles"], final["sourceStatus"], crawler.load_config().get("qualityGate", {})
        )
        result.update({
            "mode": "snapshot-derived-shadow",
            "baselineRaw": len(before["articles"]),
            "baselineAfterSourcePolicy": len(existing),
            "knownNew": len(new), "historicalActualRows": len(after["articles"]),
            "historicalLost": len(lost), "crawlerRetained": len(retained),
            "finalRetained": len(final["articles"]),
            "historicalLostRetained": len(lost & final_keys),
            "historicalLostNotRetained": len(lost - final_keys),
            "capacity": crawler.MAX_ARTICLES,
            "qualityPassed": quality["passed"],
            "qualityFailedChecks": [key for key, check in quality["checks"].items()
                                    if not check["passed"]],
            "retentionErrors": snapshot_retention.validate_retention(final),
            "uniqueArticleIds": len({row["id"] for row in final["articles"]}) == len(final["articles"]),
            "migration": migration_report,
            "reconciliation": audit["snapshotReconciliation"],
            "limitations": [
                "original rejected and refreshed-same-URL candidates unavailable",
                "current source policy/configuration applied to historical snapshots",
                "post-refresh source statuses are proxy inputs, not the original run-only statuses",
            ],
        })
        return 0

    with patch.dict(os.environ, {"VCIQ_CANDIDATE_LEDGER": str(ledger_path.resolve())}), \
         patch.object(crawler, "load_existing_payload",
                      side_effect=lambda *a, **kw: copy.deepcopy(before)), \
         patch.object(crawler, "main", side_effect=run):
        entry.main()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    args = parser.parse_args()
    try:
        args.ledger = article_candidate_ledger.private_ledger_path(args.ledger)
    except ValueError as exc:
        parser.error(str(exc))
    result = replay(load_snapshot(args.before), load_snapshot(args.after), args.ledger)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not (result["qualityPassed"] and result["uniqueArticleIds"]
                   and not result["retentionErrors"]))


if __name__ == "__main__":
    raise SystemExit(main())
