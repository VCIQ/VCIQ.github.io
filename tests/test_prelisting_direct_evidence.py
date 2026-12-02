import unittest
import json

from tools import audit_prelisting_direct_evidence as pilot


class DirectEvidencePilotTests(unittest.TestCase):
    def test_qiming_explicit_date_and_event_in_title(self):
        spec = pilot.EVIDENCE[0]
        body = '<h2>凌川科技完成10亿元B轮融资，启明创投联合领投</h2><div class="news-source"><span class="date-display-single">04/11/2026</span> | 来源</div><div class="news-main">Body</div>'
        result = pilot.extract_evidence(spec, body)
        self.assertEqual(result["status"], "source-evidence-observed")
        self.assertEqual(result["sourceDate"], "2026-11-04")
        self.assertEqual(result["dateKind"], "publisher-publication-date")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("联合领投", "讨论"))["status"], "entity-or-event-marker-missing")

    def test_nju_requires_explicit_date_and_headline(self):
        spec = pilot.EVIDENCE[1]
        body = '<h1>南京大学联合仁烁光能实现钙钛矿组件效率22%</h1><span class="arti_update">发布时间：2026-08-12</span>'
        self.assertEqual(pilot.extract_evidence(spec, body)["sourceDate"], "2026-08-12")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("arti_update", "sidebar"))["status"], "date-unverified")
        self.assertEqual(pilot.extract_evidence(spec, body + '<span class="arti_update">发布时间：2026-08-13</span>')["status"], "date-unverified")

    def test_repository_update_not_article_date(self):
        spec = pilot.EVIDENCE[2]
        body = "- **2026.11.26 Update of Ascend Attention Kernels**: Ascend 950 prefill 98.5%."
        result = pilot.extract_evidence(spec, body)
        self.assertEqual(result["status"], "source-evidence-observed")
        self.assertEqual(result["dateKind"], "repository-update-date")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("98.5%", "90%") + "\nOther update 98.5%")["status"], "entity-or-event-marker-missing")

    def test_transport_failure_not_counted(self):
        def fail(_):
            raise TimeoutError()
        row = pilot.observe(pilot.EVIDENCE[0], fail)
        self.assertEqual(row["status"], "fetch-error")
        self.assertNotIn("sourceDate", row)

    def test_inventory_uses_exact_names_not_keyword_matches(self):
        config = pilot.tracking.load_tracking()
        report = pilot.inventory(config, {"companies": [
            {"name": "DeepSeek", "aliases": [], "newsUrls": ["https://example.com/news"]},
            {"name": "DeepSeek unrelated", "aliases": [], "newsUrls": ["https://example.com/news"]},
            {"name": "仁烁光能", "aliases": [], "newsUrls": []},
        ]})
        self.assertEqual(report["watchlistCompanies"], 42)
        self.assertEqual(report["selectedDirectEvidenceCompanies"], 6)
        self.assertEqual(report["registryExactMatchNames"], ["DeepSeek"])

    def test_unexpected_redirect_cannot_be_treated_as_same_document(self):
        handler = pilot.SameDocumentRedirect(pilot.EVIDENCE[0]["url"])
        for destination in ("https://other.example/en/node/7704",
                            "https://www.qimingvc.com/en/node/7705",
                            "http://www.qimingvc.com/en/node/7704"):
            with self.assertRaises(ValueError):
                handler.redirect_request(None, None, 302, "", {}, destination)

    def test_transaction_adviser_requires_article_data_and_visible_title(self):
        spec = pilot.EVIDENCE[3]
        title = "德和衡助力北辰航天完成数千万元天使++轮融资"
        data = json.dumps({"props": {"article": {"articleTitle": title,
                         "sendTime": "2026-11-21 11:11:43", "articleBody": "<p>北辰航天</p>"}}})
        body = '<div class="print-sub-title">' + title + '</div><div class="print-body">北辰航天</div><script id="__NEXT_DATA__" type="application/json">' + data + '</script>'
        self.assertEqual(pilot.extract_evidence(spec, body)["sourceDate"], "2026-11-21")
        self.assertNotEqual(pilot.extract_evidence(spec, body.replace("print-sub-title", "sidebar"))["status"], "source-evidence-observed")

    def test_investor_visit_keeps_cumulative_context_and_checks_body(self):
        spec = pilot.EVIDENCE[4]
        body = '<h1 class="newsDetTit">华控基金高层深度调研诺瓦聚变</h1><div class="newsDeTime"><span>发布时间：2026-11-04</span><span>分享：</span></div><div class="newsDeBot"><p>累计融资24亿元，此后多轮投资</p></div>'
        result = pilot.observe(spec, lambda _: body)
        self.assertEqual(result["status"], "source-evidence-observed")
        self.assertEqual(result["scope"], "historical-portfolio-context-not-new-round")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("newsDeBot", "footer"))["status"], "detail-body-unverified")

    def test_investor_report_checks_explicit_date_and_never_relabels_scope(self):
        spec = pilot.EVIDENCE[5]
        body = '<div class="t1 f_32 fbd">芯联动力完成近20亿元C轮融资</div><div class="tim">2026-11-04</div><div class="edit">芯联动力科技（绍兴）有限公司完成近20亿元C轮融资</div><div class="t1">周一至周五 9:30 - 18:30</div>'
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["scope"], "reported-round-not-new-investor-participation")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("2026-11-04", "2026-11-05"))["status"], "date-changed-needs-review")
