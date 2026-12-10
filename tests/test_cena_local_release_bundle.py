"""Offline release-bundle tests; synthetic articles never reach production."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest import mock

from tools import apply_cena_local_release as release
from tools import cena_local_handoff as handoff
from tools import crawl_articles as native
from tools import enrich_tracking_snapshot, snapshot_retention
from tools import reviewed_rss_projection as reviewed, automatic_rss_projection as automatic


def empty_feed(source):
    return {"schemaVersion": 1, "source": source, "generatedAt": "",
            "items": [], "tombstones": [], "contentHash": reviewed.feed_hash([], [])}


class CenaReleaseBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tracking = json.loads((release.ROOT / "config/user_tracking.json").read_bytes())
        cls.registry = (release.ROOT / "config/company_registry.json").read_bytes()

    def setUp(self):
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        pub = (self.now - timedelta(hours=3)).astimezone(timezone(timedelta(hours=8)))
        day = pub.date().isoformat()
        observed = (self.now-timedelta(minutes=2)).isoformat()
        existing = native._external_article(
            {"id":"fixture-existing","name":"Synthetic fixture","region":"中国",
             "platform":"专业媒体","sourceLevel":"媒体报道"},
            title="离线测试量子通信模拟装置", summary="Synthetic baseline fixture.",
            url="https://example.org/test-existing", published_at=day)
        existing["firstSeenAt"] = existing["lastVerifiedAt"] = observed
        existing["firstSeenEstimated"] = existing["lastVerifiedEstimated"] = False
        baseline = {
            "schemaVersion":1,"generatedAt":(self.now-timedelta(minutes=5)).isoformat(),"articleCount":1,
            "articles":[existing],
            "sourceStatus":[{"id":"fixture-existing","name":"Synthetic fixture","status":"ok","accepted":1,"scanned":1}],
            "refreshAudit":{"mode":"frequent","pipelineCompleted":True,"completedAt":observed},
            "qualityGate":{"trackingQuality":{"scoredUserArticles":9,"acceptedUserArticles":4,"rejectedUserArticles":5}}
        }
        baseline = enrich_tracking_snapshot.enrich(baseline, self.tracking)
        baseline, _ = snapshot_retention.apply_retention(baseline)
        # Thresholds here belong solely to an offline two-record fixture.
        # No production quality configuration is changed or bypassed.
        quality = {k:0 for k in (
            "minimumArticles","minimumHealthySources","minimumRegions","minimumSourceLevels",
            "minimumPlatforms","minimumEventTypes","minimumChinaArticles","minimumUsArticles")}
        quality["maximumSingleSourceShare"] = 1
        self.before = {
            release.ARTICLES:release.encoded(baseline),
            release.SUMMARY:b"{}\n",
            release.POLICY:release.encoded(release.EXPECTED_POLICY),
            "config/user_tracking.json":release.encoded(self.tracking),
            "config/company_registry.json":self.registry,
            "config/intelligence_sources.json":release.encoded({"qualityGate":quality}),
            "config/source_health_policy.json":release.encoded({"quarantineGrades":["C","D"]}),
            "public/data/source_health.json":release.encoded({"sources":{}}),
            "public/data/automatic-rss.json":release.encoded(empty_feed(automatic.SOURCE)),
            "public/data/reviewed-rss.json":release.encoded(empty_feed(reviewed.SOURCE)),
        }
        self.packet = {
            "schemaVersion":1,"kind":"cena-local-review-packet","sourceId":handoff.SOURCE,
            "feedUrl":handoff.FEED,"observedAt":observed,
            "baselineSha256":handoff.digest(self.before[release.ARTICLES]),
            "feedSha256":"1"*64,"robotsSha256":"2"*64,"rawCount":1,
            "reasons":{"parser-accepted":1},"publicationAllowed":False,
            "items":[{"title":"人工智能模型发布技术进展",
                      "url":f"https://www.cena.com.cn/intelligence/{pub:%Y%m%d}/12345.html",
                      "rssPublishedAt":pub.isoformat(),"originalPublishedText":pub.strftime("%Y-%m-%d %H:%M"),
                      "originalSha256":"3"*64,"sector":"AI / AGI"}],
        }

    def prepare(self, packet=None, before=None):
        with mock.patch.object(release, "read_inputs", return_value=self.before if before is None else before):
            return release.prepare_bundle(release.ROOT, self.packet if packet is None else packet, self.now)

    def test_bundle_uses_real_gates_and_preserves_baseline(self):
        before, after, report = self.prepare()
        self.assertEqual(set(after), {release.ARTICLES, release.SUMMARY})
        self.assertEqual(before, self.before)
        old = json.loads(before[release.ARTICLES])
        new = json.loads(after[release.ARTICLES])
        self.assertEqual(new["articleCount"],2)
        self.assertIn(old["articles"][0], new["articles"])
        self.assertEqual(old["refreshAudit"],new["refreshAudit"])
        self.assertEqual(old["qualityGate"]["trackingQuality"],new["qualityGate"]["trackingQuality"])
        self.assertNotEqual(old["generatedAt"],new["generatedAt"])
        self.assertEqual({k:v["lastRun"] for k,v in old["trackCoverage"].items()},
                         {k:v["lastRun"] for k,v in new["trackCoverage"].items()})
        self.assertIn(old["sourceStatus"][0],new["sourceStatus"])
        self.assertTrue(new["qualityGate"]["passed"])
        self.assertEqual(snapshot_retention.validate_retention(new),[])
        row = next(x for x in new["articles"] if x["sourceId"]==handoff.SOURCE)
        self.assertEqual(row["source"]["evidenceGrade"],"C")
        self.assertTrue(row["trackSlugs"])
        self.assertEqual(report["newArticleCount"],1)
        self.assertFalse(report["published"])
        self.assertFalse(report["publicationAllowed"])

    def test_title_only_cena_does_not_inherit_generic_keywords(self):
        tracks = [
            {"slug":"ai","name":"AI / AGI","keywords":[]},
            {"slug":"robotics","name":"机器人","keywords":[]},
            {"slug":"humanoid","name":"人形机器人","keywords":[]},
            {"slug":"fusion","name":"可控核聚变","keywords":["科技产业"]},
            {"slug":"biotech","name":"生物科技","keywords":["EDA"]},
        ]
        ai = {"sourceId":handoff.SOURCE,"sector":"AI / AGI","title":"AI给国产EDA带来机会","company":"科技产业"}
        robot = {"sourceId":handoff.SOURCE,"sector":"机器人","title":"人形机器人市场研究报告","company":"科技产业"}
        ordinary = {**ai,"sourceId":"ordinary-fixture"}
        enrich_tracking_snapshot.assign_track_slugs([ai, robot, ordinary], tracks)
        self.assertEqual(ai["trackSlugs"],["ai"])
        self.assertEqual(robot["trackSlugs"],["robotics","humanoid"])
        self.assertIn("fusion",ordinary["trackSlugs"])
        self.assertIn("biotech",ordinary["trackSlugs"])

    def test_unknown_policy_rejected(self):
        before = dict(self.before)
        before[release.POLICY] = b"{}\n"
        with self.assertRaisesRegex(ValueError,"local-source-not-approved"):
            self.prepare(before=before)

    def test_quarantined_source_rejected(self):
        before = dict(self.before)
        before["public/data/source_health.json"] = release.encoded(
            {"sources":{handoff.SOURCE:{"evidenceGrade":"C","collectionState":"quarantined"}}})
        with self.assertRaisesRegex(ValueError,"publication-quarantined"):
            self.prepare(before=before)

    def test_changed_baseline_rejected(self):
        before = dict(self.before)
        before[release.ARTICLES] += b" "
        with self.assertRaisesRegex(ValueError,"stale-baseline"):
            self.prepare(before=before)

    def test_invalid_wechat_feed_rejected(self):
        before = dict(self.before)
        before["public/data/automatic-rss.json"] = b"{}\n"
        with self.assertRaises(ValueError):
            self.prepare(before=before)

    def test_empty_packet_is_noop(self):
        packet = copy.deepcopy(self.packet)
        packet["items"] = []
        packet["reasons"] = {"topic-or-noise-hold":1}
        before, after, report = self.prepare(packet)
        self.assertEqual(before,self.before)
        self.assertEqual(after,{})
        self.assertFalse(report["changed"])
        self.assertFalse(report["published"])

    def test_bound_prelisting_evidence_cannot_be_discarded(self):
        summaries = [
            {"summary": {"currentRunLedgerBound": True}},
            {"batchObservedAt": "2026-12-10T07:34:33+00:00",
             "evidence": {"currentRunKind": "runtime-final-snapshot"},
             "summary": {"companiesWithCurrentRunRetention": 9}},
            {"displayObservedAt": "2026-12-10T07:34:33+00:00"},
            {"summary": {"companyPagesVerified": 1}},
            {"summary": {"companiesWithVerifiedDisplayedArticles": 0}},
            {"evidence": {"currentRunKind": "committed-snapshot"}},
            {"evidence": {"deploymentVerified": True}},
        ]
        for summary in summaries:
            with self.subTest(summary=summary):
                before = dict(self.before)
                before[release.SUMMARY] = release.encoded(summary)
                with self.assertRaisesRegex(ValueError, "release-would-discard-bound-prelisting-evidence"):
                    self.prepare(before=before)

    def test_unbound_summary_remains_rebuildable(self):
        before = dict(self.before)
        before[release.SUMMARY] = release.encoded({
            "batchObservedAt": None, "displayObservedAt": None,
            "evidence": {"scope": "current-run-ledger", "currentRunKind": "unavailable",
                         "publicationVerified": False, "deploymentVerified": False},
            "summary": {"currentRunLedgerBound": False, "companiesWithCurrentRunRetention": None,
                        "companiesWithVerifiedDisplayedArticles": None, "companyPagesVerified": 0,
                        "displayCoverageComplete": False},
        })
        _, after, report = self.prepare(before=before)
        self.assertEqual(set(after), {release.ARTICLES, release.SUMMARY})
        self.assertTrue(report["changed"])

    def test_empty_packet_preserves_bound_evidence(self):
        before = dict(self.before)
        before[release.SUMMARY] = release.encoded({"summary": {"currentRunLedgerBound": True}})
        packet = copy.deepcopy(self.packet)
        packet["items"] = []
        packet["reasons"] = {"topic-or-noise-hold": 1}
        original, after, report = self.prepare(packet=packet, before=before)
        self.assertEqual(original, before)
        self.assertEqual(after, {})
        self.assertFalse(report["changed"])

    def test_unrelated_row_mutation_rejected(self):
        original = enrich_tracking_snapshot.enrich
        def mutation(payload, config):
            enriched = original(payload,config)
            next(x for x in enriched["articles"] if x["sourceId"]=="fixture-existing")["summary"] = "unexpected rewrite"
            return enriched
        with mock.patch.object(enrich_tracking_snapshot,"enrich",side_effect=mutation):
            with self.assertRaisesRegex(ValueError,"release-would-change-unrelated-article"):
                self.prepare()

    def test_duplicate_json_fields_rejected(self):
        with self.assertRaises(ValueError):
            release.load_object(b'{"schemaVersion":1,"schemaVersion":1}')


if __name__ == "__main__":
    unittest.main()
