"""Offline evidence capture for OpenAlex works and SEC submission arrays."""
import hashlib
import io
import json
import unittest
from contextlib import contextmanager, redirect_stderr
from unittest.mock import patch

from tools import article_candidate_ledger as audit
from tools import crawl_articles as crawler


NOW = "2026-12-04T00:00:00+00:00"
OPENALEX = {"id": "synthetic-openalex", "name": "Synthetic OpenAlex",
            "keywords": ["synthetic"], "maxItems": 1}
SEC_COMPANIES = {"SYN": ("0000000123", "Synthetic Company", "synthetic", "AI", "美国")}


def work(identifier="1", **fields):
    return {"title": "Synthetic paper " + identifier, "publication_date": "2026-12-01",
            "primary_location": {"landing_page_url": "https://example.test/paper/" + identifier},
            **fields}


def submissions(forms=None):
    forms = ["10-K"] if forms is None else forms
    return {"form": forms, "filingDate": ["2026-12-01"] * len(forms),
            "accessionNumber": [f"0000000123-26-{i:06d}" for i in range(len(forms))],
            "primaryDocument": [f"filing-{i}.htm" for i in range(len(forms))]}


@contextmanager
def capture():
    ledger = audit.CandidateLedger(NOW)
    token = audit.RAW_ACTIVE.set(ledger)
    try:
        yield ledger
    finally:
        audit.RAW_ACTIVE.reset(token)


def run_sec(recent, *, body=None, fetch_error=None, financial_error=None):
    def fetch(url, user_agent):
        if fetch_error:
            raise fetch_error
        if "/submissions/" in url:
            return body if body is not None else json.dumps({"filings": {"recent": recent}})
        if "/companyfacts/" in url:
            return "{}"
        raise AssertionError("unexpected network request")
    with patch.object(crawler, "_resolve_sec_companies", return_value=SEC_COMPANIES), \
            patch.object(crawler, "fetch_text", side_effect=fetch), \
            patch.object(crawler, "_company_financials", return_value={"synthetic": True},
                         side_effect=financial_error):
        return crawler.crawl_sec("offline-fixture")


class StructuredParserEvidenceTests(unittest.TestCase):
    def assert_exact_identities(self, articles, ledger):
        expected = {audit.identity(row) for row in articles}
        actual = {(row["acceptedIdentity"]["articleId"], row["acceptedIdentity"]["sourceId"],
                   row["acceptedIdentity"]["urlSha256"])
                  for row in ledger.raw_candidates if "acceptedIdentity" in row}
        self.assertEqual(actual, expected)

    def test_openalex_acceptance_records_the_returned_identity(self):
        body = json.dumps({"results": [work()]})
        expected = crawler.parse_openalex(body, OPENALEX)
        self.assertEqual(len(expected), 1)
        with capture() as ledger:
            actual = crawler.parse_openalex(body, OPENALEX)
        self.assertEqual(actual, expected)
        self.assertEqual(len(ledger.raw_candidates), 1)
        self.assert_exact_identities(actual, ledger)
        self.assertEqual(ledger.raw_candidates[0]["parser"], "openalex-json")

    def test_sec_acceptance_records_the_returned_identity(self):
        recent = submissions()
        expected = run_sec(recent)
        self.assertEqual(len(expected[0]), 1)
        with capture() as ledger:
            actual = run_sec(recent)
        self.assertEqual(actual, expected)
        self.assertEqual(len(ledger.raw_candidates), 1)
        self.assert_exact_identities(actual[0], ledger)
        row = ledger.raw_candidates[0]
        self.assertEqual((row["sourceId"], row["ordinal"], row["parser"]),
                         ("sec", 1, "sec-submissions-json"))
        self.assertEqual(row["titleSha256"], hashlib.sha256(b"").hexdigest())

    def test_openalex_filters_and_cap_are_observed_without_changing_output(self):
        rows = [work(title=""), work(publication_date="invalid"),
                work(primary_location={}), work(title="Other subject"), work("ok"),
                work("cap"), None]
        body = json.dumps({"results": rows})
        expected = crawler.parse_openalex(body, OPENALEX)
        with capture() as ledger:
            actual = crawler.parse_openalex(body, OPENALEX)
        self.assertEqual(actual, expected)
        self.assertEqual([row["ordinal"] for row in ledger.raw_candidates], list(range(1, 8)))
        self.assertEqual([row["parserDecision"] for row in ledger.raw_candidates], [
            "missing-title", "invalid-or-missing-date", "missing-url", "keyword-mismatch",
            "parser-accepted", "source-item-cap-not-evaluated", "source-item-cap-not-evaluated",
        ])
        self.assert_exact_identities(actual, ledger)
        encoded = json.dumps(ledger.raw_candidates)
        self.assertNotIn("https://example.test", encoded)
        self.assertNotIn("Synthetic paper", encoded)

    def test_openalex_doi_fallback_empty_and_bad_json(self):
        record = work(primary_location={}, doi="https://doi.org/10.0000/synthetic")
        with capture() as ledger:
            articles = crawler.parse_openalex(json.dumps({"results": [record]}), OPENALEX)
        self.assert_exact_identities(articles, ledger)
        self.assertEqual(articles[0]["source"]["url"], record["doi"])
        with capture() as empty:
            self.assertEqual(crawler.parse_openalex('{"results": []}', OPENALEX), [])
        self.assertEqual(empty.raw_candidates, [])
        with capture() as invalid, self.assertRaises(json.JSONDecodeError):
            crawler.parse_openalex("{", OPENALEX)
        self.assertEqual(invalid.raw_candidates, [])

    def test_openalex_nonpositive_caps_and_malformed_tail_keep_the_existing_result(self):
        body = json.dumps({"results": [work(),
                          work("tail", primary_location="invalid", authorships=123,
                               publication_date={"bad": "date"}), None]})
        for maximum in (0, -1, 1):
            spec = {**OPENALEX, "maxItems": maximum}
            with self.subTest(maximum=maximum):
                expected = crawler.parse_openalex(body, spec)
                self.assertEqual(len(expected), 1)
                with capture() as ledger:
                    actual = crawler.parse_openalex(body, spec)
                self.assertEqual(actual, expected)
                self.assertEqual([row["parserDecision"] for row in ledger.raw_candidates],
                                 ["parser-accepted", "source-item-cap-not-evaluated",
                                  "source-item-cap-not-evaluated"])
                self.assert_exact_identities(actual, ledger)

    def test_sec_filters_precede_cap_and_keep_original_array_ordinals(self):
        recent = submissions(["4", "10-K", "10-Q", "8-K", "6-K", "10-K"])
        recent["filingDate"][1] = "invalid"
        recent["primaryDocument"] = recent["primaryDocument"][:5]
        with patch.object(crawler, "MAX_FILINGS_PER_COMPANY", 1):
            expected = run_sec(recent)
            with capture() as ledger:
                actual = run_sec(recent)
        self.assertEqual(actual, expected)
        self.assertEqual([row["ordinal"] for row in ledger.raw_candidates], list(range(1, 7)))
        self.assertEqual([row["parserDecision"] for row in ledger.raw_candidates], [
            "unsupported-form", "invalid-or-missing-date", "parser-accepted",
            "source-item-cap-not-selected", "source-item-cap-not-selected", "missing-filing-field",
        ])
        self.assert_exact_identities(actual[0], ledger)
        self.assertEqual(actual[0][0]["type"], "财报")
        self.assertEqual(ledger.raw_candidates[2]["urlSha256"],
                         hashlib.sha256(actual[0][0]["source"]["url"].encode()).hexdigest())
        self.assertTrue(all(row["sourceId"] == "sec" for row in ledger.raw_candidates))
        self.assertNotIn("https://www.sec.gov", json.dumps(ledger.raw_candidates))

    def test_sec_empty_and_failed_responses_never_fabricate_accepted_rows(self):
        scenarios = [({}, {}), ({}, {"body": "{"}),
                     ({}, {"fetch_error": OSError("offline failure")}),
                     (submissions(["4"]), {}),
                     ({"form": ["10-K"]}, {})]
        for recent, options in scenarios:
            with self.subTest(recent=recent, options=tuple(options)), capture() as ledger, \
                    redirect_stderr(io.StringIO()), self.assertRaisesRegex(
                        RuntimeError, "SEC returned no supported filings"):
                run_sec(recent, **options)
            self.assertFalse(any("acceptedIdentity" in row for row in ledger.raw_candidates))
        with capture() as empty, redirect_stderr(io.StringIO()), self.assertRaises(RuntimeError):
            run_sec({})
        self.assertEqual(empty.raw_candidates, [])

    def test_sec_financial_failure_keeps_real_filing_evidence_and_partial_status(self):
        with capture() as ledger, redirect_stderr(io.StringIO()):
            articles, facts, status = run_sec(submissions(), financial_error=ValueError("offline"))
        self.assertEqual(len(articles), 1)
        self.assertEqual(facts, {})
        self.assertEqual(status["status"], "partial")
        self.assertEqual(status["failed"], 1)
        self.assert_exact_identities(articles, ledger)

    def test_sec_source_ordinals_are_per_issuer_and_exact_identities_remain_distinct(self):
        companies = {**SEC_COMPANIES,
                     "TWO": ("0000000456", "Second Company", "second", "AI", "美国")}
        recent = submissions()
        def fetch(url, user_agent):
            if "/submissions/" in url:
                return json.dumps({"filings": {"recent": recent}})
            if "/companyfacts/" in url:
                return "{}"
            raise AssertionError("unexpected network request")
        with capture() as ledger, \
                patch.object(crawler, "_resolve_sec_companies", return_value=companies), \
                patch.object(crawler, "fetch_text", side_effect=fetch) as requests, \
                patch.object(crawler, "_company_financials", return_value={}):
            articles, facts, status = crawler.crawl_sec("offline-fixture")
        self.assertEqual(len(articles), 2)
        self.assertEqual(len(facts), 2)
        self.assertEqual(status["status"], "ok")
        self.assertEqual(requests.call_count, 4)
        self.assertEqual([row["ordinal"] for row in ledger.raw_candidates], [1, 1])
        self.assertEqual(len({row["urlSha256"] for row in ledger.raw_candidates}), 2)
        self.assert_exact_identities(articles, ledger)


if __name__ == "__main__":
    unittest.main()
