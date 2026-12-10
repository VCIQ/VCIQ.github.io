"""Regression for four bounded publisher category routes and a shared budget."""
import unittest
import subprocess
from datetime import date
from tools import venture_media_sources as strict
from tools import venture_media_runtime as runtime
from tools.venture_media_transport import PublicTransport, DiscoveryTransportError
from test_venture_media_pedaily_sector import (
    SPEC, Crawler, FakeTransport, link, detail_html, HOME, ROOT, COMPANIES,
)

class MultiSectorTests(unittest.TestCase):
    def test_observed_microscope_phrase_is_not_company_attribution(self):
        company = {"company": "速显微", "aliases": []}
        false_title = "深度医疗完成近亿元B轮融资，加速显微镜手术机器人多适应症临床与海外拓展"
        false_body = "深度医疗宣布完成融资，将加速显微镜手术机器人研发及市场拓展。" * 8
        true_title = "速显微科技发布新产品，加速显微镜技术研发"
        true_body = "速显微科技发布新产品并介绍研发进展，将加速显微镜相关技术创新。" * 8
        day = date(2026, 12, 10)
        url = HOME + "202612/580001.shtml"
        for title in (false_title, false_title.replace("加速显微镜", "加速 显微 镜")):
            with self.subTest(title=title):
                self.assertFalse(runtime._mentions(title, company))
                fields = {"url": url, "publisher": "pedaily", "title": title,
                          "body": false_body, "publishedAt": "2026-12-04"}
                self.assertEqual(strict.evaluate_watchlist_candidate(fields, [company], day)["reason"],
                                 "watchlist_title_missing")
        self.assertTrue(runtime._mentions(true_title, company))
        fields = {"url": url, "publisher": "pedaily", "title": true_title,
                  "body": false_body, "publishedAt": "2026-12-04"}
        self.assertEqual(strict.evaluate_watchlist_candidate(fields, [company], day)["reason"],
                         "watchlist_body_missing")
        fields["body"] = true_body
        result = strict.evaluate_watchlist_candidate(fields, [company], day)
        self.assertTrue(result["eligible"])
        self.assertEqual([m["company"] for m in result["matches"]], ["速显微"])
        # A separate true mention must survive even when the collision comes first.
        self.assertTrue(runtime._mentions("加速显微镜创新，速显微科技发布新品", company))

    def test_false_microscope_title_spends_no_detail_budget(self):
        false_url = HOME + "202612/580001.shtml"
        pages = {HOME: link(false_url, "深度医疗融资，加速显微镜机器人研发")}
        pages.update({root: "<div>no more</div>" for root in strict.PEDAILY_SECTOR_ROOTS})
        transport = FakeTransport(pages)
        audit = []
        rows, receipt = runtime.collect_verified_documents(
            SPEC, Crawler, [{"company": "速显微", "aliases": []}], transport,
            date(2026, 12, 10), audit=lambda *a, **k: audit.append(a[4]), clock=lambda: 0)
        self.assertEqual(rows, [])
        self.assertEqual(receipt["detailAttempts"], 0)
        self.assertEqual(audit, ["no-watchlist-title-mention"])
        self.assertNotIn(false_url, transport.calls)

    def test_only_exact_observed_category_next_links(self):
        for root in strict.PEDAILY_SECTOR_ROOTS:
            with self.subTest(root=root):
                self.assertEqual(strict.pedaily_sector_next_index_url(root, link(root+"2/")), root+"2/")
                self.assertEqual(strict.pedaily_sector_next_index_url(root+"2/", link(root+"3/")), root+"3/")
                self.assertEqual(strict.pedaily_sector_next_index_url(root+"5/", link(root+"6/")), "")
                self.assertEqual(strict.pedaily_sector_next_index_url(root, link(root+"3/")), "")
                self.assertEqual(strict.pedaily_sector_next_index_url(root, link(root+"2/?x=1")), "")
                other = next(x for x in strict.PEDAILY_SECTOR_ROOTS if x != root)
                self.assertEqual(strict.pedaily_sector_next_index_url(root, link(other+"2/")), "")

    def test_shared_budget_uses_newest_hints_then_verified_dates(self):
        pages = {HOME: "<div>home</div>"}
        # 20 detail candidates across 4 roots, one per page.
        details = {}
        for j, root in enumerate(strict.PEDAILY_SECTOR_ROOTS):
            for i in range(1, 6):
                url = root if i == 1 else root+str(i)+"/"
                article = HOME+f"202611/{580000+j*5+i}.shtml"
                pages[url] = link(article, "聚时科技完成融资")
                if i < 5:
                    pages[url] += link(root+str(i+1)+"/")
                # Deliberately invert URL ordering versus verified dates.
                day = 30 - (j*5+i)
                details[article] = detail_html().replace("2026-11-05T", f"2026-11-{day:02d}T")
        pages.update(details)
        transport = FakeTransport(pages)
        rows, receipt = runtime.collect_verified_documents(
            SPEC, Crawler, COMPANIES, transport, date(2026,12,10),
            audit=lambda *a, **k: None, clock=lambda: 0)
        self.assertEqual(receipt["sectorIndexPages"], 20)
        self.assertEqual(receipt["sectorIndexBudget"], 20)
        self.assertEqual(receipt["detailAttempts"], 16)
        self.assertEqual(len(rows), 16)
        self.assertEqual(transport.calls[1:5], list(strict.PEDAILY_SECTOR_ROOTS))
        self.assertEqual(transport.calls[21], HOME+"202611/580020.shtml")
        self.assertEqual([r["publishedAt"] for r in rows],
                         sorted([r["publishedAt"] for r in rows], reverse=True))
        self.assertTrue(all(r["sourceId"] == SPEC["id"] for r in rows))
        self.assertFalse(receipt["discoveryComplete"])

    def test_www_indexes_have_own_robots_and_no_detail_fallback(self):
        calls = []
        def runner(args, **kwargs):
            url = args[-1]; calls.append(url)
            if url.endswith("/robots.txt"):
                body = "User-agent: *\nDisallow: /i109/\n"
                typ = "text/plain"
            else:
                body = "<html>index</html>"; typ = "text/html"
            return subprocess.CompletedProcess(args, 0, (body+f"\nVCIQ_CURL_META\t200\t{typ}\t{url}").encode(), b"")
        t = PublicTransport(runner=runner)
        self.assertIn("index", t.request(strict.PEDAILY_SECTOR_ROOTS[1]))
        self.assertIn("index", t.request(strict.PEDAILY_SECTOR_ROOTS[2]+"3/"))
        with self.assertRaises(DiscoveryTransportError) as exc:
            t.request(strict.PEDAILY_SECTOR_ROOTS[3])
        self.assertEqual(exc.exception.code, "robots_disallowed")
        for url in ("https://www.pedaily.cn/",
                    "https://www.pedaily.cn/202611/571956.shtml",
                    "https://www.pedaily.cn/i107/6/",
                    "https://www.pedaily.cn/i107/2/?x=1",
                    "https://www.pedaily.cn/i-manufacturing/"):
            with self.assertRaises(DiscoveryTransportError) as exc:
                t.request(url)
            self.assertEqual(exc.exception.code, "url_not_allowed")
        self.assertEqual(calls, ["https://www.pedaily.cn/robots.txt",
                                 strict.PEDAILY_SECTOR_ROOTS[1],
                                 strict.PEDAILY_SECTOR_ROOTS[2]+"3/"])

    def test_403_stops_further_category_requests(self):
        ai = strict.PEDAILY_SECTOR_ROOTS[1]
        transport = FakeTransport({HOME: "<div>home</div>", ROOT: link("/i-chip/2/"),
                                   ai: RuntimeError("http_status: 403")})
        rows, receipt = runtime.collect_verified_documents(
            SPEC, Crawler, COMPANIES, transport, date(2026,12,10),
            audit=lambda *a, **k: None, clock=lambda: 0)
        self.assertEqual(rows, [])
        self.assertEqual(transport.calls, [HOME, ROOT, ai])
        self.assertEqual(receipt["sectorIndexPages"], 1)
        self.assertIn("http_status: 403", receipt["errors"])
        self.assertFalse(receipt["discoveryComplete"])

if __name__ == "__main__":
    unittest.main()
