"""Regression tests of the guarded CENA RSS adapter."""
from datetime import datetime, timezone
from unittest import TestCase, mock
from xml.etree import ElementTree as ET

try:
    from tools import cena_official_rss as cena
except ImportError:
    import cena_official_rss as cena

NOW = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
DATE = "Tue, 08 Dec 2026 14:27:34 +0800"
URL = "https://www.cena.com.cn/semi/20261208/12345.html"
TITLE = "某企业发布先进封装芯片产品"
SPEC = {"id": cena.SOURCE_ID, "url": cena.FEED, "name": cena.PUBLISHER, "adapter": "cena_official_rss", "sourceLevel": "媒体报道", "maxItems": 3}


def feed(rows, publisher=cena.PUBLISHER, link="https://www.cena.com.cn/"):
    r = ET.Element("rss")
    c = ET.SubElement(r, "channel")
    ET.SubElement(c, "title").text = publisher
    ET.SubElement(c, "link").text = link
    for t,u,d in rows:
        i = ET.SubElement(c,"item")
        ET.SubElement(i,"title").text=t
        ET.SubElement(i,"link").text=u
        ET.SubElement(i,"pubDate").text=d
        ET.SubElement(i,"description").text="must not copy"
    return ET.tostring(r)


def page(title=TITLE, date="2026-12-08 14:27"):
    return f"<html><head><title>{title} - 中国电子报</title></head><body><p>发布时间：{date}</p></body></html>".encode()


def make(spec, **kw):
    return {**kw, "source": {"url":kw["url"]}}


class CenaOfficialRssTests(TestCase):
    def test_valid(self):
        rows=cena.parse_feed(feed([(TITLE,URL,DATE)]),NOW)
        self.assertEqual(rows[0]["sector"],"半导体")
        self.assertEqual(rows[0]["decision"],"metadata-candidate")
        self.assertNotIn("description",rows[0])

    def test_wrong_identity(self):
        for payload in (feed([],publisher="other"), feed([],link="https://other.test/")):
            with self.assertRaises(ValueError):cena.parse_feed(payload,NOW)

    def test_unsafe_xml(self):
        with self.assertRaises(ValueError):cena.parse_feed(b"<!DOCTYPE rss><rss/>",NOW)

    def test_bad_links(self):
        for url in ("http://www.cena.com.cn/semi/20261208/12345.html",URL+"?tracking=x",URL+"#fragment","https://www.cena.com.cn@other.test/semi/20261208/12345.html","https://www.cena.com.cn/robots.txt"):
            self.assertIsNone(cena.article_url(url))

    def test_date_required(self):
        self.assertEqual(cena.parse_feed(feed([(TITLE,URL,"2026-12-08 14:27")]),NOW)[0]["decision"],"invalid-metadata")

    def test_old_and_future(self):
        for date in ("2026-12-10T00:00:00+08:00","2026-11-30T00:00:00+08:00"):
            self.assertEqual(cena.parse_feed(feed([(TITLE,URL,date)]),NOW)[0]["decision"],"outside-freshness-window")

    def test_duplicate_and_conflict(self):
        self.assertEqual([x["decision"] for x in cena.parse_feed(feed([(TITLE,URL,DATE)]*2),NOW)],["metadata-candidate","duplicate-url"])
        self.assertEqual([x["decision"] for x in cena.parse_feed(feed([(TITLE,URL,DATE),("另一个芯片标题",URL,DATE)]),NOW)],["conflicting-url","conflicting-url"])

    def test_noise_and_ambiguous(self):
        for title in ("芯片培训报名","机器人和芯片产业动态","一般行业消息"):
            self.assertEqual(cena.parse_feed(feed([(title,URL,DATE)]),NOW)[0]["decision"],"topic-or-noise-hold")

    def test_robots_unknown(self):
        for payload in (b"<html></html>",b"unknown"):
            with self.assertRaises(ValueError):cena.robots_policy(payload)

    def test_robots_blocks_before_feed(self):
        transport=mock.Mock(return_value=b"User-agent: *\nDisallow: /\n")
        with self.assertRaises(ValueError):cena.collect(SPEC,"VCIQ/1.0",make_article=make,infer_sector=lambda *_:"半导体",audit=mock.Mock(),transport=transport,now=NOW)
        self.assertEqual(transport.call_count,1)

    def test_original_matches_local_minute(self):
        row=cena.parse_feed(feed([(TITLE,URL,DATE)]),NOW)[0]
        self.assertTrue(cena.original_matches(page(),row))
        self.assertFalse(cena.original_matches(page(date="2026-12-08 11:27"),row))
        self.assertFalse(cena.original_matches(page(title="其他标题"),row))
        self.assertFalse(cena.original_matches(page().replace("中国电子报".encode(),b"unknown"),row))

    def test_collect_valid_and_timestamp(self):
        transport=mock.Mock(side_effect=[b"User-agent: *\nAllow: /\n",feed([(TITLE,URL,DATE)]),page()])
        audit=mock.Mock()
        rows,raw,counts=cena.collect(SPEC,"VCIQ/1.0",make_article=make,infer_sector=lambda *_:"半导体",audit=audit,transport=transport,now=NOW)
        self.assertEqual(raw,1)
        self.assertEqual(counts,{"parser-accepted":1})
        self.assertEqual(rows[0]["published_at"],"2026-12-08")
        self.assertEqual(rows[0]["source"]["publisherRssPublishedAt"],"2026-12-08T06:27:34+00:00")
        self.assertEqual(rows[0]["summary"],"")
        self.assertTrue(audit.call_args.kwargs["detail_fetch_succeeded"])

    def test_sector_disagreement(self):
        transport=mock.Mock(side_effect=[b"User-agent: *\nAllow: /\n",feed([(TITLE,URL,DATE)])])
        rows,_,counts=cena.collect(SPEC,"VCIQ/1.0",make_article=make,infer_sector=lambda *_:"AI / AGI",audit=mock.Mock(),transport=transport,now=NOW)
        self.assertEqual(rows,[])
        self.assertEqual(counts,{"sector-disagreement-hold":1})
        self.assertEqual(transport.call_count,2)

    def test_original_blocked(self):
        transport=mock.Mock(side_effect=[b"User-agent: *\nDisallow: /semi/\n",feed([(TITLE,URL,DATE)])])
        rows,_,counts=cena.collect(SPEC,"VCIQ/1.0",make_article=make,infer_sector=lambda *_:"半导体",audit=mock.Mock(),transport=transport,now=NOW)
        self.assertEqual(rows,[])
        self.assertEqual(counts,{"robots-denied-original":1})

    def test_original_mismatch_held(self):
        transport=mock.Mock(side_effect=[b"User-agent: *\nAllow: /\n",feed([(TITLE,URL,DATE)]),page(date="2026-12-07 14:27")])
        rows,_,counts=cena.collect(SPEC,"VCIQ/1.0",make_article=make,infer_sector=lambda *_:"半导体",audit=mock.Mock(),transport=transport,now=NOW)
        self.assertEqual(rows,[])
        self.assertEqual(counts,{"original-identity-or-date-hold":1})

class CenaNativeWiringTests(TestCase):
    @staticmethod
    def native_row(source_id, title=TITLE, published_at="2026-12-08", sector="半导体"):
        return {"id":source_id,"sourceId":source_id,"title":title,"publishedAt":published_at,
                "sector":sector,"company":"某企业","importance":50,
                "source":{"name":source_id,"url":"https://example.org/"+source_id,
                          "level":"媒体报道","platform":"专业媒体"}}

    def test_native_hook_and_audit_counts(self):
        from tools import crawl_articles as native
        spec={**SPEC,"platform":"专业媒体","region":"中国"}
        with mock.patch.object(cena,"collect",return_value=([],30,{"topic-or-noise-hold":30})) as collect:
            with mock.patch.object(native,"fetch_text",side_effect=AssertionError("generic transport must not run")):
                rows,status=native._crawl_config_source(spec,"VCIQ/1.0")
        self.assertEqual(rows,[])
        self.assertEqual(status["status"],"empty")
        self.assertEqual(status["rssRawEntries"],30)
        self.assertEqual(status["rssAdmissionCounts"],{"topic-or-noise-hold":30})
        collect.assert_called_once()

    def test_configuration_is_bounded(self):
        from tools import crawl_articles as native
        specs=[r for r in native.load_config()["feeds"] if r["id"]==cena.SOURCE_ID]
        self.assertEqual(len(specs),1)
        self.assertEqual(specs[0]["adapter"],"cena_official_rss")
        self.assertEqual(specs[0]["url"],cena.FEED)
        self.assertLessEqual(specs[0]["maxItems"],cena.MAX_DETAIL)
        self.assertEqual(specs[0]["sourceLevel"],"媒体报道")

    def test_scoped_duplicate_never_removes_other_media(self):
        from tools import tracking_quality
        original=self.native_row("ordinary-media")
        new=self.native_row(cena.SOURCE_ID)
        rows,count=tracking_quality.cluster_tracking_articles([new,original])
        self.assertEqual(count,1)
        self.assertEqual(rows,[original])
        self.assertNotIn("relatedSources",original)

    def test_other_media_pair_unchanged(self):
        from tools import tracking_quality
        rows,count=tracking_quality.cluster_tracking_articles([self.native_row("ordinary-a"),self.native_row("ordinary-b")])
        self.assertEqual(count,0)
        self.assertEqual(len(rows),2)

    def test_cena_nonmatching_pairs_unchanged(self):
        from tools import tracking_quality
        new=self.native_row(cena.SOURCE_ID)
        for other in (self.native_row("ordinary-media",published_at="2026-12-01"),
                      self.native_row("ordinary-media",published_at=""),
                      self.native_row("ordinary-media",sector="机器人"),
                      self.native_row("ordinary-media",title="企业年度经营情况与行业市场分析")):
            rows,count=tracking_quality.cluster_tracking_articles([new,other])
            self.assertEqual(count,0)
            self.assertEqual(len(rows),2)

class CenaTransportTests(TestCase):
    def test_timeout_retry_for_robots_and_feed_only(self):
        from urllib.error import URLError
        for url in (cena.ROBOTS, cena.FEED):
            response=mock.MagicMock()
            response.__enter__.return_value=response
            response.status=200
            response.headers={}
            response.read.return_value=b"data"
            opener=mock.Mock()
            opener.open.side_effect=[URLError(TimeoutError("timed out")),response]
            with mock.patch.object(cena,"build_opener",return_value=opener):
                self.assertEqual(cena.fetch(url,"VCIQ/1.0",100),b"data")
            self.assertEqual(opener.open.call_count,2)

    def test_detail_timeout_no_retry(self):
        opener=mock.Mock()
        opener.open.side_effect=TimeoutError("timed out")
        with mock.patch.object(cena,"build_opener",return_value=opener):
            with self.assertRaises(TimeoutError):
                cena.fetch(URL,"VCIQ/1.0",100)
        self.assertEqual(opener.open.call_count,1)

    def test_http_denials_and_certificates_no_retry(self):
        from urllib.error import HTTPError, URLError
        from ssl import SSLCertVerificationError
        for exc in (HTTPError(cena.FEED,403,"Forbidden",None,None),
                    HTTPError(cena.FEED,429,"Too Many Requests",None,None),
                    URLError(SSLCertVerificationError("certificate error"))):
            opener=mock.Mock()
            opener.open.side_effect=exc
            with mock.patch.object(cena,"build_opener",return_value=opener):
                with self.assertRaises(URLError):
                    cena.fetch(cena.FEED,"VCIQ/1.0",100)
            self.assertEqual(opener.open.call_count,1)

