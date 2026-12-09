"""Offline NIST RSS feed classification tests; no network, no publication."""
import unittest
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from tools.nist_official_rss_shadow import (
    FEEDS, merge_nist_shadow_reports, project_nist_rss_shadow,
)

NOW = datetime(2026, 12, 9, 4, 30, tzinfo=timezone.utc)
ELECTRONICS = "https://www.nist.gov/news-events/electronics/rss.xml"
ENERGY = "https://www.nist.gov/news-events/energy/rss.xml"
NEWS = "https://www.nist.gov/news-events/news/2026/12/nist-semiconductor-announcement"


def rss(*items: tuple[str, str, str]) -> bytes:
    nodes = []
    for title, url, pub_date in items:
        nodes.append(
            f"<item><title>{escape(title)}</title>"
            f"<link>{escape(url)}</link>"
            f"<pubDate>{escape(pub_date)}</pubDate>"
            "<description>Copyrightable body is excluded.</description></item>"
        )
    return ("<rss version='2.0'><channel><title>NIST</title>"
            + "".join(nodes) + "</channel></rss>").encode("utf-8")


VALID = ("NIST semiconductor announcement", NEWS, "Tue, 08 Dec 2026 12:00:00 +0000")


def projection(xml, feed=ELECTRONICS, **kwargs):
    return project_nist_rss_shadow(
        xml, feed, now=NOW,
        http_status=kwargs.pop("http_status", 200),
        waf_challenge=kwargs.pop("waf_challenge", False),
        **kwargs,
    )


class NistShadowFeedTests(unittest.TestCase):
    def test_one_valid_news_stays_metadata_only(self):
        result = projection(rss(VALID))
        self.assertEqual(result["classification_counts"], {"shadow_metadata_only": 1})
        self.assertEqual(len(result["observations"]), 1)
        row = result["observations"][0]
        self.assertEqual(row["publisher_source_id"], "nist-official-news")
        self.assertEqual(row["original_url"], NEWS)
        self.assertEqual(row["publisher_feed_date"], "2026-12-08T12:00:00+00:00")
        self.assertEqual(row["date_evidence"], "publisher_feed")
        self.assertFalse(row["article_body_verified"])
        self.assertFalse(row["publisher_rights_verified"])
        self.assertFalse(row["publication_allowed"])
        self.assertFalse(row["original_source_recovered"])
        self.assertNotIn("description", row)

    def test_feed_events_and_future_news_are_excluded(self):
        event = ("2027 NIST workshop",
                 "https://www.nist.gov/news-events/events/2027/02/workshop",
                 "Wed, 24 Feb 2027 00:00:00 -0500")
        future = ("Unreleased news",
                  "https://www.nist.gov/news-events/news/2026/12/future",
                  "Thu, 10 Dec 2026 12:00:00 +0000")
        result = projection(rss(VALID, event, future))
        self.assertEqual(result["classification_counts"], {
            "shadow_metadata_only": 1, "event_not_news": 1, "future_feed_date": 1,
        })
        self.assertEqual(len(result["observations"]), 1)

    def test_stale_missing_date_and_non_nist_links_rejected(self):
        stale = ("Old news", "https://www.nist.gov/news-events/news/2025/11/old",
                 "Sat, 08 Nov 2025 12:00:00 +0000")
        no_date = ("Missing date", "https://www.nist.gov/news-events/news/2026/12/empty", "")
        wrong_host = ("External site", "https://attacker.example/news-events/news/2026/12/x",
                      "Tue, 08 Dec 2026 12:00:00 +0000")
        result = projection(rss(stale, no_date, wrong_host))
        self.assertEqual(result["observations"], [])
        self.assertEqual(result["classification_counts"], {
            "stale": 1, "missing_feed_date": 1, "untrusted_article_url": 1,
        })

    def test_duplicate_in_one_feed_is_not_republished(self):
        result = projection(rss(VALID, VALID))
        self.assertEqual(len(result["observations"]), 1)
        self.assertEqual(result["classification_counts"]["duplicate"], 1)

    def test_explicit_feed_and_status_allowlist(self):
        data = rss(VALID)
        for url in ("https://www.nist.gov/news-events/events/rss.xml",
                    "http://www.nist.gov/news-events/electronics/rss.xml",
                    "https://example.org/news-events/electronics/rss.xml"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                projection(data, url)
        for status in (0, 403, 429, 500):
            with self.subTest(status=status), self.assertRaises(ValueError):
                projection(data, http_status=status)
        with self.assertRaises(ValueError):
            projection(data, waf_challenge=True)
        with self.assertRaises(ValueError):
            projection(data, waf_challenge=None)

    def test_malformed_and_entity_payloads_rejected(self):
        for payload in (
            b"", b"not xml", b"<feed><item /></feed>",
            b"<!DOCTYPE rss [<!ENTITY spy 'x'>]><rss><channel /></rss>",
            b"<rss><channel /></rss>" + b"x" * 260000,
        ):
            with self.subTest(payload=payload[:32]), self.assertRaises(ValueError):
                projection(payload)

    def test_cross_feed_duplicate_shares_publisher_not_original_media(self):
        first = projection(rss(VALID), ELECTRONICS)
        second = projection(rss(VALID), ENERGY)
        merged = merge_nist_shadow_reports([first, second])
        self.assertEqual(len(merged["observations"]), 1)
        self.assertEqual(merged["observations"][0]["collection_endpoints"],
                         ["nist-electronics", "nist-energy"])
        self.assertFalse(merged["publication_allowed"])

    def test_cross_feed_conflicting_dates_quarantined(self):
        first = projection(rss(VALID), ELECTRONICS)
        other = (VALID[0], VALID[1], "Mon, 07 Dec 2026 12:00:00 +0000")
        second = projection(rss(other), ENERGY)
        merged = merge_nist_shadow_reports([first, second])
        self.assertEqual(merged["observations"], [])
        self.assertEqual(merged["conflicting_article_urls"], [NEWS])
        self.assertFalse(merged["original_source_recovered"])


if __name__ == "__main__":
    unittest.main()
