"""Offline proof-contract regression tests; no network or publication."""
import unittest
from copy import deepcopy
from datetime import datetime, timezone

from tools.fallback_evidence_preflight import preflight_alternate_evidence

NOW = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)
BATCH = "crawl-2026-12-08T19:30Z"
REVIEW = {
    "publisher_id": "publisher-independent",
    "target_source_id": "original-source",
    "publisher_url": "https://example.org/",
    "terms_url": "https://example.org/terms",
    "reviewed_at": "2026-12-08T19:00:00Z",
    "reviewer_approved": True,
    "identity_verified": True,
    "robots_allowed": True,
    "usage_allowed": True,
}
OBS = {
    "article_url": "https://example.org/articles/story",
    "crawl_batch_id": BATCH,
    "fetched_at": "2026-12-08T19:30:00Z",
    "published_at": "2026-12-08T18:00:00Z",
    "date_evidence": "publisher_feed",
    "http_status": 200,
    "body_verified": True,
    "waf_challenge": False,
}


class AlternateEvidencePreflightTests(unittest.TestCase):
    def assess(self, observation=None, review=None, batch=BATCH):
        return preflight_alternate_evidence(
            OBS if observation is None else observation,
            REVIEW if review is None else review,
            audit_batch_id=batch, now=NOW,
        )

    def test_complete_attestation_is_still_not_a_right_to_publish(self):
        value = self.assess()
        self.assertEqual(value["reason"], "structurally_complete")
        self.assertTrue(value["shadow_candidate_only"])
        self.assertFalse(value["publisher_rights_verified"])
        self.assertFalse(value["publication_allowed"])
        self.assertFalse(value["original_source_recovered"])

    def test_historical_rows_and_unidentified_batches_fail_closed(self):
        for batch in ("", "older-run", None):
            with self.subTest(batch=batch):
                ob = {**OBS, "crawl_batch_id": batch}
                self.assertEqual(self.assess(ob)["reason"], "batch_unverified")
        self.assertEqual(self.assess(batch="other-run")["reason"], "batch_unverified")

    def test_missing_permission_and_identity_rejected(self):
        for key in ("robots_allowed", "usage_allowed"):
            self.assertEqual(
                self.assess(review={**REVIEW, key: None})["reason"],
                "permission_unverified",
            )
        for key in ("identity_verified", "reviewer_approved"):
            self.assertEqual(
                self.assess(review={**REVIEW, key: False})["reason"],
                "identity_pending",
            )

    def test_same_original_and_alternate_publisher_cannot_match(self):
        review = {**REVIEW, "publisher_id": REVIEW["target_source_id"]}
        self.assertEqual(self.assess(review=review)["reason"], "publisher_identity_mismatch")

    def test_copied_or_non_https_article_url_does_not_prove_identity(self):
        for url in ("https://other.example.org/a", "http://example.org/a",
                    "https://user@example.org/a", "https://example.org:8443/a"):
            with self.subTest(url=url):
                self.assertEqual(
                    self.assess(observation={**OBS, "article_url": url})["reason"],
                    "publisher_identity_mismatch",
                )

    def test_nonpublic_and_malformed_hosts_cannot_be_publisher_evidence(self):
        for host in ("localhost", "127.0.0.1", "192.168.1.8",
                     "10.0.0.5", "169.254.169.254", "host.internal",
                     "host.local", "-bad.example.org", "bad_.example.org"):
            with self.subTest(host=host):
                review = {
                    **REVIEW,
                    "publisher_url": f"https://{host}/",
                    "terms_url": f"https://{host}/terms",
                }
                observation = {**OBS, "article_url": f"https://{host}/article"}
                self.assertEqual(
                    self.assess(observation=observation, review=review)["reason"],
                    "publisher_identity_mismatch",
                )

    def test_terms_evidence_must_belong_to_selected_publisher_host(self):
        for terms in ("https://other.example.org/terms", "http://example.org/terms",
                      "https://example.org:8080/terms", None):
            with self.subTest(terms=terms):
                review = {**REVIEW, "terms_url": terms}
                self.assertEqual(
                    self.assess(review=review)["reason"],
                    "publisher_identity_mismatch",
                )

    def test_waf_and_restricted_responses_never_succeed(self):
        for status in (401, 403, 429):
            self.assertEqual(
                self.assess(observation={**OBS, "http_status": status})["reason"],
                "access_blocked",
            )
        self.assertEqual(
            self.assess(observation={**OBS, "waf_challenge": True})["reason"],
            "access_blocked",
        )
        for partial in (
            {**OBS, "waf_challenge": None},
            {**OBS, "http_status": 500},
            {**OBS, "http_status": None},
        ):
            self.assertEqual(self.assess(observation=partial)["reason"], "access_blocked")

    def test_listing_only_and_unverified_publisher_dates_rejected(self):
        self.assertEqual(
            self.assess(observation={**OBS, "body_verified": False})["reason"],
            "body_unverified",
        )
        for date in (None, "2026-12-08", "bad"):
            self.assertEqual(
                self.assess(observation={**OBS, "published_at": date})["reason"],
                "published_date_unverified",
            )
        self.assertEqual(
            self.assess(observation={**OBS, "date_evidence": "url_path"})["reason"],
            "published_date_unverified",
        )

    def test_stale_or_future_crawl_and_articles_rejected(self):
        for time_value in ("2026-12-01T00:00:00Z", "2026-12-09T00:00:00Z"):
            reason = self.assess(observation={**OBS, "fetched_at": time_value})["reason"]
            self.assertEqual(reason, "crawl_stale")
        self.assertEqual(
            self.assess(observation={**OBS, "published_at": "2026-01-01T00:00:00Z"})["reason"],
            "article_stale",
        )
        self.assertEqual(
            self.assess(observation={**OBS, "published_at": "2026-12-09T00:00:00Z"})["reason"],
            "published_date_future",
        )

    def test_review_must_precede_observed_fetch(self):
        review = {**REVIEW, "reviewed_at": "2026-12-08T19:45:00Z"}
        self.assertEqual(self.assess(review=review)["reason"], "review_after_fetch")

    def test_article_cannot_be_published_after_its_verified_fetch(self):
        observation = {**OBS, "published_at": "2026-12-08T19:40:00Z"}
        self.assertEqual(self.assess(observation=observation)["reason"], "article_after_fetch")

    def test_review_and_publication_before_fetch_remain_shadow_only(self):
        value = self.assess()
        self.assertTrue(value["shadow_candidate_only"])
        self.assertFalse(value["publication_allowed"])

    def test_input_not_mutated(self):
        obs, review = deepcopy(OBS), deepcopy(REVIEW)
        self.assess(obs, review)
        self.assertEqual(obs, OBS)
        self.assertEqual(review, REVIEW)


if __name__ == "__main__":
    unittest.main()
