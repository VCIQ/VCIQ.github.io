"""Regression tests for conservative pre-listing subject-role and date rules."""
import unittest
from datetime import date, timedelta

from tools.audit_prelisting_targeted import classify_date_window, classify_subject_role, export_limit, is_google_news_rate_limit_error


class PrelistingSubjectRoleTests(unittest.TestCase):
    def test_export_limits_expand_default_and_known_high_volume_sources(self):
        self.assertEqual(export_limit("共绩科技"), 30)
        self.assertEqual(export_limit("开源中国"), 30)
        self.assertEqual(export_limit("DeepSeek"), 50)
        self.assertEqual(export_limit("蓝点触控"), 60)
        self.assertEqual(export_limit("脑虎科技"), 60)
        self.assertEqual(export_limit("零一万物"), 60)
        self.assertEqual(export_limit("原力无限"), 60)
        self.assertEqual(export_limit("凌川科技"), 30)
        self.assertEqual(export_limit("未知企业"), 30)

    def test_latest_coverage_snapshot_records_deepseek_truncation_before_cap_raise(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261128_run46155215392.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["candidateRows"], 396)
        self.assertEqual(snapshot["summary"]["uniqueEvidenceRows"], 394)
        deepseek = next(row for row in snapshot["companies"] if row["company"] == "DeepSeek")
        self.assertEqual(deepseek["candidateCount"], 26)
        self.assertEqual(deepseek["exportedCandidateCount"], 25)
        self.assertTrue(deepseek["truncated"])
        self.assertEqual(snapshot["collection"]["publisherUrlRateLimitResponseCount"], 1)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalRateLimitSkippedCount"], 246)

    def test_third_run_coverage_snapshot_distinguishes_cap_reached_from_truncation(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261128_run46162149052.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["source"]["runId"], 46162149052)
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["candidateRows"], 409)
        self.assertEqual(snapshot["summary"]["uniqueEvidenceRows"], 407)
        self.assertEqual(snapshot["summary"]["sourceLimitReachedCompanyCount"], 20)
        self.assertEqual(snapshot["summary"]["truncatedCompanies"], ["DeepSeek"])
        deepseek = next(row for row in snapshot["companies"] if row["company"] == "DeepSeek")
        self.assertEqual((deepseek["candidateCount"], deepseek["exportedCandidateCount"], deepseek["exportLimit"]), (32, 30, 30))
        self.assertTrue(deepseek["truncated"])
        self.assertEqual(snapshot["collection"]["publisherArticleFetchCounts"]["fetched"], 17)
        self.assertEqual(snapshot["collection"]["publisherArticleFetchCounts"]["blocked_challenge"], 1)
        self.assertEqual(snapshot["collection"]["publisherBodyExtractionMethods"], {
            "jsonld_articleBody": 1, "semantic_article_text": 10, "visible_text_fallback": 7
        })
        self.assertEqual(snapshot["collection"]["publisherUrlRateLimitResponseCount"], 1)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalRateLimitSkippedCount"], 255)

    def test_fourth_run_coverage_snapshot_validates_40_and_70_caps(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261130_run46333409304.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["source"]["runId"], 46333409304)
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["matchedCompanyCount"], 40)
        self.assertEqual(snapshot["summary"]["emptyCompanyCount"], 2)
        self.assertEqual(snapshot["summary"]["candidateRows"], 600)
        self.assertEqual(snapshot["summary"]["uniqueEvidenceRows"], 598)
        self.assertEqual(snapshot["summary"]["truncatedCompanies"], ["DeepSeek"])
        self.assertEqual(snapshot["summary"]["sourceLimitReachedCompanyCount"], 6)
        deepseek = next(row for row in snapshot["companies"] if row["company"] == "DeepSeek")
        self.assertEqual((deepseek["candidateCount"], deepseek["exportedCandidateCount"], deepseek["exportLimit"]), (52, 50, 50))
        self.assertEqual(snapshot["collection"]["publisherInvestorRoleMentionCount"], 94)
        self.assertEqual(snapshot["collection"]["publisherUsableBodyCount"], 20)
        self.assertEqual(snapshot["collection"]["publisherUrlRateLimitResponseCount"], 1)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalRateLimitSkippedCount"], 346)

    def test_fourth_run_coverage_snapshot_preserves_observed_50_limit_before_next_raise(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261130_run46333409304.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["source"]["runId"], 46333409304)
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["matchedCompanyCount"], 40)
        self.assertEqual(snapshot["summary"]["emptyCompanyCount"], 2)
        self.assertEqual(snapshot["summary"]["candidateRows"], 600)
        self.assertEqual(snapshot["summary"]["uniqueEvidenceRows"], 598)
        self.assertEqual(snapshot["summary"]["sourceLimitReachedCompanyCount"], 6)
        self.assertEqual(snapshot["summary"]["truncatedCompanies"], ["DeepSeek"])
        deepseek = next(row for row in snapshot["companies"] if row["company"] == "DeepSeek")
        self.assertEqual((deepseek["candidateCount"], deepseek["exportedCandidateCount"], deepseek["exportLimit"]), (52, 50, 50))
        self.assertEqual(snapshot["collection"]["publisherParsedPageCount"], 20)
        self.assertEqual(snapshot["collection"]["publisherUsableBodyCount"], 20)
        self.assertEqual(snapshot["collection"]["publisherInvestorRoleMentionCount"], 94)
        self.assertEqual(snapshot["collection"]["publisherUrlRateLimitResponseCount"], 1)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalRateLimitSkippedCount"], 346)

    def test_publisher_resolution_window_rotates_in_twelve_company_batches(self):
        from tools.audit_prelisting_targeted import resolution_rotation_offset
        self.assertEqual(resolution_rotation_offset(4666, 42, stride=12), 6)
        self.assertEqual(resolution_rotation_offset(4667, 42, stride=12), 18)
        self.assertEqual(resolution_rotation_offset(4668, 42, stride=12), 30)
        self.assertEqual(resolution_rotation_offset(0, 42, stride=12), 0)
        self.assertEqual(resolution_rotation_offset(1, 0, stride=12), 0)

    def test_investor_extraction_requires_a_capital_event_title(self):
        from tools.audit_prelisting_targeted import is_financing_or_investment_title
        self.assertFalse(is_financing_or_investment_title("脑虎科技“模拟人生”试验"))
        self.assertTrue(is_financing_or_investment_title("脑虎科技完成7亿元B轮融资"))
        self.assertTrue(is_financing_or_investment_title("首程控股投资辉羲智能"))
        self.assertTrue(is_financing_or_investment_title("企业完成增资扩股"))

    def test_fifth_run_snapshot_validates_no_truncation_and_rotating_24_call_budget(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261130_run46341819255.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["source"]["runId"], 46341819255)
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["matchedCompanyCount"], 40)
        self.assertEqual(snapshot["summary"]["emptyCompanyCount"], 2)
        self.assertEqual(snapshot["summary"]["candidateRows"], 605)
        self.assertEqual(snapshot["summary"]["uniqueEvidenceRows"], 603)
        self.assertEqual(snapshot["summary"]["truncatedCompanyCount"], 0)
        self.assertEqual(snapshot["summary"]["sourceLimitReachedCompanyCount"], 3)
        self.assertEqual(snapshot["collection"]["publisherUrlResolutionAttemptCount"], 25)
        self.assertEqual(snapshot["collection"]["publisherUrlRateLimitResponseCount"], 0)
        self.assertEqual(snapshot["collection"]["publisherUrlResolutionRotationOffset"], 12)
        self.assertEqual(snapshot["collection"]["publisherUrlResolutionRotationStride"], 12)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalResolutionBudget"], 24)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalResolutionAttempts"], 24)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalResolutionBudgetSkippedCount"], 378)
        self.assertEqual(snapshot["collection"]["publisherParsedPageCount"], 19)
        self.assertEqual(snapshot["collection"]["publisherUsableBodyZeroMentionCount"], 13)
        self.assertEqual(snapshot["collection"]["publisherInvestorRoleMentionCount"], 41)
        deepseek = next(row for row in snapshot["companies"] if row["company"] == "DeepSeek")
        self.assertEqual((deepseek["candidateCount"], deepseek["exportedCandidateCount"], deepseek["exportLimit"]), (46, 46, 70))
        self.assertFalse(deepseek["truncated"])

    def test_sixth_run_snapshot_validates_rotating_budget_and_four_saturated_sources(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261130_run46343361628.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["source"]["runId"], 46343361628)
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["matchedCompanyCount"], 40)
        self.assertEqual(snapshot["summary"]["emptyCompanyCount"], 2)
        self.assertEqual(snapshot["summary"]["candidateRows"], 645)
        self.assertEqual(snapshot["summary"]["uniqueEvidenceRows"], 643)
        self.assertEqual(snapshot["summary"]["truncatedCompanyCount"], 0)
        self.assertEqual(snapshot["summary"]["sourceLimitReachedCompanies"], ["蓝点触控", "脑虎科技", "零一万物", "原力无限"])
        self.assertEqual(snapshot["collection"]["publisherUrlResolvedCount"], 23)
        self.assertEqual(snapshot["collection"]["publisherUrlResolutionAttemptCount"], 24)
        self.assertEqual(snapshot["collection"]["publisherUrlRateLimitResponseCount"], 1)
        self.assertEqual(snapshot["collection"]["publisherUrlResolutionRotationOffset"], 18)
        self.assertEqual(snapshot["collection"]["publisherUrlResolutionRotationStride"], 12)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalResolutionBudget"], 24)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalResolutionAttempts"], 21)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalRateLimitSkippedCount"], 479)
        self.assertEqual(snapshot["collection"]["publisherParsedPageCount"], 18)
        self.assertEqual(snapshot["collection"]["publisherUsableBodyCount"], 18)
        self.assertEqual(snapshot["collection"]["publisherUsableBodyZeroMentionCount"], 14)
        self.assertEqual(snapshot["collection"]["publisherInvestorRoleMentionCount"], 16)

    def test_seventh_run_coverage_snapshot_records_actual_cap_and_resolver_outcomes(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261130_run46389135919.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["source"]["runId"], 46389135919)
        self.assertEqual(snapshot["source"]["artifactId"], 15361703901)
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["matchedCompanyCount"], 40)
        self.assertEqual(snapshot["summary"]["emptyCompanyCount"], 2)
        self.assertEqual(snapshot["summary"]["eventCandidateCount"], 634)
        self.assertEqual(snapshot["summary"]["eventEvidenceCount"], 632)
        self.assertEqual(snapshot["summary"]["truncatedCompanies"], ["DeepSeek"])
        self.assertEqual(snapshot["summary"]["sourceLimitReachedCompanies"], ["DeepSeek"])
        deepseek = next(row for row in snapshot["companies"] if row["company"] == "DeepSeek")
        self.assertEqual((deepseek["candidateCount"], deepseek["exportedCandidateCount"], deepseek["exportLimit"]), (71, 70, 70))
        self.assertTrue(deepseek["truncated"])
        self.assertEqual(snapshot["collection"]["publisherUrlResolvedCount"], 25)
        self.assertEqual(snapshot["collection"]["publisherUrlUnresolvedCount"], 609)
        self.assertEqual(snapshot["collection"]["publisherUrlRateLimitResponseCount"], 0)
        self.assertEqual(snapshot["collection"]["publisherUrlGlobalResolutionBudgetSkippedCount"], 406)
        self.assertEqual(snapshot["collection"]["publisherParsedPageCount"], 20)
        self.assertEqual(snapshot["collection"]["publisherUsableBodyZeroMentionCount"], 15)
        self.assertEqual(snapshot["collection"]["publisherInvestorRoleMentionCount"], 32)
        self.assertFalse(snapshot["summary"]["eventGroupsAreVerifiedFinancingEvents"])

    def test_google_news_rate_limit_detection(self):
        class RateLimitedError(Exception):
            code = 429

        self.assertTrue(is_google_news_rate_limit_error(RateLimitedError("Too Many Requests")))
        self.assertTrue(is_google_news_rate_limit_error(RuntimeError("HTTP Error 429: Too Many Requests")))
        self.assertFalse(is_google_news_rate_limit_error(RuntimeError("connection timed out")))

    def test_investee_is_not_misclassified_as_investor(self):
        self.assertEqual(
            classify_subject_role("知乎回应间接投资DeepSeek", "DeepSeek"),
            "investee",
        )

    def test_investor_is_distinguished_from_investee(self):
        self.assertEqual(
            classify_subject_role("知乎战略投资某科技公司", "知乎"),
            "investor",
        )

    def test_funding_subject(self):
        self.assertEqual(
            classify_subject_role("杉数科技完成D轮融资", "杉数科技"),
            "funding_subject",
        )

    def test_partner(self):
        self.assertEqual(
            classify_subject_role("开源中国与共绩科技达成战略合作", "开源中国"),
            "partner",
        )

    def test_mentioned_is_not_funding(self):
        self.assertEqual(
            classify_subject_role("行业报告提及速显微技术路线", "速显微"),
            "mentioned",
        )

    def test_unknown_for_ambiguous_title(self):
        self.assertEqual(classify_subject_role("企业动态观察", "某公司"), "unknown")

    def test_recent_date_window(self):
        recent = (date.today() - timedelta(days=30)).isoformat()
        self.assertEqual(classify_date_window(recent), "last_12_months")

    def test_historical_date_window(self):
        old = (date.today() - timedelta(days=500)).isoformat()
        self.assertEqual(classify_date_window(old), "historical")

    def test_missing_and_invalid_dates(self):
        self.assertEqual(classify_date_window(""), "date_missing")
        self.assertEqual(classify_date_window("2026-99-99"), "date_missing")


    def test_42_company_coverage_snapshot_is_a_discovery_only_baseline(self):
        import json
        from pathlib import Path
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_company_coverage_snapshot_20261128.json"
        snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["summary"]["companyCount"], 42)
        self.assertEqual(snapshot["summary"]["matchedCompanyCount"], 41)
        self.assertEqual(snapshot["summary"]["emptyCompanyCount"], 1)
        self.assertEqual(snapshot["summary"]["candidateRows"], 395)
        self.assertEqual(snapshot["summary"]["uniqueEvidenceRows"], 393)
        self.assertEqual(snapshot["summary"]["truncatedCompanies"], ["DeepSeek"])
        self.assertFalse(snapshot["summary"]["eventGroupsAreVerifiedFinancingEvents"])
        self.assertEqual(len(snapshot["companies"]), 42)
        for company in snapshot["companies"]:
            self.assertLessEqual(company["exportedCandidateCount"], company["exportLimit"])


if __name__ == "__main__":
    unittest.main()
