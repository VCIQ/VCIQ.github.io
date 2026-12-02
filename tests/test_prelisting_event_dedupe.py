import json
import unittest
from pathlib import Path

from tools.prelisting_event_dedupe import (
    cluster_candidates,
    extract_amount,
    extract_round,
)


class PrelistingEventDedupeTests(unittest.TestCase):
    def test_source_retains_investor_extraction_provenance(self):
        rows = [
            {"company": "杉数科技", "title": "杉数科技完成D轮融资，红杉中国领投", "publishedAt": "2026-11-22", "subjectRole": "funding_subject", "publisherUrl": "https://news.example/a"},
        ]
        source = cluster_candidates(rows)[0]["sources"][0]
        self.assertEqual(source["investorsExtracted"], ["红杉中国"])
        self.assertEqual(source["investorExtractionMethod"], "title_explicit_pattern")
        self.assertEqual(source["investorExtractionSelectionPolicy"], "not_applicable")
        self.assertEqual(source["investorEvidenceStatus"], "DISCOVERED")

    def test_body_investor_source_records_largest_clause_selection_policy(self):
        rows = [
            {
                "company": "蓝点触控",
                "title": "蓝点触控完成D3轮融资",
                "subjectRole": "funding_subject",
                "publisherUrl": "https://news.example/bluepoint",
                "investorMentions": [
                    {"name": "洪泰基金", "role": "investor_label", "evidenceText": "本轮投资方包括洪泰基金"}
                ],
            }
        ]
        source = cluster_candidates(rows)[0]["sources"][0]
        self.assertEqual(source["investorExtractionMethod"], "body_explicit_role_clause")
        self.assertEqual(source["investorExtractionSelectionPolicy"], "largest_explicit_clause_per_role_ties_keep_first")

    def test_investor_role_extraction_rejects_generic_and_unrelated_phrases(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        text = "九大券商集体参投DeepSeek。还可能通过另类投资子公司参与IPO。红杉中国领投，深创投跟投。"
        mentions = extract_investor_mentions(text)
        pairs = {(item["name"], item["role"]) for item in mentions}
        self.assertIn(("红杉中国", "lead"), pairs)
        self.assertIn(("深创投", "follow"), pairs)
        self.assertNotIn(("九大券商集体", "participant"), pairs)
        self.assertNotIn(("还可能通过另类投资子公司参与IPO", "follow"), pairs)
        self.assertTrue(all(item.get("evidenceText") for item in mentions))

    def test_extract_explicit_investor_list_without_splitting_legal_name(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        text = "本轮融资由亦庄国投屹唐盛和基金、启明创投、朝晖资本联合领投。"
        mentions = extract_investor_mentions(text)
        pairs = {(item["name"], item["role"]) for item in mentions}
        self.assertIn(("亦庄国投屹唐盛和基金", "co_lead"), pairs)
        self.assertIn(("启明创投", "co_lead"), pairs)
        self.assertIn(("朝晖资本", "co_lead"), pairs)
        self.assertNotIn(("基金", "co_lead"), pairs)

    def test_source_backed_annotation_candidate_extracts_investor_list(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_investor_annotation_candidates.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        record = fixture["records"][0]
        self.assertEqual(record["annotationStatus"], "pending_human_confirmation")
        self.assertIsNone(record["eventDate"])
        self.assertEqual(record["candidatePublishedAt"], "2026-11-17")
        self.assertEqual(record["bodyDisplayedPublicationTime"], "2026-11-18 22:58")
        self.assertTrue(record["publicationDateConflict"])
        mentions = extract_investor_mentions(record["evidenceText"])
        self.assertEqual(
            {item["name"] for item in mentions},
            set(record["investors"]),
        )
        self.assertTrue(all(item["role"] == "investor_label" for item in mentions))

    def test_source_backed_lingchuan_joint_lead_candidate(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_investor_annotation_candidates.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        record = next(item for item in fixture["records"] if item["company"] == "凌川科技")
        mentions = extract_investor_mentions(record["evidenceText"])
        actual = {item["name"]: item["role"] for item in mentions}
        self.assertEqual(actual, record["investorRoles"])
        self.assertEqual(record["annotationStatus"], "pending_human_confirmation")
        self.assertIsNone(record["eventDate"])

    def test_extract_investor_list_including_plain_investor_field(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        text = "本轮投资方包括洪泰基金、弘毅投资、中关村科学城、浙创投。"
        mentions = extract_investor_mentions(text)
        names = {item["name"] for item in mentions}
        self.assertEqual(names, {"洪泰基金", "弘毅投资", "中关村科学城", "浙创投"})

    def test_extract_investor_roles_from_body(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = extract_investor_mentions("红杉中国领投，深创投跟投，腾讯投资参与投资。")
        roles = {(item["name"], item["role"]) for item in mentions}
        self.assertIn(("红杉中国", "lead"), roles)
        self.assertIn(("深创投", "follow"), roles)
        self.assertIn(("腾讯投资", "participant"), roles)

    def test_real_lingchuan_article_lead_investor_snippet(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        text = "本轮由亦庄国投屹唐盛和基金、启明创投、朝晖资本联合领投，国泰海通开元、华控投资等机构参与。"
        mentions = extract_investor_mentions(text)
        lead_names = {item["name"] for item in mentions if item["role"] == "co_lead"}
        self.assertEqual(lead_names, {"亦庄国投屹唐盛和基金", "启明创投", "朝晖资本"})

    def test_real_bluepoint_article_investor_list_snippet(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        text = "本轮投资方包括洪泰基金、弘毅投资、中关村科学城、浙创投、厦门海投集团、厦门海沧产投、奥普特、新未来、秦创投、陕西国晟、江门金控、山证投资、曦晨资本、君安控股。"
        mentions = extract_investor_mentions(text)
        names = {item["name"] for item in mentions}
        self.assertEqual(len(names), 14)
        self.assertIn("厦门海沧产投", names)
        self.assertIn("中关村科学城", names)

    def test_lead_extraction_discards_navigation_and_title_prefix(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = extract_investor_mentions(
            "首页 资讯 EN 团队 凌川科技完成10亿元B轮融资，启明创投联合领投。"
        )
        self.assertEqual(
            {(item["name"], item["role"]) for item in mentions},
            {("启明创投", "co_lead")},
        )

    def test_lead_extraction_strips由_prefix_without_losing_investor_name(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = extract_investor_mentions("本轮融资由中国移动链长基金领投。")
        self.assertEqual(
            {(item["name"], item["role"]) for item in mentions},
            {("中国移动链长基金", "lead")},
        )

    def test_lead_extraction_preserves由_inside_investor_names(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        for text in (
            "本轮融资由自由资本、理由基金联合领投。",
            "本轮由自由资本、理由基金联合领投。",
            "自由资本、理由基金联合领投。",
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    {(item["name"], item["role"]) for item in extract_investor_mentions(text)},
                    {("自由资本", "co_lead"), ("理由基金", "co_lead")},
                )

    def test_financing_prefix_keeps_all_comma_delimited_co_leads(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        for delimiter in ("，", ","):
            with self.subTest(delimiter=delimiter):
                text = delimiter.join(("某公司完成10亿元B轮融资", "甲资本", "乙资本联合领投"))
                self.assertEqual(
                    {(item["name"], item["role"]) for item in extract_investor_mentions(text)},
                    {("甲资本", "co_lead"), ("乙资本", "co_lead")},
                )

    def test_list_conjunction_is_removed_from_each_investor_name(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        text = "本轮融资由甲资本联合领投，乙资本、以及石溪资本、龙芯创投参与投资。"
        self.assertEqual(
            {(item["name"], item["role"]) for item in extract_investor_mentions(text)},
            {
                ("甲资本", "co_lead"), ("乙资本", "participant"),
                ("石溪资本", "participant"), ("龙芯创投", "participant"),
            },
        )

    def test_general_role_explanation_preserves_only_disclosed_investor_list(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "10月28日，脑虎科技宣布完成7亿元B轮融资，投资方包括国投聚力、深创投、"
            "勤智资本、中芯聚源、黄浦投资、IDG资本等机构。"
            "脑虎科技创始人陶虎对此的解释是，脑机接口已纳入国家战略，国资领投能够强化政策支持。"
        )
        mentions = extract_investor_mentions(body)
        self.assertEqual(
            {(item["name"], item["role"]) for item in mentions},
            {(name, "investor_label") for name in (
                "国投聚力", "深创投", "勤智资本", "中芯聚源", "黄浦投资", "IDG资本",
            )},
        )

    def test_generic_wholly_owned_subsidiary_participation_is_not_named_as_investor(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "11月3日，共绩科技宣布完成数亿元新一轮融资，宁德时代全资子公司参与投资。"
        self.assertEqual(extract_investor_mentions(body), [])

    def test_existing_shareholders_and_financial_adviser_are_separated_from_new_investors(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "投资方包括中国互联网投资基金、元禾璞华、赛目科技、德石投资、启恒共创等机构，"
            "老股东春华资本、力合创投、新进创投继续追加投资，光源资本担任独家财务顾问。"
        )
        mentions = extract_investor_mentions(body)
        investor_labels = {item["name"] for item in mentions if item["role"] == "investor_label"}
        follow = {item["name"] for item in mentions if item["role"] == "follow"}
        self.assertEqual(investor_labels, {"中国互联网投资基金", "元禾璞华", "赛目科技", "德石投资", "启恒共创"})
        self.assertEqual(follow, {"春华资本", "力合创投", "新进创投"})
        self.assertNotIn("光源资本", investor_labels | follow)

    def test_nested_vehicle_participation_is_not_misread_as_target_investor(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "11月26日消息，知乎11月23日发布自愿公告，宣布知乎参投的"
            "天津砺思星深股权投资合伙企业已通过中间主体间接投资DeepSeek，"
            "取得低个位数百分比股权。"
        )
        self.assertEqual(extract_investor_mentions(body), [])

    def test_explicit_investor_list_with_participated_marker_is_preserved(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "由深创投、岩山科技、大湾区共同家园、力鼎资本、蕴盛资本等产业及市场化机构参投。"
        mentions = extract_investor_mentions(body)
        self.assertEqual(
            {item["name"] for item in mentions if item["role"] == "participant"},
            {"深创投", "岩山科技", "大湾区共同家园", "力鼎资本", "蕴盛资本"},
        )

    def test_historical_year_clause_is_excluded_using_article_publication_year(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "2024年10月该公司宣布完成数亿元融资，由海外基金Prosperity7 Ventures领投，盛视科技、行至资本等跟投。"
        self.assertEqual(
            extract_investor_mentions(body, reference_date="2026-10-23"),
            [],
        )

    def test_same_year_current_event_investor_clause_is_not_filtered(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "2026年10月该公司宣布完成超10亿元融资，由甲资本领投，乙资本跟投。"
        names = {(item["name"], item["role"]) for item in extract_investor_mentions(body, reference_date="2026-10-23")}
        self.assertIn(("甲资本", "lead"), names)
        self.assertIn(("乙资本", "follow"), names)

    def test_role_followed_by_general_modal_predicate_is_not_a_fact(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        for predicate in ("能够", "可以", "有助于", "有利于"):
            with self.subTest(predicate=predicate):
                body = f"产业资本领投{predicate}强化政策支持并带动其他机构跟投。"
                self.assertEqual(extract_investor_mentions(body), [])

    def test_disclosed_lead_before_separate_explanation_remains_a_fact(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        for predicate in ("能够", "可以", "有助于", "有利于"):
            with self.subTest(predicate=predicate):
                body = f"本轮融资由国投聚力领投，{predicate}强化政策支持。"
                self.assertEqual(
                    [(item["name"], item["role"]) for item in extract_investor_mentions(body)],
                    [("国投聚力", "lead")],
                )

    def test_declarative_lead_verb_remains_a_fact(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        self.assertEqual(
            [(item["name"], item["role"]) for item in extract_investor_mentions("国投聚力领投本轮融资。")],
            [("国投聚力", "lead")],
        )

    def test_joint_lead_and_single_lead_are_distinguished(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = extract_investor_mentions("甲资本、乙资本联合领投，丙资本领投。")
        roles = {(item["name"], item["role"]) for item in mentions}
        self.assertEqual(
            roles,
            {
                ("甲资本", "co_lead"),
                ("乙资本", "co_lead"),
                ("丙资本", "lead"),
            },
        )

    def test_participant_extraction_anchors_after_financing_and_trims_open_ended_tail(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "聚时科技完成数亿元C轮融资，财通资本、日联科技等联合参投。"
        mentions = extract_investor_mentions(body, event_round="C轮")
        self.assertEqual(
            {(item["name"], item["role"]) for item in mentions},
            {("财通资本", "participant"), ("日联科技", "participant")},
        )

    def test_participating_institution_label_does_not_capture_article_attribution(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "证券之星消息，根据天眼查APP于5月25日公布的信息整理，"
            "东莞普莱信智能技术有限公司公布D轮融资，融资额未披露，"
            "参与投资的机构包括复朴投资。"
        )
        mentions = extract_investor_mentions(body, event_round="D轮")
        self.assertEqual(
            {(item["name"], item["role"]) for item in mentions},
            {("复朴投资", "investor_label")},
        )

    def test_open_ended_investor_label_tail_is_not_an_entity_name(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "本次C轮投资方为财通资本、益华资本、日联科技（688531）、"
            "上海国投旗下上海科创、吉力创投等产业基金与直接上市公司。"
        )
        names = {item["name"] for item in extract_investor_mentions(body, event_round="C轮")}
        self.assertEqual(
            names,
            {"财通资本", "益华资本", "日联科技（688531）", "上海国投旗下上海科创", "吉力创投"},
        )
        self.assertFalse(any("等产业基金" in name or "直接上市公司" in name for name in names))

    def test_extract_explicit_lead_investor(self):
        from tools.prelisting_event_dedupe import extract_investors
        self.assertIn("红杉中国", extract_investors("杉数科技完成D轮融资，红杉中国领投"))

    def test_do_not_infer_investor_from_company_mention(self):
        from tools.prelisting_event_dedupe import extract_investors
        self.assertEqual(extract_investors("知乎回应间接投资DeepSeek"), [])

    def test_equivalent_rmb_amount_units_normalize(self):
        from tools.prelisting_event_dedupe import normalize_amount
        self.assertEqual(normalize_amount("20亿元"), normalize_amount("20亿人民币"))
        self.assertNotEqual(normalize_amount("20亿元"), normalize_amount("20亿美元"))

    def test_extract_round_and_amount(self):
        self.assertEqual(extract_round("杉数科技完成D轮融资，金额数亿元"), "D轮")
        self.assertEqual(extract_amount("完成融资，金额3.5亿元"), "3.5亿元")

    def test_indexed_letter_rounds_preserve_the_index(self):
        for text, expected in (
            ("公司完成D轮融资", "D轮"),
            ("蓝点触控完成数亿元D3轮融资", "D3轮"),
            ("公司完成D4轮融资", "D4轮"),
            ("公司完成A1轮融资", "A1轮"),
            ("公司完成D3+轮融资", "D3轮+"),
            ("公司完成D3融资", "D3轮"),
            ("D3", "D3轮"),
        ):
            with self.subTest(text=text):
                self.assertEqual(extract_round(text), expected)
        self.assertIsNone(extract_round("CUDA3产品发布"))

    def test_angel_plus_round_remains_distinct_from_angel_round(self):
        self.assertEqual(extract_round("公司完成天使轮融资"), "天使轮")
        for spelling in ("天使+轮", "天使＋轮", "天使轮+", "天使轮PLUS"):
            with self.subTest(spelling=spelling):
                self.assertEqual(extract_round(f"瑞启深空完成超亿元{spelling}融资"), "天使轮+")

    def test_indexed_round_scope_keeps_only_the_full_target_list(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "公司D轮融资由早期资本领投。"
            "公司D3轮融资由乾融资本领投，苏创投、火炬电子跟投。"
            "公司D4轮融资由后期资本领投。"
        )
        self.assertEqual(
            {(item["name"], item["role"]) for item in extract_investor_mentions(body, event_round="D3轮")},
            {("乾融资本", "lead"), ("苏创投", "follow"), ("火炬电子", "follow")},
        )

    def test_angel_plus_scope_preserves_current_investors_and_excludes_angel_round(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "公司天使轮融资由早期资本领投。"
            "公司天使+轮融资由东吴创新领投，苏创投、火炬电子、乾融资本、金雨茂物等机构跟投。"
            "公司天使轮融资由历史资本领投。"
        )
        self.assertEqual(
            {(item["name"], item["role"]) for item in extract_investor_mentions(body, event_round="天使轮+")},
            {("东吴创新", "lead")} | {
                (name, "follow") for name in ("苏创投", "火炬电子", "乾融资本", "金雨茂物")
            },
        )

    def test_indexed_and_angel_plus_rounds_do_not_collapse_same_month_events(self):
        for rounds in (("D轮", "D3轮", "D4轮"), ("天使轮", "天使+轮")):
            with self.subTest(rounds=rounds):
                rows = [
                    {"company": "某科技", "title": f"某科技完成{round_name}融资", "subjectRole": "funding_subject", "eventDate": "2026-11-20", "publisherUrl": f"https://news.example/{index}"}
                    for index, round_name in enumerate(rounds)
                ]
                self.assertEqual(len(cluster_candidates(rows)), len(rounds))

    def test_same_round_same_month_cluster(self):
        rows = [
            {"company": "杉数科技", "title": "杉数科技完成D轮融资", "publishedAt": "2026-11-22", "eventDate": "2026-11-22", "subjectRole": "funding_subject"},
            {"company": "杉数科技", "title": "杉数科技获D轮融资，多家机构参与", "publishedAt": "2026-11-25", "eventDate": "2026-11-22", "subjectRole": "funding_subject"},
        ]
        groups = cluster_candidates(rows)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["candidateCount"], 2)
        self.assertEqual(groups[0]["eventStatus"], "DISCOVERED")

    def test_different_rounds_do_not_merge(self):
        rows = [
            {"company": "诺顶智能", "title": "诺顶智能完成B轮融资", "publishedAt": "2026-11-02", "subjectRole": "funding_subject"},
            {"company": "诺顶智能", "title": "诺顶智能完成C轮融资", "publishedAt": "2026-11-20", "subjectRole": "funding_subject"},
        ]
        self.assertEqual(len(cluster_candidates(rows)), 2)

    def test_investor_story_is_not_clustered_as_company_funding(self):
        rows = [
            {"company": "DeepSeek", "title": "知乎回应间接投资DeepSeek", "publishedAt": "2026-11-20", "subjectRole": "investee"},
        ]
        groups = cluster_candidates(rows)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["eventType"], "investment_received")
        self.assertEqual(groups[0]["dedupeConfidence"], "singleton-unverified")

    def test_event_id_is_stable_across_headline_variants(self):
        from tools.prelisting_event_dedupe import event_fingerprint
        first = event_fingerprint("杉数科技", "financing", "D轮", None, "2026-11-22", "杉数科技完成D轮融资")
        second = event_fingerprint("杉数科技", "financing", "D轮", None, "2026-11-25", "杉数科技获D轮融资，多家机构参与")
        self.assertEqual(first, second)

    def test_conflicting_amounts_do_not_merge(self):
        rows = [
            {"company": "某科技", "title": "某科技完成B轮融资3亿元", "publishedAt": "2026-11-03", "subjectRole": "funding_subject"},
            {"company": "某科技", "title": "某科技完成B轮融资5亿元", "publishedAt": "2026-11-03", "subjectRole": "funding_subject"},
        ]
        self.assertEqual(len(cluster_candidates(rows)), 2)

    def test_plus_round_is_preserved(self):
        self.assertEqual(extract_round("某科技完成C+轮融资"), "C轮+")

    def test_distinct_same_month_events_get_unique_ids(self):
        rows = [
            {"company": "某科技", "title": "某科技完成B轮融资", "publishedAt": "2026-11-03", "subjectRole": "funding_subject", "investors": ["甲资本"], "publisherUrl": "https://a.example/news/1"},
            {"company": "某科技", "title": "某科技B轮融资落地", "publishedAt": "2026-11-03", "subjectRole": "funding_subject", "investors": ["乙资本"], "publisherUrl": "https://b.example/news/2"},
        ]
        groups = cluster_candidates(rows)
        self.assertEqual(len(groups), 2)
        self.assertEqual(len({g["eventId"] for g in groups}), 2)

    def test_duplicate_feed_rows_are_deduplicated(self):
        row = {"company": "开源中国", "title": "超智算科技携手共绩科技、开源中国达成战略合作", "publishedAt": "2026-08-22", "subjectRole": "partner", "publisherUrl": "https://news.example/item/1"}
        groups = cluster_candidates([row, dict(row)])
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["candidateCount"], 1)
        self.assertEqual(len(groups[0]["sources"]), 1)

    def test_mentions_do_not_extract_financing_amount(self):
        rows = [
            {"company": "DeepSeek", "title": "95亿元！九大券商集体参投DeepSeek", "publishedAt": "2026-11-27", "subjectRole": "mentioned"},
        ]
        groups = cluster_candidates(rows)
        self.assertIsNone(groups[0]["amount"])

    def test_event_group_keeps_event_date_null_and_publication_date_separate(self):
        rows = [
            {"company": "某科技", "title": "某科技完成B轮融资", "publishedAt": "2026-11-25", "subjectRole": "funding_subject"},
        ]
        group = cluster_candidates(rows)[0]
        self.assertIsNone(group["eventDate"])
        self.assertEqual(group["publishedAt"], "2026-11-25")

    def test_published_at_is_not_assumed_to_be_event_date(self):
        rows = [
            {"company": "杉数科技", "title": "杉数科技完成D轮融资", "publishedAt": "2026-11-22", "subjectRole": "funding_subject"},
            {"company": "杉数科技", "title": "杉数科技获D轮融资，多家机构参与", "publishedAt": "2026-11-25", "subjectRole": "funding_subject"},
        ]
        groups = cluster_candidates(rows)
        self.assertEqual(len(groups), 2)
        self.assertTrue(all(g["dedupeConfidence"] == "singleton-unverified" for g in groups))

    def test_undated_items_remain_singletons(self):
        rows = [
            {"company": "企业甲", "title": "企业甲完成A轮融资", "subjectRole": "funding_subject"},
            {"company": "企业甲", "title": "企业甲获A轮融资", "subjectRole": "funding_subject"},
        ]
        self.assertEqual(len(cluster_candidates(rows)), 2)


    def test_investor_identity_candidates_remain_unresolved_until_human_review(self):
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_investor_entity_resolution_candidates.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(fixture["status"], "pending_human_identity_review")
        bluepoint = next(item for item in fixture["records"] if item["company"] == "蓝点触控")
        lingchuan = next(item for item in fixture["records"] if item["company"] == "凌川科技")
        self.assertEqual(len(bluepoint["disclosedInvestors"]), 14)
        self.assertEqual(len(lingchuan["disclosedInvestors"]), 3)
        self.assertEqual(bluepoint["disclosedRole"], "investor_label")
        self.assertEqual(lingchuan["disclosedRole"], "co_lead")
        for record in fixture["records"]:
            self.assertTrue(record["sourceUrl"].startswith("https://"))
            self.assertTrue(record["evidenceText"])
            for investor in record["disclosedInvestors"]:
                self.assertEqual(investor["entityResolutionStatus"], "pending_identity_review")
                self.assertIsNone(investor["canonicalEntityId"])
                self.assertIsNone(investor["canonicalName"])
                self.assertEqual(investor["aliasCandidates"], [])


    def test_existing_investor_directory_lookup_uses_exact_matches_only(self):
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_investor_directory_lookup_20261128.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(fixture["summary"]["disclosedNameCount"], 17)
        self.assertEqual(fixture["summary"]["exactMatchCount"], 2)
        self.assertEqual(fixture["summary"]["unresolvedCount"], 15)
        self.assertEqual(fixture["summary"]["aliasRegistryExactMatchCount"], 1)
        self.assertEqual(fixture["summary"]["aliasRegistryUnresolvedCount"], 16)
        alias_matches = {row["disclosedName"]: row for row in fixture["records"] if row["aliasRegistryStatus"] == "exact_alias_registry_match"}
        self.assertEqual(set(alias_matches), {"启明创投"})
        self.assertEqual(alias_matches["启明创投"]["aliasRegistryExactMatches"], ["启明创投"])
        matches = {row["disclosedName"]: row for row in fixture["records"] if row["resolutionStatus"] == "exact_existing_directory_match"}
        self.assertEqual(set(matches), {"洪泰基金", "启明创投"})
        self.assertEqual(matches["洪泰基金"]["exactDirectoryMatches"][0]["entityId"], "institution:洪泰基金")
        self.assertEqual(matches["启明创投"]["exactDirectoryMatches"][0]["entityId"], "profile:qiming")
        for row in fixture["records"]:
            if row["resolutionStatus"] == "unresolved_no_exact_match":
                self.assertEqual(row["exactDirectoryMatches"], [])


    def test_full_bluepoint_body_does_not_mix_peer_company_investors(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "蓝点触控完成数亿元D3轮融资。本轮投资方包括洪泰基金、弘毅投资、中关村科学城、浙创投、厦门海投集团、厦门海沧产投、奥普特、新未来、秦创投、陕西国晟、江门金控、山证投资、曦晨资本、君安控股。"
            "近半年来，蓝点触控融资额已超10亿元。资本热度方面，鑫精诚传感器于2026年9月完成B轮数亿元融资，投资方包括上海电科、深创投、深圳聚合资本、龙岗金控、苏高新金控、青稞资本、丰源资本。"
        )
        mentions = extract_investor_mentions(body)
        names = {item["name"] for item in mentions if item["role"] == "investor_label"}
        self.assertEqual(len(names), 14)
        self.assertIn("洪泰基金", names)
        self.assertIn("君安控股", names)
        self.assertNotIn("上海电科", names)
        self.assertNotIn("深创投", names)

    def test_lingchuan_body_prefers_full_b_round_lead_list_over_short_and_old_round_clauses(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "凌川科技完成10亿元B轮融资，启明创投联合领投。"
            "” 本轮融资由亦庄国投屹唐盛和基金、启明创投、朝晖资本联合领投，国泰海通开元、华控投资、国寿长三角科创基金等机构参与。"
            "今年6月公司完成数亿元A+轮融资，由啟赋资本领投。"
        )
        mentions = extract_investor_mentions(body, event_round="B轮")
        leads = {item["name"] for item in mentions if item["role"] == "co_lead"}
        self.assertEqual(leads, {"亦庄国投屹唐盛和基金", "启明创投", "朝晖资本"})
        self.assertNotIn("啟赋资本", {item["name"] for item in mentions})
        self.assertNotIn("” 本轮融资由亦庄国投屹唐盛和基金", leads)

    def test_round_scope_excludes_roundless_historical_continuations(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "某公司完成B轮融资，由甲资本领投。"
            "今年6月，公司完成A+轮融资。由啟赋资本领投。乙资本跟投。"
            "本轮投资方还包括其他老股东。"
            "本次B轮融资已完成。丙资本参与投资。"
        )
        mentions = extract_investor_mentions(body, event_round="B轮")
        self.assertEqual(
            {(item["name"], item["role"]) for item in mentions},
            {("甲资本", "lead"), ("丙资本", "participant")},
        )

    def test_round_scope_rejects_a_clause_mixing_two_rounds(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "A轮由甲资本领投，B轮由乙资本领投。"
        self.assertEqual(extract_investor_mentions(body, event_round="B轮"), [])

    def test_round_scope_distinguishes_plus_rounds_and_preserves_evidence(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "某公司B轮融资由甲资本领投。某公司B+轮融资由乙资本领投。"
        mentions = extract_investor_mentions(body, event_round="B轮+")
        self.assertEqual([(item["name"], item["role"]) for item in mentions], [("乙资本", "lead")])
        self.assertEqual(mentions[0]["evidenceText"], "某公司B+轮融资由乙资本领投")

    def test_strategic_investor_description_does_not_change_round_scope(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "某公司完成C轮融资。"
            "本轮融资由中国移动链长基金领投，乙资本等战略投资方联合投资。"
        )
        mentions = extract_investor_mentions(body, event_round="C轮")
        self.assertEqual(
            [(item["name"], item["role"]) for item in mentions],
            [("中国移动链长基金", "lead")],
        )

    def test_tied_same_role_lists_keep_the_first_clause(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = extract_investor_mentions("甲资本、乙资本联合领投。丙资本、丁资本联合领投。")
        self.assertEqual({item["name"] for item in mentions}, {"甲资本", "乙资本"})

    def test_financing_characters_inside_investor_name_do_not_drop_follow_list(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "本轮融资由东吴创新领投，苏创投、火炬电子、乾融资本、金雨茂物等机构跟投。"
        self.assertEqual(
            {(item["name"], item["role"]) for item in extract_investor_mentions(body)},
            {("东吴创新", "lead")} | {
                (name, "follow") for name in ("苏创投", "火炬电子", "乾融资本", "金雨茂物")
            },
        )

    def test_reporting_attribution_does_not_become_investor_name(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "国信集团披露，在参与投资的同时，还促成了城鑫致达、简越智科等多只"
            "私募股权基金在青岛落户，总规模达到75.81亿元。"
        )
        self.assertEqual(extract_investor_mentions(body), [])
        # Direct investment wording remains distinct from the attribution.
        self.assertEqual(
            {(item["name"], item["role"]) for item in extract_investor_mentions("国信集团参与投资。")},
            {("国信集团", "participant")},
        )

    def test_descriptive_headline_prefix_does_not_become_lead_investor(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "厨电上市公司跨界投资商业航天，火星人领投天链测控B+轮融资。"
        self.assertEqual(
            {(item["name"], item["role"]) for item in extract_investor_mentions(body, event_round="B轮+")},
            {("火星人", "lead")},
        )

    def test_explicit_earlier_rounds_do_not_displace_current_round_without_title_round(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "本轮Pre-A轮融资由深创投领投、国新基金联合领投，多家产业方及知名财务投资机构参与；"
            "量晶科技由海桐国际创新中心孵化，此前天使轮、天使+轮分别由启赋资本和临港数科、"
            "中核基金和中车转型升级基金领投，上海未来产业基金联合领投。"
        )
        self.assertEqual(
            {(item["name"], item["role"]) for item in extract_investor_mentions(body)},
            {("深创投", "lead"), ("国新基金", "co_lead")},
        )

    def test_historical_clause_does_not_remove_same_investor_disclosed_in_current_round(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "本轮B轮融资由启明创投、朝晖资本联合领投。"
            "此前A轮由朝晖资本、甲资本、乙资本联合领投。"
        )
        for target_round in (None, "B轮"):
            with self.subTest(target_round=target_round):
                self.assertEqual(
                    {(item["name"], item["role"]) for item in extract_investor_mentions(body, event_round=target_round)},
                    {("启明创投", "co_lead"), ("朝晖资本", "co_lead")},
                )

    def test_joint_lead_conjunction_and_generic_descriptors_are_handled(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = (
            "本轮融资由浙财创新、萧山资本、工银投资、中关村科学城、星连资本及钱江世纪城共同领投。"
            "本轮投资方包括多家AIDC产业链CVC基金、Lavender Hill Capital Partners（LHCP）、达晨财智、元禾控股、园丰资本。"
        )
        mentions = extract_investor_mentions(body)
        leads = {item["name"] for item in mentions if item["role"] == "co_lead"}
        labelled = {item["name"] for item in mentions if item["role"] == "investor_label"}
        self.assertEqual(leads, {"浙财创新", "萧山资本", "工银投资", "中关村科学城", "星连资本", "钱江世纪城"})
        self.assertNotIn("多家AIDC产业链CVC基金", labelled)
        self.assertEqual(labelled, {"Lavender Hill Capital Partners（LHCP）", "达晨财智", "元禾控股", "园丰资本"})

    def test_follow_on_list_strips_generic_tail_without_losing_names(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        body = "中芯聚源、黄浦投资、基石资本、IDG 资本、曦晨资本、江西金控 等知名机构跟投。"
        mentions = extract_investor_mentions(body)
        names = {item["name"] for item in mentions if item["role"] == "follow"}
        self.assertEqual(names, {"中芯聚源", "黄浦投资", "基石资本", "IDG 资本", "曦晨资本", "江西金控"})


    def test_comma_delimited_investor_label_keeps_all_names(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = extract_investor_mentions("本轮投资方包括洪泰基金，弘毅投资，浙创投。")
        self.assertEqual(
            {item["name"] for item in mentions if item["role"] == "investor_label"},
            {"洪泰基金", "弘毅投资", "浙创投"},
        )

    def test_comma_separated_lead_and_follow_roles_do_not_cross_contaminate(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = extract_investor_mentions("红杉中国、启明创投联合领投，深创投跟投，腾讯投资参与投资。")
        actual = {(item["name"], item["role"]) for item in mentions}
        self.assertEqual(
            actual,
            {
                ("红杉中国", "co_lead"),
                ("启明创投", "co_lead"),
                ("深创投", "follow"),
                ("腾讯投资", "participant"),
            },
        )


    def test_joint_lead_phrasing_maps_to_co_lead_not_lead(self):
        from tools.prelisting_event_dedupe import extract_investor_mentions
        mentions = (
            extract_investor_mentions("甲资本、乙资本联合领投。")
            + extract_investor_mentions("丙资本、丁资本共同领投。")
            + extract_investor_mentions("戊资本领投。")
        )
        roles = {(item["name"], item["role"]) for item in mentions}
        self.assertEqual(
            roles,
            {
                ("甲资本", "co_lead"),
                ("乙资本", "co_lead"),
                ("丙资本", "co_lead"),
                ("丁资本", "co_lead"),
                ("戊资本", "lead"),
            },
        )

    def test_real_article_investor_review_candidates_remain_pending(self):
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_real_article_investor_review_20261128.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(fixture["status"], "pending_human_confirmation")
        self.assertEqual(fixture["summary"]["articleCount"], 10)
        self.assertEqual(fixture["summary"]["companyCount"], 6)
        self.assertEqual(fixture["summary"]["mentionCount"], 60)
        self.assertEqual(fixture["sourceRunId"], 46153116206)
        self.assertEqual(fixture["sourceArtifactId"], 15266461525)
        for record in fixture["records"]:
            self.assertTrue(record["sourceUrl"].startswith("https://"))
            self.assertEqual(record["annotationStatus"], "pending_human_confirmation")
            self.assertIsNone(record["eventDate"])
            self.assertTrue(record["mentionsByRole"])
            for role, group in record["mentionsByRole"].items():
                self.assertTrue(group["evidenceText"])
                self.assertTrue(group["names"])
                self.assertEqual(len(group["names"]), len(set(group["names"])))
        pending_groups = [r for r in fixture["records"] if r.get("provisionalClusterId")]
        self.assertTrue(all(r["crossMediaMatchStatus"] == "pending_review" for r in pending_groups))


    def test_cross_media_event_review_groups_remain_unmerged_pending_human_review(self):
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_cross_media_event_review_20261128.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(fixture["status"], "pending_human_event_identity_review")
        self.assertEqual(fixture["summary"]["candidateGroupCount"], 3)
        self.assertEqual(fixture["summary"]["sourceArticleCount"], 6)
        self.assertEqual(fixture["summary"]["automaticMerges"], 0)
        self.assertEqual(fixture["summary"]["approvedGoldGroups"], 0)
        for group in fixture["groups"]:
            self.assertEqual(len(group["sources"]), 2)
            self.assertEqual(len(set(source["url"] for source in group["sources"])), 2)
            self.assertTrue(group["matchSignals"])
            self.assertTrue(group["unresolved"])
            self.assertTrue(all(source["url"].startswith("https://") for source in group["sources"]))


    def test_latest_19_fetched_article_review_snapshot_preserves_raw_machine_output(self):
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_all_fetched_article_review_20261128_run46155215392.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(fixture["status"], "pending_human_confirmation")
        self.assertEqual(fixture["source"]["runId"], 46155215392)
        self.assertEqual(fixture["summary"]["articleCount"], 19)
        self.assertEqual(fixture["summary"]["companyCount"], 11)
        self.assertEqual(fixture["summary"]["articlesWithMentions"], 6)
        self.assertEqual(fixture["summary"]["zeroMentionArticles"], 13)
        self.assertEqual(fixture["summary"]["proposedInvestorMentions"], 48)
        self.assertEqual(fixture["summary"]["reviewed"], 0)
        self.assertEqual(fixture["summary"]["goldEligible"], 0)
        flagged = [r for r in fixture["records"] if r.get("qualityFlags")]
        self.assertTrue(any(r["company"] == "凌川科技" for r in flagged))
        self.assertTrue(any(r["company"] == "芯联动力" for r in flagged))
        for record in fixture["records"]:
            self.assertTrue(record["sourceUrl"].startswith("https://"))
            self.assertEqual(record["annotationStatus"], "pending_human_confirmation")
            self.assertIsNone(record["eventDate"])

    def test_manual_adjudication_queue_keeps_all_tasks_pending_and_non_gold(self):
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_manual_adjudication_queue_20261128.json"
        queue = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(queue["status"], "pending_human_review")
        self.assertEqual(queue["summary"]["totalTasks"], len(queue["tasks"]))
        self.assertEqual(queue["summary"]["approvedTasks"], 0)
        self.assertEqual(queue["summary"]["goldEligibleTasks"], 0)
        self.assertEqual(queue["summary"]["p0Tasks"], sum(task["priority"] == "P0" for task in queue["tasks"]))
        for task in queue["tasks"]:
            self.assertFalse(task["goldEligible"])
            self.assertEqual(task["adjudication"]["decision"], "pending")
            self.assertIsNone(task["adjudication"]["reviewer"])
            self.assertIsNone(task["adjudication"]["reviewedAt"])


    def test_all_fetched_article_review_queue_covers_zero_mention_pages_and_exact_evidence(self):
        fixture_path = Path(__file__).parent / "fixtures" / "prelisting_all_fetched_article_review_20261128.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.assertEqual(fixture["status"], "pending_human_confirmation")
        self.assertEqual(fixture["summary"]["articleCount"], 21)
        self.assertEqual(fixture["summary"]["companyCount"], 12)
        self.assertEqual(fixture["summary"]["articleRowsWithExtractedInvestorMentions"], 10)
        self.assertEqual(fixture["summary"]["proposedInvestorMentions"], 60)
        self.assertEqual(fixture["summary"]["zeroMentionArticles"], 11)
        self.assertEqual(fixture["summary"]["reviewed"], 0)
        self.assertEqual(fixture["summary"]["goldEligible"], 0)
        for record in fixture["records"]:
            self.assertTrue(record["sourceUrl"].startswith("https://"))
            self.assertEqual(record["annotationStatus"], "pending_human_confirmation")
            self.assertIsNone(record["eventDate"])
            for mention in record["proposedInvestorMentions"]:
                self.assertTrue(mention["name"])
                self.assertTrue(mention["role"])
                self.assertTrue(mention["evidenceText"])
                self.assertFalse(record["goldEligible"])


if __name__ == "__main__":
    unittest.main()
