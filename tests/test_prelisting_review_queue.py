"""Integrity checks for the review handoff, not extraction accuracy tests."""

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.build_prelisting_review_queue import (
    ARTICLE_FIXTURES,
    ARTICLE_TASK_TYPE,
    CROSS_MEDIA_FIXTURE,
    CROSS_MEDIA_TASK_TYPE,
    QUEUE_PATH,
    build_queue,
    ensure_queue_has_no_review_work,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def read_fixture(path):
    return json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))


class PrelistingReviewQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queue = read_fixture(QUEUE_PATH)
        cls.snapshots = {path: read_fixture(path) for path in ARTICLE_FIXTURES}
        cls.cross = read_fixture(CROSS_MEDIA_FIXTURE)
        cls.articles = [task for task in cls.queue["tasks"] if task["taskType"] == ARTICLE_TASK_TYPE]
        cls.cross_tasks = [task for task in cls.queue["tasks"] if task["taskType"] == CROSS_MEDIA_TASK_TYPE]

    def test_committed_queue_is_reproducible_from_versioned_sources(self):
        self.assertEqual(self.queue, build_queue(REPO_ROOT))

    def test_every_observation_from_all_seven_runs_remains_reachable(self):
        expected = {
            (snapshot["source"]["runId"], path, index)
            for path, snapshot in self.snapshots.items()
            for index in range(len(snapshot["records"]))
        }
        actual = [
            (task["source"]["runId"], task["source"]["fixturePath"], task["source"]["recordIndex"])
            for task in self.articles
        ]
        self.assertEqual(set(actual), expected)
        self.assertEqual(len(actual), len(expected))
        self.assertEqual(len(self.articles), 134)
        # Explicitly guard the three pending articles lost by replacing the old
        # queue with the smaller new crawl.
        restored = {
            task["sourceUrl"] for task in self.articles
            if task["source"]["runId"] == 46153116206
        }
        self.assertIn("https://www.donews.com/news/detail/1/6782282.html", restored)
        self.assertIn("https://www.21jingji.com/article/20261120/herald/617d8bf7b4ecd701a729e8bd4c73631d.html", restored)
        self.assertIn("https://news.pedaily.cn/202610/570968.shtml", restored)

    def test_unique_article_work_items_deduplicate_only_exact_company_url_pairs(self):
        work_items = self.queue["articleReviewWorkItems"]
        self.assertEqual(len(work_items), 60)
        self.assertEqual(self.queue["summary"]["uniqueArticleReviewWorkItems"], 60)
        self.assertEqual(self.queue["summary"]["duplicateObservationGroups"], 39)
        self.assertEqual(self.queue["summary"]["humanReviewWorkItems"], 63)
        self.assertEqual(self.queue["summary"]["uniqueArticleP0WorkItems"], 7)
        self.assertEqual(self.queue["summary"]["humanReviewP0WorkItems"], 10)

        by_id = {task["taskId"]: task for task in self.articles}
        linked_observations = []
        for item in work_items:
            self.assertEqual(item["annotationStatus"], "pending_human_confirmation")
            self.assertFalse(item["goldEligible"])
            self.assertEqual(item["adjudication"]["decision"], "pending")
            self.assertGreaterEqual(len(item["sourceObservationTaskIds"]), 1)
            self.assertEqual(len(item["observations"]), len(item["sourceObservationTaskIds"]))
            for observation_id, snapshot in zip(item["sourceObservationTaskIds"], item["observations"]):
                observation = by_id[observation_id]
                self.assertEqual(observation["reviewWorkItemId"], item["taskId"])
                self.assertEqual(observation["company"], item["company"])
                self.assertEqual(observation["sourceUrl"], item["sourceUrl"])
                self.assertEqual(snapshot["taskId"], observation_id)
                self.assertEqual(snapshot["source"], observation["source"])
                self.assertEqual(snapshot["proposedInvestorGroups"], observation["proposedInvestorGroups"])
                linked_observations.append(observation_id)
        self.assertEqual(sorted(linked_observations), sorted(by_id))

        # Query-string variants are deliberately not collapsed into one source.
        sina_items = [item for item in work_items if item["company"] == "辉羲智能" and "finance.sina.cn/" in item["sourceUrl"]]
        self.assertEqual(len(sina_items), 2)
        self.assertNotEqual(sina_items[0]["sourceUrl"], sina_items[1]["sourceUrl"])

    def test_cross_media_tasks_link_to_unique_article_work_items(self):
        by_id = {item["taskId"]: item for item in self.queue["articleReviewWorkItems"]}
        for task in self.cross_tasks:
            self.assertEqual(len(task["sourceReviewWorkItemIds"]), len(task["sources"]))
            for work_item_id, source in zip(task["sourceReviewWorkItemIds"], task["sources"]):
                item = by_id[work_item_id]
                self.assertEqual(item["company"], task["company"])
                self.assertEqual(item["sourceUrl"], source["url"])

    def test_article_links_and_extraction_metadata_match_the_source_record(self):
        declared_sources = {(source["runId"], source["artifactId"]) for source in self.queue["sourceArtifacts"]}
        self.assertEqual(declared_sources, {
            (46153116206, 15266461525),
            (46155215392, 15267691376),
            (46162149052, 15269824078),
            (46333409304, 15339261569),
            (46341819255, 15342124632),
            (46343361628, 15343182754),
            (46389135919, 15361703901),
        })
        for task in self.articles:
            with self.subTest(task=task["taskId"]):
                ref = task["source"]
                snapshot = self.snapshots[ref["fixturePath"]]
                source = snapshot["source"]
                record = snapshot["records"][ref["recordIndex"]]
                self.assertEqual((ref["runId"], ref["artifactId"]), (source["runId"], source["artifactId"]))
                self.assertIn((ref["runId"], ref["artifactId"]), declared_sources)
                self.assertEqual(ref["sourceHead"], source["sourceHead"])
                self.assertEqual(ref["checkoutSha"], source.get("checkoutSha", source.get("extractorHead")))
                self.assertEqual(ref["recordId"], record.get("taskId", record.get("id")))
                for field in ("company", "title", "sourceUrl", "publishedAt", "eventDate"):
                    self.assertEqual(task[field], record.get(field))
                self.assertTrue(task["sourceUrl"])
                self.assertEqual(task["bodyExtractionMethod"], record.get("bodyExtractionMethod", record.get("bodyMethod")))
                self.assertEqual(task["bodyFetchStatus"], "fetched")
                self.assertTrue(task["bodyExtractionMethod"])
                self.assertEqual(task["qualityFlags"], record.get("qualityFlags", []))
                for field in ("rawTitle", "resolvedPublisherUrl", "publisherCanonicalUrl", "artifactLocation"):
                    if field in record:
                        self.assertEqual(task[field], record[field])

    def test_grouped_evidence_is_lossless_and_does_not_relabel_historical_roles(self):
        for task in self.articles:
            with self.subTest(task=task["taskId"]):
                ref = task["source"]
                record = self.snapshots[ref["fixturePath"]]["records"][ref["recordIndex"]]
                self.assertNotIn("proposedInvestorMentions", task)
                if "groups" in record:
                    self.assertEqual(task["proposedInvestorGroups"], record["groups"])
                elif "proposedInvestorGroups" in record:
                    self.assertEqual(task["proposedInvestorGroups"], record["proposedInvestorGroups"])
                else:
                    mentions = [
                        {"name": name, "role": group["role"], "evidenceText": group["evidence"]}
                        for group in task["proposedInvestorGroups"] for name in group["names"]
                    ]
                    self.assertEqual(mentions, record["proposedInvestorMentions"])

    def test_cross_media_provenance_and_observation_links_use_the_older_run(self):
        by_id = {task["taskId"]: task for task in self.articles}
        self.assertEqual(len(self.cross_tasks), len(self.cross["groups"]))
        for task in self.cross_tasks:
            ref = task["source"]
            group = self.cross["groups"][ref["recordIndex"]]
            self.assertEqual(ref["fixturePath"], CROSS_MEDIA_FIXTURE)
            self.assertEqual((ref["runId"], ref["artifactId"]), (46153116206, 15266461525))
            self.assertEqual(task["taskId"], group["id"])
            self.assertEqual(task["sources"], group["sources"])
            self.assertEqual(task["matchSignals"], group["matchSignals"])
            self.assertEqual(task["unresolved"], group["unresolved"])
            self.assertEqual(len(task["sourceObservationTaskIds"]), len(task["sources"]))
            for task_id, source in zip(task["sourceObservationTaskIds"], task["sources"]):
                observation = by_id[task_id]
                self.assertEqual(observation["source"]["runId"], ref["runId"])
                self.assertEqual(observation["sourceUrl"], source["url"])
                self.assertEqual(observation["company"], task["company"])

    def test_existing_task_ids_and_raw_url_variants_are_preserved(self):
        task_ids = [task["taskId"] for task in self.queue["tasks"]]
        self.assertEqual(len(task_ids), len(set(task_ids)))
        self.assertTrue({f"run461552-article-{index:02d}" for index in range(1, 20)} <= set(task_ids))
        self.assertTrue({task["taskId"] for task in self.articles if task["source"]["runId"] == 46162149052} <= set(task_ids))
        self.assertTrue({group["id"] for group in self.cross["groups"]} <= set(task_ids))
        sina_observations = [task for task in self.articles if task["company"] == "辉羲智能" and "finance.sina.cn/" in task["sourceUrl"]]
        self.assertEqual(len(sina_observations), 4)
        self.assertEqual(len({task["sourceUrl"] for task in sina_observations}), 2)
        self.assertFalse(any("reviewUrl" in task for task in sina_observations))

    def test_summary_counts_observations_and_names_instead_of_groups(self):
        summary = self.queue["summary"]
        self.assertEqual(summary["articleReviewTasks"], len(self.articles))
        self.assertEqual(summary["articleObservationCount"], 134)
        self.assertEqual(summary["articleObservationsByRun"], {"46153116206": 21, "46155215392": 19, "46162149052": 17, "46333409304": 20, "46341819255": 19, "46343361628": 18, "46389135919": 20})
        self.assertEqual(summary["crossMediaReviewTasks"], len(self.cross_tasks))
        self.assertEqual(summary["totalTasks"], len(self.queue["tasks"]))
        self.assertEqual(summary["totalTasks"], 137)
        self.assertEqual(summary["p0Tasks"], sum(task["priority"] == "P0" for task in self.queue["tasks"]))
        self.assertEqual(summary["zeroMentionArticleTasks"], sum(not task["proposedInvestorGroups"] for task in self.articles))
        self.assertEqual(summary["zeroMentionArticleTasks"], 82)
        self.assertEqual(summary["proposedInvestorMentions"], sum(len(group["names"]) for task in self.articles for group in task["proposedInvestorGroups"]))
        self.assertEqual(summary["proposedInvestorMentions"], 357)

    def test_third_run_snapshot_preserves_17_fetched_pages_and_66_machine_mentions(self):
        snapshot = self.snapshots[ARTICLE_FIXTURES[2]]
        self.assertEqual(snapshot["source"]["runId"], 46162149052)
        self.assertEqual(snapshot["source"]["artifactId"], 15269824078)
        self.assertEqual(len(snapshot["records"]), 17)
        self.assertEqual(snapshot["summary"]["companyCount"], 11)
        self.assertEqual(snapshot["summary"]["articlesWithInvestorMentions"], 9)
        self.assertEqual(snapshot["summary"]["zeroMentionArticles"], 8)
        self.assertEqual(snapshot["summary"]["proposedInvestorMentions"], 66)
        tasks = [task for task in self.articles if task["source"]["runId"] == 46162149052]
        self.assertEqual(len(tasks), 17)
        self.assertEqual(sum(len(group["names"]) for task in tasks for group in task["proposedInvestorGroups"]), 66)

    def test_fourth_run_snapshot_preserves_all_20_fetched_pages_and_94_machine_mentions(self):
        snapshot = self.snapshots[ARTICLE_FIXTURES[3]]
        self.assertEqual(snapshot["source"]["runId"], 46333409304)
        self.assertEqual(snapshot["source"]["artifactId"], 15339261569)
        self.assertEqual(len(snapshot["records"]), 20)
        self.assertEqual(snapshot["summary"]["companyCount"], 11)
        self.assertEqual(snapshot["summary"]["articlesWithInvestorMentions"], 12)
        self.assertEqual(snapshot["summary"]["zeroMentionArticles"], 8)
        self.assertEqual(snapshot["summary"]["proposedInvestorMentions"], 94)
        self.assertEqual(snapshot["summary"]["reviewed"], 0)
        self.assertEqual(snapshot["summary"]["goldEligible"], 0)
        tasks = [task for task in self.articles if task["source"]["runId"] == 46333409304]
        self.assertEqual(len(tasks), 20)
        self.assertEqual(sum(len(group["names"]) for task in tasks for group in task["proposedInvestorGroups"]), 94)
        flagged = [task for task in tasks if task["qualityFlags"]]
        self.assertTrue(any(task["company"] == "DeepSeek" for task in flagged))
        self.assertTrue(any(task["company"] == "亿铸科技" for task in flagged))

    def test_sixth_run_snapshot_preserves_all_18_fetched_pages_and_16_machine_mentions(self):
        snapshot = self.snapshots[ARTICLE_FIXTURES[5]]
        self.assertEqual(snapshot["source"]["runId"], 46343361628)
        self.assertEqual(snapshot["source"]["artifactId"], 15343182754)
        self.assertEqual(len(snapshot["records"]), 18)
        self.assertEqual(snapshot["summary"]["companyCount"], 11)
        self.assertEqual(snapshot["summary"]["articlesWithInvestorMentions"], 4)
        self.assertEqual(snapshot["summary"]["zeroMentionArticles"], 14)
        self.assertEqual(snapshot["summary"]["proposedInvestorMentions"], 16)
        self.assertEqual(snapshot["summary"]["reviewed"], 0)
        self.assertEqual(snapshot["summary"]["goldEligible"], 0)
        tasks = [task for task in self.articles if task["source"]["runId"] == 46343361628]
        self.assertEqual(len(tasks), 18)
        self.assertEqual(sum(len(group["names"]) for task in tasks for group in task["proposedInvestorGroups"]), 16)

    def test_seventh_run_snapshot_preserves_20_pages_and_32_machine_mentions(self):
        snapshot = self.snapshots[ARTICLE_FIXTURES[6]]
        self.assertEqual(snapshot["source"]["runId"], 46389135919)
        self.assertEqual(snapshot["source"]["artifactId"], 15361703901)
        self.assertEqual(len(snapshot["records"]), 20)
        self.assertEqual(snapshot["summary"]["companyCount"], 11)
        self.assertEqual(snapshot["summary"]["articlesWithInvestorMentions"], 5)
        self.assertEqual(snapshot["summary"]["zeroMentionArticles"], 15)
        self.assertEqual(snapshot["summary"]["proposedInvestorMentions"], 32)
        self.assertEqual(snapshot["summary"]["reviewed"], 0)
        self.assertEqual(snapshot["summary"]["goldEligible"], 0)
        tasks = [task for task in self.articles if task["source"]["runId"] == 46389135919]
        self.assertEqual(len(tasks), 20)
        self.assertEqual(sum(len(group["names"]) for task in tasks for group in task["proposedInvestorGroups"]), 32)

    def test_seventh_run_investor_identity_candidates_remain_unresolved_and_non_gold(self):
        fixture = read_fixture("tests/fixtures/prelisting_investor_identity_review_candidates_run46389135919.json")
        self.assertEqual(fixture["source"]["runId"], 46389135919)
        self.assertEqual(fixture["source"]["artifactId"], 15361703901)
        self.assertEqual(fixture["summary"]["mentionCount"], 32)
        self.assertEqual(fixture["summary"]["uniqueMentionStrings"], 32)
        self.assertEqual(fixture["summary"]["canonicalized"], 0)
        self.assertEqual(fixture["summary"]["goldEligible"], 0)
        self.assertEqual(fixture["summary"]["compoundNameCandidates"], 1)
        self.assertEqual(fixture["summary"]["existingShareholderFollowOnCandidates"], 3)
        self.assertTrue(all(row["normalizationStatus"] == "pending_human_identity_review" for row in fixture["mentions"]))
        self.assertTrue(all(row["canonicalInstitutionName"] is None for row in fixture["mentions"]))
        self.assertTrue(all(row["goldEligible"] is False for row in fixture["mentions"]))
        composite = [row for row in fixture["mentions"] if row["institutionCandidateName"] == "宁德时代系宁波问鼎和溥泉资本"]
        self.assertEqual(len(composite), 1)
        self.assertIn("compound_name_requires_entity_split", composite[0]["qualityFlags"])
        follow_ons = [row for row in fixture["mentions"] if "existing_shareholder_follow_on_not_new_investor" in row["qualityFlags"]]
        self.assertEqual({row["institutionCandidateName"] for row in follow_ons}, {"春华资本", "力合创投", "新进创投"})

    def test_p0_source_verification_supplement_preserves_conflicts_without_gold(self):
        supplement = read_fixture("tests/fixtures/prelisting_p0_source_verification_supplement_20261130.json")
        self.assertEqual(supplement["status"], "evidence_review_pending_human_adjudication")
        self.assertEqual({event["company"] for event in supplement["events"]}, {"杉数科技", "凌川科技", "芯联动力"})
        self.assertTrue(all(event["eventDate"] is None for event in supplement["events"]))
        shanshu = next(event for event in supplement["events"] if event["company"] == "杉数科技")
        conflict = [claim for claim in shanshu["sourceClaims"] if claim.get("conflict")]
        self.assertEqual(len(conflict), 1)
        self.assertIn("中银国际", conflict[0]["investors"])
        lingchuan = next(event for event in supplement["events"] if event["company"] == "凌川科技")
        self.assertIn("A+ round", lingchuan["currentDisposition"])
        self.assertEqual(lingchuan["provisionalRoleSplit"]["co_lead"], ["亦庄国投屹唐盛和基金", "启明创投", "朝晖资本"])
        self.assertTrue(all(event["currentDisposition"] for event in supplement["events"]))

    def test_fifth_run_snapshot_preserves_all_19_fetched_pages_and_41_machine_mentions(self):
        snapshot = self.snapshots[ARTICLE_FIXTURES[4]]
        self.assertEqual(snapshot["source"]["runId"], 46341819255)
        self.assertEqual(snapshot["source"]["artifactId"], 15342124632)
        self.assertEqual(len(snapshot["records"]), 19)
        self.assertEqual(snapshot["summary"]["companyCount"], 11)
        self.assertEqual(snapshot["summary"]["articlesWithInvestorMentions"], 6)
        self.assertEqual(snapshot["summary"]["zeroMentionArticles"], 13)
        self.assertEqual(snapshot["summary"]["proposedInvestorMentions"], 41)
        self.assertEqual(snapshot["summary"]["reviewed"], 0)
        self.assertEqual(snapshot["summary"]["goldEligible"], 0)
        tasks = [task for task in self.articles if task["source"]["runId"] == 46341819255]
        self.assertEqual(len(tasks), 19)
        self.assertEqual(sum(len(group["names"]) for task in tasks for group in task["proposedInvestorGroups"]), 41)
        self.assertTrue(any("non_financing_article_title" in flag for task in tasks for flag in task["qualityFlags"]))
        self.assertTrue(any(task["company"] == "共绩科技" and task["qualityFlags"] for task in tasks))

    def test_all_pending_tasks_remain_unadjudicated_including_zero_mention_pages(self):
        self.assertEqual(self.queue["status"], "pending_human_review")
        self.assertEqual(self.queue["summary"]["approvedTasks"], 0)
        self.assertEqual(self.queue["summary"]["goldEligibleTasks"], 0)
        for task in self.queue["tasks"]:
            self.assertFalse(task["goldEligible"])
            self.assertIsNone(task["eventDate"])
            self.assertEqual(task["adjudication"]["decision"], "pending")
            self.assertTrue(all(value is None for key, value in task["adjudication"].items() if key != "decision"))
        for task in self.queue["articleReviewWorkItems"]:
            self.assertFalse(task["goldEligible"])
            self.assertEqual(task["adjudication"]["decision"], "pending")
            self.assertTrue(all(value is None for key, value in task["adjudication"].items() if key != "decision"))

    def test_missing_source_fields_fail_instead_of_silently_disappearing(self):
        for field in ("sourceUrl", "bodyMethod"):
            with self.subTest(field=field):
                snapshots = deepcopy(self.snapshots)
                del snapshots[ARTICLE_FIXTURES[1]]["records"][0][field]
                fixtures = {**snapshots, CROSS_MEDIA_FIXTURE: self.cross}
                with patch("tools.build_prelisting_review_queue._read_json", side_effect=lambda path: fixtures[path.relative_to(REPO_ROOT).as_posix()]):
                    with self.assertRaises(ValueError):
                        build_queue(REPO_ROOT)

    def test_regeneration_refuses_to_overwrite_review_work(self):
        ensure_queue_has_no_review_work(self.queue)
        for field, value in (("decision", "approved"), ("reviewer", "reviewer-one"), ("reason", "Unfinished review note")):
            with self.subTest(field=field):
                reviewed = deepcopy(self.queue)
                reviewed["tasks"][0]["adjudication"][field] = value
                with self.assertRaisesRegex(ValueError, "Refusing to overwrite"):
                    ensure_queue_has_no_review_work(reviewed)
        reviewed = deepcopy(self.queue)
        reviewed["articleReviewWorkItems"][0]["adjudication"]["reviewer"] = "reviewer-one"
        with self.assertRaisesRegex(ValueError, "Refusing to overwrite"):
            ensure_queue_has_no_review_work(reviewed)


if __name__ == "__main__":
    unittest.main()
