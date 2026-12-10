"""Local review packet regression tests; no network or snapshot writes."""
import copy
from datetime import datetime,timedelta,timezone
import unittest

from tools import cena_local_handoff as h
from tools import crawl_articles as native
from tools import source_evidence,article_publication_gate,article_observation,tracking_quality,snapshot_retention

class LocalHandoffTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime.now(timezone.utc).replace(microsecond=0)
        self.baseline=h.encoded({"articleCount":0,"articles":[]})
        pub=(self.now-timedelta(hours=3)).astimezone(timezone(timedelta(hours=8)))
        self.packet={
            "schemaVersion":1,"kind":"cena-local-review-packet","sourceId":h.SOURCE,"feedUrl":h.FEED,
            "observedAt":(self.now-timedelta(minutes=1)).isoformat(),
            "baselineSha256":h.digest(self.baseline),"feedSha256":"1"*64,"robotsSha256":"2"*64,
            "rawCount":1,"reasons":{"parser-accepted":1},"publicationAllowed":False,
            "items":[{
                "title":"人工智能模型发布技术进展","url":f"https://www.cena.com.cn/intelligence/{pub:%Y%m%d}/12345.html",
                "rssPublishedAt":pub.isoformat(),"originalPublishedText":pub.strftime("%Y-%m-%d %H:%M"),
                "originalSha256":"3"*64,"sector":"AI / AGI"
            }]
        }

    def replay(self,packet=None,baseline=None,tracks=("AI / AGI",),quarantined=(),wechat=()):
        return h.replay(self.packet if packet is None else packet,self.baseline if baseline is None else baseline,self.now,
                        native=native,source_evidence=source_evidence,publication_gate=article_publication_gate,
                        observation=article_observation,tracking_quality=tracking_quality,
                        retention=snapshot_retention,enabled_tracks=tracks,quarantined_ids=quarantined,wechat_items=wechat)

    def assert_invalid(self,packet,reason,baseline=None):
        with self.assertRaisesRegex(ValueError,reason):
            h.validate(packet,self.baseline if baseline is None else baseline,self.now)

    def test_valid_native_replay(self):
        accepted,report=self.replay()
        self.assertEqual(len(accepted),1)
        row=accepted[0]
        self.assertEqual(row["sourceId"],h.SOURCE)
        self.assertEqual(row["source"]["evidenceGrade"],"C")
        self.assertEqual(row["source"]["sourceRole"],"corroboration")
        self.assertEqual(row["sector"],"AI / AGI")
        self.assertTrue(row["source"]["publisherRssPublishedAt"])
        self.assertFalse(report["publicationAllowed"])
        self.assertEqual(report["baselineCount"],0)

    def test_stale_baseline(self):
        self.assert_invalid(self.packet,"stale-baseline",b'{"articleCount":1,"articles":[]}')

    def test_no_packet_publication_grant(self):
        p=copy.deepcopy(self.packet);p["publicationAllowed"]=True
        self.assert_invalid(p,"invalid-provenance")

    def test_invalid_source_identity(self):
        p=copy.deepcopy(self.packet);p["sourceId"]="wechat-rss"
        self.assert_invalid(p,"invalid-provenance")

    def test_original_url(self):
        p=copy.deepcopy(self.packet);p["items"][0]["url"]+="?redirect=example"
        self.assert_invalid(p,"invalid-original-url")

    def test_visible_date_disagreement(self):
        p=copy.deepcopy(self.packet);row=p["items"][0]
        row["originalPublishedText"]=(h.stamp(row["rssPublishedAt"])-timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
        self.assert_invalid(p,"original-date-disagreement")

    def test_missing_timezone(self):
        p=copy.deepcopy(self.packet);row=p["items"][0]
        row["rssPublishedAt"]=h.stamp(row["rssPublishedAt"]).replace(tzinfo=None).isoformat()
        self.assert_invalid(p,"invalid-timestamp")

    def test_expired_receipt(self):
        p=copy.deepcopy(self.packet);p["observedAt"]=(self.now-timedelta(hours=25)).isoformat()
        self.assert_invalid(p,"expired-or-future-receipt")

    def test_future_receipt(self):
        p=copy.deepcopy(self.packet);p["observedAt"]=(self.now+timedelta(minutes=1)).isoformat()
        self.assert_invalid(p,"expired-or-future-receipt")

    def test_stale_article(self):
        p=copy.deepcopy(self.packet);pub=h.stamp(p["items"][0]["rssPublishedAt"])-timedelta(days=8)
        p["items"][0]["rssPublishedAt"]=pub.isoformat()
        p["items"][0]["originalPublishedText"]=pub.strftime("%Y-%m-%d %H:%M")
        self.assert_invalid(p,"outside-publication-window")

    def test_extra_body_field(self):
        p=copy.deepcopy(self.packet);p["items"][0]["body"]="not permitted"
        self.assert_invalid(p,"invalid-candidate-fields")

    def test_audit_count_mismatch(self):
        p=copy.deepcopy(self.packet);p["rawCount"]=2
        self.assert_invalid(p,"invalid-audit-counts")

    def test_duplicate_in_packet(self):
        p=copy.deepcopy(self.packet);p["items"].append(copy.deepcopy(p["items"][0]));p["rawCount"]=2;p["reasons"]["parser-accepted"]=2
        self.assert_invalid(p,"duplicate-packet-material")

    def test_disabled_track_held(self):
        rows,report=self.replay(tracks=("机器人",))
        self.assertEqual(rows,[])
        self.assertEqual(report["duplicateOrPolicyHolds"],{"disabled-track":1})

    def test_quarantine_held(self):
        with self.assertRaisesRegex(ValueError,"publication-quarantined"):
            self.replay(quarantined=(h.SOURCE,))

    def test_existing_article_held_without_mutation(self):
        rows,_=self.replay()
        baseline=h.encoded({"articleCount":1,"articles":rows})
        p=copy.deepcopy(self.packet);p["baselineSha256"]=h.digest(baseline)
        accepted,report=self.replay(packet=p,baseline=baseline)
        self.assertEqual(accepted,[])
        self.assertEqual(report["duplicateOrPolicyHolds"],{"existing-material":1})
        self.assertEqual(baseline,h.encoded({"articleCount":1,"articles":rows}))

    def test_wechat_duplicate_held(self):
        item=self.packet["items"][0]
        rows,report=self.replay(wechat=[{"title":item["title"],"href":"https://mp.weixin.qq.com/s/fixture","publishedAt":item["rssPublishedAt"]}])
        self.assertEqual(rows,[])
        self.assertEqual(report["duplicateOrPolicyHolds"],{"wechat-duplicate-hold":1})

    def test_old_wechat_title_not_duplicate(self):
        item=self.packet["items"][0]
        old=(h.stamp(item["rssPublishedAt"])-timedelta(days=5)).isoformat()
        rows,_=self.replay(wechat=[{"title":item["title"],"href":"https://mp.weixin.qq.com/s/fixture","publishedAt":old}])
        self.assertEqual(len(rows),1)

if __name__=="__main__":unittest.main()
