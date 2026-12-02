import unittest
from datetime import date

from tools.audit_deepseek_changelog import inspect_changelog


def heading(tag, anchor, text):
    return f'<{tag} id="{anchor}">{text}<a href="#{anchor}">\u200b</a></{tag}>'


DAY = heading("h2", "date-2026-11-13", "Date: 2026-11-13")
FIRST = heading("h3", "release-one", "First release") + "<p>New API feature.</p>"
SECOND = heading("h3", "release-two", "Second release") + "<p>Another API feature.</p>"


class DeepSeekChangelogTests(unittest.TestCase):
    def inspect(self, html):
        return inspect_changelog(html, as_of=date(2026, 12, 2))

    def test_real_anchor_sections_not_collapsed_or_exported(self):
        result = self.inspect("<article>" + DAY + FIRST + SECOND + "</article>")
        self.assertTrue(result["passed"])
        self.assertEqual(result["observedSections"], 2)
        self.assertEqual(result["distinctObservedSectionUrls"], 2)
        self.assertEqual(result["legacyNormalizedUrls"], 1)
        self.assertTrue(result["articleIdentityCollision"])
        self.assertFalse(result["articleExported"])
        self.assertFalse(result["snapshotPublished"])

    def test_duplicate_anchors_fail_closed(self):
        result = self.inspect("<article>" + DAY + FIRST + FIRST + "</article>")
        self.assertFalse(result["passed"])
        self.assertEqual(result["heldSections"], 2)

    def test_future_day_never_inherits_prior_valid_day(self):
        future = heading("h2", "date-2027-01-01", "Date: 2027-01-01")
        result = self.inspect("<article>" + DAY + FIRST + future + SECOND + "</article>")
        self.assertEqual(result["observedSections"], 1)
        self.assertIsNone(result["sections"][1]["sectionDate"])
        self.assertFalse(result["passed"])

    def test_sidebar_and_unverified_anchor_ignored_or_held(self):
        result = self.inspect(DAY + FIRST + "<article>" + DAY +
                              '<h3 id="no-link">Release</h3><p>Body</p></article>')
        self.assertEqual(result["sectionCount"], 1)
        self.assertEqual(result["observedSections"], 0)

    def test_missing_or_incomplete_article_rejected(self):
        for html in (DAY + FIRST, "<article>" + DAY + FIRST):
            with self.assertRaises(ValueError):
                self.inspect(html)
