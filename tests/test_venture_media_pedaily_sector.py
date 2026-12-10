"""Bounded chip-sector discovery without changing evidence or publication policy."""
from datetime import date
import subprocess
import unittest

from tools import venture_media_sources as strict
from tools import venture_media_runtime as runtime
from tools.venture_media_transport import PublicTransport, DiscoveryTransportError

ROOT = strict.PEDAILY_CHIP_ROOT
HOME = "https://news.pedaily.cn/"
DETAIL = HOME + "202611/571405.shtml"
TITLE = "聚时科技完成数亿元C轮融资"
SPEC = {"id": "user-source-source-track-rcvvao-2", "name": "投资界",
        "sourceUrl": HOME, "adapter": "rss", "sourceCategory": "media",
        "sourceLevel": "待交叉验证", "platform": "用户媒体来源", "maxItems": 10}
COMPANIES = [{"company": "聚时科技", "aliases": [], "trackSlug": "track-6l9y0y"}]

def link(url, text="下一页"):
    return f'<a href="{url}">{text}</a>'

def detail_html():
    return ('<meta property="article:published_time" content="2026-11-05T13:29:00+08:00">'
            f'<h1 id="newstitle">{TITLE}</h1><div id="news-content">'
            + "聚时科技完成数亿元C轮融资，资金用于技术研发。" * 8 + "</div>")

class Crawler:
    @staticmethod
    def _external_article(spec, **fields):
        return {"sourceId": spec["id"], "company": fields["company"],
                "title": fields["title"], "publishedAt": fields["published_at"],
                "source": {"url": fields["url"], "level": fields["source_level"]}}

class FakeTransport:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []
    def request(self, url):
        self.calls.append(url)
        value = self.pages[url]
        if isinstance(value, Exception):
            raise value
        return value

class SectorTests(unittest.TestCase):
    def test_next_visible_sequential_and_bounded(self):
        self.assertEqual(strict.pedaily_chip_next_index_url(ROOT, link("/i-chip/2/")), ROOT + "2/")
        self.assertEqual(strict.pedaily_chip_next_index_url(ROOT + "2/", link(ROOT + "3/")), ROOT + "3/")
        self.assertEqual(strict.pedaily_chip_next_index_url(ROOT + "5/", link(ROOT + "6/")), "")

    def test_next_rejects_hidden_ambiguous_and_unreviewed_links(self):
        for html in (link("/i-chip/3/"), link("/i-chip/2/?q=x"),
                     link("https://evil.example/i-chip/2/"),
                     link("/2/"), link("/i-chip/2/", "2"),
                     '<div hidden>' + link("/i-chip/2/") + '</div>',
                     link("/i-chip/2/") + link("/i-chip/3/")):
            with self.subTest(html=html):
                self.assertEqual(strict.pedaily_chip_next_index_url(ROOT, html), "")
        self.assertEqual(strict.pedaily_chip_next_index_url(HOME, link("/i-chip/2/")), "")

    def collect(self, pages, clock=lambda: 0):
        transport = FakeTransport(pages)
        rows, receipt = runtime.collect_verified_documents(
            SPEC, Crawler, COMPANIES, transport, date(2026,12,10),
            audit=lambda *a, **k: None, clock=clock)
        return rows, receipt, transport.calls

    def test_live_shape_discovers_detail_under_same_source_identity(self):
        pages = {**{root: "<div>no more</div>" for root in strict.PEDAILY_SECTOR_ROOTS[1:]},
                 HOME: "<div>home</div>", ROOT: link("/i-chip/2/"),
                 ROOT+"2/": link("/i-chip/3/"), ROOT+"3/": link("/i-chip/4/"),
                 ROOT+"4/": link("/i-chip/5/"),
                 ROOT+"5/": link(DETAIL, TITLE)+link("/i-chip/6/"), DETAIL: detail_html()}
        rows, receipt, calls = self.collect(pages)
        self.assertEqual(calls, [HOME, ROOT, *strict.PEDAILY_SECTOR_ROOTS[1:],
                                 ROOT+"2/", ROOT+"3/", ROOT+"4/", ROOT+"5/", DETAIL])
        self.assertEqual(receipt["sectorIndexPages"], 8)
        self.assertEqual(receipt["sectorPagesByRoot"][ROOT], 5)
        self.assertFalse(receipt["discoveryComplete"])
        self.assertEqual(receipt["verified"], 1)
        self.assertEqual(rows[0]["sourceId"], SPEC["id"])
        self.assertEqual(rows[0]["source"]["level"], "待交叉验证")
        self.assertEqual(rows[0]["collectionEvidence"]["discoveryUrl"], ROOT+"5/")
        self.assertEqual(rows[0]["publishedAt"], "2026-11-05")

    def test_sector_failure_does_not_guess_or_retry_next_page(self):
        pages = {**{root: "<div>no more</div>" for root in strict.PEDAILY_SECTOR_ROOTS[1:]},
                 HOME: link(DETAIL, TITLE), ROOT: link("/i-chip/2/"),
                 ROOT+"2/": RuntimeError("http_status: 403"), DETAIL: detail_html()}
        rows, receipt, calls = self.collect(pages)
        self.assertEqual(calls, [HOME, ROOT, *strict.PEDAILY_SECTOR_ROOTS[1:], ROOT+"2/", DETAIL])
        self.assertEqual(receipt["sectorIndexPages"], 4)
        self.assertEqual(len(rows), 1)
        self.assertTrue(receipt["errors"])

    def test_no_sector_request_when_homepage_access_fails(self):
        rows, receipt, calls = self.collect({HOME: RuntimeError("robots_unavailable")})
        self.assertEqual(calls, [HOME])
        self.assertEqual(rows, [])
        self.assertTrue(receipt["errors"])

    def test_robots_applies_and_unreviewed_index_urls_rejected(self):
        calls = []
        def runner(args, **kwargs):
            url = args[-1]
            calls.append(url)
            if url.endswith("/robots.txt"):
                body = "User-agent: *\nDisallow: /i-chip/2/\n"
                typ = "text/plain"
            else:
                body = "<html>index</html>"
                typ = "text/html"
            return subprocess.CompletedProcess(args, 0, (body+f"\nVCIQ_CURL_META\t200\t{typ}\t{url}").encode(), b"")
        t = PublicTransport(runner=runner)
        self.assertIn("index", t.request(ROOT))
        with self.assertRaises(DiscoveryTransportError) as exc:
            t.request(ROOT+"2/")
        self.assertEqual(exc.exception.code, "robots_disallowed")
        for url in (ROOT+"6/", ROOT+"1/", ROOT+"02/", ROOT+"2/?q=x", HOME+"i-unknown/"):
            with self.assertRaises(DiscoveryTransportError) as exc:
                t.request(url)
            self.assertEqual(exc.exception.code, "url_not_allowed")
        self.assertEqual(calls, [HOME+"robots.txt", ROOT])

if __name__ == "__main__":
    unittest.main()
