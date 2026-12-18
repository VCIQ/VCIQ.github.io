"""Pure selection for the independent 42-company publication index.

The caller must supply only complete, current-gate-approved article rows
from the last capacity boundary, or historical publications independently
revalidated under the same rules. Raw discovery candidates, audit-ledger
metadata and a historic URL alone are not valid inputs. This module does
not change the global snapshot, perform network I/O or publish anything.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable
from urllib.parse import urlsplit

from .crawl_articles import validate_article
from .prelisting_company_scope import ROOT, classified_company
from .snapshot_retention import article_sort_key, canonical_article_url

WINDOW_DAYS = 45
# A hard safety ceiling, not a ranking or source admission rule. Exceeding
# it must stop the index build rather than silently drop eligible companies.
MAX_ROWS = 42 * 100
MAX_BYTES = 8 * 1024 * 1024


def reviewed_stale_event_holds(as_of: date, *, path: Path = ROOT /
                               "config/prelisting_index_event_date_reviews.json") -> tuple[set[str], set[str]]:
    """Exact reviewed old-event exclusions for this index only.

    A later listing or repeat observation must not turn a documented old event
    into new news. Keep the original publishedAt unchanged. This is not a source
    ban or a withdrawal claim; unrelated articles from the same source remain
    eligible. A known document stays held even if its title or metadata changes.
    """
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schemaVersion") != 1 or not isinstance(value.get("reviews"), list):
        raise ValueError("invalid independent-index event-date reviews")
    ids, urls, seen_ids, seen_urls = set(), set(), set(), set()
    for review in value["reviews"]:
        try:
            article_id, url = review["articleId"], review["sourceUrl"]
            event_date = date.fromisoformat(review["eventDateUpperBound"])
            evidence = review["evidenceUrls"]
            if (not all(isinstance(review[k], str) and review[k].strip()
                        for k in ("articleId", "sourceId", "sourceUrl", "title", "reason"))
                    or not isinstance(evidence, list) or not evidence
                    or not all(isinstance(link, str) for link in evidence)):
                raise ValueError("invalid review fields")
            for link in [url, *evidence]:
                parsed = urlsplit(link)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                    raise ValueError("invalid review original/evidence URL")
            canonical = canonical_article_url({"source": {"url": url}})
            if not canonical or article_id in seen_ids or canonical in seen_urls:
                raise ValueError("duplicate review identity")
            seen_ids.add(article_id)
            seen_urls.add(canonical)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError("invalid independent-index event-date review") from exc
        if event_date < as_of - timedelta(days=WINDOW_DAYS):
            ids.add(article_id)
            urls.add(url)
    return ids, urls


def _key(row: dict) -> tuple[str, str]:
    return str(row.get("id", "")), canonical_article_url(row)


def _valid(row: dict, as_of: date, companies, blocked_ids, blocked_urls,
           disabled_sources) -> str | None:
    try:
        article_id, url = _key(row)
        parsed = urlsplit(row["source"]["url"])
        published = date.fromisoformat(row["publishedAt"])
        if (not article_id or not parsed.hostname or parsed.username or parsed.password
                or parsed.scheme not in {"https", "http"}
                or article_id in blocked_ids or url in blocked_urls
                or row.get("sourceId") in disabled_sources
                or not as_of - timedelta(days=WINDOW_DAYS) <= published <= as_of
                or validate_article(row)):
            return None
        return classified_company(row, companies)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None


def build_index(snapshot_bytes: bytes, *, approved_capacity_rows: Iterable[dict],
                revalidated_history: Iterable[dict] = (), companies,
                as_of: date, governance_sha256: str, blocked_ids: Iterable[str] = (),
                blocked_urls: Iterable[str] = (),
                disabled_sources: Iterable[str] = ()) -> dict:
    """Bind to a checked snapshot; prefer its current row over any history.

    `approved_capacity_rows` excludes everything rejected before capacity.
    `revalidated_history` is deliberately separate and must never be filled
    from raw historic audit rows or merely because a row vanished. A caller
    must prove prior publication, current eligibility and no withdrawal.
    Explicit removals also apply to snapshot rows (fail closed for the index).
    The main article array is never mutated or used as an output target.
    """
    if not re.fullmatch(r"[0-9a-f]{64}", governance_sha256):
        raise ValueError("index requires verified governance version")
    snapshot = json.loads(snapshot_bytes)
    articles = snapshot.get("articles")
    if (not isinstance(articles, list) or snapshot.get("articleCount") != len(articles)
            or snapshot.get("qualityGate", {}).get("passed") is not True):
        raise ValueError("index requires a quality-passed final snapshot")
    names = {row["company"]: row["trackSlug"] for row in companies}
    if len(names) != 42:
        raise ValueError("index requires exactly the approved 42 companies")
    blocked_ids = set(blocked_ids)
    blocked_urls = {canonical_article_url({"source": {"url": url}})
                    for url in blocked_urls}
    disabled_sources = set(disabled_sources)
    # Reserve every current snapshot identity independently of display
    # selection. A snapshot row skipped as a duplicate can still own a
    # different ID, original URL or cluster. The frontend checks all of
    # these against the entire current snapshot, not just selected rows.
    current_keys = [_key(row) for row in articles]
    current_ids = {key[0] for key in current_keys}
    current_urls = {key[1] for key in current_keys}
    current_clusters = {row["eventClusterId"] for row in articles
                        if row.get("eventClusterId")}
    seen_ids, seen_urls, seen_clusters = set(), set(), set()
    rows = []
    # A current non-company row also supersedes a historical company row of
    # the same identity, e.g. after an attribution correction.
    for origin, candidates in (("snapshot", articles),
                               ("capacity", approved_capacity_rows),
                               ("history", revalidated_history)):
        for row in sorted(candidates, key=article_sort_key, reverse=True):
            article_id, url = _key(row)
            cluster = row.get("eventClusterId")
            if origin != "snapshot" and (
                    article_id in current_ids or url in current_urls
                    or (cluster and cluster in current_clusters)):
                continue
            if (article_id in seen_ids or url in seen_urls
                    or (cluster and cluster in seen_clusters)):
                continue
            # Reserve current identities even if expired or reclassified.
            if origin == "snapshot":
                seen_ids.add(article_id)
                seen_urls.add(url)
                if cluster:
                    seen_clusters.add(cluster)
            company = _valid(row, as_of, companies, blocked_ids, blocked_urls,
                             disabled_sources)
            if not company:
                continue
            seen_ids.add(article_id)
            seen_urls.add(url)
            if cluster:
                seen_clusters.add(cluster)
            rows.append({"company": company, "trackSlug": names[company],
                         "origin": origin, "article": row})
    if len(rows) > MAX_ROWS:
        raise ValueError("independent index exceeds row safety ceiling")
    rows.sort(key=lambda row: article_sort_key(row["article"]), reverse=True)
    result = {"schemaVersion": 2, "windowDays": WINDOW_DAYS,
              "governanceSha256": governance_sha256,
              "asOf": as_of.isoformat(), "companyCount": len(names),
              "snapshotSha256": hashlib.sha256(snapshot_bytes).hexdigest(),
              "snapshotGeneratedAt": snapshot.get("generatedAt"),
              "articleCount": len(rows), "rows": rows}
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
        raise ValueError("independent index exceeds byte safety ceiling")
    return result
