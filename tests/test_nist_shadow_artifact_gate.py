"""Offline, fake-transport tests for the NIST reviewer artifact safety gate."""
import unittest
from copy import deepcopy
from datetime import timedelta

from tools.nist_live_readonly_audit import collect_nist_readonly_evidence
from tools.nist_shadow_artifact_gate import validate_nist_review_artifact
from tests.test_nist_live_readonly_audit import FakeFetch, NOW

BATCH = "nist-shadow-" + "a" * 32


def report():
    return collect_nist_readonly_evidence(
        fetch=FakeFetch(), now=NOW, batch_id=BATCH,
    )


class NistArtifactGateTests(unittest.TestCase):
    def test_real_contract_fixture_is_reviewable_but_never_publishable(self):
        data = report()
        initial = deepcopy(data)
        summary = validate_nist_review_artifact(data, now=NOW + timedelta(minutes=1))
        self.assertEqual(summary["official_feeds"], 2)
        self.assertEqual(summary["raw_feed_items"], 2)
        self.assertEqual(summary["eligible_metadata_only"], 1)
        self.assertFalse(summary["publication_allowed"])
        self.assertEqual(data, initial)

    def test_top_level_rights_and_publication_flags_never_default_to_true(self):
        for flag in ("bodyVerified", "publisherRightsVerified",
                     "publicationAllowed", "originalSourceRecovered",
                     "productionSourceStatusUpdated"):
            with self.subTest(flag=flag):
                data = report()
                data[flag] = True
                with self.assertRaises(ValueError):
                    validate_nist_review_artifact(data, now=NOW)
                del data[flag]
                with self.assertRaises(ValueError):
                    validate_nist_review_artifact(data, now=NOW)

    def test_no_hidden_body_or_image_fields_in_review_artifact(self):
        for target in ("top", "feed", "item"):
            data = report()
            value = (data if target == "top" else
                     data["feedEvidence"][0] if target == "feed" else
                     data["observations"][0])
            value["description"] = "an unauthorized copied description"
            with self.subTest(target=target), self.assertRaises(ValueError):
                validate_nist_review_artifact(data, now=NOW)

    def test_fresh_batch_and_timestamps_required(self):
        data = report()
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW + timedelta(hours=2))
        data["feedEvidence"][0]["crawlBatchId"] = "nist-shadow-" + "b" * 32
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)
        data = report()
        data["observations"][0]["fetchedAt"] = "2026-01-01T00:00:00Z"
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)

    def test_no_missing_or_unverified_feed(self):
        data = report()
        data["feedEvidence"].pop()
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)
        data = report()
        data["feedEvidence"][0]["httpStatus"] = 403
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)
        data = report()
        data["feedEvidence"][0]["sha256"] = "unverified"
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)

    def test_classification_and_article_identity_have_independent_checks(self):
        data = report()
        data["feedEvidence"][0]["candidateCount"] = 20
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)
        data = report()
        data["observations"][0]["original_url"] = "https://example.org/article"
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)
        data = report()
        data["observations"][0]["title"] = "x" * 800
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)

    def test_original_and_reviewer_flags_remain_false(self):
        for flag in ("article_body_verified", "publication_allowed",
                     "original_source_recovered", "publishedAtVerified",
                     "bodyVerified", "publisherRightsVerified",
                     "publicationAllowed", "originalSourceRecovered"):
            with self.subTest(flag=flag):
                data = report()
                data["observations"][0][flag] = True
                with self.assertRaises(ValueError):
                    validate_nist_review_artifact(data, now=NOW)

    def test_rejects_unspecified_future_date_and_cross_feed_duplicates(self):
        data = report()
        data["observations"][0]["publisher_feed_date"] = "2026-12-10T00:00:00Z"
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)
        data = report()
        data["observations"].append(deepcopy(data["observations"][0]))
        with self.assertRaises(ValueError):
            validate_nist_review_artifact(data, now=NOW)


if __name__ == "__main__":
    unittest.main()
