"""Crossref factual metadata projection, not news or RSS publication (#764).

Pure offline parsing. Never fetch, publish, store abstracts, or attribute a
third-party DOI to an original media source. Caller must assess actual rights.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any
from urllib.parse import quote

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/[^\s<>\x00-\x1f]+$", re.IGNORECASE)


def _date_parts(raw: Any) -> tuple[str, str] | None:
    """Preserve exactly the date precision supplied by the publisher."""
    if not isinstance(raw, dict):
        return None
    parts = raw.get("date-parts")
    if not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], list):
        return None
    values = parts[0]
    if not 1 <= len(values) <= 3 or any(type(v) is not int for v in values):
        return None
    try:
        year = values[0]
        if not 1000 <= year <= 9999:
            return None
        if len(values) == 1:
            return f"{year:04d}", "year"
        month = values[1]
        if len(values) == 2:
            date(year, month, 1)
            return f"{year:04d}-{month:02d}", "month"
        day = values[2]
        date(year, month, day)
        return f"{year:04d}-{month:02d}-{day:02d}", "day"
    except (ValueError, TypeError, IndexError):
        return None


def project_crossref_journal_metadata(work: dict[str, Any]) -> dict[str, Any] | None:
    """Return a minimal DOI-backed journal record, or None on invalid input.

    No abstract, full text, author profile or inferred publication day is
    copied. Even day-level precision is Crossref-reported, not independent
    verification of the publisher's actual release day or rights.
    """
    if not isinstance(work, dict) or work.get("type") != "journal-article":
        return None
    doi = work.get("DOI")
    titles = work.get("title")
    publisher = work.get("publisher")
    published = _date_parts(work.get("published"))
    if (not isinstance(doi, str) or not DOI_PATTERN.fullmatch(doi)
            or not isinstance(titles, list) or not titles
            or not isinstance(titles[0], str) or not titles[0].strip()
            or not isinstance(publisher, str) or not publisher.strip()
            or published is None):
        return None
    doi = doi.strip()
    published_value, precision = published
    return {
        "source": "crossref-metadata",
        "doi": doi,
        "title": titles[0].strip(),
        "publisher": publisher.strip(),
        "published": published_value,
        "date_precision": precision,
        "doi_url": "https://doi.org/" + quote(doi, safe="/-._~()"),
        "metadata_only": True,
        "day_precision_available": precision == "day",
        "publisher_rights_verified": False,
        "publication_allowed": False,
        "original_source_recovered": False,
    }
