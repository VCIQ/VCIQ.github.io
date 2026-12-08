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


if __name__ == "__main__":
    unittest.main()
