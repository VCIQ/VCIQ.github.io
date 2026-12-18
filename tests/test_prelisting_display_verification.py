from __future__ import annotations

import json
import unittest
from urllib.error import HTTPError

from tests.test_prelisting_collection_report import fixtures
from tools.prelisting_collection_report import build_report, digest, public_summary
from tools.verify_prelisting_company_display import (
    ARTICLES, BASE, INDEX, PROVENANCE, StaticPage, VerificationError,
    fetch_site_bytes, verify_company_display,
)


class CompanyDisplayVerificationTest(unittest.TestCase):
    def setup_fetch(self, *, hidden_only=False, changed_provenance=False, missing_page=False):
        config, registry, article, data, _ = fixtures()
        provenance = {"schemaVersion": 1, "repository": "VCIQ/VCIQ.github.io",
                      "jobId": "pages-deploy", "sourceRef": "refs/heads/main",
                      "qualityGate": "passed", "failurePolicy": "retain-last-good",
                      "sourceSha": "a" * 40, "runId": "gha:123:1:pages-deploy",
                      "generatedAt": "2026-12-05T06:10:00Z"}
        link = '<a href="https://example.com/a">article</a>'
        company_html = '<h1>DeepSeek</h1>' + (f'<script>{link}</script><div hidden>{link}</div>'
                                           if hidden_only else link)
        pages = {BASE + "/companies/deepseek/": company_html.encode()}
        for track in config["tracks"]:
            pages[BASE + "/technology/" + track["slug"] + "/"] = (
                '<h1>' + ' '.join(track["sampleCompanies"]) + '</h1>').encode()
        calls = []

        def fetch(url):
            calls.append(url)
            if url == PROVENANCE:
                current = dict(provenance)
                if changed_provenance and calls.count(PROVENANCE) == 2:
                    current["generatedAt"] = "2026-12-05T06:11:00Z"
                return json.dumps(current).encode()
            if url == ARTICLES:
                return data
            if missing_page and url.endswith('/companies/deepseek/'):
                raise HTTPError(url, 404, 'missing', {}, None)
            return pages[url]
        return config, registry, data, fetch, calls

    def test_capture_binds_42_rows_and_fetches_shared_track_pages_once(self):
        config, registry, data, fetch, calls = self.setup_fetch()
        result = verify_company_display(config, registry, "a" * 40, data, fetch=fetch)
        self.assertTrue(result["passed"])
        self.assertTrue(result["stableDeploymentVerified"])
        self.assertEqual(result["companyPagesObserved"], 42)
        self.assertEqual(result["distinctPagesRequested"], 3)
        self.assertEqual(len(calls), 6)
        row = build_report(config, registry, data, display_receipt=result)["companies"][0]
        self.assertEqual(row["displayedCount"], 1)

    def test_script_and_hidden_anchors_cannot_count_as_displayed_articles(self):
        config, registry, data, fetch, _ = self.setup_fetch(hidden_only=True)
        result = verify_company_display(config, registry, "a" * 40, data, fetch=fetch)
        self.assertTrue(result["passed"])
        self.assertEqual(result["perCompany"][0]["observedArticleUrls"], [])
        row = build_report(config, registry, data, display_receipt=result)["companies"][0]
        self.assertEqual(row["displayedCount"], 0)
        page = StaticPage(BASE)
        page.feed('<head><title>DeepSeek</title></head><script>DeepSeek</script>'
                  '<div style="display:none">DeepSeek</div><p>other</p>')
        self.assertNotIn("DeepSeek", " ".join(page.text))

    def test_deployment_race_invalidates_display_evidence(self):
        config, registry, data, fetch, _ = self.setup_fetch(changed_provenance=True)
        result = verify_company_display(config, registry, "a" * 40, data, fetch=fetch)
        self.assertFalse(result["stableDeploymentVerified"])
        self.assertFalse(result["passed"])
        self.assertIsNone(build_report(config, registry, data, display_receipt=result)["companies"][0]["displayedCount"])

    def test_failed_company_page_remains_unknown_instead_of_zero(self):
        config, registry, data, fetch, _ = self.setup_fetch(missing_page=True)
        result = verify_company_display(config, registry, "a" * 40, data, fetch=fetch)
        self.assertTrue(result["stableDeploymentVerified"])
        self.assertFalse(result["passed"])
        self.assertEqual(result["perCompany"][0]["status"], 404)
        self.assertIsNone(build_report(config, registry, data, display_receipt=result)["companies"][0]["displayedCount"])

    def test_wrong_expected_commit_stops_before_company_fetches(self):
        config, registry, data, fetch, calls = self.setup_fetch()
        result = verify_company_display(config, registry, "b" * 40, data, fetch=fetch)
        self.assertFalse(result["passed"])
        self.assertEqual(calls, [PROVENANCE])

    def index_fixture(self, *, missing_track_link=False, mismatch=False, changed=False,
                      invalid_origin=False):
        config, registry, data, base_fetch, calls = self.setup_fetch()
        snap = json.loads(data)
        original = snap["articles"][0]
        extra = dict(original, id="b", source={"url": "https://example.com/b"})
        index = dict(schemaVersion=2, windowDays=45, companyCount=42,
                     snapshotSha256=digest(data), snapshotGeneratedAt=snap["generatedAt"],
                     governanceSha256="b" * 64, articleCount=2, rows=[
                         dict(company="DeepSeek", trackSlug="track-jq5v2n", origin="snapshot", article=original),
                         dict(company="DeepSeek", trackSlug="track-jq5v2n",
                              origin="snapshot" if invalid_origin else "capacity", article=extra)])
        raw = json.dumps(index).encode()
        def fetch(url):
            if url == INDEX:
                calls.append(url)
                return raw + b" " if mismatch or (changed and calls.count(INDEX) == 2) else raw
            value = base_fetch(url)
            if url.endswith("/companies/deepseek/"):
                value += b'<a href="https://example.com/b">extra</a>'
            if url.endswith("/technology/track-jq5v2n/"):
                value += b'<a href="https://example.com/a">original</a>'
                if not missing_track_link:
                    value += b'<a href="https://example.com/b">extra</a>'
            return value
        result = verify_company_display(config, registry, "a" * 40, data, fetch=fetch,
                                        expected_index_bytes=raw, expected_governance_sha256="b" * 64)
        return result, calls

    def test_bound_independent_index_requires_both_company_and_track_original_links(self):
        result, calls = self.index_fixture()
        self.assertTrue(result["passed"])
        self.assertTrue(result["independentIndex"]["bytesVerified"])
        self.assertTrue(result["independentIndex"]["allOriginalLinksVerified"])
        self.assertEqual(result["independentIndex"]["verifiedCompanyCoverage"], 1)
        self.assertEqual(result["perCompany"][0]["independentIndexObservedCount"], 2)
        self.assertEqual(result["perCompany"][0]["observedArticleUrls"], ["https://example.com/a"])
        self.assertEqual(calls.count(INDEX), 2)
        self.assertEqual(calls.count(ARTICLES), 2)

    def test_missing_track_link_is_not_full_index_coverage(self):
        result, _ = self.index_fixture(missing_track_link=True)
        self.assertFalse(result["passed"])
        self.assertEqual(result["independentIndex"]["verifiedCompanyCoverage"], 0)
        self.assertEqual(result["perCompany"][0]["independentIndexObservedCount"], 1)

    def test_wrong_index_bytes_or_snapshot_identity_stops_before_routes(self):
        for args in (dict(mismatch=True), dict(invalid_origin=True)):
            with self.subTest(args=args):
                result, calls = self.index_fixture(**args)
                self.assertFalse(result["passed"])
                self.assertFalse(result["independentIndex"]["bytesVerified"])
                self.assertFalse(any("/companies/" in url or "/technology/" in url for url in calls))

    def test_index_changes_mid_observation_invalidate_coverage(self):
        result, _ = self.index_fixture(changed=True)
        self.assertFalse(result["passed"])
        self.assertFalse(result["stableDeploymentVerified"])
        self.assertIsNone(result["independentIndex"]["verifiedCompanyCoverage"])
        self.assertIsNone(result["perCompany"][0]["independentIndexObservedCount"])

    def test_fetch_scope_rejects_other_hosts_and_queries_before_network(self):
        for url in ('https://evil.example/companies/x/', 'http://vciq.github.io/companies/x/',
                    'https://vciq.github.io/private', 'https://vciq.github.io/companies/x/?token=a'):
            with self.subTest(url=url), self.assertRaises(VerificationError):
                fetch_site_bytes(url)


class SourceStageCountersTest(unittest.TestCase):
    def test_public_projection_never_exposes_private_evidence_or_carries_stale_run_counts(self):
        config, registry, _, data, ledger = fixtures()
        report = build_report(config, registry, data, ledger=ledger, ledger_sha256="private-digest")
        report["companies"][0]["retainedEvidence"][0]["privatePath"] = "/private/example"
        public = public_summary(report)
        encoded = json.dumps(public)
        for forbidden in ("private-digest", "/private/example", "urlSha256", "ledgerSha256", "retainedEvidence"):
            self.assertNotIn(forbidden, encoded)
        self.assertEqual(len(public["companies"]), 42)
        self.assertEqual(public["companies"][0]["currentRun"]["retainedCount"], 1)
        changed = json.loads(data)
        changed["generatedAt"] = "2026-12-05T07:00:00Z"
        current = public_summary(build_report(config, registry, json.dumps(changed).encode(), ledger=ledger))
        self.assertIsNone(current["companies"][0]["currentRun"])
        self.assertIsNone(current["batchObservedAt"])

    def test_fresh_source_totals_are_separate_from_raw_urls_and_stale_or_nonarticles(self):
        config, registry, _, data, ledger = fixtures()
        snapshot = json.loads(data)
        common = {"company": "DeepSeek", "companySlug": "deepseek", "discovered": 10,
                  "detailAttempted": 2, "detailFetchSucceeded": 2, "detailParsedAccepted": 1,
                  "lastAttemptAt": "2026-12-05T05:59:00Z"}
        snapshot["sourceStatus"] = [dict(common, id="fresh"),
            dict(common, id="stale", lastAttemptAt="2026-12-04T00:00:00Z"),
            dict(common, id="changelog", articleEligible=False, discovered=0,
                 detailAttempted=0, detailFetchSucceeded=0, detailParsedAccepted=0, datedSectionCount=9)]
        data = json.dumps(snapshot).encode()
        ledger["publicationBinding"]["snapshotBytesSha256"] = digest(data)
        current = build_report(config, registry, data, ledger=ledger)["companies"][0]["currentRun"]
        counters = current["sourceStageCounters"]
        self.assertEqual(current["discoveredCount"], 1)
        self.assertEqual(counters["totals"]["discovered"], 10)
        self.assertEqual(counters["totals"]["detailFetchSucceeded"], 2)
        self.assertEqual(counters["excludedSourceIds"], ["stale"])
        self.assertEqual(counters["nonArticleSources"][0]["datedSectionCount"], 9)

    def test_missing_source_time_cannot_be_current(self):
        config, registry, _, data, ledger = fixtures()
        snapshot = json.loads(data)
        snapshot["sourceStatus"] = [{"id": "unbound", "company": "DeepSeek", "discovered": 100,
            "detailAttempted": 3, "detailFetchSucceeded": 3, "detailParsedAccepted": 3}]
        data = json.dumps(snapshot).encode()
        ledger["publicationBinding"]["snapshotBytesSha256"] = digest(data)
        result = build_report(config, registry, data, ledger=ledger)["companies"][0]["currentRun"]
        self.assertIsNone(result["sourceStageCounters"]["totals"])
        self.assertEqual(result["sourceStageCounters"]["excludedSourceIds"], ["unbound"])


if __name__ == "__main__":
    unittest.main()
