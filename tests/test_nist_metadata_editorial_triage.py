"""Network-free NIST editorial triage regressions, including real title shapes.

The seven title/date combinations below are synthetic audit fixtures modeled
on the 2026-12-09 GitHub Actions metadata review; no protected content or
production data is copied.
"""
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone

from tools.nist_live_readonly_audit import collect_nist_readonly_evidence
from tools.nist_metadata_editorial_triage import triage_nist_metadata
from tests.test_nist_live_readonly_audit import FakeFetch, NOW

AUDIT_BATCH = "nist-shadow-" + "b" * 32
TRIAGE_NOW = datetime(2026, 12, 9, 16, tzinfo=timezone.utc)

TITLE_DATE_KIND = (
    ("Finalization of CHIPS R&D Award with GlobalFoundries", "2026-12-09", "government_research_award_finalized"),
    ("Direct Funding Agreement with Rogue Valley Microdevices", "2026-12-08", "government_funding_agreement"),
    ("Finalization of CHIPS R&D Award with Diraq", "2026-11-24", "government_research_award_finalized"),
    ("Finalization of CHIPS R&D Award with Atom Computing", "2026-11-13", "government_research_award_finalized"),
    ("NIST Low-Uncertainty Broadband Antenna Gain Calibrations", "2026-10-29", "technical_metrology_service"),
    ("Letters of Intent With 4 Companies for R&D Awards for Semiconductors", "2026-10-22", "government_award_intent_not_final"),
    ("GlobalFoundries Amend Existing CHIPS Program Award for Silicon Photonics", "2026-10-14", "government_award_amendment_not_new_round"),
)


def seeded_audit():
    data = collect_nist_readonly_evidence(
        fetch=FakeFetch(), now=NOW, batch_id=AUDIT_BATCH,
    )
    template = data["observations"][0]
    rows = []
    for n, (title, published, _) in enumerate(TITLE_DATE_KIND):
        item = deepcopy(template)
        item["title"] = title
        item["original_url"] = (
            f"https://www.nist.gov/news-events/news/2026/12/triage-case-{n}"
        )
        item["publisher_feed_date"] = published + "T12:00:00+00:00"
        item["collection_endpoints"] = ["nist-electronics", "nist-energy"] if n == 5 else ["nist-electronics"]
        rows.append(item)
    data["observations"] = rows
    data["feedEvidence"][0]["candidateCount"] = 7
    data["feedEvidence"][0]["classificationCounts"] = {"shadow_metadata_only": 7}
    data["feedEvidence"][1]["candidateCount"] = 1
    data["feedEvidence"][1]["classificationCounts"] = {"shadow_metadata_only": 1}
    return data


class NistTriageTests(unittest.TestCase):
    def test_seven_items_reconcile_into_recency_buckets(self):
        result = triage_nist_metadata(seeded_audit(), now=TRIAGE_NOW)
        self.assertEqual(len(result["items"]), 7)
        self.assertEqual(result["counts_by_freshness"], {
            "recent_0_7_days": 2,
            "background_8_30_days": 2,
            "archive_31_plus_days": 3,
        })
        self.assertEqual(result["counts_by_priority"], {
            "priority_human_review": 2,
            "background_human_review": 2,
            "archive_or_manual_only": 2,
            "low_investment_relevance": 1,
        })
        self.assertFalse(result["publication_allowed"])
        self.assertFalse(result["public_channel_updated"])
        self.assertFalse(result["production_articles_updated"])

    def test_real_title_shapes_not_mislabeled_as_private_equity_rounds(self):
        result = triage_nist_metadata(seeded_audit(), now=TRIAGE_NOW)
        for row, (_, _, expected) in zip(result["items"], TITLE_DATE_KIND):
            self.assertEqual(row["event_kind"], expected)
            self.assertIs(row["vc_financing_round"], False)
            self.assertIs(row["owner_publication_approved"], False)
            self.assertIs(row["publication_allowed"], False)
            self.assertIs(row["source_page_body_verified"], False)

    def test_letters_of_intent_not_claimed_finalized(self):
        result = triage_nist_metadata(seeded_audit(), now=TRIAGE_NOW)
        match = [x for x in result["items"] if "Letters of Intent" in x["title"]]
        self.assertEqual(len(match), 1)
        self.assertEqual(match[0]["event_kind"], "government_award_intent_not_final")
        self.assertEqual(match[0]["relevance_priority"], "archive_or_manual_only")

    def test_without_site_baseline_duplicate_status_is_unknown(self):
        result = triage_nist_metadata(seeded_audit(), now=TRIAGE_NOW)
        self.assertFalse(result["site_baseline_supplied"])
        self.assertTrue(all(
            x["site_duplicate_status"] == "site_baseline_not_checked"
            for x in result["items"]
        ))

    def test_explicit_site_baseline_detects_known_duplicates_not_certifies_absences(self):
        audit = seeded_audit()
        known_url = audit["observations"][0]["original_url"]
        result = triage_nist_metadata(
            audit, now=TRIAGE_NOW, existing_article_urls={known_url},
        )
        self.assertTrue(result["site_baseline_supplied"])
        self.assertEqual(result["items"][0]["site_duplicate_status"], "known_site_duplicate")
        self.assertTrue(all(
            x["site_duplicate_status"] == "not_found_in_supplied_baseline_not_proof"
            for x in result["items"][1:]
        ))

    def test_reject_non_audited_flags_and_unexpected_content(self):
        for key in ("publicationAllowed", "publisherRightsVerified"):
            audit = seeded_audit()
            audit[key] = True
            with self.assertRaises(ValueError):
                triage_nist_metadata(audit, now=TRIAGE_NOW)
        audit = seeded_audit()
        audit["observations"][0]["description"] = "copyrighted body"
        with self.assertRaises(ValueError):
            triage_nist_metadata(audit, now=TRIAGE_NOW)

    def test_expired_and_future_audits_cannot_be_used_as_current(self):
        audit = seeded_audit()
        with self.assertRaises(ValueError):
            triage_nist_metadata(audit, now=TRIAGE_NOW + timedelta(days=8))
        with self.assertRaises(ValueError):
            triage_nist_metadata(audit, now=NOW - timedelta(hours=1))

    def test_cannot_claim_independent_page_date_or_license_from_rss(self):
        summary = triage_nist_metadata(seeded_audit(), now=TRIAGE_NOW)
        for item in summary["items"]:
            self.assertIs(item["source_page_date_independently_verified"], False)
            self.assertIs(item["item_rights_independently_verified"], False)
            self.assertIs(item["publication_allowed"], False)
        self.assertIn("verify_item_specific_copyright_and_attribution",
                      summary["required_before_any_publication"])


if __name__ == "__main__":
    unittest.main()
