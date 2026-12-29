"""Read-only CENA acceptance: expose each transport stage, never publish."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
import os
import time

from tools import article_candidate_ledger, article_publication_gate
from tools import cena_official_rss as cena
from tools import crawl_articles as native
from tools import source_evidence


def main():
    spec = next(s for s in native.load_config()["feeds"] if s["id"] == cena.SOURCE_ID)
    agent = os.environ.get("SEC_USER_AGENT", "").strip() or native.DEFAULT_USER_AGENT
    calls = []
    ledger = article_candidate_ledger.CandidateLedger(datetime.now(timezone.utc).isoformat())

    def transport(url, user_agent, cap):
        stage = "robots" if url == cena.ROBOTS else "feed" if url == cena.FEED else "original"
        start = time.monotonic()
        record = {"stage": stage}
        calls.append(record)
        try:
            result = cena.fetch(url, user_agent, cap)
            record.update(ok=True, bytes=len(result))
            return result
        except Exception as exc:
            record.update(ok=False, errorType=type(exc).__name__)
            raise
        finally:
            record["elapsedSeconds"] = round(time.monotonic()-start, 2)
            print(json.dumps(record, ensure_ascii=False), flush=True)

    token = article_candidate_ledger.RAW_ACTIVE.set(ledger)
    try:
        rows, raw, counts = cena.collect(
            spec, agent, make_article=native._external_article,
            infer_sector=native.infer_sector, audit=article_candidate_ledger.record_raw,
            transport=transport,
        )
    except Exception as exc:
        print(json.dumps({"status": "transport-or-source-failed",
                          "errorType": type(exc).__name__, "calls": calls}, ensure_ascii=False))
        return 1
    finally:
        article_candidate_ledger.RAW_ACTIVE.reset(token)
    passed, gate = article_publication_gate.filter_publishable_articles(
        source_evidence.enrich_article_sources(native.repair_media_company_attribution(rows))
    )
    receipt = {
        "status": "candidate-verified" if passed else "no-verified-candidate",
        "publicationAllowed": False, "raw": raw, "reasons": counts,
        "gateCount": len(passed),
        "rawAuditCount": len(ledger.raw_candidates),
        "sectors": dict(Counter(r["sector"] for r in passed)),
        "preciseTimestampCount": sum(bool(r["source"].get("publisherRssPublishedAt")) for r in passed),
        "calls": calls, "gate": gate,
    }
    print(json.dumps(receipt, ensure_ascii=False, indent=2), flush=True)
    return 0 if passed and raw == len(ledger.raw_candidates) and receipt["preciseTimestampCount"] == len(passed) else 1


if __name__ == "__main__":
    raise SystemExit(main())
