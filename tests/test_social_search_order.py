"""Explicit native ordering, with stable identities and no platform requests."""
import copy
import json
import unittest
from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import urlencode

from tests.test_social_contracts import fixture, records
from tests.test_social_scheduler import NOW, COMMIT, UPSTREAM, tracking
from tests.test_social_bilibili_transport import search_url as bili_url
from tests.test_social_zhihu_transport import search_url as zhihu_url
from tools.social.contracts import ContractError, digest, validate
from tools.social.policy import load_policy
from tools.social.query_registry import build_query_registry
from tools.social.scheduler import plan_jobs, utc
from workers.mediacrawler import bootstrap, observer
from workers.mediacrawler.bilibili_transport import BilibiliGate
from workers.mediacrawler.weibo_transport import WeiboGate
from workers.mediacrawler.zhihu_transport import ZhihuGate


class SearchOrderContractTests(unittest.TestCase):
    def test_legacy_fixtures_remain_valid_and_order_requires_native_platform(self):
        for doc in records():
            validate(doc)
        for platform in ("xhs", "bili", "wb", "zhihu"):
            job = fixture("crawl_job", platform)
            old_ids, window = (job["queryId"], job["jobId"]), copy.deepcopy(job["window"])
            job["searchOrder"] = "latest"
            validate(job)
            self.assertEqual((job["queryId"], job["jobId"]), old_ids)
            self.assertEqual(job["window"], window)
            job["searchOrder"] = "popularity"
            with self.assertRaises(ContractError):
                validate(job)
        job = fixture("crawl_job", "wechat")
        job["searchOrder"] = "latest"
        with self.assertRaisesRegex(ContractError, "native_search_order_platform"):
            validate(job)

    def test_default_activation_and_all_other_budgets_stay_disabled_or_unchanged(self):
        policy = load_policy()
        self.assertEqual(policy["nativeSearchOrder"], "latest")
        self.assertFalse(policy["enabled"])
        self.assertFalse(policy["publish"])
        self.assertTrue(all(not row["enabled"] for row in policy["platforms"].values()))
        self.assertEqual(policy["budget"], {"jobsPerPlatformPerRun": 5,
            "pagesPerJob": 1, "recordsPerJob": 20, "wallSecondsPerJob": 180})

    def test_order_policy_does_not_create_new_query_or_override_due_lease_pause(self):
        current = load_policy()
        legacy = copy.deepcopy(current)
        legacy.pop("nativeSearchOrder")
        platforms = ("xhs", "bili", "wb", "zhihu", "wechat")
        old_registry = build_query_registry(tracking(["合成企业"]), legacy, platforms=platforms)
        registry = build_query_registry(tracking(["合成企业"]), current, platforms=platforms)
        self.assertEqual(registry, old_registry)
        by_platform = {row["platform"]: row["queryId"] for row in registry.entries}
        state = {"queries": {
            by_platform["xhs"]: {"nextDueAt": utc(NOW + timedelta(hours=1))},
            by_platform["bili"]: {"leaseUntil": utc(NOW + timedelta(minutes=5))}},
            "platforms": {"wb": {"pauseReason": "auth_required", "pauseUntil": None}}}
        before = copy.deepcopy(state)
        def plan(policy, snapshot):
            return plan_jobs(registry, snapshot, NOW, policy, vciq_commit=COMMIT,
                config_hash=digest(policy), upstream_commit=UPSTREAM)
        self.assertEqual({job["platform"] for job in plan(current, state)["jobs"]}, {"zhihu", "wechat"})
        self.assertEqual(state, before)
        old_jobs = {job["platform"]: job for job in plan(legacy, {})["jobs"]}
        for job in plan(current, {})["jobs"]:
            old = old_jobs[job["platform"]]
            for key in ("queryId", "jobId", "query", "window", "limits"):
                self.assertEqual(job[key], old[key])
            if job["platform"] == "wechat":
                self.assertNotIn("searchOrder", job)
            else:
                self.assertEqual(job["searchOrder"], "latest")
        for old in old_jobs.values():
            self.assertNotIn("searchOrder", old)


class NativeOrderGateTests(unittest.TestCase):
    def test_bilibili_gate_accepts_only_selected_order(self):
        latest = BilibiliGate(observer, "robot", 1, 1, order="pubdate")
        latest.check_url("GET", bili_url(order="pubdate"))
        for url in (bili_url(), bili_url(order="click"), bili_url(order="pubdate", page=2),
                    bili_url(order="pubdate", pubtime_begin_s=1)):
            with self.assertRaises(observer.CollectorError):
                latest.check_url("GET", url)
        with self.assertRaises(observer.CollectorError):
            BilibiliGate(observer, "robot", 1, 1).check_url("GET", bili_url(order="pubdate"))

    def test_weibo_gate_accepts_only_selected_search_type(self):
        def url(search_type):
            return "https://m.weibo.cn/api/container/getIndex?" + urlencode({
                "containerid": "100103type=" + search_type + "&q=机器人", "page_type": "searchall", "page": 1})
        latest = WeiboGate(observer, "机器人", 1, search_type="61")
        latest.check_url("GET", url("61"))
        for other in ("1", "60", "64"):
            with self.assertRaises(observer.CollectorError):
                latest.check_url("GET", url(other))

    def test_zhihu_gate_accepts_only_selected_sort_and_keeps_time_window(self):
        latest = ZhihuGate(observer, "机器人", 1, sort="created_time")
        latest.check_url("GET", zhihu_url(sort="created_time"))
        for url in (zhihu_url(), zhihu_url(sort="upvoted_count"),
                    zhihu_url(sort="created_time", time_interval="a_week")):
            with self.assertRaises(observer.CollectorError):
                latest.check_url("GET", url)

    def test_xhs_payload_cannot_fall_back_expand_budget_or_change_query(self):
        job = fixture("crawl_job", "xhs")
        job["searchOrder"] = "latest"
        job["limits"]["maxSearchPages"] = 1
        payload = {"keyword": job["query"]["text"], "page": 1, "page_size": 20,
                   "search_id": "synthetic-search-id", "sort": "time_descending", "note_type": 0}
        check = lambda value: bootstrap.check_search_payload(value, job, "synthetic-search-id", observer)
        check(json.dumps(payload))
        for changes in ({"sort": "general"}, {"sort": "popularity_descending"}, {"page": 2},
                        {"page": True}, {"page_size": 40}, {"note_type": False}, {"keyword": "other"}):
            with self.subTest(changes=changes), self.assertRaises(observer.CollectorError):
                check(json.dumps({**payload, **changes}))
        with self.assertRaises(observer.CollectorError):
            check(json.dumps(payload)[:-1] + ', "sort":"time_descending"}')


class XhsNativeOrderBindingTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_latest_enum_is_passed_without_changing_query_or_page_size(self):
        module = SimpleNamespace(SearchSortType=SimpleNamespace(
            LATEST=SimpleNamespace(value="time_descending"), GENERAL=SimpleNamespace(value="general")))
        calls = []
        class Client:
            async def get_note_by_keyword(self, **kwargs):
                calls.append(kwargs)
                return {"items": [], "has_more": False}
        job = fixture("crawl_job", "xhs")
        for selected, expected in ((None, "general"), ("latest", "time_descending")):
            if selected is not None:
                job["searchOrder"] = selected
            await bootstrap.search_notes(Client(), module, job, "synthetic-search-id",
                                         job["query"]["text"], 1, observer)
            self.assertEqual(calls[-1]["sort"].value, expected)
            self.assertEqual(calls[-1]["page_size"], 20)
            self.assertEqual(calls[-1]["page"], 1)
            self.assertEqual(calls[-1]["keyword"], job["query"]["text"])
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
