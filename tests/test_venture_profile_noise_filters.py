from __future__ import annotations

import unittest
from unittest.mock import patch

from tools import crawl_venture_profiles as crawler
from tools import venture_profile_extraction as extraction


class VentureProfileNoiseFilterTests(unittest.TestCase):
    def test_team_extraction_rejects_navigation_and_role_fragments(self) -> None:
        body = '''
        <html><head><title>领导团队</title></head><body>
          <p>关于智元 合伙人 新闻资讯 合伙人 无限生产力 合伙人</p>
          <p>智元 合伙人 联席 总裁 营销服 总裁 高级副 总裁</p>
          <p>邓泰华 创始人 彭志辉 联合创始人 姜青松 合伙人</p>
        </body></html>
        '''
        page = extraction.parse_public_page(
            "https://www.zhiyuan-robot.com/company/leadership",
            body,
            "company",
        )
        team = extraction.extract_team([page], ("智元机器人", "智元"))
        names = {item["name"] for item in team}
        self.assertEqual(names, {"邓泰华", "彭志辉", "姜青松"})
        self.assertNotIn("关于智元", names)
        self.assertNotIn("新闻资讯", names)
        self.assertNotIn("无限生产力", names)
        self.assertNotIn("智元", names)
        self.assertNotIn("联席", names)
        self.assertNotIn("营销服", names)
        self.assertNotIn("高级副", names)

    def test_products_prioritize_catalog_and_reject_document_navigation(self) -> None:
        body = '''
        <html><head><title>产品中心</title></head><body>
          <h2>产品软件包</h2>
          <h2>产品参数</h2>
          <h2>产品手册</h2>
          <h2>产品资料与下载</h2>
          <h2>售后服务政策</h2>
          <h2>具身智能服务机器人大赛</h2>
          <h2>Transforming Defense Capabilities with Advanced Technology</h2>
          <h2>远征A3人形机器人</h2>
          <a href="/products/a3">远征A3人形机器人</a>
        </body></html>
        '''
        page = extraction.parse_public_page(
            "https://www.zhiyuan-robot.com/products",
            body,
            "company",
        )
        products = extraction.extract_products(
            [page],
            "远征A2、灵犀X2 与 Genie Studio具身智能开发平台",
        )
        self.assertTrue(
            {"远征A2", "灵犀X2", "Genie Studio具身智能开发平台"}.issubset(
                set(products[:3])
            )
        )
        self.assertIn("远征A3人形机器人", products)
        self.assertNotIn("产品软件包", products)
        self.assertNotIn("产品参数", products)
        self.assertNotIn("产品手册", products)
        self.assertNotIn("产品资料与下载", products)
        self.assertNotIn("售后服务政策", products)
        self.assertNotIn("具身智能服务机器人大赛", products)
        self.assertNotIn("Transforming Defense Capabilities with Advanced Technology", products)

    def test_retained_history_is_resanitized_after_homepage_timeout(self) -> None:
        company = extraction.CatalogCompany(
            slug="agibot",
            name="智元机器人",
            english_name="AgiBot",
            region="中国",
            sector="机器人",
            stage="成长期",
            status="运营中",
            summary="研发具身智能机器人。",
            product="远征A2、灵犀X2",
            source_name="智元机器人",
            source_url="https://www.zhiyuan-robot.com/",
        )
        previous = {
            "slug": "agibot",
            "name": "智元机器人",
            "updatedAt": "2026-07-24T00:00:00+00:00",
            "status": "ok",
            "background": "完整背景。",
            "technology": "完整技术资料。",
            "products": ["产品手册", "具身智能服务机器人大赛", "远征A2"],
            "team": [
                {"name": "关于智元", "role": "合伙人", "summary": "", "sourceUrl": company.source_url},
                {"name": "智元", "role": "合伙人", "summary": "", "sourceUrl": company.source_url},
                {"name": "高级副", "role": "总裁", "summary": "", "sourceUrl": company.source_url},
                {"name": "邓泰华", "role": "创始人", "summary": "", "sourceUrl": company.source_url},
                {"name": "具身业务部", "role": "总裁", "summary": "", "sourceUrl": company.source_url},
            ],
            "financing": [],
            "capitalMarkets": [],
            "sources": [{"name": "智元机器人", "url": company.source_url, "level": "官方披露"}],
            "warnings": [],
            "evidenceScore": 90,
        }
        with patch.object(crawler, "crawl_pages", return_value=([], ["homepage timeout"])):
            profile, status = crawler.crawl_company(
                company,
                crawler.DEFAULT_USER_AGENT,
                6,
                previous,
            )
        self.assertEqual(status["status"], "retained")
        self.assertEqual([item["name"] for item in profile["team"]], ["邓泰华"])
        self.assertNotIn("产品手册", profile["products"])
        self.assertNotIn("具身智能服务机器人大赛", profile["products"])
        self.assertIn("远征A2", profile["products"])



    def test_company_narrative_does_not_import_partner_about_boilerplate(self) -> None:
        page = extraction.parse_public_page(
            "https://www.euclyd.ai/euclyd-and-fmc-announce-strategic-collaboration",
            """
            <html><body><h1>EUCLYD and FMC announce strategic collaboration</h1>
            <h2>About EUCLYD</h2>
            <p>EUCLYD is a European semiconductor systems company developing ultra-efficient infrastructure for foundation AI models.</p>
            <p>Its roadmap spans agentic AI silicon, advanced memory architecture, and datacenter systems engineered to reduce cost and energy use.</p>
            <p>MEDIA CONTACT Catchfire EuclydPR@catchfire.co</p>
            <h2>About Ferroelectric Memory Company (FMC)</h2>
            <p>FMC is a leading memory chip and solutions company based in Dresden, Germany.</p>
            <h2>About Somerset Capital Partners</h2>
            <p>Somerset Capital Partners was founded in 2005 and pursues a long-term, multi-asset investment strategy.</p>
            </body></html>
            """,
            "company",
        )
        text = " ".join(extraction.company_narrative_sentences(page, ("Euclyd",)))
        self.assertIn("European semiconductor systems company", text)
        self.assertIn("advanced memory architecture", text)
        self.assertNotIn("MEDIA CONTACT", text)
        self.assertNotIn("Dresden", text)
        self.assertNotIn("multi-asset investment strategy", text)

    def test_target_about_scope_can_resume_after_partner(self) -> None:
        page = extraction.parse_public_page(
            "https://example.com/news/partnership",
            """
            <h2>About Other Company</h2><p>Other Company designs specialty sensors for the automotive industry.</p>
            <h2>About Acme AI</h2><p>Acme AI develops an enterprise inference platform for industrial customers.</p>
            """,
            "company",
        )
        text = " ".join(extraction.company_narrative_sentences(page, ("Acme AI",)))
        self.assertIn("enterprise inference platform", text)
        self.assertNotIn("specialty sensors", text)

    def test_sangfor_flattened_navigation_does_not_overwrite_company_facts(self) -> None:
        original = (
            "深信服科技股份有限公司成立于2000年，是中国网络安全、云计算和AI基础设施领域的创新标杆企业。 "
            "公司简介-了解深信服-关于我们-深信服 智安全 信服云 更多 欢迎， 个人中心 退出 "
            "中文(中文) 英语(English) 搜索 中文 公司简介 使命愿景 企业介绍。 "
            "拥有智安全和信服云两大业务品牌，持续承载和保护用户的数字化及AI业务创新。"
        )
        clean = extraction.clean_retained_company_narrative(
            original, ("深信服", "深信服科技股份有限公司"), "已审核目录摘要。"
        )
        self.assertIn("成立于2000年", clean)
        self.assertIn("智安全和信服云两大业务品牌", clean)
        self.assertNotIn("个人中心", clean)
        self.assertNotIn("英语(English)", clean)
        self.assertEqual(extraction.clean_retained_company_narrative(
            clean, ("深信服", "深信服科技股份有限公司"), "已审核目录摘要。"
        ), clean)

    def test_target_about_us_scope_resumes_without_title_case(self) -> None:
        for heading in ("About us", "about Acme AI", "ABOUT OUR COMPANY"):
            with self.subTest(heading=heading):
                page = extraction.parse_public_page(
                    "https://example.com/news/partnership",
                    "<h2>About Other Company</h2>"
                    "<p>Other Company designs automotive sensors.</p>"
                    "<h2>" + heading + "</h2>"
                    "<p>Acme AI develops an enterprise inference platform.</p>",
                    "company",
                )
                text = " ".join(extraction.company_narrative_sentences(page, ("Acme AI",)))
                self.assertIn("enterprise inference platform", text)
                self.assertNotIn("automotive sensors", text)

    def test_verizon_consumer_copy_is_not_technology_evidence(self) -> None:
        noise = (
            "Loyalty you’ll love Earn 3% cash back in Verizon Dollars, every single month. "
            "Shop Verizon smartphone deals and wireless plans on the largest 4G LTE network. "
            "Add Verizon Home Internet Get 2 months free With select Verizon Home Internet plans."
        )
        fallback = "Verizon provides mobile communication and broadband network services."
        self.assertEqual(extraction.clean_retained_company_narrative(
            noise, ("Verizon",), fallback
        ), fallback)
        page = extraction.parse_public_page(
            "https://www.verizon.com/solutions-and-services/report-security-vulnerability/",
            "<p>Verizon technology customers should forward it to phishing@verizon.net and we'll take care of it.</p>",
            "company",
        )
        self.assertEqual(extraction.company_narrative_sentences(page, ("Verizon",)), [])

    def test_service_link_filter_keeps_security_product_and_financing_pages(self) -> None:
        page = extraction.parse_public_page(
            "https://example.com/",
            """
            <a href="/technology/report-security-vulnerability/">Technology report security vulnerability</a>
            <a href="/technology/customer-service/">Technology customer service</a>
            <a href="/technology/network-security/">Network security technology</a>
            <a href="/news/funding/">Company financing and funding news</a>
            """,
            "company",
        )
        urls = {url for _, url in extraction.score_discovered_links(
            page, "https://example.com/", "company"
        )}
        self.assertNotIn("https://example.com/technology/report-security-vulnerability/", urls)
        self.assertNotIn("https://example.com/technology/customer-service/", urls)
        self.assertIn("https://example.com/technology/network-security/", urls)
        self.assertIn("https://example.com/news/funding/", urls)

    def test_ordinary_about_technology_and_retained_text_are_preserved(self) -> None:
        original = "Acme AI develops a reliable multimodal inference architecture for enterprise customers."
        self.assertEqual(extraction.clean_retained_company_narrative(
            original, ("Acme AI",), "fallback"
        ), original)
        page = extraction.parse_public_page(
            "https://example.com/technology",
            "<h2>About Technology</h2><p>Our technology supports secure network infrastructure and edge computing.</p>",
            "company",
        )
        self.assertIn("secure network infrastructure", " ".join(
            extraction.company_narrative_sentences(page, ("Acme AI",))
        ))

    def test_contaminated_identity_can_use_reviewed_catalog(self) -> None:
        original = (
            "Founded in 2024 by Bernardo Kastrup MEDIA CONTACT Catchfire. "
            "EUCLYD is headquartered in Eindhoven. "
            "About Ferroelectric Memory Company FMC develops memory chip solutions."
        )
        reviewed = "Euclyd develops efficient infrastructure for foundation AI models."
        self.assertEqual(extraction.clean_retained_company_narrative(
            original, ("Euclyd",), reviewed, prefer_catalog=True
        ), reviewed)
        self.assertEqual(extraction.clean_retained_company_narrative(
            reviewed, ("Euclyd",), "unrelated fallback", prefer_catalog=True
        ), reviewed)

    def test_contaminated_fallback_is_not_reintroduced(self) -> None:
        self.assertEqual(extraction.clean_retained_company_narrative(
            "Forward it to phishing@verizon.net and we'll take care of it.",
            ("Verizon",), "Earn 3% cash back in Verizon Dollars every month."
        ), "")

    def test_long_contaminated_block_is_rejected_before_truncation(self) -> None:
        raw = "Our technology " + "supports efficient network infrastructure " * 20 + "MEDIA CONTACT"
        page = extraction.ParsedPage(
            url="https://example.com/technology", title="Technology",
            description="", blocks=[raw], headings=[], links=[], people=[]
        )
        self.assertEqual(extraction.company_narrative_sentences(page, ("Acme AI",)), [])


if __name__ == "__main__":
    unittest.main()
