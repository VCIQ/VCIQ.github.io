import unittest

from tools import audit_site_bounded_recall as recall


class SiteBoundedRecallTests(unittest.TestCase):
    def test_same_filter_native_rss_compared_with_search(self):
        sid, host, direct = recall.TARGETS["amd"]
        search = {"id": sid, "name": "AMD", "url": "https://www.bing.com/search?format=rss",
                  "allowedHosts": [host], "keywords": ["AI"], "maxItems": 10,
                  "sourceLevel": "媒体报道", "region": "美国", "sector": "半导体"}
        native = {**search, "id": "amd-newsroom", "url": direct}
        def feed(url, title):
            return ("<rss><channel><item><title>" + title + "</title><link>" + url
                    + "</link><pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate>"
                    "<description>AI news</description></item></channel></rss>")
        bodies = {search["url"]: feed("https://outside.example/news/one", "AI news"),
                  direct: feed("https://newsroom.amd.com/news/one", "AI news")}
        result = recall.compare_routes("amd", search, native, bodies.__getitem__,
                                      baseline_urls={"https://newsroom.amd.com/news/one"})
        self.assertEqual(result["search"]["strictPublisherUniqueUrls"], 0)
        self.assertEqual(result["direct"]["strictPublisherUniqueUrls"], 1)
        self.assertEqual(result["directOnlyUniqueUrls"], 1)
        self.assertFalse(result["publicationAuthorized"])
        self.assertEqual(result["existingNativePolicy"]["parserAccepted"], 1)
        self.assertEqual(result["existingNativePolicy"]["directAiUrlsAlreadyCovered"], 1)
        self.assertEqual(result["existingNativePolicy"]["directAiUrlsNotCovered"], 0)
        self.assertEqual(result["existingNativePolicy"]["alreadyInBaseline"], 1)
        self.assertEqual(result["directNewRelativeToBaseline"], 0)

    def test_institution_scope_replays_same_capture_without_changing_ai_policy(self):
        from unittest.mock import patch
        sid, host, direct = recall.TARGETS["qiming"]
        search = {"id": sid, "name": "AI", "url": "https://www.bing.com/search?format=rss",
                  "allowedHosts": [host], "keywords": ["AI"], "maxItems": 10}
        institution = {"id": recall.institution.SOURCES["qiming"][0],
                       "sourceUrl": "https://www.qimingvc.com/cn/news/example",
                       "keywords": ["启明创投"]}
        calls = []
        def fetch(url):
            calls.append(url)
            return "<rss><channel/></rss>" if url == search["url"] else "document"
        def run_source(source, spec, limit, get, *, accepted_rows):
            get(direct)
            url = "https://www.qimingvc.com/cn/news/example"
            get(url)
            if spec["keywords"] == ["启明创投"]:
                accepted_rows.append({"source": {"url": url}})
            return {"status": "checked", "attempted": 1, "fetched": 1,
                    "proposedAccepted": len(accepted_rows), "results": []}
        with patch.object(recall.institution, "run_source", side_effect=run_source):
            result = recall.compare_routes("qiming", search, {}, fetch,
                                          institution_spec=institution)
        self.assertEqual(len(calls), 3)
        self.assertEqual(result["direct"]["parserAccepted"], 0)
        self.assertEqual(result["existingInstitutionPolicy"]["institutionOnlyUniqueUrls"], 1)
        self.assertFalse(result["publicationAuthorized"])

    def test_disallow_unsafe_or_offsite_article_addresses(self):
        for url in ("https://newsroom.amd.com.evil.example/news/1",
                    "http://newsroom.amd.com/news/1",
                    "https://user@newsroom.amd.com/news/1",
                    "https://newsroom.amd.com:444/news/1",
                    "https://newsroom.amd.com/"):
            self.assertFalse(recall.allowed_article(url, "newsroom.amd.com"))

    def test_non_rss_and_config_drift_fail_closed(self):
        with self.assertRaises(ValueError):
            recall.rss_observation("<html/>", {}, "example.com")
        with self.assertRaises(ValueError):
            recall.compare_routes("amd", {"id": "unexpected"}, {}, lambda _: self.fail())
