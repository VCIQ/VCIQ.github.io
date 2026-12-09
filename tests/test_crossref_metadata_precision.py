"""Crossref metadata precision and no-publication offline acceptance tests."""
import unittest
from copy import deepcopy

from tools.crossref_metadata_precision import project_crossref_journal_metadata

BASE = {
    "DOI": "10.1016/j.tsf.2026.141078",
    "title": ["Semiconductor thickness dependent capacitance"],
    "publisher": "Elsevier BV",
    "published": {"date-parts": [[2026, 12]]},
    "type": "journal-article",
    "abstract": "<p>Copyrighted abstract: do not copy</p>",
    "author": [{"given": "Private", "family": "Researcher"}],
}


class CrossrefMetadataPrecisionTests(unittest.TestCase):
    def test_month_precision_is_never_fabricated_as_day(self):
        row = project_crossref_journal_metadata(BASE)
        self.assertEqual(row["published"], "2026-12")
        self.assertEqual(row["date_precision"], "month")
        self.assertFalse(row["day_precision_available"])
        self.assertNotIn("abstract", row)
        self.assertNotIn("author", row)
        self.assertEqual(row["doi_url"], "https://doi.org/10.1016/j.tsf.2026.141078")
        self.assertTrue(row["metadata_only"])
        self.assertFalse(row["publication_allowed"])
        self.assertFalse(row["publisher_rights_verified"])
        self.assertFalse(row["original_source_recovered"])

    def test_year_and_day_precision(self):
        for parts, expected, precision in (
            ([2026], "2026", "year"),
            ([2026, 12, 8], "2026-12-08", "day"),
        ):
            with self.subTest(parts=parts):
                row = project_crossref_journal_metadata({
                    **BASE, "published": {"date-parts": [parts]}
                })
                self.assertEqual(row["published"], expected)
                self.assertEqual(row["date_precision"], precision)
                self.assertEqual(row["day_precision_available"], precision == "day")
                self.assertFalse(row["publication_allowed"])

    def test_bad_or_ambiguous_dates_rejected(self):
        for val in (
            None, {}, {"date-parts": []}, {"date-parts": [[2026, 13]]},
            {"date-parts": [[2026, 2, 30]]}, {"date-parts": [[2026, 12, 0]]},
            {"date-parts": [[2026, True]]},
            {"date-parts": [[2026, 12], [2026, 11]]},
        ):
            with self.subTest(val=val):
                self.assertIsNone(project_crossref_journal_metadata({**BASE, "published": val}))

    def test_non_journal_ambiguous_publisher_or_bad_doi_rejected(self):
        self.assertIsNone(project_crossref_journal_metadata({**BASE, "type": "other"}))
        self.assertIsNone(project_crossref_journal_metadata({**BASE, "publisher": ""}))
        self.assertIsNone(project_crossref_journal_metadata({**BASE, "title": []}))
        for doi in ("example", "10.1234/", "10.1234/invalid whitespace", "http://doi.org/10.1234/abc"):
            self.assertIsNone(project_crossref_journal_metadata({**BASE, "DOI": doi}))

    def test_projection_does_not_mutate_api_record_or_copy_fulltext(self):
        raw = deepcopy(BASE)
        row = project_crossref_journal_metadata(raw)
        self.assertEqual(raw, BASE)
        self.assertEqual(set(row), {
            "source", "doi", "title", "publisher", "published", "date_precision",
            "doi_url", "metadata_only", "day_precision_available",
            "publisher_rights_verified", "publication_allowed",
            "original_source_recovered",
        })


if __name__ == "__main__":
    unittest.main()
