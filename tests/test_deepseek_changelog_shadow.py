import copy
import unittest
from datetime import date

from tools.audit_deepseek_changelog import inspect_changelog, merge_section_receipts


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

    def test_section_receipt_history_replay_is_idempotent(self):
        report = self.inspect("<article>" + DAY + FIRST + SECOND + "</article>")
        stamp = "2026-12-02T12:00:00+00:00"
        first = merge_section_receipts(None, report, observed_at=stamp)
        repeat = merge_section_receipts(first, report, observed_at=stamp)
        self.assertEqual(first["lastRun"]["decisionCounts"], {"new-section": 2})
        self.assertEqual(repeat["lastRun"]["decisionCounts"], {"unchanged": 2})
        self.assertEqual(first["receipts"], repeat["receipts"])
        self.assertEqual(len({r["sectionId"] for r in repeat["receipts"]}), 2)
        self.assertEqual(repeat["pendingReceipts"], [])
        self.assertEqual(repeat["lastRun"]["previousReceiptsNotObserved"], 0)

    def test_date_or_body_change_never_overwrites_retained_receipt(self):
        report = self.inspect("<article>" + DAY + FIRST + SECOND + "</article>")
        first = merge_section_receipts(None, report, observed_at="2026-12-02T12:00:00+00:00")
        changed = copy.deepcopy(report)
        changed["sections"][0]["sectionDate"] = "2026-11-14"
        changed["sections"][1]["bodySha256"] = "1" * 64
        second = merge_section_receipts(first, changed, observed_at="2026-12-02T13:00:00+00:00")
        self.assertEqual(second["lastRun"]["decisionCounts"], {"changed-section-needs-review": 2})
        self.assertEqual(second["receipts"], first["receipts"])
        self.assertEqual(len(second["pendingReceipts"]), 2)
        repeat = merge_section_receipts(second, changed, observed_at="2026-12-02T13:00:00+00:00")
        self.assertEqual(second["pendingReceipts"], repeat["pendingReceipts"])
        restored = merge_section_receipts(repeat, report, observed_at="2026-12-02T14:00:00+00:00")
        self.assertEqual(len(restored["pendingReceipts"]), 2)
        self.assertEqual(restored["lastRun"]["decisionCounts"], {"unchanged": 2})

    def test_missing_sections_and_incomplete_capture_do_not_delete_history(self):
        report = self.inspect("<article>" + DAY + FIRST + SECOND + "</article>")
        first = merge_section_receipts(None, report, observed_at="2026-12-02T12:00:00+00:00")
        subset = self.inspect("<article>" + DAY + FIRST + "</article>")
        second = merge_section_receipts(first, subset, observed_at="2026-12-02T13:00:00+00:00")
        self.assertEqual(second["lastRun"]["previousReceiptsNotObserved"], 1)
        self.assertEqual(len(second["receipts"]), 2)
        invalid = self.inspect("<article>" + DAY + FIRST + FIRST + "</article>")
        held = merge_section_receipts(second, invalid, observed_at="2026-12-02T14:00:00+00:00")
        self.assertFalse(held["lastRun"]["completeScan"])
        self.assertIsNone(held["lastRun"]["previousReceiptsNotObserved"])
        self.assertEqual(second["receipts"], held["receipts"])

    def test_new_anchor_with_identical_evidence_is_held_as_possible_alias(self):
        report = self.inspect("<article>" + DAY + FIRST + "</article>")
        first = merge_section_receipts(None, report, observed_at="2026-12-02T12:00:00+00:00")
        alias = self.inspect("<article>" + DAY + FIRST.replace("release-one", "renamed-release") + "</article>")
        held = merge_section_receipts(first, alias, observed_at="2026-12-02T13:00:00+00:00")
        self.assertEqual(held["receipts"], first["receipts"])
        self.assertEqual(held["lastRun"]["decisionCounts"], {"possible-anchor-alias-needs-review": 1})
        self.assertEqual(len(held["pendingReceipts"]), 1)
        changed_alias = self.inspect("<article>" + DAY +
                                     FIRST.replace("release-one", "renamed-release").replace(
                                         "New API feature.", "Different API feature.") + "</article>")
        still_held = merge_section_receipts(held, changed_alias, observed_at="2026-12-02T14:00:00+00:00")
        self.assertEqual(still_held["receipts"], first["receipts"])
        self.assertEqual(still_held["lastRun"]["decisionCounts"], {"pending-section-needs-review": 1})
        self.assertEqual(len(still_held["pendingReceipts"]), 2)

    def test_forged_section_url_and_backward_capture_rejected(self):
        report = self.inspect("<article>" + DAY + FIRST + "</article>")
        first = merge_section_receipts(None, report, observed_at="2026-12-02T12:00:00+00:00")
        with self.assertRaises(ValueError):
            merge_section_receipts(first, report, observed_at="2026-12-02T11:00:00+00:00")
        forged = copy.deepcopy(report)
        forged["sections"][0]["sectionUrl"] = "https://other.example/updates/#release-one"
        with self.assertRaises(ValueError):
            merge_section_receipts(None, forged, observed_at="2026-12-02T12:00:00+00:00")
