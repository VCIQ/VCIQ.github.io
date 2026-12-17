"""Regression tests for the staged rolling-window news refresh."""
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import crawl_articles as crawler
from tools import (
    article_candidate_ledger,
    article_publication_gate,
    source_health_runtime,
    tracking_quality,
)
from tests.test_crawler import article


NOW = "2026-12-02T04:48:39+00:00"


def row(name, source="feed-a", day="2026-12-01"):
    value = article(name, "https://example.com/" + name, source)
    value["publishedAt"] = day
    return value


def status(source="feed-a", state="ok", accepted=1):
    return {"id": source, "status": state, "accepted": accepted}


class CandidateRetentionTests(unittest.TestCase):
    def process(self, existing, incoming, statuses):
        return crawler.process_refresh_candidates(existing, incoming, statuses, NOW)

    def test_successful_window_does_not_erase_historical_rows(self):
        old, new = row("old"), row("new", day="2026-12-02")
        self.assertEqual(crawler.replace_source_batches([old], [new], [status()]), [new])
        retained, _ = self.process([old], [new], [status()])
        self.assertEqual([item["id"] for item in retained], ["new", "old"])

    def test_preserve_only_keeps_bounded_history_without_private_ledger(self):
        historical = [
            row("old-ok", "feed-ok"),
            row("old-partial", "feed-partial"),
            row("old-empty", "feed-empty"),
            row("old-error", "feed-error"),
            row("old-direct", "prelisting-direct-example"),
            row("old-disabled", "feed-disabled"),
            row("curated-disabled", "feed-disabled"),
        ]
        historical[-1]["curated"] = True
        incoming = [
            row("new-ok", "feed-ok", day="2026-12-02"),
            row("new-partial", "feed-partial", day="2026-12-02"),
            row("new-direct", "prelisting-direct-example", day="2026-12-02"),
            row("new-disabled", "feed-disabled", day="2026-12-02"),
        ]
        statuses = [
            status("feed-ok"),
            status("feed-partial", state="partial"),
            status("feed-empty", state="empty", accepted=0),
            status("feed-error", state="error", accepted=0),
            status("prelisting-direct-example"),
            status("feed-disabled", state="disabled", accepted=0),
        ]
        passive = article_candidate_ledger.CandidateLedger(NOW)
        passive.add(historical, "baseline")
        passive.add(incoming, "crawl-accepted")
        with tempfile.TemporaryDirectory() as folder:
            private_path = Path(folder) / "ambient-private-ledger.json"
            passive_token = article_candidate_ledger.PASSIVE_ACTIVE.set(passive)
            try:
                with patch.dict("os.environ", {
                    "VCIQ_CANDIDATE_LEDGER": str(private_path),
                    "VCIQ_CANDIDATE_ARCHIVE_DATABASE_URL": "",
                }):
                    retained = crawler.select_refresh_candidates(
                        historical, incoming, statuses, NOW
                    )
            finally:
                article_candidate_ledger.PASSIVE_ACTIVE.reset(passive_token)
            self.assertFalse(private_path.exists())
        self.assertEqual({item["id"] for item in retained}, {
            "old-ok", "old-partial", "old-empty", "old-error", "old-direct",
            "curated-disabled", "new-ok", "new-partial", "new-direct",
        })
        self.assertIsNone(article_candidate_ledger.ACTIVE.get())
        self.assertFalse(article_candidate_ledger.source_window_preservation_active())
        stages = [stage["stage"] for stage in passive.stages]
        self.assertIn("source-window-preservation", stages)
        self.assertLess(stages.index("classification-and-publication"),
                        stages.index("capacity-retention"))

    def test_active_private_ledger_takes_precedence_over_passive_audit(self):
        old, new = row("old"), row("new", day="2026-12-02")
        passive = article_candidate_ledger.CandidateLedger(NOW)
        token = article_candidate_ledger.PASSIVE_ACTIVE.set(passive)
        try:
            retained, active = self.process([old], [new], [status()])
        finally:
            article_candidate_ledger.PASSIVE_ACTIVE.reset(token)
        self.assertEqual([item["id"] for item in retained], ["new", "old"])
        self.assertTrue(active.stages)
        self.assertEqual(passive.stages, [])
        self.assertIsNone(article_candidate_ledger.ACTIVE.get())

    def test_preserve_only_filters_invalid_historical_rows_before_capacity(self):
        valid = row("valid-history", day="2026-11-30")
        invalid = row("invalid-history", day="2026-12-01")
        with patch.object(crawler, "MAX_ARTICLES", 1), patch.object(
            crawler,
            "repair_media_company_attribution",
            side_effect=lambda rows: [
                item for item in rows if item["id"] != "invalid-history"
            ],
        ):
            retained = crawler.select_refresh_candidates(
                [valid, invalid], [], [], NOW
            )
        self.assertEqual(retained, [valid])

    def test_opt_in_tail_excludes_earlier_rejections_and_preserves_snapshot(self):
        newest = row("newest", day="2026-12-02")
        displaced = row("displaced", day="2026-11-30")
        rejected = row("rejected", day="2026-12-01")
        tail = [{"id": "stale"}]
        with patch.object(crawler, "MAX_ARTICLES", 1), patch.object(
            crawler, "repair_media_company_attribution",
            side_effect=lambda rows: [r for r in rows if r["id"] != "rejected"],
        ):
            baseline = crawler.select_refresh_candidates([newest, displaced, rejected], [], [], NOW)
            retained = crawler.select_refresh_candidates(
                [newest, displaced, rejected], [], [], NOW, capacity_tail=tail
            )
        self.assertEqual(retained, baseline)
        self.assertEqual(retained, [newest])
        self.assertEqual(tail, [displaced])
        tail[0]["source"]["url"] = "https://example.invalid/changed"
        self.assertEqual(displaced["source"]["url"], "https://example.com/displaced")

    def test_rolling_selector_passes_tail_without_altering_ledger(self):
        newest = row("newest", day="2026-12-02")
        displaced = row("displaced", day="2026-11-30")
        tail = []
        with patch.object(crawler, "MAX_ARTICLES", 1):
            retained, ledger = crawler.process_refresh_candidates(
                [newest, displaced], [], [], NOW, capacity_tail=tail
            )
        self.assertEqual(retained, [newest])
        self.assertEqual(tail, [displaced])
        self.assertIn("capacity-retention", [stage["stage"] for stage in ledger.stages])

    def test_quarantined_probe_is_withheld_while_verified_history_is_retained(self):
        verified = row("verified-history", "media-c")
        probe = row("quarantined-probe", "media-c", day="2026-12-02")
        statuses = [status("media-c")]
        publishable, replacement_statuses = (
            source_health_runtime.withhold_quarantined_publication(
                [probe], statuses, {"media-c"}
            )
        )
        retained = crawler.select_refresh_candidates(
            [verified], publishable, replacement_statuses, NOW
        )
        self.assertEqual(retained, [verified])
        self.assertTrue(statuses[0]["publicationWithheld"])

    def test_passive_legacy_replacement_records_loss_without_changing_policy(self):
        success = row("old-success", "feed-ok")
        partial = row("old-partial", "feed-partial")
        disabled = row("old-disabled", "feed-disabled")
        curated = row("curated", "feed-disabled")
        curated["curated"] = True
        empty = row("old-empty", "feed-empty")
        error = row("old-error", "feed-error")
        direct = row("old-direct", "prelisting-direct-example")
        incoming = [
            row("new-success", "feed-ok", day="2026-12-02"),
            row("new-partial", "feed-partial", day="2026-12-02"),
            row("new-direct", "prelisting-direct-example", day="2026-12-02"),
        ]
        baseline = [success, partial, disabled, curated, empty, error, direct]
        statuses = [
            status("feed-ok"),
            status("feed-partial", state="partial"),
            status("feed-disabled", state="disabled", accepted=0),
            status("feed-empty", state="empty", accepted=0),
            status("feed-error", state="error", accepted=0),
            status("prelisting-direct-example"),
        ]
        expected = crawler.replace_source_batches(baseline, incoming, statuses)
        ledger = article_candidate_ledger.CandidateLedger(NOW)
        ledger.add(baseline, "baseline")
        ledger.add(incoming, "crawl-accepted")
        token = article_candidate_ledger.PASSIVE_ACTIVE.set(ledger)
        try:
            actual = crawler.replace_source_batches(baseline, incoming, statuses)
        finally:
            article_candidate_ledger.PASSIVE_ACTIVE.reset(token)
        self.assertEqual(actual, expected)
        self.assertEqual({item["id"] for item in actual}, {
            "curated", "old-empty", "old-error", "old-direct",
            "new-success", "new-partial", "new-direct",
        })
        with patch.dict("os.environ", {"VCIQ_CANDIDATE_LEDGER": ""}):
            ledger.finish(actual, "passive-test")
        removed = {
            item["articleId"]: item["removedAt"]
            for item in ledger.rows if item.get("removedAt")
        }
        self.assertEqual(removed, {
            "old-success": "source-window-preservation",
            "old-partial": "source-window-preservation",
            "old-disabled": "source-window-preservation",
        })
        stages = [stage["stage"] for stage in ledger.stages]
        self.assertLess(stages.index("source-window-preservation"),
                        stages.index("canonical-url-dedup"))

    def test_primary_media_level_preserves_authored_company(self):
        for source_fields, article_fields in [
            ({"sourceRole": "primary"}, {}),
            ({}, {"sourceRole": "primary"}),
            ({"evidenceGrade": "A"}, {}),
            ({"evidenceGrade": "B"}, {}),
        ]:
            with self.subTest(source=source_fields, article=article_fields):
                primary = row("authored-primary", "official-alpha")
                primary["title"] = "Shared research collaboration update"
                primary["company"] = "Alpha Research"
                primary["companySlug"] = "alpha-research"
                primary["source"].update({"level": "媒体报道", **source_fields})
                primary.update(article_fields)
                repaired = crawler.repair_media_company_attribution([primary])
                self.assertEqual(repaired[0]["company"], "Alpha Research")
                self.assertEqual(repaired[0]["companySlug"], "alpha-research")

    def test_equal_title_primary_companies_survive_rolling_refresh(self):
        first, second = row("alpha", "official-alpha"), row("beta", "official-beta")
        for item, company in [(first, "Alpha Research"), (second, "Beta Research")]:
            item["title"] = "Shared research collaboration update"
            item["company"] = company
            item["companySlug"] = item["id"] + "-research"
            item["source"].update({
                "level": "媒体报道", "sourceRole": "primary", "evidenceGrade": "B",
            })
        retained, ledger = self.process([first, second], [], [])
        self.assertEqual({item["id"] for item in retained}, {"alpha", "beta"})
        self.assertEqual(
            {(item["company"], item["companySlug"]) for item in retained},
            {("Alpha Research", "alpha-research"), ("Beta Research", "beta-research")},
        )
        self.assertTrue(any(stage["stage"] == "title-dedup" and stage["output"] == 2
                            for stage in ledger.stages))

    def test_ordinary_media_company_is_still_repaired_in_rolling_refresh(self):
        media = row("media-attribution", "media-example")
        media["title"] = "Claude introduces a synthetic test feature"
        media["company"] = "OpenAI"
        media["companySlug"] = "openai"
        media["source"].update({
            "level": "媒体报道", "sourceRole": "secondary", "evidenceGrade": "C",
        })
        retained, _ = self.process([media], [], [])
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0]["company"], "Anthropic")
        self.assertEqual(retained[0]["companySlug"], "anthropic")

    def test_disabled_source_removes_generated_rows_but_not_curated(self):
        old, curated = row("old"), row("curated")
        curated["curated"] = True
        retained, _ = self.process([old, curated], [row("unexpected")],
                                   [status(state="disabled", accepted=0)])
        self.assertEqual([item["id"] for item in retained], ["curated"])

    def test_filter_before_capacity_does_not_displace_valid_rows(self):
        old = row("old", day="2026-11-29")
        valid = row("valid", day="2026-11-30")
        invalid = row("invalid", day="2026-12-02")
        with patch.object(crawler, "MAX_ARTICLES", 2), patch.object(
            crawler, "repair_media_company_attribution",
            side_effect=lambda rows: [item for item in rows if item["id"] != "invalid"],
        ):
            retained, ledger = self.process([old], [valid, invalid], [status(accepted=2)])
        self.assertEqual([item["id"] for item in retained], ["valid", "old"])
        stages = [stage["stage"] for stage in ledger.stages]
        self.assertLess(stages.index("classification-and-publication"),
                        stages.index("capacity-retention"))

    def test_rejected_same_url_candidate_cannot_overwrite_baseline(self):
        old, bad = row("old"), row("bad", day="2026-12-02")
        bad["source"]["url"] = old["source"]["url"]
        with patch.object(crawler, "repair_media_company_attribution",
                          side_effect=lambda rows: [item for item in rows if item["id"] != "bad"]):
            retained, ledger = self.process([old], [bad], [status()])
        self.assertEqual(retained, [old])
        ledger.finish(retained, "test")
        self.assertEqual(ledger.rows[1]["removedAt"], "classification-and-publication")

    def test_valid_duplicate_records_representative_and_final_classification(self):
        old, new = row("old"), row("new")
        new["source"]["url"] = old["source"]["url"]
        retained, ledger = self.process([old], [new], [status()])
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0]["id"], "old")
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "ledger.json"
            with patch.dict("os.environ", {"VCIQ_CANDIDATE_LEDGER": str(target)}):
                ledger.finish(retained, "test")
            payload = json.loads(target.read_text())
        self.assertEqual(payload["candidates"][1]["finalStatus"], "deduplicated")
        self.assertEqual(payload["candidates"][1]["representative"]["articleId"], "old")
        self.assertIn("finalClassification", payload["candidates"][0])
        self.assertNotIn("https://example.com", json.dumps(payload))

    def test_publication_gate_precedes_event_clustering(self):
        primary = row("primary", "official-example")
        primary["title"] = "Example launches next-generation accelerator"
        primary["source"]["sourceRole"] = "primary"
        weak = row("weak", "user-track-example")
        weak["title"] = primary["title"]
        weak["source"]["sourceRole"] = "discovery"
        weak["source"]["level"] = "待交叉验证"
        weak["company"] = "Unrelated"
        weak.pop("companySlug", None)
        def gate(rows):
            approved, _ = article_publication_gate.filter_publishable_articles(rows)
            return approved
        def cluster(rows):
            return tracking_quality.cluster_tracking_articles(rows)[0]
        with patch.object(crawler, "repair_media_company_attribution", side_effect=gate), \
             patch.object(crawler, "post_publication_dedup", side_effect=cluster):
            retained, ledger = self.process([primary], [weak], [status("user-track-example")])
        self.assertEqual([item["id"] for item in retained], ["primary"])
        self.assertFalse(retained[0].get("relatedSources"))
        ledger.finish(retained, "test")
        self.assertEqual(ledger.rows[1]["removedAt"], "classification-and-publication")

    def test_oldest_valid_article_only_evicted_at_capacity(self):
        old, middle, new = row("old", day="2026-11-29"), row("middle"), row("new", day="2026-12-02")
        with patch.object(crawler, "MAX_ARTICLES", 2):
            retained, ledger = self.process([old, middle], [new], [status()])
        ledger.finish(retained, "test")
        self.assertEqual([item["id"] for item in retained], ["new", "middle"])
        self.assertEqual(ledger.rows[0]["removedAt"], "capacity-retention")

    def test_weaker_new_source_cannot_overwrite_primary_record(self):
        primary = row("official", "official-example")
        primary["source"]["sourceRole"] = "primary"
        primary["source"]["evidenceGrade"] = "B"
        weak = row("new", "user-track-example", day="2026-12-02")
        weak["source"]["url"] = primary["source"]["url"]
        weak["source"]["sourceRole"] = "discovery"
        weak["source"]["evidenceGrade"] = "D"
        weak["summary"] = "weaker source"
        retained, ledger = self.process([primary], [weak], [status("user-track-example")])
        self.assertEqual(retained, [primary])
        ledger.finish(retained, "test")
        self.assertEqual(ledger.rows[1]["representative"]["articleId"], "official")

    def test_stronger_new_source_keeps_its_own_id_and_classification(self):
        weak, primary = row("weak", "feed-a"), row("official", "official-example")
        weak["source"]["sourceRole"] = "discovery"
        weak["source"]["evidenceGrade"] = "D"
        primary["source"]["url"] = weak["source"]["url"]
        primary["source"]["sourceRole"] = "primary"
        primary["source"]["evidenceGrade"] = "B"
        retained, ledger = self.process([weak], [primary], [status("official-example")])
        self.assertEqual(retained, [primary])
        ledger.finish(retained, "test")
        self.assertEqual(ledger.rows[0]["representative"]["articleId"], "official")

    def test_final_canonical_url_dedup_before_capacity(self):
        old, newer, duplicate = row("old", day="2026-11-29"), row("newer"), row("duplicate")
        duplicate["source"]["url"] = newer["source"]["url"] + "?fbclid=tracker"
        duplicate["publishedAt"] = "2026-12-02"
        with patch.object(crawler, "MAX_ARTICLES", 2):
            retained, ledger = self.process([old, newer], [duplicate], [status()])
        self.assertIn("old", {item["id"] for item in retained})
        self.assertEqual(len(retained), 2)
        self.assertTrue(any(s["stage"] == "snapshot-url-dedup" and s["output"] == 2
                            for s in ledger.stages))

    def test_rss_audit_has_one_decision_per_entry_without_changing_output(self):
        def item(name, url, day="2026-12-01"):
            return f"<item><title>{name}</title><link>{url}</link><pubDate>{day}</pubDate></item>"
        xml = "<rss><channel>" + "".join([
            item("Example chip launch", "https://example.com/ok"),
            item("Example chip launch", "https://example.com/ok"),
            item("Example chip launch", "https://outside.test/no"),
            item("Other event", "https://example.com/keyword"),
            item("Example event", "https://example.com/required"),
            item("Example chip launch", "https://example.com/bad-date", "invalid"),
            item("Example chip launch 2", "https://example.com/ok-2"),
            item("Example chip launch 3", "https://example.com/cap"),
        ]) + "</channel></rss>"
        spec = {"id": "feed-a", "name": "Example", "allowedHosts": ["example.com"],
                "keywords": ["Example"], "requiredKeywords": ["chip"], "maxItems": 2}
        expected = crawler.parse_feed_items(xml, spec)
        ledger = article_candidate_ledger.CandidateLedger(NOW)
        token = article_candidate_ledger.RAW_ACTIVE.set(ledger)
        try:
            with patch.object(crawler, "fetch_text", return_value=xml):
                articles, statuses, errors = crawler._crawl_config_group(
                    [{**spec, "url": "https://example.com/rss"}], "test")
        finally:
            article_candidate_ledger.RAW_ACTIVE.reset(token)
        self.assertEqual(articles, expected)
        self.assertEqual(errors, [])
        self.assertEqual(statuses[0]["rssRawEntries"], 8)
        self.assertEqual([r["parserDecision"] for r in ledger.raw_candidates], [
            "parser-accepted", "duplicate-url", "host-not-allowed", "keyword-mismatch",
            "required-keyword-mismatch", "invalid-or-missing-date", "parser-accepted",
            "source-item-cap-not-evaluated",
        ])
        self.assertNotIn("https://example.com", json.dumps(ledger.raw_candidates))

    def test_sina_json_raw_audit_preserves_parser_output(self):
        spec = {"id": "sina-test", "name": "Sina", "keywords": ["Example"],
                "requiredKeywords": ["chip"], "maxItems": 1}
        def item(title, url="https://example.com/ok", day="2026-12-01"):
            return {"title": title, "url": url, "createtime": day}
        body = json.dumps({"data": [
            item("Other news"), item("Example launch"), item("Example chip", day="invalid"),
            item("Example chip launch"), item("Example chip update", "https://example.com/next"),
        ]})
        expected = crawler.parse_sina_items(body, spec)
        ledger = article_candidate_ledger.CandidateLedger(NOW)
        token = article_candidate_ledger.RAW_ACTIVE.set(ledger)
        try:
            self.assertEqual(crawler.parse_sina_items(body, spec), expected)
        finally:
            article_candidate_ledger.RAW_ACTIVE.reset(token)
        self.assertEqual([r["parserDecision"] for r in ledger.raw_candidates], [
            "keyword-mismatch", "required-keyword-mismatch", "invalid-or-missing-date",
            "parser-accepted", "source-item-cap-not-evaluated",
        ])
        self.assertEqual({r["parser"] for r in ledger.raw_candidates}, {"sina-json"})

    def test_mittrchina_json_raw_audit_preserves_parser_output(self):
        spec = {"id": "mittr-test", "name": "MITTR", "keywords": ["Example"], "maxItems": 2}
        def item(identifier, title="Example chip"):
            return {"id": identifier, "name": title, "start_time": 1796083200}
        body = json.dumps({"code": 10000, "data": {"items": [
            item("invalid"), item(1), item(1), item(2, "Other news"), item(3), item(4),
        ]}})
        expected = crawler.parse_mittrchina_items(body, spec)
        ledger = article_candidate_ledger.CandidateLedger(NOW)
        token = article_candidate_ledger.RAW_ACTIVE.set(ledger)
        try:
            self.assertEqual(crawler.parse_mittrchina_items(body, spec), expected)
        finally:
            article_candidate_ledger.RAW_ACTIVE.reset(token)
        self.assertEqual([r["parserDecision"] for r in ledger.raw_candidates], [
            "invalid-publisher-id", "parser-accepted", "duplicate-publisher-id",
            "keyword-mismatch", "parser-accepted", "source-item-cap-not-evaluated",
        ])
        self.assertEqual({r["parser"] for r in ledger.raw_candidates}, {"mittrchina-json"})

    def test_raw_audit_rejected_rows_without_source_id(self):
        cases = [
            (crawler.parse_feed_items, '<rss><channel><item><title>missing link</title></item></channel></rss>'),
            (crawler.parse_sina_items, json.dumps({'data': [None, {'title': 'missing link'}]})),
            (crawler.parse_mittrchina_items, json.dumps({'code': 10000, 'data': {'items': [None, {'id': 'bad'}]}})),
        ]
        for parse, body in cases:
            with self.subTest(parser=parse.__name__):
                self.assertEqual(parse(body, {}), [])
                ledger = article_candidate_ledger.CandidateLedger(NOW)
                token = article_candidate_ledger.RAW_ACTIVE.set(ledger)
                try:
                    self.assertEqual(parse(body, {}), [])
                finally:
                    article_candidate_ledger.RAW_ACTIVE.reset(token)
                self.assertTrue(ledger.raw_candidates)
                self.assertTrue(all(item['sourceId'] == '' for item in ledger.raw_candidates))

    def test_tracking_quality_audit_records_reasons_without_changing_gate(self):
        weak = row("weak", "user-track-ai")
        weak["source"]["level"] = "待交叉验证"
        strong = row("strong", "user-track-ai")
        strong["source"]["level"] = "待交叉验证"
        other = row("irrelevant", "user-track-ai")
        other["source"]["level"] = "待交叉验证"
        exempt = row("exempt", "user-x-ai")
        exempt["source"]["level"] = "待交叉验证"
        inputs = [weak, strong, other, exempt, weak]
        scores = {"weak": (12, [], False), "strong": (45, [], True),
                  "irrelevant": (45, [], False), "exempt": (5, [], False)}
        ledger = article_candidate_ledger.CandidateLedger(NOW)
        ledger.add(inputs, "crawl-accepted")
        with patch.object(tracking_quality, "score_tracking_article", side_effect=lambda a, s: scores[a["id"]]):
            expected, expected_report = tracking_quality.apply_tracking_quality(inputs, {}, cluster=False)
            token = article_candidate_ledger.ACTIVE.set(ledger)
            try:
                actual, report = tracking_quality.apply_tracking_quality(inputs, {}, cluster=False)
            finally:
                article_candidate_ledger.ACTIVE.reset(token)
        self.assertEqual(actual, expected)
        self.assertEqual(report, expected_report)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "quality.json"
            with patch.dict("os.environ", {"VCIQ_CANDIDATE_LEDGER": str(target)}):
                ledger.finish(actual, "test")
            payload = json.loads(target.read_text())
        self.assertEqual(payload["trackingQualityDecisionCounts"], {"rejected": 3, "accepted": 1, "policy-exempt": 1})
        self.assertEqual(payload["trackingQualityRejectionReasonCounts"], {"irrelevant-to-track": 3, "below-minimum-score": 2})
        evaluation = payload["candidates"][0]["trackingQualityEvaluations"][0]
        self.assertEqual(evaluation["occurrences"], 2)
        self.assertEqual(evaluation["score"], 12)
        self.assertEqual(evaluation["minimumScore"], 31)
        self.assertEqual(evaluation["reasonCodes"], ["irrelevant-to-track", "below-minimum-score"])
        self.assertEqual(payload["candidates"][4]["trackingQualityEvaluations"], [evaluation])

    def test_private_ledger_atomic_owner_only_write_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "private" / "ledger.json"
            article_candidate_ledger.write_private_ledger(target, {"version": 1})
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode), 0o700)
            with patch.object(article_candidate_ledger.os, "replace", side_effect=OSError("simulated write failure")):
                with self.assertRaises(OSError):
                    article_candidate_ledger.write_private_ledger(target, {"version": 2})
            self.assertEqual(json.loads(target.read_text()), {"version": 1})
            self.assertEqual(list(target.parent.iterdir()), [target])
            target.chmod(0o644)
            article_candidate_ledger.write_private_ledger(target, {"version": 3})
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            self.assertEqual(json.loads(target.read_text()), {"version": 3})

    def test_private_ledger_rejects_checkout_and_symlink(self):
        target = article_candidate_ledger.REPOSITORY_ROOT / "diagnostics" / "article-retention-never-write.json"
        with self.assertRaisesRegex(ValueError, "outside the repository"):
            article_candidate_ledger.private_ledger_path(target)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            linked = root / "link.json"
            actual = root / "actual.json"
            actual.write_text("original")
            linked.symlink_to(actual)
            with self.assertRaisesRegex(ValueError, "symbolic link"):
                article_candidate_ledger.write_private_ledger(linked, {"changed": True})
            self.assertEqual(actual.read_text(), "original")
            checkout_link = root / "checkout"
            checkout_link.symlink_to(article_candidate_ledger.REPOSITORY_ROOT, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "outside the repository"):
                article_candidate_ledger.private_ledger_path(checkout_link / "public" / "ledger.json")

    def test_raw_and_adapter_identity_coverage_is_not_occurrence_count(self):
        matched, unmatched = row("matched"), row("unmatched")
        ledger = article_candidate_ledger.CandidateLedger(NOW)
        ledger.add([matched, matched, unmatched], "crawl-accepted")
        for ordinal in (1, 2):
            ledger.raw("feed-a", ordinal, matched["title"], matched["source"]["url"],
                       "parser-accepted", matched)
        ledger.adapter("professional-media-final-selection", "feed-a", 1, matched,
                       "selected", matched)
        ledger.adapter("professional-media-final-selection", "feed-a", 2, matched,
                       "duplicate-url", matched)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "coverage.json"
            with patch.dict("os.environ", {"VCIQ_CANDIDATE_LEDGER": str(target)}):
                ledger.finish([matched, unmatched], "test")
            payload = json.loads(target.read_text())
        self.assertEqual(payload["rawParserIdentityCoverage"], {
            "uniqueCrawlAcceptedIdentities": 2, "matchedRawParserIdentities": 1,
            "unmatchedRawParserIdentities": 1,
        })
        self.assertEqual(payload["adapterDecisionCounts"], {
            "professional-media-final-selection": {"selected": 1, "duplicate-url": 1},
        })
        self.assertEqual(payload["adapterDecisions"][1]["representativeCrawlerOutcomes"], ["shared-identity-retained"])
        self.assertNotIn("https://example.com", json.dumps(payload["adapterDecisions"]))

    def test_final_snapshot_reconciliation_distinguishes_downstream_removal(self):
        old, new = row("old"), row("new")
        retained, ledger = self.process([old], [new], [status()])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.json"
            with patch.dict("os.environ", {"VCIQ_CANDIDATE_LEDGER": str(path)}):
                ledger.finish(retained, "test")
            payload = json.loads(path.read_text())
        new["sector"] = "半导体"
        result = article_candidate_ledger.reconcile_snapshot(
            payload, {"articleCount": 1, "articles": [new]}, stage="shadow-final")
        self.assertEqual(result["snapshotReconciliation"]["matchedArticleCount"], 1)
        self.assertEqual(result["candidates"][0]["snapshotOutcome"],
                         "removed-downstream-or-identity-changed")
        self.assertEqual(result["candidates"][0]["finalStatus"], "retained")
        self.assertEqual(result["candidates"][1]["snapshotClassification"]["sector"], "半导体")

    def test_adaptive_limit_applies_after_publication_gate(self):
        old, valid, invalid = row("old"), row("valid", day="2026-12-02"), row("invalid", day="2026-12-02")
        adaptive = {**status(accepted=2), "adapter": "adaptive-public-v1", "historyLimit": 2}
        with patch.object(crawler, "repair_media_company_attribution",
                          side_effect=lambda rows: [item for item in rows if item["id"] != "invalid"]):
            retained, ledger = self.process([old], [valid, invalid], [adaptive])
        self.assertEqual([item["id"] for item in retained], ["valid", "old"])
        self.assertEqual(adaptive["retainedCount"], 2)
        self.assertEqual(adaptive["retainedPreviousCount"], 1)
        stages = [stage["stage"] for stage in ledger.stages]
        self.assertLess(stages.index("classification-and-publication"),
                        stages.index("adaptive-source-retention"))


if __name__ == "__main__":
    unittest.main()
