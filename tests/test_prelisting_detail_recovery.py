import unittest
from datetime import date
from unittest.mock import Mock, patch

from tools import prelisting_direct_sources as direct


class DetailRecovery(unittest.TestCase):
    spec = dict(id="prelisting-direct-cardopt", kind="cardopt", family="expanded",
                company="杉数科技", sector="人工智能", trackSlug="track-jq5v2n",
                indexUrl="https://www.cardopt.com/news")
    transient = (None, dict(status="fetch_error", http="000", curlExit=28))
    good = ('<h1 class="public_title">杉数科技公布经营进展</h1>'
            '<div class="date">2026-11-23</div><div class="new_content ql-editor">'
            + "杉数科技公开披露经营进展，相关信息以公告为准。" * 8 + "</div>", {"status": "ok"})

    def collect(self, responses, count=1):
        listing = '<div class="list_flex">' + ''.join(
            f'<a href="/news/detail?id={i+1}">2026 11/23 杉数</a>'
            for i in range(count)) + '</div>'
        get = Mock(side_effect=[(listing, {"status": "ok"}), *responses])
        ledger = Mock()
        rows, status = direct.collect_one(self.spec, date(2026, 12, 2),
                                         ledger=ledger, get=get, sleep=lambda _: None)
        return rows, status, get, ledger

    def test_fresh_detail_recovered_once(self):
        for code in (6, 7, 28):
            with self.subTest(code=code):
                rows, status, get, ledger = self.collect([
                    (None, dict(self.transient[1], curlExit=code)), self.good])
                self.assertEqual(get.call_args_list[1], get.call_args_list[2])
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["publishedAt"], "2026-11-23")
                self.assertEqual(len(rows[0]["collectionEvidence"]["bodySha256"]), 64)
                self.assertEqual(status["detailAttempted"], 1)
                self.assertEqual(status["detailRetryCurlExit"], code)
                self.assertEqual(ledger.raw.call_count, 1)

    def test_http_tls_or_uncertain_failure_never_retried(self):
        for http, code in (("403", 0), ("429", 0), ("500", 0), ("200", 28),
                           ("000", 60), ("000", 35), ("unknown", 28)):
            rows, status, get, _ = self.collect([(None, dict(
                status="fetch_error", http=http, curlExit=code))])
            self.assertFalse(rows)
            self.assertEqual(get.call_count, 2)
            self.assertNotIn("detailRetryCurlExit", status)

    def test_bad_date_after_retry_still_held(self):
        rows, status, _, _ = self.collect([self.transient, (
            self.good[0].replace("2026-11-23", "2026-11-22"), self.good[1])])
        self.assertFalse(rows)
        self.assertEqual(status["rejectedByReason"], {"index_detail_date_conflict": 1})

    def test_double_failure_stops_next_request(self):
        rows, status, get, _ = self.collect([self.transient] * 2, 2)
        self.assertEqual(get.call_count, 3)
        self.assertFalse(rows)
        self.assertEqual(status["rejectedByReason"]["not_attempted_circuit_stop"], 1)

    def test_no_spare_slot_and_no_second_retry(self):
        _, status, get, _ = self.collect([self.transient, self.good] * 4, 8)
        self.assertEqual(get.call_count, 9)
        self.assertNotIn("detailRetryCurlExit", status)
        _, _, get, _ = self.collect([self.transient, self.good, self.transient], 2)
        self.assertEqual(get.call_count, 4)

    def test_gong_failed_alias_reaches_reconciliation(self):
        spec = dict(self.spec, kind="gong", family="cohort5", id="prelisting-direct-gong",
                    company="共绩科技", indexUrl="https://suanli.cn/blog/")
        link = dict(url="https://suanli.cn/blog/2026/a/b/", indexTitle="共绩算力")
        with patch.object(direct, "discover", return_value=([link], {"scopedDetailUrls": 1})), \
             patch.object(direct.fifth, "reconcile_gong", return_value=([], [], [])) as reconcile:
            get = Mock(side_effect=[("index", {}), self.transient, self.transient])
            rows, status = direct.collect_one(spec, date(2026, 12, 2), get=get, sleep=lambda _: None)
            self.assertFalse(rows)
            self.assertFalse(status["detailRetryFetchSucceeded"])
            self.assertEqual(reconcile.call_args.args[0][0]["status"], "fetch_error")
