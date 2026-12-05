import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from tools import crawl_research_reports as reports
from tools import research_report_adapters as adapters


class ResearchReportCrawlerTests(unittest.TestCase):
    def company(self):
        return {"slug": "joby", "name": "Joby Aviation", "ticker": "JOBY", "market": "美股", "sector": "商业航天"}

    def record(self, slug="old", url="https://example.com/report.pdf", **overrides):
        return {
            "id": slug, "slug": slug, "title": "Joby Annual Report", "publishedAt": "2025-12-01",
            "companySlug": "joby", "originalPdfUrl": url, "sourcePageUrl": "https://example.com/reports",
            "indexedAt": "2026-12-04T00:00:00+00:00", "storageMode": "external", **overrides,
        }

    def test_parse_jsonp(self):
        payload = reports.parse_json_or_jsonp(
            b'callback({"data":[{"infoCode":"AP1"}]});'
        )
        self.assertEqual(payload["data"][0]["infoCode"], "AP1")

    def test_link_builders_do_not_request_pdf_or_invent_publication_date(self):
        with patch.object(reports, "request_bytes", side_effect=AssertionError("PDF download attempted")):
            public = reports.build_public_report({"url": "https://example.com/report.pdf", "title": "Annual report", "sourcePageUrl": "https://example.com/reports"}, self.company())
            eastmoney = reports.build_eastmoney_report({"infoCode": "AP123", "title": "公司深度研究"}, self.company())
        self.assertEqual(public["sourcePageUrl"], "https://example.com/reports")
        self.assertEqual(public["publishedAt"], "")
        for record in (public, eastmoney):
            self.assertEqual(record["storageMode"], "external")
            self.assertNotIn("localPdfUrl", record)
            self.assertNotIn("fileSizeBytes", record)

    def test_discovery_rejects_pdf_url_before_network_access(self):
        with patch.object(reports, "urlopen") as network:
            with self.assertRaises(reports.PdfDownloadDisabled):
                reports.request_bytes("https://example.com/report.PDF?x=1")
        network.assert_not_called()

    def test_discovery_rejects_pdf_headers_without_reading_body(self):
        response = MagicMock()
        response.headers = {"Content-Type": "application/pdf"}
        response.geturl.return_value = "https://example.com/download"
        response.__enter__.return_value = response
        with patch.object(reports, "urlopen", return_value=response):
            with self.assertRaises(reports.PdfDownloadDisabled):
                reports.request_bytes("https://example.com/download")
        response.read.assert_not_called()

    def test_discovery_stops_after_pdf_signature_when_headers_are_wrong(self):
        response = MagicMock()
        response.headers = {"Content-Type": "text/html"}
        response.geturl.return_value = "https://example.com/download"
        response.read.return_value = b"%PDF-1.7\n"
        response.__enter__.return_value = response
        with patch.object(reports, "urlopen", return_value=response):
            with self.assertRaises(reports.PdfDownloadDisabled):
                reports.request_bytes("https://example.com/download")
        self.assertEqual(response.read.call_count, 1)

    def test_duplicate_content_preserves_both_routes_and_original_urls(self):
        first = self.record(contentGitBlobSha1="a" * 40, localPdfUrl="/research-reports/old.pdf", archivedAt="2026-12-01T00:00:00Z")
        second = self.record("other", "https://example.com/alternate.pdf", contentGitBlobSha1="a" * 40)
        merged = reports.deduplicate_reports([first, second])
        self.assertEqual(len(merged), 1)
        self.assertEqual({merged[0]["slug"], *merged[0]["aliases"]}, {"old", "other"})
        self.assertEqual({merged[0]["originalPdfUrl"], *merged[0]["alternatePdfUrls"]}, {first["originalPdfUrl"], second["originalPdfUrl"]})
        self.assertNotIn("localPdfUrl", merged[0])
        self.assertNotIn("archivedAt", merged[0])
        self.assertIn("localPdfUrl", first)  # Pure migration must not mutate caller data.
        self.assertEqual(reports.deduplicate_reports(merged), merged)

    def test_shared_company_source_page_is_not_a_duplicate(self):
        records = [self.record(), self.record("other", "https://example.com/report-2024.pdf")]
        self.assertEqual(len(reports.deduplicate_reports(records)), 2)

    def test_new_source_page_keeps_known_publication_metadata(self):
        new = self.record(publishedAt="")
        previous = self.record(publishedAt="2025-12-01", fileSizeBytes=2048)
        merged = reports.deduplicate_reports([new, previous])[0]
        self.assertEqual(merged["sourcePageUrl"], "https://example.com/reports")
        self.assertEqual(merged["publishedAt"], "2025-12-01")
        self.assertEqual(merged["fileSizeBytes"], 2048)

    def test_url_identity_preserves_signed_query_parameters(self):
        self.assertEqual(reports.canonical_url("https://EXAMPLE.com/a.pdf?sig=one#page=2"), "https://example.com/a.pdf?sig=one")
        records = [self.record(url="https://example.com/a.pdf?sig=one"), self.record("other", "https://example.com/a.pdf?sig=two")]
        self.assertEqual(len(reports.deduplicate_reports(records)), 2)
        self.assertEqual(reports.canonical_url("javascript:alert(1)"), "")
        self.assertEqual(reports.canonical_url("https://user:secret@example.com/a.pdf"), "")

    def test_company_window_eviction_keeps_old_reader_aliases(self):
        old = self.record(aliases=["older-bookmark"])
        new = [self.record(f"new-{i}", f"https://example.com/new-{i}.pdf", publishedAt="2026-12-04") for i in range(3)]
        with patch.object(reports, "fetch_eastmoney_reports", return_value=[]), patch.object(reports, "discover_public_pdf_candidates", return_value=[]):
            with patch.object(reports, "build_public_report", side_effect=new):
                current, _ = reports.crawl_company(self.company(), "", "", [{"url": r["originalPdfUrl"]} for r in new], [old])
        self.assertNotIn("old", {r["slug"] for r in current})
        active, history = reports.retain_reader_history(current, [old])
        self.assertEqual(len(active), 3)
        self.assertEqual(history[0]["slug"], "old")
        self.assertIn("older-bookmark", history[0]["aliases"])

    def test_global_window_eviction_and_removed_company_keep_reader_routes(self):
        old = self.record()
        other_company = self.record("removed-company", "https://example.com/removed.pdf", companySlug="removed")
        new = [self.record(f"new-{i}", f"https://example.com/new-{i}.pdf") for i in range(48)]
        active, history = reports.retain_reader_history(new, [old, other_company])
        self.assertEqual(len(active), 48)
        self.assertEqual({r["slug"] for r in history}, {"old", "removed-company"})

    def test_history_keeps_unique_routes_and_only_short_metadata(self):
        old = self.record("pinned", indexedAt="2020-01-01T00:00:00Z", summary="x" * 1000)
        newer = [self.record(f"history-{i}", f"https://example.com/{i}.pdf") for i in range(110)]
        _, history = reports.retain_reader_history([], [old, *newer])
        self.assertEqual(len(history), 111)
        pinned = next(r for r in history if r["slug"] == "pinned")
        self.assertLessEqual(len(pinned["summary"]), 400)

    def test_index_budget_failure_preserves_the_complete_previous_index(self):
        with tempfile.TemporaryDirectory() as folder:
            index = Path(folder) / "index.json"
            previous = '{"reports": [{"slug": "old-reader"}]}\n'
            index.write_text(previous)
            with patch.multiple(reports, INDEX_PATH=index, MAX_REPORT_INDEX_BYTES=100):
                with self.assertRaisesRegex(ValueError, "previous index preserved"):
                    reports.write_report_index({"historicalReports": [self.record(summary="x" * 200)]})
            self.assertEqual(index.read_text(), previous)

    def test_refresh_retains_old_routes_without_creating_pdf_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "tracking.json"
            index = root / "research_reports.json"
            config.write_text(json.dumps({"listedCompanies": []}))
            index.write_text(json.dumps({"reports": [self.record(aliases=["old-alias"], localPdfUrl="/research-reports/old.pdf")], "preservedSlugs": ["old", "old-alias"]}))
            with patch.multiple(reports, CONFIG_PATH=config, INDEX_PATH=index), patch.object(reports, "load_company_websites", return_value={}), patch.object(reports, "load_official_websites", return_value={}), patch.object(reports, "load_curated_pdf_candidates", return_value={}), patch.object(reports, "load_sec_ticker_map", return_value={}), patch.object(reports, "load_local_cik_map", return_value={}), patch.object(reports, "request_bytes", side_effect=AssertionError("Unexpected download")):
                self.assertEqual(reports.main(), 0)
            result = json.loads(index.read_text())
            self.assertEqual(result["reports"], [])
            self.assertEqual(result["historicalReports"][0]["slug"], "old")
            self.assertEqual(result["historicalReports"][0]["aliases"], ["old-alias"])
            self.assertNotIn("localPdfUrl", result["historicalReports"][0])
            self.assertEqual(result["archiveBytes"], 0)
            self.assertEqual(list(root.rglob("*.pdf")), [])

    def test_wrd_wildlife_false_positive_is_rejected(self):
        url = "https://tpwd.texas.gov/publications/pwdforms/media/pwd_980_l2000_wildlife_resource_document.pdf"
        self.assertIsNone(reports.external_report(self.record(url=url, title="WRD form")))
        with self.assertRaises(ValueError):
            reports.build_public_report({"url": url, "title": "WRD form"}, self.company())

    def test_embedded_json_title_uses_report_filename(self):
        title = adapters.clean_report_title('"filingDate":1745798400000,"snapshotUrl":"https://example.com/thumb.png"', "https://example.com/rxrxannualreport2024.pdf", "Recursion Pharmaceuticals")
        self.assertEqual(title, "Recursion Pharmaceuticals 2024 Annual Report")

    def test_unknown_date_is_not_the_refresh_date(self):
        for parser in (reports.parse_date, adapters.parse_date):
            self.assertEqual(parser(""), "")
            self.assertEqual(parser("annual report"), "")
            self.assertEqual(parser("2026-99-44"), "")
            self.assertEqual(parser("2026/12/04"), "2026-12-04")

    def test_normalizes_a_share_company(self):
        company = reports.normalize_company(
            {
                "id": "catalog-cambricon",
                "catalogSlug": "cambricon",
                "name": "寒武纪",
                "ticker": "688256.SH",
                "market": "A股",
                "sector": "半导体",
                "enabled": True,
            }
        )
        self.assertEqual(company["ticker"], "688256")
        self.assertEqual(company["slug"], "cambricon")
        self.assertEqual(company["market"], "A股")

    def test_normalizes_hong_kong_ticker_variants(self):
        for ticker in ["700", "0700", "00700", "0700.HK", "HK0700"]:
            with self.subTest(ticker=ticker):
                company = reports.normalize_company(
                    {
                        "id": "listed-hk-00700",
                        "name": "腾讯控股",
                        "ticker": ticker,
                        "market": "港股",
                        "sector": "AI / AGI",
                        "enabled": True,
                    }
                )
                self.assertIsNotNone(company)
                self.assertEqual(company["ticker"], "00700")

    def test_normalizes_us_ticker(self):
        company = reports.normalize_company(
            {
                "id": "listed-us-aapl",
                "name": "Apple",
                "ticker": "aapl",
                "market": "美股",
                "sector": "消费电子",
                "enabled": True,
            }
        )
        self.assertEqual(company["ticker"], "AAPL")
        self.assertEqual(company["market"], "美股")

    def test_disabled_and_invalid_companies_are_rejected(self):
        self.assertIsNone(
            reports.normalize_company(
                {
                    "id": "catalog-ionq",
                    "name": "IonQ",
                    "ticker": "IONQ",
                    "market": "美股",
                    "enabled": False,
                }
            )
        )
        self.assertIsNone(
            reports.normalize_company(
                {
                    "id": "bad",
                    "name": "Bad",
                    "ticker": "not a ticker!",
                    "market": "美股",
                    "enabled": True,
                }
            )
        )

    def test_research_candidate_requires_company_and_pdf_semantics(self):
        company = {
            "id": "catalog-ionq",
            "slug": "ionq",
            "name": "IonQ",
            "ticker": "IONQ",
            "market": "美股",
            "sector": "量子计算",
        }
        valid = {
            "title": "IonQ investor presentation 2026 PDF",
            "description": "IONQ investor materials",
            "url": "https://investors.example.com/ionq-presentation.pdf",
        }
        unrelated = {
            "title": "Another company annual report PDF",
            "description": "unrelated",
            "url": "https://example.com/other.pdf",
        }
        login_page = {
            "title": "IonQ equity research PDF",
            "description": "IONQ",
            "url": "https://www.scribd.com/document/123",
        }
        self.assertTrue(reports.is_research_candidate(valid, company, ""))
        self.assertFalse(reports.is_research_candidate(unrelated, company, ""))
        self.assertFalse(reports.is_research_candidate(login_page, company, ""))

    def test_company_domain_candidate_still_requires_research_keyword(self):
        company = {
            "id": "catalog-joby",
            "slug": "joby",
            "name": "Joby Aviation",
            "ticker": "JOBY",
            "market": "美股",
            "sector": "商业航天",
        }
        presentation = {
            "title": "Investor presentation",
            "description": "Company update",
            "url": "https://investors.jobyaviation.com/static-files/deck.pdf",
        }
        random_pdf = {
            "title": "Privacy policy",
            "description": "Legal",
            "url": "https://investors.jobyaviation.com/privacy.pdf",
        }
        website = "https://investors.jobyaviation.com/"
        self.assertTrue(
            reports.is_research_candidate(presentation, company, website)
        )
        self.assertFalse(reports.is_research_candidate(random_pdf, company, website))

    def test_report_classification(self):
        self.assertEqual(reports.classify_report("2025 Annual Report"), "年度报告")
        self.assertEqual(reports.classify_report("公司招股书"), "招股书")
        self.assertEqual(
            reports.classify_report("Q2 Investor Presentation"), "投资者演示"
        )
        self.assertEqual(reports.classify_report("半导体行业研究"), "行业研报")
        self.assertEqual(reports.classify_report("公司深度研究"), "个股研报")

    def test_extracts_hkex_annual_report_pdf(self):
        company = {
            "slug": "xtalpi",
            "name": "晶泰科技",
            "ticker": "02228",
            "market": "港股",
            "sector": "生物科技",
        }
        html = b'''
        <html><body>
          <a href="/listedco/listconews/sehk/2026/0417/annual-report-2025.pdf">
            Annual Report 2025
          </a>
        </body></html>
        '''
        items = adapters.extract_pdf_links(
            "https://www1.hkexnews.hk/search/titlesearch.xhtml?stockId=1",
            html,
            company,
            "https://www.xtalpi.com/",
        )
        self.assertEqual(len(items), 1)
        self.assertIn("annual-report-2025.pdf", items[0]["url"])

    def test_extracts_company_ir_presentation_pdf(self):
        company = {
            "slug": "ionq",
            "name": "IonQ",
            "ticker": "IONQ",
            "market": "美股",
            "sector": "量子计算",
        }
        html = b'''
        <html><body>
          <a href="/static-files/ionq-q1-2026-investor-presentation.pdf">
            First Quarter 2026 Earnings Presentation
          </a>
        </body></html>
        '''
        items = adapters.extract_pdf_links(
            "https://investors.ionq.com/events-and-presentations/",
            html,
            company,
            "https://ionq.com/",
        )
        self.assertEqual(len(items), 1)
        self.assertIn("investor-presentation.pdf", items[0]["url"])

    def test_sec_ars_uses_aligned_report_period_without_guessing_from_filing_date(self):
        company = {"slug": "ionq", "name": "IonQ", "ticker": "IONQ", "market": "美股", "sector": "量子计算"}
        for report_dates, year in (
            (["2023-12-31", "2025-12-31"], "2025"),
            (["2023-12-31"], ""),
            (["2023-12-31", "2025-99-44"], ""),
            ([], ""),
        ):
            with self.subTest(report_dates=report_dates):
                recent = {
                    "form": ["10-K", "ARS"],
                    "primaryDocument": ["ionq.htm", "ionq-2026-annual-report.pdf"],
                    "accessionNumber": ["0001193125-26-071562", "0001193125-26-197584"],
                    "filingDate": ["2026-02-25", "2026-04-30"],
                    "reportDate": report_dates,
                    "primaryDocDescription": ["10-K", "ARS"],
                }
                items = adapters.discover_sec_candidates(
                    company, "0001824920",
                    lambda *_args, **_kwargs: json.dumps({"filings": {"recent": recent}}).encode(),
                )
                self.assertEqual(len(items), 1)
                expected_title = f"IonQ {year + ' ' if year else ''}Annual Report to Security Holders (ARS)"
                self.assertEqual(items[0]["title"], expected_title)
                self.assertEqual(items[0]["publishedAt"], "2026-04-30")
                self.assertEqual(items[0]["sourcePageUrl"], "https://www.sec.gov/Archives/edgar/data/1824920/000119312526197584/0001193125-26-197584-index.html")
                with patch.object(reports, "request_bytes", side_effect=AssertionError("PDF download attempted")):
                    record = reports.build_public_report(items[0], company)
                self.assertEqual(record["title"], expected_title)
                self.assertEqual(record["reportType"], "年度报告")
                self.assertEqual(record["publishedAt"], "2026-04-30")

        recent["accessionNumber"][1] = "invalid accession 2026"
        self.assertEqual(adapters.discover_sec_candidates(
            company, "0001824920",
            lambda *_args, **_kwargs: json.dumps({"filings": {"recent": recent}}).encode(),
        ), [])

    def test_verified_sec_metadata_survives_failed_discovery_and_keeps_bookmarks(self):
        original = "https://www.sec.gov/Archives/edgar/data/1819848/000181984826000315/joby-2026xars.pdf"
        source = "https://ir.jobyaviation.com/sec-filings/annual-reports"
        mirror = "https://ir.jobyaviation.com/sec-filings/all-sec-filings/content/0001819848-26-000315/joby-2026xars.pdf"
        previous = self.record(
            "public-977d082bce94df414c16", original, title="ARS", companyName="Joby Aviation",
            publishedAt="2026-04-21", sourcePageUrl=original, reportType="个股研报",
            aliases=["older-joby-bookmark"],
        )
        with patch.object(reports, "fetch_eastmoney_reports", return_value=[]), patch.object(reports, "discover_public_pdf_candidates", return_value=[]), patch.object(reports, "request_bytes", side_effect=OSError("SEC unavailable")) as network:
            retained, status = reports.crawl_company(self.company(), "", "0001819848", [], [previous])
        self.assertEqual(status["status"], "retained")
        self.assertEqual(network.call_count, 1)
        self.assertEqual(network.call_args.args[0], "https://data.sec.gov/submissions/CIK0001819848.json")
        self.assertEqual(len(retained), 1)
        result = retained[0]
        for key in ("id", "slug", "originalPdfUrl", "publishedAt", "aliases"):
            self.assertEqual(result[key], previous[key])
        self.assertEqual(result["title"], "Joby Aviation 2025 Annual Report to Security Holders (ARS)")
        self.assertEqual(result["reportType"], "年度报告")
        self.assertEqual(result["sourcePageUrl"], source)
        self.assertEqual(result["alternatePdfUrls"], [mirror])
        self.assertNotIn("localPdfUrl", result)
        self.assertEqual(previous["title"], "ARS")  # Migration does not mutate caller data.

        with patch.object(reports, "request_bytes", side_effect=AssertionError("PDF download attempted")):
            fresh = reports.build_public_report({"url": original, "title": "ARS", "publishedAt": "2026-04-21"}, self.company())
            merged = reports.deduplicate_reports([fresh, previous])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["slug"], previous["slug"])
        self.assertEqual(merged[0]["aliases"], previous["aliases"])
        self.assertEqual(merged[0]["alternatePdfUrls"], [mirror])
        self.assertEqual(merged[0]["sourcePageUrl"], source)

    def test_new_verified_mirror_before_unaliased_sec_record_keeps_sec_identity(self):
        original = "https://www.sec.gov/Archives/edgar/data/1819848/000181984826000315/joby-2026xars.pdf"
        mirror = "https://ir.jobyaviation.com/sec-filings/all-sec-filings/content/0001819848-26-000315/joby-2026xars.pdf"
        previous = self.record(
            "public-977d082bce94df414c16", original, title="ARS", companyName="Joby Aviation",
            publishedAt="2026-04-21", sourcePageUrl=original, reportType="个股研报",
        )
        self.assertNotIn("aliases", previous)
        self.assertNotIn("contentGitBlobSha1", previous)
        with patch.object(reports, "request_bytes", side_effect=AssertionError("PDF download attempted")):
            fresh = reports.build_public_report({"url": mirror, "title": "ARS"}, self.company())
            merged = reports.deduplicate_reports([fresh, previous])
        self.assertEqual(len(merged), 1)
        for key in ("id", "slug", "originalPdfUrl", "publishedAt"):
            self.assertEqual(merged[0][key], previous[key])
        self.assertEqual(fresh["originalPdfUrl"], original)
        self.assertEqual(fresh["slug"], previous["slug"])
        self.assertEqual(merged[0]["title"], "Joby Aviation 2025 Annual Report to Security Holders (ARS)")
        self.assertEqual(merged[0]["reportType"], "年度报告")
        self.assertEqual(merged[0]["sourcePageUrl"], "https://ir.jobyaviation.com/sec-filings/annual-reports")
        self.assertEqual(merged[0]["alternatePdfUrls"], [mirror])
        self.assertEqual(previous["title"], "ARS")

    def test_public_and_retained_alternate_urls_are_safe_and_deduplicated(self):
        original = "https://example.com/report.pdf"
        candidate = {
            "url": original, "title": "Annual Report",
            "alternatePdfUrls": [
                original, "http://example.com/insecure.pdf", "javascript:alert(1)",
                "https://user:secret@example.com/private.pdf",
                "https://IR.EXAMPLE.COM/report.pdf?sig=one#page=2",
                "https://ir.example.com/report.pdf?sig=one",
            ],
        }
        fresh = reports.build_public_report(candidate, self.company())
        expected = ["https://ir.example.com/report.pdf?sig=one"]
        self.assertEqual(fresh["alternatePdfUrls"], expected)
        retained = reports.external_report(self.record(alternatePdfUrls=candidate["alternatePdfUrls"]))
        self.assertEqual(retained["alternatePdfUrls"], expected)
        malformed = reports.external_report(self.record(alternatePdfUrls="https://example.com/one.pdf"))
        self.assertNotIn("alternatePdfUrls", malformed)

    def test_verified_metadata_does_not_fill_future_sec_discovery_quota(self):
        company = {"slug": "rocket-lab", "name": "Rocket Lab", "ticker": "RKLB", "market": "美股", "sector": "商业航天"}
        previous = [self.record(f"rocket-{i}", f"https://example.com/rocket-{i}.pdf", companySlug="rocket-lab", companyName="Rocket Lab") for i in range(3)]
        candidate = {"url": "https://example.com/rocket-new.pdf", "title": "Rocket Lab 2026 Annual Report", "publishedAt": "2027-04-01"}
        curated = reports.load_curated_pdf_candidates().get("rocket-lab", [])
        with patch.object(reports, "fetch_eastmoney_reports", return_value=[]), patch.object(reports, "discover_sec_candidates", return_value=[candidate]) as sec, patch.object(reports, "discover_public_pdf_candidates", return_value=[]):
            current, _ = reports.crawl_company(company, "", "0001819994", curated, previous)
        sec.assert_called_once()
        self.assertEqual(len(current), 3)
        self.assertIn(candidate["url"], {record["originalPdfUrl"] for record in current})

    def test_discovers_sec_ars_pdf(self):
        company = {
            "slug": "ionq",
            "name": "IonQ",
            "ticker": "IONQ",
            "market": "美股",
            "sector": "量子计算",
        }
        payload = {
            "filings": {
                "recent": {
                    "form": ["ARS", "10-K"],
                    "primaryDocument": ["ionq-2025-annual-report.pdf", "ionq.htm"],
                    "accessionNumber": ["0001193125-26-197584", "0001193125-26-071562"],
                    "filingDate": ["2026-04-30", "2026-02-25"],
                    "primaryDocDescription": ["2025 Annual Report", "10-K"],
                }
            }
        }

        def fake_request(url, **kwargs):
            return json.dumps(payload).encode("utf-8")

        items = adapters.discover_sec_candidates(
            company,
            "0001824920",
            fake_request,
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "2025 Annual Report")
        self.assertTrue(items[0]["url"].endswith("ionq-2025-annual-report.pdf"))


if __name__ == "__main__":
    unittest.main()
