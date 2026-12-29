import unittest
import json
import ssl
import subprocess
from urllib.error import URLError
from unittest.mock import Mock, patch

from tools import audit_prelisting_direct_evidence as pilot


class DirectEvidencePilotTests(unittest.TestCase):
    def test_explicit_selection_is_bounded_and_unknown_fails(self):
        selected = pilot.select_evidence(["蓝点触控", "蓝点触控", "墨芯人工智能"])
        self.assertEqual([row["company"] for row in selected], ["蓝点触控", "墨芯人工智能", "墨芯人工智能"])
        self.assertEqual(len(pilot.select_evidence([])), 53)
        andes = [row for row in pilot.select_evidence(["后摩智能"]) if row["parser"] == "andes-houmo"]
        self.assertEqual(len(andes), 1)
        self.assertEqual(andes[0]["url"], pilot.ANDES_HOUMO_URL)
        self.assertEqual(andes[0]["expectedDate"], "2026-11-18")
        force = pilot.select_evidence(["原力无限"])
        self.assertEqual(len(force), 1)
        self.assertEqual(force[0]["expectedDate"], "2026-11-19")
        self.assertEqual(force[0]["url"], "https://news.pedaily.cn/202611/572086.shtml")
        self.assertEqual([row["expectedDate"] for row in pilot.select_evidence(["普莱信智能"])],
                         ["2024-05-29", "2026-12-14"])
        self.assertEqual(len(pilot.select_evidence(["亿铸科技", "九天睿芯", "零一万物"])), 6)
        self.assertEqual(len(pilot.select_evidence(["凌川科技", "趋境科技"])), 5)
        with self.assertRaises(ValueError):
            pilot.select_evidence(["not-reviewed"])
    def test_bda_republication_requires_visible_date_source_and_scoped_body(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "bda-reprint")
        title = "凌川科技完成10亿元B轮融资"
        body = (f'<meta name="ArticleTitle" content="{title}">'
                '<meta name="PubDate" content="2026-11-09 14:30">'
                '<meta name="ContentSource" content="亦城时报">'
                f'<h2>{title}</h2>'
                '<div class="article-info">来源：亦城时报 时间：2026年11月09日 14:30 分享</div>'
                '<div id="div_zhengwen">凌川科技宣布完成10亿元B轮融资。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["sourceDate"], "2026-11-09")
        self.assertEqual(row["evidenceClass"], "republication-context")
        self.assertEqual(row["scope"], "same-reported-b-round-not-independent-financing-event")
        self.assertEqual(row["priorUrl"], "https://www.qimingvc.com/en/node/7704")
        for changed in (
            body.replace("div_zhengwen", "sidebar"),
            body.replace("2026年11月09日", "2026年11月10日"),
            body.replace('content="亦城时报"', 'content="其他媒体"'),
            body + '<meta name="PubDate" content="2026-11-10 14:30">',
            body.replace("凌川科技宣布完成10亿元B轮融资。", "<script>凌川科技10亿元B轮融资</script>"),
        ):
            self.assertNotEqual(pilot.extract_evidence(spec, changed)["status"], "source-evidence-observed")

    def test_ncsti_republication_checks_three_dates_and_original_attribution(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "ncsti-reprint")
        title = "13亿！趋境科技B轮融资落地，中关村科学城共同领投"
        body = (f'<meta name="ArticleTitle" content="{title}">'
                '<meta name="PubDate" content="2026-10-28 10:44:28">'
                '<meta name="PublishDate" content="2026-10-28">'
                '<meta name="ContentSource" content="中关村科学城官微">'
                f'<h1>{title}</h1>'
                '<div class="NewsArticlePubDay">2026-10-28</div>'
                '<div class="dydetail1 mobileNone">发布时间：2026-10-28 信息来源：中关村科学城官微 字体：大</div>'
                '<div class="trs_editor_view">趋境科技B轮融资超13亿元。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["sourceDate"], "2026-10-28")
        self.assertEqual(row["evidenceClass"], "republication-context")
        self.assertEqual(len(row["scopedBodySha256"]), 64)
        for changed in (
            body.replace('name="PublishDate" content="2026-10-28"', 'name="PublishDate" content="2026-10-29"'),
            body.replace('NewsArticlePubDay">2026-10-28', 'NewsArticlePubDay">2026-10-29'),
            body.replace("信息来源：中关村科学城官微", "信息来源：其他媒体"),
            body.replace("trs_editor_view", "sidebar"),
            body.replace("趋境科技B轮融资超13亿元。", "行业融资资讯。"),
            body + '<h1>另一篇文章</h1>',
        ):
            self.assertNotEqual(pilot.extract_evidence(spec, changed)["status"], "source-evidence-observed")

    def test_qiming_explicit_date_and_event_in_title(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "qiming")
        body = '<h2>凌川科技完成10亿元B轮融资，启明创投联合领投</h2><div class="news-source"><span class="date-display-single">04/11/2026</span> | 来源</div><div class="news-main">Body</div>'
        result = pilot.extract_evidence(spec, body)
        self.assertEqual(result["status"], "source-evidence-observed")
        self.assertEqual(result["sourceDate"], "2026-11-04")
        self.assertEqual(result["dateKind"], "publisher-publication-date")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("联合领投", "讨论"))["status"], "entity-or-event-marker-missing")

    def test_nju_requires_explicit_date_and_headline(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "nju")
        body = '<h1>南京大学联合仁烁光能实现钙钛矿组件效率22%</h1><span class="arti_update">发布时间：2026-08-12</span>'
        self.assertEqual(pilot.extract_evidence(spec, body)["sourceDate"], "2026-08-12")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("arti_update", "sidebar"))["status"], "date-unverified")
        self.assertEqual(pilot.extract_evidence(spec, body + '<span class="arti_update">发布时间：2026-08-13</span>')["status"], "date-unverified")

    def test_repository_update_not_article_date(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "readme")
        body = "- **2026.11.26 Update of Ascend Attention Kernels**: Ascend 950 prefill 98.5%."
        result = pilot.extract_evidence(spec, body)
        self.assertEqual(result["status"], "source-evidence-observed")
        self.assertEqual(result["dateKind"], "repository-update-date")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("98.5%", "90%") + "\nOther update 98.5%")["status"], "entity-or-event-marker-missing")

    def test_transport_failure_not_counted(self):
        def fail(_):
            raise TimeoutError()
        row = pilot.observe(next(row for row in pilot.EVIDENCE if row["parser"] == "qiming"), fail)
        self.assertEqual(row["status"], "fetch-error")
        self.assertNotIn("sourceDate", row)

    def test_certificate_only_system_tls_fallback_is_scoped_and_verified(self):
        url = next(row for row in pilot.EVIDENCE if row["parser"] == "deheheng")["url"]
        opener = Mock()
        opener.open.side_effect = URLError(ssl.SSLCertVerificationError("untrusted python CA"))
        completed = subprocess.CompletedProcess(
            [], 0, stdout=b"<html>reviewed</html>\n200\ttext/html; charset=utf-8", stderr=b"")
        with patch.object(pilot, "build_opener", return_value=opener), \
             patch.object(pilot.subprocess, "run", return_value=completed) as curl:
            self.assertEqual(pilot.fetch_document(url), "<html>reviewed</html>")
            argv = curl.call_args.args[0]
            self.assertEqual(argv[-1], url)
            self.assertIn("--proto", argv)
            self.assertIn("=https", argv)
            self.assertIn("--max-filesize", argv)
            self.assertNotIn("--location", argv)
            self.assertNotIn("--insecure", argv)
            self.assertNotIn("-k", argv)

    def test_other_transport_failure_never_uses_fallback(self):
        url = next(row for row in pilot.EVIDENCE if row["parser"] == "deheheng")["url"]
        opener = Mock()
        opener.open.side_effect = URLError("HTTP 403")
        with patch.object(pilot, "build_opener", return_value=opener), \
             patch.object(pilot.subprocess, "run") as curl:
            with self.assertRaises(URLError):
                pilot.fetch_document(url)
            curl.assert_not_called()

    def test_bad_system_tls_response_and_unknown_url_are_rejected(self):
        url = next(row for row in pilot.EVIDENCE if row["parser"] == "deheheng")["url"]
        with self.assertRaises(ValueError):
            pilot.fetch_document_with_system_tls("https://example.com/nonreviewed")
        completed = subprocess.CompletedProcess(
            [], 0, stdout=b"redirect\n302\ttext/html", stderr=b"")
        with patch.object(pilot.subprocess, "run", return_value=completed):
            with self.assertRaises(ConnectionError):
                pilot.fetch_document_with_system_tls(url)

    def test_only_reviewed_cls_html_can_recover_missing_content_type(self):
        cls_url = next(spec["url"] for spec in pilot.EVIDENCE if spec["parser"] == "cls")
        other_url = next(row for row in pilot.EVIDENCE if row["parser"] == "deheheng")["url"]
        real_html = b"<!DOCTYPE html><html lang='zh'><head></head><body>Reviewed</body></html>"
        completed = subprocess.CompletedProcess([], 0, stdout=real_html + b"\n200\t", stderr=b"")
        with patch.object(pilot.subprocess, "run", return_value=completed):
            self.assertIn("Reviewed", pilot.fetch_document_with_system_tls(cls_url))
            with self.assertRaises(ConnectionError):
                pilot.fetch_document_with_system_tls(other_url)
        ambiguous = subprocess.CompletedProcess([], 0, stdout=b"<html>short</html>\n200\t", stderr=b"")
        with patch.object(pilot.subprocess, "run", return_value=ambiguous):
            with self.assertRaises(ConnectionError):
                pilot.fetch_document_with_system_tls(cls_url)

    def test_inventory_uses_exact_names_not_keyword_matches(self):
        config = pilot.tracking.load_tracking()
        report = pilot.inventory(config, {"companies": [
            {"name": "DeepSeek", "aliases": [], "newsUrls": ["https://example.com/news"]},
            {"name": "DeepSeek unrelated", "aliases": [], "newsUrls": ["https://example.com/news"]},
            {"name": "仁烁光能", "aliases": [], "newsUrls": []},
        ]})
        self.assertEqual(report["watchlistCompanies"], 42)
        self.assertEqual(report["selectedDirectEvidenceCompanies"], 33)
        self.assertEqual(report["registryExactMatchNames"], ["DeepSeek"])

    def test_unexpected_redirect_cannot_be_treated_as_same_document(self):
        handler = pilot.SameDocumentRedirect(next(row for row in pilot.EVIDENCE if row["parser"] == "qiming")["url"])
        for destination in ("https://other.example/en/node/7704",
                            "https://www.qimingvc.com/en/node/7705",
                            "http://www.qimingvc.com/en/node/7704"):
            with self.assertRaises(ValueError):
                handler.redirect_request(None, None, 302, "", {}, destination)

    def test_transaction_adviser_requires_article_data_and_visible_title(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "deheheng")
        title = "德和衡助力北辰航天完成数千万元天使++轮融资"
        data = json.dumps({"props": {"article": {"articleTitle": title,
                         "sendTime": "2026-11-21 11:11:43", "articleBody": "<p>北辰航天</p>"}}})
        body = '<div class="print-sub-title">' + title + '</div><div class="print-body">北辰航天</div><script id="__NEXT_DATA__" type="application/json">' + data + '</script>'
        self.assertEqual(pilot.extract_evidence(spec, body)["sourceDate"], "2026-11-21")
        self.assertNotEqual(pilot.extract_evidence(spec, body.replace("print-sub-title", "sidebar"))["status"], "source-evidence-observed")

    def test_investor_visit_keeps_cumulative_context_and_checks_body(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "huacontrol")
        body = '<h1 class="newsDetTit">华控基金高层深度调研诺瓦聚变</h1><div class="newsDeTime"><span>发布时间：2026-11-04</span><span>分享：</span></div><div class="newsDeBot"><p>累计融资24亿元，此后多轮投资</p></div>'
        result = pilot.observe(spec, lambda _: body)
        self.assertEqual(result["status"], "source-evidence-observed")
        self.assertEqual(result["scope"], "historical-portfolio-context-not-new-round")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("newsDeBot", "footer"))["status"], "detail-body-unverified")

    def test_investor_report_checks_explicit_date_and_never_relabels_scope(self):
        spec = next(row for row in pilot.EVIDENCE if row["parser"] == "zjfh")
        body = '<div class="t1 f_32 fbd">芯联动力完成近20亿元C轮融资</div><div class="tim">2026-11-04</div><div class="edit">芯联动力科技（绍兴）有限公司完成近20亿元C轮融资</div><div class="t1">周一至周五 9:30 - 18:30</div>'
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["scope"], "reported-round-not-new-investor-participation")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("2026-11-04", "2026-11-05"))["status"], "date-changed-needs-review")

    def test_pedaily_uses_body_not_ai_summary_or_modified_date(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "墨芯人工智能")
        body = ('<meta property="article:published_time" content="2026-11-03T09:08:00+08:00">'
                '<meta property="article:modified_time" content="2026-11-29T10:00:00+08:00">'
                '<h1 id="newstitle">墨芯人工智能完成近10亿C+轮融资</h1>'
                '<div id="news-content">墨芯完成近10亿元人民币 <strong>C+轮融资</strong>，两轮累计融资近20亿元。</div>'
                '<div class="newsai">2023年C轮融资。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["sourceDate"], "2026-11-03")
        self.assertEqual(row["scope"], "reported-cplus-not-earlier-c-round-or-cumulative")
        self.assertEqual(len(row["scopedBodySha256"]), 64)
        self.assertEqual(pilot.extract_evidence(spec, body.replace('id="news-content"', 'id="newsai"'))["status"], "detail-body-unverified")
        self.assertEqual(pilot.extract_evidence(spec, body.replace('article:published_time', 'date-unrelated'))["status"], "date-unverified")

    def test_pedaily_does_not_use_summary_to_rescue_missing_body_marker(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "零一万物")
        body = ('<meta property="article:published_time" content="2026-10-30T10:26:00+08:00">'
                '<h1 id="newstitle">零一万物获国资支持</h1>'
                '<div id="news-content">零一万物与杭州市、临平区达成合作。</div>'
                '<div class="newsai">向零一万物投资数亿元</div>')
        self.assertEqual(pilot.extract_evidence(spec, body)["status"], "detail-body-unverified")

    def test_pku_requires_matching_visible_and_metadata_date(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "寒序科技")
        title = "寒序科技获千万级融资"
        body = (f'<meta name="ArticleTitle" content="{title}">'
                '<meta name="PubDate" content="2026-03-17 15:00:00">'
                f'<h3 id="shareTitle">{title}</h3><span class="date">| 日期：2026-03-17</span>'
                '<div id="articleDiv">寒序科技千万级融资，由彼岸时代、源合资本投资。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["scope"], "historical-retelling-possible-event-date-unresolved")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("2026-03-17 15", "2026-03-18 15"))["status"],
                         "date-metadata-conflict-needs-review")

    def test_hanxu_november_report_keeps_current_round_and_publication_date_separate(self):
        rows = pilot.select_evidence(["寒序科技"])
        self.assertEqual(len(rows), 2)
        spec = next(row for row in rows if row["expectedDate"] == "2026-11-13")
        title = "寒序科技完成数亿元融资"
        body = (f'<meta name="ArticleTitle" content="{title}">'
                '<meta name="PubDate" content="2026-11-13 11:02:00">'
                f'<h3 id="shareTitle">{title}</h3><span class="date">| 日期：2026-11-13</span>'
                '<div id="articleDiv">近日，寒序科技完成数亿元融资，用于样片验证和量产准备。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["sourceDate"], "2026-11-13")
        self.assertEqual(row["dateKind"], "publisher-publication-date")
        self.assertEqual(row["scope"], "reported-current-round-exact-closing-date-and-investors-unresolved")
        self.assertEqual(row["evidenceClass"], "university-participant-report")
        self.assertNotIn("eventDate", row)
        self.assertEqual(pilot.extract_evidence(spec, body.replace("2026-11-13 11", "2026-11-14 11"))["status"],
                         "date-metadata-conflict-needs-review")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("数亿元融资，用于", "千万级融资，用于"))["status"],
                         "detail-body-unverified")

    def test_donews_scoped_timestamp_and_body(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "亿铸科技")
        body = ('<div class="general-content-title">芯片公司亿铸科技宣布完成超10亿元融资</div>'
                '<div class="general-info-left">杨亮 2026-10-23 21:35:42</div>'
                '<div class="general-article">亿铸科技宣布完成超10亿元融资。</div>')
        self.assertEqual(pilot.extract_evidence(spec, body)["sourceDate"], "2026-10-23")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("general-info-left", "footer"))["status"], "date-unverified")

    def test_chinaventure_uses_body_round_not_only_title(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "聚时科技")
        body = ('<h1>聚时科技完成数亿元人民币股权融资</h1>'
                '<div class="article_resource">2026-11-05 14:02:46 分钟 2 阅读需 351 字数</div>'
                '<div class="article_container">聚时科技完成数亿元C轮融资，财通资本、益华资本、日联科技、吉力创投。</div>')
        self.assertEqual(pilot.extract_evidence(spec, body)["status"], "source-evidence-observed")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("C轮", "B轮"))["status"], "detail-body-unverified")

    def test_36kr_disagreement_is_held_not_counted_as_pass(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "瑞启深空")
        body = ('<meta property="article:published_time" content="2026-12-02T20:44:12+08:00">'
                '<h1 class="article-title">瑞启深空获超亿元天使+轮融资</h1>'
                '<span class="item-time">· 2026年10月23日 18:24</span>'
                '<div class="articleDetailContent">瑞启深空完成超亿元天使+轮融资，东吴创新领投。</div>')
        row = pilot.extract_evidence(spec, body)
        self.assertEqual(row["status"], "date-metadata-conflict-needs-review")
        self.assertEqual(row["displayedPublicationDate"], "2026-10-23")
        self.assertEqual(row["metadataPublicationDate"], "2026-12-02")
        self.assertNotIn("sourceDate", row)

    def test_final_cohort_republication_and_historical_scope(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "普莱信智能")
        body = ('<meta property="article:published_time" content="2024-05-29T19:33:10+08:00">'
                '<meta property="article:modified_time" content="2026-12-02T12:49:58Z">'
                '<h1 class="article-title">普莱信智能公布D轮融资，投资方为复朴投资</h1>'
                '<div id="article-content">普莱信智能D轮融资，根据天眼查APP整理，融资额未披露。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["sourceDate"], "2024-05-29")
        self.assertEqual(row["evidenceClass"], "database-derived-context")
        self.assertEqual(row["scope"], "historical-outside-window-database-derived")

    def test_sina_conflicting_publication_fields_are_not_accepted(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "知行机器人")
        body = ('<meta property="article:published_time" content="2026-11-24 18:35:55">'
                '<meta property="og:published_time" content="2026-11-25 18:35:55">'
                '<h1 class="art_tit_h1">知行机器人获800万元投资，1.1976%股权</h1>'
                '<section class="art_content">知行机器人800万元，取得1.1976%股权。</section>')
        self.assertEqual(pilot.extract_evidence(spec, body)["status"], "date-unverified")
        row = pilot.observe(spec, lambda _: body.replace("2026-11-25", "2026-11-24"))
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["scope"], "single-investor-contribution-not-round-total")

    def test_moxin_cls_confirms_cplus_not_c_round_or_cumulative(self):
        rows = pilot.select_evidence(["墨芯人工智能"])
        self.assertEqual({row["parser"] for row in rows}, {"pedaily", "cls"})
        self.assertEqual(len(rows), 2)
        spec = next(row for row in rows if row["parser"] == "cls")
        body = ('<div class="article-title">AI推理芯片再获大额融资 墨芯C+轮融了近10亿元</div>'
                '<div class="m-r-10">原创</div><div class="m-r-10">2026-11-03 23:59 星期二</div>'
                '<div class="detail-content">墨芯人工智能科技（深圳）有限公司宣布完成近10亿元人民币C+轮融资，'
                '投资方包括仁爱资本、海棠基金。两轮累计融资近20亿元。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["sourceDate"], "2026-11-03")
        self.assertEqual(row["dateKind"], "publisher-publication-date")
        self.assertEqual(row["scope"], "reported-cplus-not-earlier-c-round-or-cumulative")
        self.assertEqual(row["evidenceClass"], "original-media-report")
        self.assertNotIn("eventDate", row)
        self.assertEqual(pilot.extract_evidence(spec, body.replace("近10亿元人民币C+轮融资", "近20亿元人民币C+轮融资"))["status"],
                         "detail-body-unverified")
        self.assertEqual(pilot.extract_evidence(spec, body.replace("近10亿元人民币C+轮融资", "近10亿元人民币C轮融资"))["status"],
                         "detail-body-unverified")
        self.assertEqual(pilot.extract_evidence(spec, body + '<div class="m-r-10">2026-11-04 10:00 星期三</div>')["status"],
                         "date-unverified")

    def test_cls_requires_unique_explicit_publication_day(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "沐创集成电路")
        body = ('<div class="article-title">沐创集成电路完成数亿元B轮融资</div>'
                '<div class="m-r-10">原创</div><div class="m-r-10">2026-08-26 23:17 星期三</div>'
                '<div class="detail-content">沐创集成电路完成数亿元B轮融资，联想创投、清控银杏投资。</div>')
        self.assertEqual(pilot.extract_evidence(spec, body)["sourceDate"], "2026-08-26")
        self.assertEqual(pilot.extract_evidence(spec, body + '<div class="m-r-10">2026-08-27 10:00 星期四</div>')["status"], "date-unverified")

    def test_issuer_technical_context_is_not_financing(self):
        spec = next(row for row in pilot.EVIDENCE if row["company"] == "诺顶智能")
        body = ('<div class="newsTit">SOC分选设备在封测自动化升级中的技术定位</div>'
                '<div class="newsDate">2026-11-20</div>'
                '<div class="newsTextBox">半导体封装与测试环节的SOC分选设备。</div>')
        row = pilot.observe(spec, lambda _: body)
        self.assertEqual(row["status"], "source-evidence-observed")
        self.assertEqual(row["scope"], "technical-background-not-financing")
        self.assertEqual(row["priorUrl"], "https://www.top-leading.com/news.html")
