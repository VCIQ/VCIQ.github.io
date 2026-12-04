from __future__ import annotations

import json
import subprocess
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import MagicMock, patch

from tools import article_candidate_ledger as ledger
from tools import crawl_articles as crawler
from tools import toutiao_public_feed as feed


SOURCE_IDS = (
    "user-track-ai-toutiao",
    "user-track-biotech-toutiao",
    "user-track-robotics-toutiao",
    "user-track-track-1ccjq49-toutiao",
)


def source(**changes):
    return {
        "id": SOURCE_IDS[0], "name": "Offline Toutiao fixture",
        "categories": ["news_tech"], "maxItems": 8, "keywords": [],
        **changes,
    }


def row(**changes):
    return {
        "item_id": "1234567890123", "title": "人工智能模型公开技术发布",
        "abstract": "离线测试公开摘要", "behot_time": 1720000000,
        "source": "Fixture publication", **changes,
    }


def response(rows):
    result = MagicMock()
    result.__enter__.return_value = result
    result.headers.get_content_charset.return_value = "utf-8"
    result.read.return_value = json.dumps({"data": rows}).encode("utf-8")
    return result


@contextmanager
def capture(enabled=True):
    result = ledger.CandidateLedger("2026-12-04T00:00:00Z")
    token = ledger.RAW_ACTIVE.set(result if enabled else None)
    try:
        yield result
    finally:
        ledger.RAW_ACTIVE.reset(token)


class ToutiaoRawEvidenceTests(unittest.TestCase):
    def test_script_entry_chain_shares_active_ledger_and_captures_http_row(self):
        script = """
import sys
sys.path.insert(0, sys.argv[1])
def offline(event, args):
    if event == 'socket.connect':
        raise AssertionError('network forbidden in script-mode fixture')
sys.addaudithook(offline)
import json
from unittest.mock import MagicMock, patch
import crawl_with_innovation_listing_watchlist as entry
import toutiao_public_feed as feed
import article_candidate_ledger as ledger

def terminal_fixture():
    crawler = entry.tracking.crawler
    assert feed.article_candidate_ledger is ledger
    assert crawler.article_candidate_ledger is ledger
    spec = {'id': 'user-track-ai-toutiao', 'name': 'Offline Toutiao fixture',
            'adapter': 'toutiao_feed', 'categories': ['news_tech'],
            'keywords': [], 'maxItems': 8}
    entry.tracking._install_runtime_overrides({'publicDiscovery': [spec]}, {}, {spec['id']})
    reply = MagicMock()
    reply.__enter__.return_value = reply
    reply.headers.get_content_charset.return_value = 'utf-8'
    reply.read.return_value = json.dumps({'data': [
        {'item_id': '1234567890123', 'title': 'Offline public technology update',
         'abstract': 'Fixture summary', 'behot_time': 1720000000}]}).encode()
    captured = ledger.CandidateLedger('2026-12-04T00:00:00Z')
    token = ledger.RAW_ACTIVE.set(captured)
    try:
        with patch.object(feed, 'urlopen', return_value=reply) as http, \\
                patch.object(feed, '_pace'), patch.dict(feed._CACHE, {}, clear=True):
            articles, status = crawler._crawl_config_source(spec, 'offline')
        assert http.call_count == 1
        assert len(articles) == 1 and status['status'] == 'ok'
        assert len(captured.raw_candidates) == 1
        raw = captured.raw_candidates[0]['acceptedIdentity']
        assert (raw['articleId'], raw['sourceId'], raw['urlSha256']) == ledger.identity(articles[0])
    finally:
        ledger.RAW_ACTIVE.reset(token)
    return 0

# Run the production entry's actual installation chain, replacing only the
# terminal crawler main to keep the check offline and free of publication.
with patch.object(entry.tracking, 'main', side_effect=terminal_fixture):
    assert entry.main() == 0
"""
        subprocess.run(
            [sys.executable, "-I", "-c", script,
             str(Path(feed.__file__).resolve().parent)],
            check=True, capture_output=True, text=True,
        )

    def run_rows(self, rows, spec, *, audit=True):
        reply = response(rows)
        with capture(audit) as recorded, patch.dict(feed._CACHE, {}, clear=True), \
                patch.object(feed, "_pace"), \
                patch.object(feed, "urlopen", return_value=reply) as http:
            result = feed.crawl_toutiao_source(spec, "fixture", crawler)
        return result, recorded, http.call_count

    def test_http_rows_bind_exact_identities_for_four_tracks_including_cache_hits(self):
        reply = response([row()])
        with capture() as recorded, patch.dict(feed._CACHE, {}, clear=True), \
                patch.object(feed, "_pace"), \
                patch.object(feed, "urlopen", return_value=reply) as http:
            accepted = []
            for source_id in SOURCE_IDS:
                articles, status = feed.crawl_toutiao_source(
                    source(id=source_id), "fixture", crawler)
                self.assertEqual(status["status"], "ok")
                self.assertEqual(len(articles), 1)
                accepted.extend(articles)
        self.assertEqual(http.call_count, 1)
        reply.read.assert_called_once_with(feed.MAX_RESPONSE_BYTES + 1)
        self.assertEqual(len(recorded.raw_candidates), 4)
        for raw, article in zip(recorded.raw_candidates, accepted):
            article_id, source_id, url_hash = ledger.identity(article)
            self.assertEqual(raw["acceptedIdentity"], {
                "articleId": article_id, "sourceId": source_id,
                "urlSha256": url_hash,
            })
            self.assertEqual(raw["sourceId"], source_id)
            self.assertEqual(raw["ordinal"], 1)
            self.assertEqual(raw["parser"], "toutiao-pc-feed-json")
            self.assertEqual(raw["parserDecision"], "parser-accepted")
        encoded = json.dumps(recorded.raw_candidates, ensure_ascii=False)
        self.assertNotIn(row()["title"], encoded)
        self.assertNotIn(row()["abstract"], encoded)
        self.assertNotIn("https://www.toutiao.com/group/", encoded)

    def test_rejected_http_rows_have_reasons_without_accepted_identities(self):
        cases = (
            (row(title=""), source(), "missing-title"),
            (row(title="短标题"), source(), "short-title"),
            (row(item_id="", display_url="https://example.invalid/story"),
             source(), "missing-url"),
            (row(behot_time=None, date="not-a-date"), source(), "invalid-or-missing-date"),
            (row(), source(keywords=["nonmatching-fixture-keyword"],
                           strictTitleKeywords=True), "keyword-mismatch"),
            (row(), source(requiredKeywords=["nonmatching-required-keyword"],
                           strictRequiredTitleKeywords=True), "required-keyword-mismatch"),
        )
        for item, spec, reason in cases:
            with self.subTest(reason=reason):
                inactive, _, inactive_calls = self.run_rows([item], spec, audit=False)
                active, recorded, active_calls = self.run_rows([item], spec)
                self.assertEqual(active, inactive)
                self.assertEqual((active_calls, inactive_calls), (1, 1))
                self.assertEqual(active[0], [])
                self.assertEqual(active[1]["status"], "empty")
                self.assertEqual(len(recorded.raw_candidates), 1)
                raw = recorded.raw_candidates[0]
                self.assertEqual(raw["parserDecision"], reason)
                self.assertNotIn("acceptedIdentity", raw)

    def test_duplicate_and_cap_preserve_output_scanning_and_request_count(self):
        rows = [row(), row(), row(item_id="1234567890124"),
                row(item_id="1234567890125")]
        spec = source(maxItems=2, categories=["news_tech", "__all__"])
        inactive, disabled, inactive_calls = self.run_rows(rows, spec, audit=False)
        active, recorded, active_calls = self.run_rows(rows, spec)
        self.assertEqual(active, inactive)
        self.assertEqual((inactive_calls, active_calls), (1, 1))
        self.assertEqual(len(active[0]), 2)
        self.assertEqual(active[1]["scanned"], 3)
        self.assertEqual(disabled.raw_candidates, [])
        self.assertEqual([raw["ordinal"] for raw in recorded.raw_candidates], [1, 2, 3])
        # Both duplicate rows were genuinely parsed, but only one is returned.
        self.assertEqual(recorded.raw_candidates[0]["acceptedIdentity"],
                         recorded.raw_candidates[1]["acceptedIdentity"])
        returned = {ledger.identity(article) for article in active[0]}
        observed = {(raw["acceptedIdentity"]["articleId"],
                     raw["acceptedIdentity"]["sourceId"],
                     raw["acceptedIdentity"]["urlSha256"])
                    for raw in recorded.raw_candidates}
        self.assertEqual(returned, observed)
        # The fourth row and the next category remain unevaluated at the same cap.
        self.assertEqual(len(recorded.raw_candidates), active[1]["scanned"])

    def test_failed_category_does_not_create_parser_evidence(self):
        spec = source(categories=["news_tech", "__all__"])
        outputs = []
        for audit in (False, True):
            denied = HTTPError(feed.FEED_ENDPOINT, 403, "offline fixture", {}, None)
            with capture(audit) as recorded, patch.dict(feed._CACHE, {}, clear=True), \
                    patch.object(feed, "_pace"), \
                    patch.object(feed, "urlopen", side_effect=[denied, response([row()])]) as http:
                outputs.append(feed.crawl_toutiao_source(spec, "fixture", crawler))
            denied.close()
            self.assertEqual(http.call_count, 2)
            if audit:
                self.assertEqual(len(recorded.raw_candidates), 1)
                self.assertEqual(recorded.raw_candidates[0]["ordinal"], 1)
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[1][1]["status"], "partial")
        self.assertEqual(outputs[1][1]["failed"], 1)
        self.assertEqual(outputs[1][1]["scanned"], 1)

    def test_empty_http_result_does_not_fabricate_raw_evidence(self):
        result, recorded, calls = self.run_rows([], source())
        self.assertEqual(calls, 1)
        self.assertEqual(result[0], [])
        self.assertEqual(result[1]["status"], "empty")
        self.assertEqual(recorded.raw_candidates, [])

    def test_existing_row_parse_exception_still_propagates_without_retry(self):
        for audit in (False, True):
            with self.subTest(audit=audit):
                reply = response([row(item_id="", display_url="https://[invalid")])
                with capture(audit) as recorded, patch.dict(feed._CACHE, {}, clear=True), \
                        patch.object(feed, "_pace"), \
                        patch.object(feed, "urlopen", return_value=reply) as http:
                    with self.assertRaises(ValueError):
                        feed.crawl_toutiao_source(source(), "fixture", crawler)
                self.assertEqual(http.call_count, 1)
                self.assertEqual(recorded.raw_candidates, [])


if __name__ == "__main__":
    unittest.main()
