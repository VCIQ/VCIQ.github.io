"""Private evidence from real first-party parser calls, with offline bodies."""
import io
import json
import unittest
from contextlib import contextmanager, redirect_stderr
from types import SimpleNamespace
from unittest.mock import patch

from tools import article_candidate_ledger as audit
from tools import core_official_adapters as adapters
from tools import crawl_articles as crawler


NOW = "2026-12-04T00:00:00+00:00"
RELEASE = "https://ir.spacex.com/updates/releases-details/2026/Synthetic-Release/default.aspx"
SECOND = "https://ir.spacex.com/updates/releases-details/2026/Second-Release/default.aspx"


def listing():
    return '<a href="/news/1">Synthetic Unitree Robot Launch 2026-12-01 Media Coverage</a>'


def release(url=RELEASE, title="Synthetic SpaceX Release", date="2026-12-01"):
    return (f'<meta property="og:url" content="{url}">'
            f'<meta property="og:title" content="{title}">'
            f'<meta property="article:published_time" content="{date}">')


def runtime(bodies, limit=10):
    requests = []
    def fetch(url, _user_agent):
        requests.append(url)
        value = bodies[url]
        if isinstance(value, Exception):
            raise value
        return value
    def unavailable(*_):
        raise RuntimeError("offline index contains no dated releases")
    names = ("NewsSource", "normalize_url", "normalize_date", "clean_text", "article_id",
             "infer_event_type", "_source", "_status", "parse_news_article")
    proxy = SimpleNamespace(**{name: getattr(crawler, name) for name in names},
                            NEWS_SOURCES=(), MAX_NEWS_PER_SOURCE=limit,
                            fetch_text=fetch, crawl_news_source=unavailable)
    adapters.install(proxy)
    return proxy, requests


def source(proxy, name):
    return next(row for row in proxy.NEWS_SOURCES if row.id == name)


@contextmanager
def capture():
    ledger = audit.CandidateLedger(NOW)
    token = audit.RAW_ACTIVE.set(ledger)
    try:
        yield ledger
    finally:
        audit.RAW_ACTIVE.reset(token)


def accepted(ledger):
    return {(r["acceptedIdentity"]["articleId"], r["acceptedIdentity"]["sourceId"],
             r["acceptedIdentity"]["urlSha256"])
            for r in ledger.raw_candidates if "acceptedIdentity" in r}


class CoreOfficialRawEvidenceTests(unittest.TestCase):
    def test_unitree_records_identity_from_actual_first_party_index(self):
        proxy, requests = runtime({"https://www.unitree.com/news/": listing()})
        with capture() as ledger, redirect_stderr(io.StringIO()):
            articles, status = proxy.crawl_news_source(source(proxy, "unitree"), "offline")
        self.assertEqual(len(articles), 1)
        self.assertEqual(requests, ["https://www.unitree.com/news/"])
        self.assertEqual(status["status"], "ok")
        self.assertEqual(accepted(ledger), {audit.identity(row) for row in articles})
        self.assertEqual(ledger.raw_candidates[0]["parser"], "unitree-first-party-index")

    def test_spacex_seed_is_not_evidence_until_real_html_is_parsed(self):
        proxy, requests = runtime({RELEASE: release()})
        with capture() as ledger, redirect_stderr(io.StringIO()), \
                patch.object(adapters, "_SPACEX_BOOTSTRAP_RELEASE_URLS", (RELEASE,)):
            articles, status = proxy.crawl_news_source(source(proxy, "spacex"), "offline")
        self.assertEqual(len(articles), 1)
        self.assertEqual(requests, [RELEASE])
        self.assertTrue(status["firstPartyFetched"])
        self.assertEqual(accepted(ledger), {audit.identity(row) for row in articles})
        self.assertEqual(ledger.raw_candidates[0]["parser"], "spacex-bootstrap-html")

    def test_unitree_date_filter_and_cap_preserve_output_and_network_calls(self):
        body = (listing() + '<a href="/news/2">Synthetic Invalid Date 2026-13-01 Media Coverage</a>'
                '<a href="/news/3">Synthetic Later Robot Launch 2026-12-02 Media Coverage</a>'
                '<a href="https://example.test/news/4">External Fake Record 2026-12-03 Media Coverage</a>')
        proxy, requests = runtime({"https://www.unitree.com/news/": body}, limit=2)
        with redirect_stderr(io.StringIO()):
            expected = proxy.crawl_news_source(source(proxy, "unitree"), "offline")
        with capture() as ledger, redirect_stderr(io.StringIO()):
            actual = proxy.crawl_news_source(source(proxy, "unitree"), "offline")
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual[0]), 1)
        self.assertEqual(len(requests), 2)
        self.assertEqual([r["parserDecision"] for r in ledger.raw_candidates],
                         ["invalid-or-missing-date", "parser-accepted", "source-item-cap-not-evaluated"])
        self.assertEqual(accepted(ledger), {audit.identity(row) for row in actual[0]})
        self.assertNotIn("Synthetic Later", json.dumps(ledger.raw_candidates))
        self.assertNotIn("https://", json.dumps(ledger.raw_candidates))

    def test_unitree_empty_and_failed_fetch_cannot_create_accepted_evidence(self):
        for body in ("<html></html>", OSError("offline failure")):
            proxy, requests = runtime({"https://www.unitree.com/news/": body})
            with self.subTest(body_type=type(body).__name__), capture() as ledger, \
                    self.assertRaises((RuntimeError, OSError)):
                proxy.crawl_news_source(source(proxy, "unitree"), "offline")
            self.assertEqual(accepted(ledger), set())
            self.assertEqual(len(requests), 1)

    def test_spacex_failed_fetch_and_rejected_html_never_become_raw_acceptance(self):
        for body in ("<html>no article title or date</html>", OSError("offline failure")):
            proxy, requests = runtime({RELEASE: body})
            with self.subTest(body_type=type(body).__name__), capture() as ledger, \
                    patch.object(adapters, "_SPACEX_BOOTSTRAP_RELEASE_URLS", (RELEASE,)), \
                    self.assertRaises(RuntimeError):
                proxy.crawl_news_source(source(proxy, "spacex"), "offline")
            self.assertEqual(accepted(ledger), set())
            self.assertEqual(requests, [RELEASE])
            if isinstance(body, str):
                self.assertEqual(ledger.raw_candidates[0]["parserDecision"], "detail-parse-rejected")
            else:
                self.assertEqual(ledger.raw_candidates, [])

    def test_spacex_parser_identity_is_separate_from_adapter_canonical_rejection(self):
        outside = "https://example.test/untrusted-canonical"
        proxy, requests = runtime({RELEASE: release(outside), SECOND: release(SECOND)})
        with capture() as ledger, redirect_stderr(io.StringIO()), \
                patch.object(adapters, "_SPACEX_BOOTSTRAP_RELEASE_URLS", (RELEASE, SECOND)):
            articles, _ = proxy.crawl_news_source(source(proxy, "spacex"), "offline")
        self.assertEqual([r["source"]["url"] for r in articles], [SECOND])
        self.assertTrue({audit.identity(r) for r in articles} <= accepted(ledger))
        self.assertEqual(len(ledger.raw_candidates), 2)
        self.assertIn("host-not-allowed", [r["decision"] for r in ledger.adapter_decisions])
        self.assertEqual(requests, [RELEASE, SECOND])

    def test_company_thread_context_already_reaches_both_real_parser_paths(self):
        proxy, _ = runtime({"https://www.unitree.com/news/": listing(), RELEASE: release()})
        sources = (source(proxy, "unitree"), source(proxy, "spacex"))
        with capture() as ledger, redirect_stderr(io.StringIO()), \
                patch.object(adapters, "_SPACEX_BOOTSTRAP_RELEASE_URLS", (RELEASE,)), \
                patch.object(crawler, "NEWS_SOURCES", sources), \
                patch.object(crawler, "crawl_news_source", proxy.crawl_news_source):
            articles, statuses, errors = crawler.crawl_company_news("offline")
        self.assertEqual(len(articles), 2)
        self.assertEqual(len(statuses), 2)
        self.assertEqual(errors, [])
        self.assertEqual(accepted(ledger), {audit.identity(row) for row in articles})
        self.assertEqual({r["sourceId"] for r in ledger.raw_candidates}, {"unitree", "spacex"})


if __name__ == "__main__":
    unittest.main()
