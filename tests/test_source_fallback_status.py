"""Offline regression fixtures for fail-closed fallback collection gate."""
import importlib.util
from pathlib import Path
import unittest
from datetime import datetime, timezone

path = Path(__file__).with_name("source-fallback-status-759.py")
spec = importlib.util.spec_from_file_location("fallback_759", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
NOW = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)


def observed(**fields):
    return {
        "robots_allowed": True,
        "usage_allowed": True,
        "source_identity_verified": True,
        "body_accessible": True,
        "published_at": "2026-12-07T09:30:00Z",
        "date_evidence": "publisher_html",
        **fields,
    }


class GateTests(unittest.TestCase):
    def test_recent_source_is_only_shadow_eligible(self):
        result = module.classify_fallback(observed(), now=NOW)
        self.assertEqual(result["state"], "shadow_eligible")
        self.assertFalse(result["publish_allowed"])
        self.assertFalse(result["original_source_recovered"])
        self.assertTrue(result["requires_event_dedup"])

    def test_waf_200_is_not_success(self):
        self.assertEqual(module.classify_fallback(observed(waf_challenge=True), now=NOW)["state"], "waf_challenge")

    def test_robots_and_usage_refusals(self):
        for change in ({"robots_allowed": False}, {"usage_allowed": None}):
            self.assertEqual(module.classify_fallback(observed(**change), now=NOW)["state"], "blocked")

    def test_alias_is_not_verified_media(self):
        self.assertEqual(module.classify_fallback(observed(source_identity_verified=False), now=NOW)["state"], "identity_pending")

    def test_listing_only(self):
        self.assertEqual(module.classify_fallback(observed(body_accessible=False), now=NOW)["state"], "listing_only")

    def test_relative_and_path_date_rejected(self):
        for change in (
            {"published_at": None},
            {"published_at": "2026-12-07"},
            {"date_evidence": "url_path"},
            {"date_evidence": "crawl_time"},
        ):
            self.assertEqual(module.classify_fallback(observed(**change), now=NOW)["state"], "date_unverified")

    def test_stale_is_not_recovered(self):
        value = module.classify_fallback(observed(published_at="2026-08-05T16:02:26Z"), now=NOW)
        self.assertEqual(value["state"], "stale")
        self.assertFalse(value["original_source_recovered"])

    def test_future_date_rejected(self):
        value = module.classify_fallback(observed(published_at="2027-01-01T00:00:00Z"), now=NOW)
        self.assertEqual(value["state"], "date_unverified")

    def test_bad_time_context(self):
        with self.assertRaises(ValueError):
            module.classify_fallback(observed(), now=datetime(2026,12,8))

    def test_aggregate_is_separate_from_original_health(self):
        observations = [
            observed(target_source_id="battery-china", alternate_source_id="bjx",
                     body_accessible=False),
            observed(target_source_id="battery-china", alternate_source_id="chbin",
                     published_at="2026-08-05T16:02:26Z"),
            observed(target_source_id="semi", alternate_source_id="aijishu"),
        ]
        projection = module.project_fallback_coverage(
            observations, now=NOW, known_source_ids={"battery-china", "semi"})
        self.assertEqual(projection["observed"], 3)
        self.assertEqual(projection["shadowEligible"], 1)
        self.assertEqual(projection["states"]["listing_only"], 1)
        self.assertEqual(projection["states"]["stale"], 1)
        self.assertFalse(projection["originalSourceRecoveryUpdated"])
        self.assertFalse(projection["publicationEnabled"])
        self.assertEqual(projection["targets"][0]["alternateSourceIds"], ["bjx", "chbin"])

    def test_unknown_or_same_publisher_not_counted(self):
        projection = module.project_fallback_coverage([
            observed(target_source_id="missing", alternate_source_id="other"),
            observed(target_source_id="semi", alternate_source_id="semi"),
            observed(target_source_id="semi", alternate_source_id="mirror"),
        ], now=NOW, known_source_ids={"semi"})
        self.assertEqual(projection["ignored"], 2)
        self.assertEqual(projection["observed"], 1)

    def test_aggregate_never_leaks_urls_or_titles(self):
        projection = module.project_fallback_coverage([
            observed(target_source_id="semi", alternate_source_id="mirror",
                     title="private title", url="https://private.example/path"),
        ], now=NOW, known_source_ids={"semi"})
        self.assertNotIn("private title", str(projection))
        self.assertNotIn("https://private.example/path", str(projection))


if __name__ == "__main__":
    unittest.main()
