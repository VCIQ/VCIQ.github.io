"""Read-only live replay of the same bounded media-original discovery code.

Prints a diagnostic JSON report. It never writes articles, source health,
source status or the production registry, and never triggers a publication.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path

try:
    from . import crawl_articles as crawler
    from . import venture_media_runtime as runtime
    from .venture_media_transport import PublicTransport
except ImportError:
    import crawl_articles as crawler
    import venture_media_runtime as runtime
    from venture_media_transport import PublicTransport

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", action="append", default=[])
    parser.add_argument("--publisher", choices=["pedaily", "chinaventure", "both"], default="both")
    parser.add_argument("--day", type=date.fromisoformat, default=None)
    args = parser.parse_args()
    companies = runtime.configured_companies()
    requested = set(args.company)
    if requested:
        unknown = requested - {row["company"] for row in companies}
        if unknown:
            parser.error("company is outside the configured watchlist: " + ", ".join(sorted(unknown)))
        companies = [row for row in companies if row["company"] in requested]
    config = json.loads((ROOT / "config/user_tracking.json").read_text(encoding="utf-8"))
    try:
        health = json.loads((ROOT / "public/data/source_health.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        health = {}
    day = args.day or datetime.now(crawler.PUBLICATION_TIMEZONE).date()
    report = {"scope": "read-only-audit", "day": day.isoformat(),
              "publicationEligible": False, "companiesRequested": len(companies), "sources": []}
    for source_id, (publisher, source_url, name) in runtime.ROUTES.items():
        if args.publisher not in {publisher, "both"}:
            continue
        rows = [row for row in config.get("sources", [])
                if "user-source-" + str(row.get("id")) == source_id
                and row.get("url") == source_url and row.get("enabled", True)]
        if len(rows) != 1 or rows[0].get("sourceCategory") != "media":
            raise ValueError("configured-media-route-missing")
        spec = {"id": source_id, "name": name, "sourceUrl": source_url,
                "adapter": "rss", "sourceCategory": "media", "sourceLevel": "待交叉验证",
                "platform": "用户媒体来源", "sector": rows[0].get("sector", "AI / AGI"),
                "region": rows[0].get("region", "全球"), "maxItems": 10}
        decisions: Counter[str] = Counter()
        def audit(*values, **_kwargs):
            decisions[values[4]] += 1
        transport = PublicTransport(max_requests=60)
        articles, receipt = runtime.collect_verified_documents(
            spec, crawler, companies, transport, day, audit=audit
        )
        state = health.get("sources", {}).get(source_id, {})
        report["sources"].append({
            "sourceId": source_id, "publisher": publisher,
            "sourceStateSnapshot": {key: state.get(key) for key in
                                    ["collectionState", "evidenceGrade"]},
            "discovery": receipt, "decisions": dict(decisions),
            "requestCount": transport.request_count, "requests": transport.receipts,
            "verifiedDocuments": [{"sourceId": row["sourceId"], "company": row["company"],
                                   "title": row["title"], "publishedAt": row["publishedAt"],
                                   "source": row["source"], "evidence": row["collectionEvidence"]}
                                  for row in articles],
        })
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
