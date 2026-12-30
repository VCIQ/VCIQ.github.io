import copy
import hashlib
import json
import unittest
from datetime import date
from unittest.mock import patch

from tools import crawl_articles as crawler
from tools import prelisting_direct_sources as direct
from tests import test_prelisting_direct_observation as qzb_fixture


class RawLedger:
    def __init__(self):
        self.rows = []

    def raw(self, *args, **kwargs):
        self.rows.append((args, kwargs))


class ProductionTests(unittest.TestCase):
    day = date(2026, 12, 5)
    fixture = direct.legacy.ShadowTests

    def setUp(self):
        self.specs = direct.load_registry()
        self.nano = next(s for s in self.specs if s["kind"] == "nano")

    def fetcher(self, detail=None):
        calls = []
        def get(url):
            calls.append(url)
            return (self.fixture.index if url == self.nano["indexUrl"] else
                    self.fixture.article if detail is None else detail), {"status": "ok", "http": "200"}
        return get, calls

    def test_registry_only_approved_routes_and_no_catalog_mutation(self):
        before = (direct.ROOT / "config/company_registry.json").read_bytes()
        self.assertEqual(len(self.specs), 49)
        self.assertEqual(sum(s["family"] != "changelog" for s in self.specs), 48)
        self.assertEqual(len({s["company"] for s in self.specs}), 41)
        andes = [s for s in self.specs if s["kind"] == "houmoandes"]
        self.assertEqual(len(andes), 1)
        self.assertEqual((andes[0]["company"], andes[0]["family"]), ("后摩智能", "reviewed-document"))
        self.assertEqual(before, (direct.ROOT / "config/company_registry.json").read_bytes())

    def test_plx_supplier_exact_scope_and_freshness(self):
        from tools import article_publication_gate as gate, audit_prelisting_direct_evidence as audit
        from tools import source_evidence

        spec = next(s for s in self.specs if s["kind"] == "plxweaver")
        url = "https://www.weaver.com.cn/subpage/aboutus/news/32594.html"
        title = "泛微携手东莞普莱信智能技术有限公司"
        org = {"@id": "https://www.weaver.com.cn/#organization"}
        graph = [{"@type": "NewsArticle", "headline": title, "datePublished": "2026-12-14",
                  "url": url, "mainEntityOfPage": {"@type": "WebPage", "@id": url},
                  "author": org, "publisher": org},
                 {"@type": "Organization", **org, "name": "泛微网络科技股份有限公司"}]
        schema = json.dumps({"@graph": graph}, ensure_ascii=False)
        # No publisher body in the fixture. Only this synthetic text has a test digest.
        text = "数智化运营平台与东莞普莱信智能技术有限公司成功合作。客户涉及半导体设备业务。" + "测试内容。" * 13
        fixture = (f'<title>{title}</title><link rel="canonical" href="{url}" />'
                   f'<meta property="og:url" content="{url}"><meta property="og:title" content="{title}">'
                   f'<script id="news-schema" type="application/ld+json">{schema}</script>'
                   '<h1>导航</h1><div id="newsDetail"><div class="newsDetail_content">'
                   f'<div class="titleBox"><h1 class="title">{title}</h1>'
                   '<div class="date">发布时间：2026-12-14</div><div class="hitNumbs">303</div></div>'
                   f'<div class="content_text"><p>{text}</p></div><div class="plist">'
                   '<div class="date">发布时间：2026-12-20</div></div></div></div>')
        day = date(2026, 12, 16)
        self.assertEqual(spec["indexUrl"], url)
        self.assertEqual(direct.verify_reviewed_document(spec, fixture, day)["status"], "held")
        self.assertFalse(direct.reviewed_document_robots_allowed(url.replace("32594", "32595")))
        with self.assertRaises(ValueError):
            direct.verify_reviewed_document(dict(spec, indexUrl=url + "?other"), fixture, day)

        def get(link):
            self.assertEqual(link, url)
            return fixture, {"status": "ok", "http": "200", "curlExit": 0}

        with patch.object(audit, "WEAVER_BODY_SHA256", hashlib.sha256(text.encode()).hexdigest()), \
                patch.object(direct, "utc_now", return_value="2026-12-16T12:00:00+00:00"):
            rows, status = direct.collect_one(spec, day, get=get, robots=lambda link: link == url)
            self.assertEqual(status["accepted"], 1)
            row, = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
            self.assertEqual((row["company"], row["type"], row["publishedAt"], row["title"]),
                             ("普莱信智能", "公司动态", "2026-12-14", title))
            self.assertEqual((row["source"]["evidenceGrade"], row["sourceRole"]), ("C", "corroboration"))
            self.assertEqual(row["collectionEvidence"]["contentRelation"], "supplier_report")
            self.assertEqual(row["collectionEvidence"]["originIndependence"], "unverified")
            self.assertIn("未披露合同金额", row["summary"])
            self.assertNotIn(text, json.dumps(row, ensure_ascii=False))
            self.assertNotIn("eventDate", row)
            self.assertNotIn("canonicalEventId", row)
            self.assertFalse(gate.financing_event_supported(row["title"], row["summary"]))
            self.assertTrue(direct.verified_company_attribution(row))
            self.assertFalse(direct.verified_company_attribution(dict(row, title="其他企业")))
            self.assertEqual(crawler.validate_article(row), [])
            self.assertEqual(gate.filter_publishable_articles([row])[1]["corroboration"], 1)
            self.assertEqual(direct.verify_reviewed_document(spec, fixture.replace("303", "304"),
                                                             date(2027, 1, 28))["status"], "review_candidate")
            # Live supplier metadata variant: same exact article and approved body.
            live_metadata = fixture.replace(f"<title>{title}</title>", f"<title>{title}_泛微官网</title>")
            live_metadata = live_metadata.replace('"datePublished": "2026-12-14"',
                                                  '"datePublished": "2026-12-14T00:00:00+08:00"')
            self.assertEqual(direct.verify_reviewed_document(spec, live_metadata, day)["status"], "review_candidate")
            for change in (
                live_metadata.replace("_泛微官网</title>", "_其他网站</title>"),
                live_metadata.replace("T00:00:00+08:00", "T00:00:00+00:00"),
                live_metadata.replace("2026-12-14T00:00:00+08:00", "2026-12-15T00:00:00+08:00"),
                live_metadata.replace("测试内容", "已完成验收"),
                fixture.replace("发布时间：2026-12-14", "发布时间：2026-12-15"),
                fixture.replace('"2026-12-14"', '"2026-12-15"'),
                fixture.replace('"2026-12-14"', '"2026-12-15", "datePublished": "2026-12-14"'),
                fixture.replace("泛微网络科技股份有限公司", "其他出版社"),
                fixture.replace(f'href="{url}"', f'href="{url}?unverified"'),
                fixture.replace(f">{title}</h1>", ">其他企业</h1>"),
                fixture.replace("成功合作", "拟合作"),
                fixture.replace(text, "正文缺失") + text,
                fixture.replace("测试内容", "已完成验收"),
                fixture + fixture,
            ):
                self.assertEqual(direct.verify_reviewed_document(spec, change, day)["status"], "held")

        def unexpected(*args):
            self.fail("out-of-window or blocked article requested")
        for expired in (date(2026, 12, 13), date(2027, 1, 29)):
            self.assertEqual(direct.collect_one(spec, expired, get=unexpected, robots=unexpected)[0], [])
        self.assertEqual(direct.collect_one(spec, day, get=unexpected, robots=lambda _: False)[0], [])

    def test_nuoding_technical_context_requires_the_issuer_inside_the_article(self):
        from tools import source_evidence, article_publication_gate
        spec = next(s for s in self.specs if s["kind"] == "nuodingmcu")
        day = date(2026, 12, 16)
        title = "MCU分选设备厂家在多应用场景芯片生产中的优势！"
        issuer = "广州诺顶智能科技有限公司"
        html = (f'<div class="newsTit">{title}</div><div class="newsDate">2026-12-11</div>'
                f'<div class="newsTextBox">{issuer}专注于半导体高精度设备。'
                '在评估 MCU芯片自动化测试分选需求 时，需要结合上料、定位、传输等应用场景。'
                '具体测试项目与测量能力由配套测试系统及测试方案决定。</div>')
        calls = []
        def get(url):
            calls.append(url)
            return html, {"status": "ok", "http": "200", "curlExit": 0}
        with patch.object(direct, "utc_now", return_value="2026-12-16T12:17:00+00:00"):
            rows, status = direct.collect_one(spec, day, get=get, robots=lambda _: True)
        self.assertEqual(status["accepted"], 1)
        enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
        row = enriched[0]
        self.assertTrue(direct.verified_company_attribution(row))
        self.assertEqual((row["company"], row["publishedAt"], row["type"]),
                         ("诺顶智能", "2026-12-11", "公司动态"))
        self.assertEqual(row["collectionEvidence"]["contentRelation"], "issuer_technical_article")
        self.assertEqual(row["source"]["sourceRole"], "corroboration")
        self.assertEqual(row["source"]["evidenceGrade"], "B")
        self.assertNotIn("canonicalEventId", row)
        self.assertNotIn("融资", row["summary"])
        self.assertEqual(crawler.validate_article(row), [])
        self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
        for bad in (html.replace(issuer, "") + issuer, html.replace(issuer, f"<script>{issuer}</script>"),
                    html.replace(title, "新产品" + title), html.replace("12-11", "12-12"),
                    html.replace("配套测试系统", "系统"), html + '<div class="newsDate">2026-11-20</div>'):
            self.assertEqual(direct.verify_reviewed_document(spec, bad, day)["status"], "held")
        self.assertEqual(direct.collect_one(spec, date(2027, 1, 26), get=get, robots=lambda _: True)[0], [])
        self.assertEqual(direct.collect_one(spec, day, get=get, robots=lambda _: False)[0], [])
        self.assertEqual(calls, ["https://www.top-leading.com/newsinfo-296.html"])

    def test_qinghe_role_and_scoped_university_date(self):
        from tools import source_evidence, article_publication_gate
        spec = next(s for s in self.specs if s["kind"] == "qinghepku")
        day = date(2026, 12, 15)
        title = "成果|应变倒置策略实现53 μm无应力GaN异质外延厚膜"
        entity = "青禾晶元半导体科技（集团）股份有限公司母凤文团队"
        html = (f'<meta name="pageTitle" content="{title}"><div class="article-tt text-center">{title}</div>'
                '<div class="article-left">发布日期：2026-11-27 <span>浏览次数</span></div>'
                '<div id="vsb_content"><div class="v_news_content"><p>2026年11月20日发表。'
                f'应变倒置策略实现53 μm无应力GaN异质外延厚膜。该工作得到了{entity}的大力支持。'
                '论文链接：https://doi.org/10.1002/adma.75772</p></div></div>')
        def get(url):
            self.assertEqual(url, spec["indexUrl"])
            return html, {"status": "ok", "http": "200", "curlExit": 0}
        with patch.object(direct, "utc_now", return_value="2026-12-15T05:00:00+00:00"):
            rows, status = direct.collect_one(spec, day, get=get, robots=lambda _: True)
        self.assertEqual(status["accepted"], 1)
        row = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))[0]
        self.assertTrue(direct.verified_company_attribution(row))
        self.assertEqual((row["company"], row["publishedAt"], row["type"]), ("青禾晶元", "2026-11-27", "公司动态"))
        self.assertIn("致谢", row["summary"])
        self.assertNotIn("eventDate", row)
        self.assertEqual(len(article_publication_gate.filter_publishable_articles([row])[0]), 1)
        for bad in (html.replace(entity, "") + entity, html.replace("11-27", "11-20"),
                    html.replace("75772", "75773"), html.replace(title, "其他成果", 1), html + html):
            self.assertEqual(direct.verify_reviewed_document(spec, bad, day)["status"], "held")
        self.assertEqual(direct.collect_one(spec, date(2027, 1, 12), get=get, robots=lambda _: True)[0], [])
        self.assertEqual(direct.collect_one(spec, day, get=get, robots=lambda _: False)[0], [])

    def test_rhinoforge_exact_release(self):
        from tools import source_evidence, article_publication_gate
        spec = next(s for s in self.specs if s["kind"] == "huixirhinoforge")
        html = ('<meta name="octolytics-dimension-repository_nwo" content="HUIXI-AI/RhinoForge">'
                '<a aria-current="page" href="/HUIXI-AI/RhinoForge/releases/tag/v1.3.0">tag</a>'
                '<h1 class="title">RhinoForge 1.3.0</h1>'
                '<relative-time datetime="2026-12-13T05:30:36Z"></relative-time>'
                '<div data-test-selector="body-content"><p>发布日期：2026-12-13。本版本只提供源码。</p>'
                '<code>RhinoForge-runtime-v1.2.0</code> business@rhino.auto '
                '6b2400b733a230d16361395707357ea78b4952f2 增加完整 Conda 环境包的制作、校验与部署工具</div>')
        day = date(2026, 12, 15)
        def get(url):
            self.assertEqual(url, spec["indexUrl"])
            return html, {"status": "ok", "http": "200", "curlExit": 0}
        with patch.object(direct, "utc_now", return_value="2026-12-15T05:00:00+00:00"):
            rows, status = direct.collect_one(spec, day, get=get, robots=lambda _: True)
        self.assertEqual(status["accepted"], 1)
        row = rows[0]
        self.assertEqual((row["company"], row["publishedAt"], row["type"]),
                         ("辉羲智能", "2026-12-13", "公司动态"))
        self.assertTrue(direct.verified_company_attribution(row))
        self.assertNotIn("canonicalEventId", row)
        enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
        self.assertEqual(enriched[0]["source"]["level"], "原始材料")
        self.assertEqual(enriched[0]["source"]["evidenceGrade"], "B")
        self.assertEqual(enriched[0]["source"]["sourceRole"], "corroboration")
        self.assertTrue(direct.verified_company_attribution(enriched[0]))
        self.assertEqual(crawler.validate_article(enriched[0]), [])
        self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
        for changed in ("HUIXI-AI", "v1.3.0", "05:30:36", "发布日期", "只提供源码", "6b2400", "business@rhino.auto"):
            self.assertEqual(direct.verify_reviewed_document(spec, html.replace(changed, "other"), day)["status"], "held")
        self.assertEqual(direct.collect_one(spec, day, get=get, robots=lambda _: False)[0], [])
        self.assertEqual(direct.collect_one(spec, date(2027, 1, 28), get=get, robots=lambda _: True)[0], [])

    def test_restructuring_and_capital_change_are_not_financing_rounds(self):
        from tools import source_evidence, article_publication_gate
        from datetime import timedelta
        for kind, stamp, title, expected_type, body, entity, author in (
            ("xinfengsina", "2026-11-10", "000632，重整投资人敲定！", "产业投资",
             "芯峰光电技术（深圳）有限公司（以下简称“芯峰光电”）作为牵头投资人。ST三木与"
             "芯峰光电指定主体福州芯峰光泓投资合伙企业（有限合伙）（以下简称“芯峰光泓”）"
             "签署《福建三木集团股份有限公司重整投资协议》。", "芯峰光电技术（深圳）有限公司", "证券时报e公司"),
            ("sunwodasina", "2026-11-30", "欣旺达动力注册资本增至约168亿元", "公司动态",
             "企查查APP显示，欣旺达动力科技股份有限公司注册资本由159.15亿元增至168.13亿元。",
             "欣旺达动力科技股份有限公司", "滚动播报"),
        ):
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                html = (f'<meta property="article:published_time" content="{stamp} 19:04:57">'
                        f'<meta name="author" content="{author}"><meta property="og:author" content="{author}">'
                        f'<h1 class="art_tit_h1">{title}</h1>'
                        '<section class="art_pic_card art_content">' + body * 4 + '</section>')
                invalid = html.replace(entity, "其他企业")
                def get(url):
                    self.assertEqual(url, spec["indexUrl"])
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                with patch.object(direct, "utc_now", return_value="2026-12-14T23:00:00+00:00"):
                    rows, status = direct.collect_one(spec, date(2026, 12, 14), get=get, robots=lambda _: True)
                self.assertEqual(status["accepted"], 1)
                self.assertEqual(len(rows), 1)
                article = rows[0]
                self.assertEqual(article["publishedAt"], stamp)
                self.assertEqual(article["company"], spec["company"])
                self.assertEqual(article["type"], expected_type)
                self.assertFalse(article_publication_gate.financing_event_supported(article["title"], article["summary"]))
                wrong = html.replace(author, "其他来源", 1)
                self.assertEqual(direct.verify_reviewed_document(spec, wrong, date(2026, 12, 14))["status"], "held")
                self.assertNotIn("eventDate", article)
                self.assertNotIn("canonicalEventId", article)
                self.assertTrue(direct.verified_company_attribution(article))
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                self.assertEqual(enriched[0]["company"], spec["company"])
                self.assertEqual(enriched[0]["source"]["evidenceGrade"], "C")
                self.assertEqual(crawler.validate_article(enriched[0]), [])
                self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
                self.assertEqual(direct.verify_reviewed_document(spec, invalid, date(2026, 12, 14))["status"], "held")
                expiry = date.fromisoformat(stamp) + timedelta(days=46)
                self.assertEqual(direct.collect_one(spec, expiry, get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, self.day, get=get, robots=lambda _: False)[0], [])

    def test_reposted_milestones_require_exact_roles_dates_and_source_scope(self):
        from tools import source_evidence, article_publication_gate
        sunwoda = ('<meta property="article:published_time" content="2026-12-14T07:26:00+08:00">'
                   '<meta name="author" content="南京日报"><meta property="og:author" content="南京日报">'
                   '<h1 class="art_tit_h1">欣旺达动力第三亿颗HEV电芯在宁下线</h1>'
                   '<div class="art_content">南报网讯 12月11日，欣旺达动力第三亿颗HEV（油电混合动力）电芯在南京下线。'
                   '报道涉及南京市欣旺达新能源有限公司（欣旺达动力南京基地）及欣旺达动力副总裁王华文。</div>')
        cells = (("地块编号：", "R2026058"), ("土地位置：", "东陈镇双群社区"),
                 ("出让面积(平方米)：", "13303"), ("规划用途：", "工业"),
                 ("成交时间：", "2026/12/9"), ("竞得单位：", "霖鼎光学（江苏）有限公司"))
        land = ('<meta name="PubDate" content="2026-12-10 12:00:00">'
                '<h2 class="ewb-trade-h">如皋市自然资源和规划局成交公示(R2026058)</h2>'
                '<div class="ewb-trade-info">信息发布时间：2026-12-10 00:00:00 来源：江苏省国土</div>'
                '<div class="ewb-trade-right l"><table>' +
                ''.join(f'<tr><td>{key}</td><td>{value}</td></tr>' for key, value in cells) +
                '</table></div>')
        cases = (
            ("sunwodahevsina", sunwoda, "2026-12-14", "公司动态", "南京日报", "累计下线数量",
             date(2027, 1, 28), date(2027, 1, 29), "欣旺达动力南京基地"),
            ("lindingjiangsu", land, "2026-12-10", "公司动态", "江苏省国土", "竞得如皋市R2026058",
             date(2027, 1, 24), date(2027, 1, 25), "霖鼎光学（江苏）有限公司"),
        )
        for kind, html, stamp, event, origin, scope, last, expired, marker in cases:
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                calls = []
                def get(url):
                    calls.append(url)
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                day = date(2026, 12, 15)
                with patch.object(direct, "utc_now", return_value="2026-12-15T05:00:00+00:00"):
                    rows, status = direct.collect_one(spec, day, get=get, robots=lambda _: True)
                self.assertEqual(status["accepted"], 1)
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                published = article_publication_gate.filter_publishable_articles(enriched)[0]
                self.assertEqual(len(published), 1)
                row = published[0]
                self.assertEqual(crawler.validate_article(row), [])
                self.assertEqual((row["company"], row["publishedAt"], row["type"]), (spec["company"], stamp, event))
                self.assertIn(scope, row["summary"])
                self.assertEqual(row["trackSlugs"], ["track-6l9y0y"])
                self.assertEqual(row["collectionEvidence"]["originHint"], origin)
                self.assertEqual(row["collectionEvidence"]["contentRelation"], "repost")
                self.assertEqual((row["source"]["evidenceGrade"], row["sourceRole"]), ("C", "corroboration"))
                self.assertTrue(direct.verified_company_attribution(row))
                self.assertFalse(direct.verified_company_attribution({**row, "type": "融资"}))
                self.assertFalse(direct.verified_company_attribution({**row, "summary": "待核实"}))
                self.assertFalse(article_publication_gate.financing_event_supported(row["title"], row["summary"]))
                self.assertNotIn("eventDate", row)
                self.assertNotIn("canonicalEventId", row)
                self.assertEqual(direct.verify_reviewed_document(spec, html, last)["status"], "review_candidate")
                self.assertEqual(direct.collect_one(spec, expired, get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, day, get=get, robots=lambda _: False)[0], [])
                self.assertEqual(calls, [spec["indexUrl"]])
                for bad in (html.replace(stamp, "2026-12-01"),
                            html.replace(marker, "其他企业") + f"<script>{marker}</script>"):
                    self.assertEqual(direct.verify_reviewed_document(spec, bad, day)["status"], "held")
        land_spec = next(s for s in self.specs if s["kind"] == "lindingjiangsu")
        for bad in (land.replace("12-10 00:", "12-09 00:"), land.replace("江苏省国土", "其他来源"),
                    land.replace("竞得单位：", "申请单位："), land.replace("13303", "133030"),
                    land.replace("2026/12/9", "2026/12/8"), land.replace("R2026058", "R2026059", 1),
                    land.replace("</table>", "<tr><td>竞得单位：</td><td>其他企业</td></tr></table>"),
                    land + "<table></table>"):
            self.assertEqual(direct.verify_reviewed_document(land_spec, bad, day)["status"], "held")

    def test_houmo_oschina_batch_reuses_reviewed_document_gates(self):
        from tools import source_evidence, article_publication_gate
        houmo_body = "后摩智能完成B轮融资，单笔融资金额高达数十亿元人民币，M50规模化交付。"
        houmo = ('<meta property="article:published_time" content="2026-11-04T10:30:00+08:00">'
                 '<h1 class="newstitle">后摩智能完成数十亿元B轮融资</h1>'
                 '<div class="news-content">' + houmo_body * 4 + '</div>')
        oschina_body = "开源中国完成D轮融资，学大教育、广投资本等多家机构联合投资。"
        oschina = ('<h1>开源中国完成D轮融资</h1><div class="article_resource">'
                   '2026-12-07 14:38:15 分钟 2 阅读需 353 字数</div>'
                   '<div class="article_container">' + oschina_body * 4 + '</div>')
        force_body = "原力无限宣布完成数千万元Pre-B轮融资，由杭州资本独家投资，资金用于AtomBrain研发。"
        force = ('<meta property="article:published_time" content="2026-11-19T10:59:00+08:00">'
                 '<h1 class="newstitle">原力无限（INFIFORCE）完成数千万元Pre-B轮融资，三个月连融四轮</h1>'
                 '<div class="news-content">' + force_body * 4 + '</div>')
        for kind, html, stamp, invalid, expiry in (
            ("forcepedaily", force, "2026-11-19", force.replace("杭州资本", "其他机构"), date(2027, 1, 4)),
            ("houmopedaily", houmo, "2026-11-04", houmo.replace("B轮融资", "C轮融资"), date(2026, 12, 20)),
            ("oschinachinaventure", oschina, "2026-12-07", oschina.replace("学大教育", "其他机构"), date(2027, 1, 22)),
        ):
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                def get(url):
                    self.assertEqual(url, spec["indexUrl"])
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                with patch.object(direct, "utc_now", return_value="2026-12-14T23:00:00+00:00"):
                    rows, status = direct.collect_one(spec, date(2026, 12, 14), get=get, robots=lambda _: True)
                self.assertEqual(status["accepted"], 1)
                self.assertEqual(len(rows), 1)
                article = rows[0]
                self.assertEqual(article["publishedAt"], stamp)
                self.assertEqual(article["company"], spec["company"])
                self.assertEqual(article["type"], "融资")
                self.assertNotIn("eventDate", article)
                self.assertNotIn("canonicalEventId", article)
                self.assertTrue(direct.verified_company_attribution(article))
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                self.assertEqual(enriched[0]["company"], spec["company"])
                self.assertEqual(enriched[0]["source"]["evidenceGrade"], "C")
                self.assertEqual(crawler.validate_article(enriched[0]), [])
                self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
                self.assertEqual(direct.verify_reviewed_document(spec, invalid, date(2026, 12, 14))["status"], "held")
                self.assertEqual(direct.collect_one(spec, expiry, get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, date(2026, 12, 14), get=get, robots=lambda _: False)[0], [])

    def test_reviewed_documents_use_exact_scoped_evidence_without_official_promotion(self):
        from tools import source_evidence, article_publication_gate
        title = "凌川科技完成10亿元B轮融资"
        html = (f'<meta name="ArticleTitle" content="{title}">'
                '<meta name="PubDate" content="2026-11-09 14:30">'
                '<meta name="ContentSource" content="亦城时报">'
                f'<h2>{title}</h2>'
                '<div class="article-info">来源：亦城时报 时间：2026年11月09日 14:30 分享</div>'
                '<div id="div_zhengwen">' + ("凌川科技宣布完成10亿元B轮融资。" * 10) + '</div>')
        spec = next(s for s in self.specs if s["kind"] == "lingchuanbda")
        calls, ledger = [], RawLedger()
        def get(url):
            calls.append(url)
            return html, {"status": "ok", "http": "200", "curlExit": 0}
        with patch.object(direct, "utc_now", return_value="2026-12-05T10:00:00+00:00"):
            rows, status = direct.collect_one(spec, self.day, get=get, robots=lambda _: True, ledger=ledger)
        self.assertEqual(calls, [spec["indexUrl"]])
        self.assertEqual(status["scanScope"], "exact-reviewed-document")
        self.assertNotIn("indexFetch", status)
        self.assertEqual(status["detailAttempted"], 1)
        self.assertEqual(status["accepted"], 1)
        self.assertEqual(len(rows), 1)
        article = rows[0]
        self.assertEqual(article["publishedAt"], "2026-11-09")
        self.assertEqual(article["source"]["evidenceGrade"], "C")
        self.assertTrue(direct.verified_company_attribution(article))
        enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
        self.assertEqual(enriched[0]["company"], "凌川科技")
        self.assertEqual(enriched[0]["source"]["evidenceGrade"], "C")
        self.assertEqual(enriched[0]["sourceRole"], "corroboration")
        self.assertEqual(crawler.validate_article(enriched[0]), [])
        self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
        self.assertNotIn("canonicalEventId", article)
        self.assertNotIn("融资", article["summary"].split("独立融资事件确认")[0].split("公开报道。")[-1])
        self.assertFalse(direct.verified_company_attribution({**article, "publishedAt": "2026-12-05"}))
        with self.assertRaises(ValueError):
            direct.collect_one({**spec, "indexUrl": "https://example.org/"}, self.day, get=get)
        self.assertEqual(direct.collect_one(spec, self.day, get=get, robots=lambda _: False)[0], [])
        self.assertEqual(direct.collect_one(spec, date(2027, 1, 1), get=get, robots=lambda _: True)[0], [])
        self.assertEqual(calls, [spec["indexUrl"]])

    def test_reviewed_investor_document_keeps_participant_report_and_body_gate(self):
        spec = next(s for s in self.specs if s["kind"] == "xinlianzjfh")
        title = "浙江省产业基金直投项目芯联动力完成近20亿元C轮融资"
        html = (f'<div class="t1 f_32 fbd">{title}</div><div class="tim">2026-11-04</div>'
                '<div class="edit">' + ("芯联动力科技（绍兴）有限公司完成近20亿元C轮融资。" * 10) + "</div>")
        with patch.object(direct, "utc_now", return_value="2026-12-05T10:00:00+00:00"):
            rows, status = direct.collect_one(spec, self.day, get=lambda _: (
                html, {"status": "ok", "http": "200", "curlExit": 0}), robots=lambda _: True)
        self.assertEqual(status["accepted"], 1)
        self.assertEqual(rows[0]["collectionEvidence"]["contentRelation"], "participant_report")
        self.assertEqual(rows[0]["source"]["name"], "浙江省创新投资集团")
        self.assertTrue(direct.verified_company_attribution(rows[0]))
        self.assertEqual(direct.collect_one(spec, self.day, get=lambda _: (
            html.replace("2026-11-04", "2026-12-05"), {"status": "ok", "http": "200", "curlExit": 0}), robots=lambda _: True)[0], [])

    def test_moxin_and_hanxu_exact_documents_keep_date_scope_and_grade(self):
        from tools import source_evidence, article_publication_gate
        moxin_title = "墨芯人工智能完成近10亿C+轮融资"
        moxin = ('<meta property="article:published_time" content="2026-11-03T09:08:00+08:00">'
                 '<meta property="article:modified_time" content="2026-11-29T10:00:00+08:00">'
                 f'<h1 id="newstitle">{moxin_title}</h1><div id="news-content">'
                 + "墨芯完成近10亿元人民币C+轮融资，两轮累计融资近20亿元。" * 5 + '</div>')
        hanxu_title = "寒序科技完成数亿元融资"
        hanxu = (f'<meta name="ArticleTitle" content="{hanxu_title}">'
                 '<meta name="PubDate" content="2026-11-13 11:02:00">'
                 f'<h3 id="shareTitle">{hanxu_title}</h3><span class="date">| 日期：2026-11-13</span>'
                 '<div id="articleDiv">'
                 + "寒序科技完成数亿元融资，用于样片验证和量产准备。" * 5 + '</div>')
        for kind, html, track, relation, bad_html, expire in (
            ("moxinpedaily", moxin, "track-jq5v2n", "publisher_report",
             moxin.replace("近10亿元人民币C+轮融资", "近20亿元人民币C+轮融资"), date(2026, 12, 19)),
            ("hanxupku", hanxu, "track-6l9y0y", "university_participant_report",
             hanxu.replace("2026-11-13 11:02:00", "2026-11-14 11:02:00"), date(2026, 12, 29)),
        ):
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                calls, ledger = [], RawLedger()
                def get(url):
                    calls.append(url)
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                with patch.object(direct, "utc_now", return_value="2026-12-13T10:00:00+00:00"):
                    rows, status = direct.collect_one(spec, date(2026, 12, 13), get=get,
                                                     robots=lambda _: True, ledger=ledger)
                self.assertEqual(status["accepted"], 1)
                self.assertEqual(calls, [spec["indexUrl"]])
                self.assertEqual(len(ledger.rows), 1)
                row = rows[0]
                self.assertEqual(row["trackSlugs"], [track])
                self.assertEqual(row["collectionEvidence"]["contentRelation"], relation)
                self.assertEqual(row["collectionEvidence"]["originIndependence"], "unverified")
                self.assertEqual(row["source"]["evidenceGrade"], "C")
                self.assertTrue(direct.verified_company_attribution(row))
                self.assertNotIn("canonicalEventId", row)
                self.assertNotIn("eventDate", row)
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                self.assertEqual(enriched[0]["company"], spec["company"])
                self.assertEqual(enriched[0]["source"]["evidenceGrade"], "C")
                self.assertEqual(enriched[0]["sourceRole"], "corroboration")
                self.assertEqual(crawler.validate_article(enriched[0]), [])
                self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
                self.assertEqual(direct.collect_one(spec, expire, get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, self.day, get=get, robots=lambda _: False)[0], [])
                self.assertEqual(calls, [spec["indexUrl"]])
                self.assertEqual(direct.verify_reviewed_document(spec, bad_html, self.day)["status"], "held")
                other = "track-6l9y0y" if track == "track-jq5v2n" else "track-jq5v2n"
                with self.assertRaises(ValueError):
                    direct.collect_one({**spec, "trackSlug": other}, self.day, get=get)

    def test_landian_tianlian_fixed_originals_respect_expiry_and_attribution(self):
        from tools import source_evidence, article_publication_gate
        cases = (
            ("landianpedaily", "蓝点触控完成数亿元D3轮融资", "2026-11-17",
             "蓝点触控完成数亿元D3轮融资，相关进展以企业披露为准。",
             "D3轮", "D2轮", "track-jq5v2n", date(2027, 1, 2)),
            ("tianlianpedaily", "天链测控完成B+轮融资", "2026-11-02",
             "天链测控完成B+轮融资，火星人领投，财通创新、广科创投参与。",
             "B+轮", "B轮", "track-6l9y0y", date(2026, 12, 18)),
        )
        for kind, title, stamp, body, marker, replacement, track, expiry in cases:
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                html = (f'<meta property="article:published_time" content="{stamp}T09:08:00+08:00">'
                        f'<h1 id="newstitle">{title}</h1><div id="news-content">'
                        + body * 5 + '</div>')
                calls, ledger = [], RawLedger()
                def get(url):
                    calls.append(url)
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                with patch.object(direct, "utc_now", return_value="2026-12-13T10:00:00+00:00"):
                    rows, status = direct.collect_one(spec, date(2026, 12, 13), get=get,
                                                     robots=lambda _: True, ledger=ledger)
                self.assertEqual(status["accepted"], 1)
                self.assertEqual(len(ledger.rows), 1)
                row = rows[0]
                self.assertEqual(row["publishedAt"], stamp)
                self.assertEqual(row["trackSlugs"], [track])
                self.assertTrue(direct.verified_company_attribution(row))
                self.assertEqual(row["collectionEvidence"]["contentRelation"], "publisher_report")
                self.assertEqual(row["collectionEvidence"]["originIndependence"], "unverified")
                self.assertNotIn("eventDate", row)
                self.assertNotIn("canonicalEventId", row)
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                self.assertEqual(enriched[0]["company"], spec["company"])
                self.assertEqual(enriched[0]["source"]["evidenceGrade"], "C")
                self.assertEqual(enriched[0]["sourceRole"], "corroboration")
                self.assertEqual(crawler.validate_article(enriched[0]), [])
                self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
                self.assertEqual(direct.collect_one(spec, expiry, get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, self.day, get=get, robots=lambda _: False)[0], [])
                self.assertEqual(calls, [spec["indexUrl"]])
                self.assertEqual(direct.verify_reviewed_document(spec, html.replace(marker, replacement), self.day)["status"], "held")
                other = "track-6l9y0y" if track == "track-jq5v2n" else "track-jq5v2n"
                with self.assertRaises(ValueError):
                    direct.collect_one({**spec, "trackSlug": other}, self.day, get=get)

    def test_jushi_beichen_fixed_documents_preserve_source_role_and_scoped_evidence(self):
        from tools import source_evidence, article_publication_gate
        jushi_title = "聚时科技完成数亿元人民币股权融资"
        jushi_body = "聚时科技完成数亿元C轮融资，财通资本、益华资本、日联科技、吉力创投。"
        jushi = (f'<h1>{jushi_title}</h1><div class="article_resource">'
                 '2026-11-05 14:02:46 分钟 2 阅读需 351 字数</div>'
                 '<div class="article_container">' + jushi_body * 4 + '</div>')
        beichen_title = "德和衡助力北辰航天完成数千万元天使++轮融资"
        beichen_body = "北辰航天完成数千万元天使++轮融资，德和衡提供法律服务。"
        data = json.dumps({"props": {"article": {"articleTitle": beichen_title,
                           "sendTime": "2026-11-21 11:11:43", "articleBody": beichen_body}}})
        beichen = (f'<div class="print-sub-title">{beichen_title}</div>'
                   '<div class="print-body">' + beichen_body * 5 + '</div>'
                   '<script id="__NEXT_DATA__" type="application/json">' + data + '</script>')
        cases = (
            ("jushichinaventure", jushi, "2026-11-05", "publisher_report",
             jushi.replace("C轮", "B轮"), date(2026, 12, 21)),
            ("beichendeheheng", beichen, "2026-11-21", "transaction_adviser_report",
             beichen.replace(beichen_body * 5, "北辰航天" * 40), date(2027, 1, 6)),
        )
        for kind, html, stamp, relation, bad_html, expiry in cases:
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                calls, ledger = [], RawLedger()
                def get(url):
                    calls.append(url)
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                with patch.object(direct, "utc_now", return_value="2026-12-13T12:00:00+00:00"):
                    rows, status = direct.collect_one(spec, date(2026, 12, 13), get=get,
                                                     robots=lambda _: True, ledger=ledger)
                self.assertEqual(status["accepted"], 1)
                self.assertEqual(len(ledger.rows), 1)
                row = rows[0]
                self.assertEqual(row["publishedAt"], stamp)
                self.assertEqual(row["trackSlugs"], ["track-6l9y0y"])
                self.assertTrue(direct.verified_company_attribution(row))
                self.assertEqual(row["collectionEvidence"]["contentRelation"], relation)
                self.assertEqual(row["collectionEvidence"]["originIndependence"], "unverified")
                self.assertNotIn("eventDate", row)
                self.assertNotIn("canonicalEventId", row)
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                self.assertEqual(enriched[0]["company"], spec["company"])
                self.assertEqual(enriched[0]["source"]["evidenceGrade"], "C")
                self.assertEqual(enriched[0]["sourceRole"], "corroboration")
                self.assertEqual(crawler.validate_article(enriched[0]), [])
                self.assertEqual(len(article_publication_gate.filter_publishable_articles(enriched)[0]), 1)
                self.assertEqual(direct.collect_one(spec, expiry, get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, self.day, get=get, robots=lambda _: False)[0], [])
                self.assertEqual(calls, [spec["indexUrl"]])
                self.assertEqual(direct.verify_reviewed_document(spec, bad_html, self.day)["status"], "held")
        adviser = next(s for s in self.specs if s["kind"] == "beichendeheheng")
        for invalid in (beichen.replace("2026-11-21 11:11:43", "2026-11-22 11:11:43"),
                        beichen.replace('id="__NEXT_DATA__"', 'id="other"'),
                        beichen.replace("print-sub-title", "sidebar"),
                        beichen + '<script id="__NEXT_DATA__">{}</script>',
                        beichen.replace(beichen_body * 5, "<script>" + beichen_body * 5 + "</script>")):
            self.assertEqual(direct.verify_reviewed_document(adviser, invalid, self.day)["status"], "held")

    def test_zhixing_and_nova_fixed_documents_keep_non_round_scope(self):
        from tools import source_evidence, article_publication_gate
        ztitle = "柯力传感：近期投资知行机器人金额仅800万元，取得其1.1976%的股权"
        zbody = "柯力传感近期投资知行机器人金额仅800万元，取得其1.1976%的股权。"
        zhixing = ('<meta property="article:published_time" content="2026-11-24T09:08:00+08:00">'
                   f'<h1 class="art_tit_h1">{ztitle}</h1>'
                   '<div class="art_content">' + zbody * 4 + '</div>')
        ntitle = "科技生态建设｜聚变能源的中国速度，华控基金高层深度调研诺瓦聚变"
        nbody = "诺瓦聚变累计融资24亿元，华控基金此后多轮投资。本次为深度调研。"
        nova = (f'<h1 class="newsDetTit">{ntitle}</h1>'
                '<div class="newsDeTime"><span>发布时间：2026-11-04</span><span>分享：</span></div>'
                '<div class="newsDeBot">' + nbody * 4 + '</div>')
        cases = (
            ("zhixingsina", zhixing, "2026-11-24", "产业投资", "track-6l9y0y",
             "非整轮融资总额", zhixing.replace(zbody * 4, zbody.replace("柯力传感", "其他投资方") * 4),
             date(2027, 1, 8), date(2027, 1, 9)),
            ("novahuacontrol", nova, "2026-11-04", "公司动态", "track-jq5v2n",
             "不是新一轮融资公告", nova.replace(nbody * 4, nbody.replace("诺瓦聚变", "其他企业") * 4),
             date(2026, 12, 19), date(2026, 12, 20)),
        )
        for kind, html, stamp, event_type, track, scope, bad_html, last_day, expired in cases:
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                calls, ledger = [], RawLedger()
                def get(url):
                    calls.append(url)
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                with patch.object(direct, "utc_now", return_value="2026-12-13T12:00:00+00:00"):
                    rows, status = direct.collect_one(spec, date(2026, 12, 13), get=get,
                                                     robots=lambda _: True, ledger=ledger)
                self.assertEqual(status["accepted"], 1)
                self.assertEqual(len(ledger.rows), 1)
                row = rows[0]
                self.assertEqual(row["publishedAt"], stamp)
                self.assertEqual(row["type"], event_type)
                self.assertIn(scope, row["summary"])
                self.assertEqual(row["trackSlugs"], [track])
                self.assertTrue(direct.verified_company_attribution(row))
                self.assertFalse(direct.verified_company_attribution({**row, "type": "融资"}))
                self.assertFalse(direct.verified_company_attribution({**row, "summary": "融资金额待确认"}))
                self.assertEqual(row["collectionEvidence"]["originIndependence"], "unverified")
                self.assertNotIn("eventDate", row)
                self.assertNotIn("canonicalEventId", row)
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                self.assertEqual(enriched[0]["company"], spec["company"])
                self.assertEqual(enriched[0]["source"]["evidenceGrade"], "C")
                self.assertEqual(enriched[0]["sourceRole"], "corroboration")
                self.assertEqual(crawler.validate_article(enriched[0]), [])
                published = article_publication_gate.filter_publishable_articles(enriched)[0]
                self.assertEqual(len(published), 1)
                self.assertEqual(published[0]["type"], event_type)
                self.assertIn(scope, published[0]["summary"])
                self.assertFalse(article_publication_gate.financing_event_supported(
                    published[0]["title"], published[0]["summary"]))
                self.assertEqual(direct.verify_reviewed_document(spec, html, last_day)["status"], "review_candidate")
                self.assertEqual(direct.collect_one(spec, expired, get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, self.day, get=get, robots=lambda _: False)[0], [])
                self.assertEqual(calls, [spec["indexUrl"]])
                self.assertEqual(direct.verify_reviewed_document(spec, bad_html, self.day)["status"], "held")

    def test_signing_technical_session_and_operating_site_reports(self):
        from datetime import timedelta
        from tools import source_evidence, article_publication_gate

        paper = ('<title>长江日报-他们为何择“谷”而栖</title>'
                 '<div style="float:right; line-height: 70px;">长江日报 2026年11月21日 星期六</div>'
                 '<div id="paperSearch">2026年11月21日 星期六</div>'
                 '<h3 id="articlePretitle">8家集成电路企业签约落地武汉</h3>'
                 '<h1 id="articleTitle">他们为何择“谷”而栖</h1>'
                 '<div id="ozoom"><div id="articleContent">长江日报记者陈智 王双双。'
                 '11月20日下午，2026存算一体产业创新发展大会上，'
                 '光谷与大普微、君正股份、华大九天、亿铸科技、微珩启元、梦忆科技、澜昆微、轲越智能8家企业集中签约。'
                 '苏州亿铸智能科技有限公司董事长熊大鹏出席。</div></div>')
        etitle = "SRAM存算一体+HBF+3D DRAM，开辟存储算力新范式"
        eda = (f'<title>{etitle} - 华秋开源硬件社区</title><h1>{etitle}</h1>'
               '<span class="article-author">晶芯观察</span><span class="article-time">2026-11-23 13:54:07</span>'
               '<div class="article-detail">11月12日，由华秋智联举办的《芯灵硬见》技术交流活动中，'
               '九天睿芯黄楚彬介绍了推理架构和SRAM存算+ HBF异构分层新路线。'
               '其中HBF承载 FFN与MoE专家池，讨论负载差异及内存安排。</div>')
        sina = ('<meta name="author" content="21世纪经济报道">'
                '<meta property="og:author" content="21世纪经济报道">'
                '<meta property="article:published_time" content="2026-11-29T10:00:00+08:00">'
                '<h1 class="art_tit_h1">零一万物内江基地投运，李开复介绍业务进展</h1>'
                '<div class="art_content">21世纪经济报道。'
                '11月25日，大模型公司零一万物与四川内江高新区共建的数智产业基地正式启用。'
                '双方合作项目整体规模超过1.5亿元。内江基地由零一万物在当地的子公司运营。'
                '本次发布的是项目启用消息。</div>')
        cases = (
            ("yizhucjrb", paper, "2026-11-21", "商业进展", "C", "长江日报", "集中签约",
             "华大九天、亿铸科技", "8家集成电路企业签约落地武汉", "2026年11月21日"),
            ("jiutianeda", eda, "2026-11-23", "公司动态", "C", "晶芯观察", "分层存储",
             "九天睿芯黄楚彬", "晶芯观察", "2026-11-23"),
            ("yi01sina", sina, "2026-11-29", "公司动态", "C", "21世纪经济报道", "整体规模",
             "共建的数智产业基地正式启用", "21世纪经济报道", "2026-11-29"),
        )
        for kind, html, stamp, event, grade, origin, scope, marker, identity, printed in cases:
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                calls = []
                def get(url):
                    calls.append(url)
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                day = date(2026, 12, 15)
                with patch.object(direct, "utc_now", return_value="2026-12-15T08:00:00+00:00"):
                    rows, status = direct.collect_one(spec, day, get=get, robots=lambda _: True)
                self.assertEqual(status["accepted"], 1)
                enriched = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                published = article_publication_gate.filter_publishable_articles(enriched)[0]
                self.assertEqual(len(published), 1)
                row = published[0]
                self.assertEqual(crawler.validate_article(row), [])
                self.assertTrue(direct.verified_company_attribution(row))
                self.assertEqual(row["company"], spec["company"])
                self.assertEqual(row["trackSlugs"], ["track-jq5v2n"])
                self.assertEqual((row["publishedAt"], row["type"]), (stamp, event))
                self.assertIn(scope, row["summary"])
                self.assertEqual(row["collectionEvidence"]["originHint"], origin)
                self.assertEqual(row["collectionEvidence"]["originIndependence"], "unverified")
                self.assertEqual((row["source"]["evidenceGrade"], row["sourceRole"]), (grade, "corroboration"))
                self.assertNotIn("eventDate", row)
                self.assertNotIn("canonicalEventId", row)
                self.assertFalse(article_publication_gate.financing_event_supported(row["title"], row["summary"]))
                for altered in ({"type": "融资"}, {"company": "其他企业"}, {"summary": "未核实"},
                                {"source": {**row["source"], "evidenceGrade": "A"}}):
                    self.assertFalse(direct.verified_company_attribution({**row, **altered}))
                last = date.fromisoformat(stamp) + timedelta(days=45)
                self.assertEqual(direct.verify_reviewed_document(spec, html, last)["status"], "review_candidate")
                self.assertEqual(direct.collect_one(spec, last + timedelta(days=1), get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, day, get=get, robots=lambda _: False)[0], [])
                self.assertEqual(calls, [spec["indexUrl"]])
                for bad in (html.replace(printed, "2025-01-01", 1),
                            html.replace(identity, "其他", 1),
                            html.replace(marker, "其他") + f'<aside>{marker}</aside><script>{marker}</script>'):
                    self.assertEqual(direct.verify_reviewed_document(spec, bad, day)["status"], "held")

    def test_project_notice_requires_fresh_matching_attachment_and_authority(self):
        from tools import audit_prelisting_direct_evidence as pilot
        from tools import article_publication_gate, source_evidence
        from urllib.parse import urlsplit
        spec = next(s for s in self.specs if s["kind"] == "liangjingstcsm")
        entry = next(x for x in pilot.EVIDENCE if x["url"] == spec["indexUrl"])
        title = entry["markers"][0]
        path = urlsplit(pilot.STCSM_LIST).path
        html = (f'<title>{title}_科技计划项目结果公布_上海市科学技术委员会</title>'
                f'<meta name="ArticleTitle" content="{title}">'
                '<meta name="PubDate" content="2026-11-12 19∶11">'
                f'<div id="ivs_title">{title}</div><div class="xxgk_content_time">'
                '<span id="ivs_date">发布日期：2026-11-12</span><span>文号：沪科〔2026〕324号</span></div>'
                '<div id="ivs_content">各有关单位：经项目申报、形式审查、专家评审、立项公示等程序，'
                '现对有关技术研究等10个项目予以立项，请各项目承担单位做好项目组织实施和管理工作。'
                '上海市科学技术委员会 2026年11月9日'
                f'<a href="{path}">{pilot.STCSM_LABEL}</a></div>')
        day = date(2026, 12, 15)

        def collect(raw=html, when=day, allow=lambda _: True):
            def get(url):
                self.assertEqual(url, spec["indexUrl"])
                return raw, {"status": "ok", "http": "200", "curlExit": 0}
            with patch.object(direct, "utc_now", return_value="2026-12-15T12:00:00+00:00"):
                return direct.collect_one(spec, when, get=get, robots=allow)[0]

        self.assertEqual(pilot.extract_evidence(entry, html)["status"], "attachment-unverified")
        with patch.object(direct, "_stcsm_schedule_digest", return_value=None) as fetch:
            for invalid in (html.replace(path, "/different.pdf"), html.replace("324号", "325号"),
                            html.replace("11-12 19", "11-13 19"), html.replace("10个项目", "1个项目"),
                            html.replace("ivs_content", "sidebar"), html.replace("ivs_title", "other")):
                self.assertEqual(collect(invalid), [])
            self.assertEqual(collect(when=date(2026, 12, 28)), [])
            fetch.assert_not_called()
            self.assertEqual(collect(), [])
            fetch.return_value = "f" * 64
            self.assertEqual(collect(), [])
            fetch.return_value = pilot.STCSM_DIGEST
            rows = collect()
        items = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
        published, *_ = article_publication_gate.filter_publishable_articles(items)
        self.assertEqual(len(published), 1)
        row = published[0]
        self.assertEqual(crawler.validate_article(row), [])
        self.assertTrue(direct.verified_company_attribution(row))
        self.assertEqual(row["source"]["url"], spec["indexUrl"])
        self.assertEqual(row["sourceRole"], "corroboration")
        self.assertEqual(row["company"], "量晶科技")
        self.assertIn("26DZ3008200", row["summary"])
        self.assertNotIn("4591", row["summary"])
        self.assertEqual(row["collectionEvidence"].pop("attachmentSha256"), pilot.STCSM_DIGEST)
        self.assertFalse(direct.verified_company_attribution(row))

    def test_municipal_schedule_transport_is_pinned_and_fails_closed(self):
        import hashlib
        import subprocess
        from tools import audit_prelisting_direct_evidence as pilot
        pdf = b"%PDF-" + b"x" * 120065
        digest = hashlib.sha256(pdf).hexdigest()
        with patch.object(direct.subprocess, "run") as run, patch.object(pilot, "STCSM_DIGEST", digest):
            check = direct._stcsm_schedule_digest
            self.assertIsNone(check(lambda url: {"allowed": False}))
            run.assert_not_called()
            for code, data, trailer in (
                (28, pdf, b"200\tapplication/pdf"), (0, pdf, b"302\tapplication/pdf"),
                (0, pdf, b"200\ttext/html"), (0, pdf[:-1], b"200\tapplication/pdf"),
                (0, pdf[:-1] + b"y", b"200\tapplication/pdf"),
            ):
                run.return_value = subprocess.CompletedProcess([], code, stdout=data + b"\n" + trailer)
                self.assertIsNone(check(lambda _: True))
            run.return_value = subprocess.CompletedProcess([], 0, stdout=pdf + b"\n200\tapplication/pdf")
            self.assertEqual(check(lambda url: {"allowed": url == pilot.STCSM_LIST}), digest)
            self.assertEqual(run.call_args.args[0][-1], pilot.STCSM_LIST)
            self.assertNotIn("--location", run.call_args.args[0])

    def test_reviewed_reports_keep_scoped_dates_entities_and_original_roles(self):
        from datetime import timedelta
        from tools import source_evidence, article_publication_gate

        # Synthetic article fragments reproduce the relevant publisher layouts.
        cases = (
            ("qujingncsti", "2026-11-24", "北京日报", "C", "词元数量", "郑环环", "PublishDate",
             '<meta name="ArticleTitle" content="{title}"><meta name="PubDate" content="2026-11-24 08:20">'
             '<meta name="PublishDate" content="2026-11-24"><meta name="ContentSource" content="北京日报">'
             '<h1>{title}</h1><div class="NewsArticlePubDay">2026-11-24</div>'
             '<div class="dydetail1 mobileNone">发布时间：2026-11-24 信息来源：北京日报</div>'
             '<div class="trs_editor_view">趋境科技副总裁郑环环说，团队根据输入、输出词元的数量计费。'
             '该公司的词元工厂平台连接着北京多区，服务覆盖河北、内蒙古等地的数十个算力中心。本文讨论服务定价和计算资源的分配。</div>'),
            ("qzbsinareg", "2026-11-11", "雷达财经", "C", "注册资本", "智元创新", "雷达财经",
             '<title>{title}_新浪财经</title><meta property="og:title" content="{title}">'
             '<meta property="article:published_time" content="2026-11-11T15:46:44+08:00">'
             '<h1>{title}</h1><span class="source">雷达财经</span><span class="date">2026年11月11日 15:46</span>'
             '<div id="artibody">雷达财经讯，天眼查App显示，无锡泉智博科技有限公司发生工商变更。'
             '登记了智元创新（上海）科技股份有限公司、广东东方精工科技股份有限公司等为股东，'
             '注册资本由约1107.92万人民币增至约1250.35万人民币。</div>'),
            ("bangxinsh", "2026-12-11", "上海市经济和信息化委员会", "B", "公示期", "宽禁带", "ArticleTitle",
             '<title>{title}</title><meta name="ArticleTitle" content="{title}">'
             '<meta name="PubDate" content="2026-12-11 15∶12"><div class="text-tit">{title}'
             '<span id="ivs_date">发布日期：2026-12-11</span></div>'
             '<div id="ivs_content">现将2026年上海市制造业单项冠军企业名单予以公示。'
             '公示时间: 2026年12月11日至12月17日。公示意见可在规定期限内提交。'
             '<table><tr><td>74</td><td>上海邦芯半导体科技有限公司</td><td>宽禁带半导体刻蚀设备</td></tr>'
             '<tr><td>75</td><td>其他企业</td></tr></table></div>'),
            ("mucseit", "2026-12-14", "IT时代网", "C", "援引沐创消息", "无锡沐创", "post-info-warp",
             '<title>{title} - IT时代网</title><h1 class="post-title">{title}</h1>'
             '<meta property="article:published_time" content="2026-12-14T17:20:44+08:00">'
             '<div class="post-info-warp">IT时代网 2026-12-14 17:20:44 321 次</div>'
             '<div class="post-copy-content">IT时代网12月14日消息，沐创方面消息，'
             '2026年国家级专精特新小巨人企业认定结果显示，无锡沐创集成电路设计有限公司入选。'
             '企业介绍了密码安全芯片和智能网络控制器芯片两条产品线。</div>'),
            ("ruiqisuzhou", "2026-11-29", "苏州日报", "C", "人工复核", "瑞启深空科技", "苏州日报",
             '<title>{title}_苏州新闻网</title><div class="title-text">{title}</div>'
             '<div class="arc-info-text">2026-11-29 08:40 来源：苏州日报</div>'
             '<div id="arcBodyText">首席记者刘晓平报道，中国国际高新技术成果交易会在深圳举行。'
             '瑞启深空科技（苏州）有限公司在会上首发“瑞启全时空大图模型”。该模型采用时空GraphRAG，'
             '以便查询遥感结果，并保留人工复核入口。</div>'),
            ("zhuoerjrtzb", "2026-11-07", "金融投资报", "C", "六家企业", "杨贵挺", "1093849.html",
             '<title>{title}---金融投资报电子版</title><h1>{title}</h1>'
             '<p>数字版&emsp;&emsp;<script>showdate("2026年11月07日")</script></p>'
             '<a href="/shtml/jrtzb/20261107/1093849.html">{title}</a>'
             '<p id="page_a">金融投资报记者苏竹青在“芯屏共振”显示驱动芯片产业生态活动采访。'
             '成都中科卓尔智能科技集团有限公司、成都太科光电技术有限责任公司等6家川内重点产业链企业现场集中签约。'
             '中科卓尔品牌公关副总监杨贵挺介绍当地情况。</p>'),
            ("renshinetw", "2026-12-14", "通威集团", "B", "技术标准", "罗昕", "倪玉玲",
             '<title>{title} - 通威集团有限公司</title><section class="article-detail"><div>{title}</div>'
             '<pre class="info">2026-12-14</pre><pre class="info">作者：倪玉玲 安振旺</pre>'
             '<div class="rich-text detail-video-center">第二届光伏CTO峰会暨技术创新大会在成都举办。'
             '仁烁光能CTO罗昕在《钙钛矿单结及叠层技术产业化进展》中介绍了标准化现状。'
             '他认为钙钛矿专属IEC 61215-1-6可靠性标准、BIPV建筑光伏标准与太空光伏标准三大方向亟待建立。'
             '</div></section>'),
        )
        from tools import audit_prelisting_direct_evidence as pilot
        for kind, stamp, origin, grade, scope, marker, identity, fragment in cases:
            with self.subTest(kind=kind):
                spec = next(s for s in self.specs if s["kind"] == kind)
                entry = next(x for x in pilot.EVIDENCE if x["url"] == spec["indexUrl"])
                title = entry["markers"][0]
                html = fragment.format(title=title)
                day = date(2026, 12, 15)
                def get(url):
                    self.assertEqual(url, spec["indexUrl"])
                    return html, {"status": "ok", "http": "200", "curlExit": 0}
                with patch.object(direct, "utc_now", return_value="2026-12-15T10:00:00+00:00"):
                    rows, status = direct.collect_one(spec, day, get=get, robots=lambda _: True)
                self.assertEqual(status["accepted"], 1)
                items = source_evidence.enrich_article_sources(crawler.repair_media_company_attribution(rows))
                published = article_publication_gate.filter_publishable_articles(items)[0]
                self.assertEqual(len(published), 1)
                row = published[0]
                self.assertTrue(direct.verified_company_attribution(row))
                self.assertEqual(crawler.validate_article(row), [])
                self.assertEqual((row["company"], row["title"], row["publishedAt"]), (spec["company"], title, stamp))
                self.assertEqual(row["trackSlugs"], ["track-jq5v2n" if kind == "qujingncsti" else "track-6l9y0y"])
                self.assertEqual((row["source"]["evidenceGrade"], row["sourceRole"]), (grade, "corroboration"))
                self.assertEqual(row["collectionEvidence"]["originHint"], origin)
                self.assertIn(scope, row["summary"])
                self.assertNotIn("eventDate", row)
                self.assertNotIn("canonicalEventId", row)
                self.assertFalse(article_publication_gate.financing_event_supported(row["title"], row["summary"]))
                self.assertFalse(direct.verified_company_attribution({**row, "company": "其他企业"}))
                last = date.fromisoformat(stamp) + timedelta(days=45)
                self.assertEqual(direct.verify_reviewed_document(spec, html, last)["status"], "review_candidate")
                self.assertEqual(direct.collect_one(spec, last + timedelta(days=1), get=get, robots=lambda _: True)[0], [])
                self.assertEqual(direct.collect_one(spec, day, get=get, robots=lambda _: False)[0], [])
                printed = "2026年11月07日" if kind == "zhuoerjrtzb" else stamp
                for bad in (html.replace(printed, "2024-01-01", 1),
                            html.replace(identity, "其他", 1),
                            html.replace(title, "其他标题", 1),
                            html.replace(marker, "其他") + f"<aside>{marker}</aside><script>{marker}</script>"):
                    self.assertNotEqual(bad, html)
                    self.assertEqual(direct.verify_reviewed_document(spec, bad, day)["status"], "held")

    def test_robots_receipt_retries_only_pre_response_transport_errors(self):
        from subprocess import CompletedProcess
        url = direct.REVIEWED_DOCUMENTS["xinlianzjfh"]["url"]
        response = lambda code, http, body=b"", kind=b"text/plain": CompletedProcess(
            [], code, body + b"\n" + http + b"\t" + kind, b"private transport detail")
        with patch.object(direct.subprocess, "run", side_effect=[
                response(28, b"000"), response(0, b"404", b"not found")]) as run:
            sleeps = []
            receipt = direct.reviewed_document_robots_check(url, sleep=sleeps.append)
            self.assertIs(receipt["allowed"], True)
            self.assertEqual(receipt["reason"], "robots-not-found")
            self.assertEqual(sleeps, [1])
            self.assertEqual(run.call_count, 2)
            self.assertEqual([r["http"] for r in receipt["attempts"]], ["000", "404"])
            self.assertEqual([r["curlExit"] for r in receipt["attempts"]], [28, 0])
            self.assertNotIn("private transport detail", json.dumps(receipt))
        with patch.object(direct.subprocess, "run", side_effect=[
                response(6, b"000"), response(28, b"000")]) as run:
            self.assertIs(direct.reviewed_document_robots_check(url, sleep=lambda _: None)["allowed"], False)
            self.assertEqual(run.call_count, 2)
        for code, http, body, kind, reason in (
            (60, b"000", b"", b"", "transport-unverified"),
            (28, b"403", b"", b"text/plain", "transport-unverified"),
            (0, b"403", b"", b"text/plain", "http-not-eligible"),
            (0, b"429", b"", b"text/plain", "http-not-eligible"),
            (0, b"503", b"", b"text/plain", "http-not-eligible"),
            (0, b"302", b"", b"text/plain", "http-not-eligible"),
            (0, b"200", b"<html>challenge</html>", b"text/html", "content-type-unverified"),
            (0, b"200", b"User-agent: *\nDisallow: /", b"text/plain", "robots-disallowed"),
            (0, b"200", b"\xff", b"text/plain", "response-unverified"),
        ):
            with self.subTest(code=code, http=http, reason=reason):
                with patch.object(direct.subprocess, "run", return_value=response(code, http, body, kind)) as run:
                    receipt = direct.reviewed_document_robots_check(url, sleep=lambda _: self.fail("unexpected retry"))
                    self.assertIs(receipt["allowed"], False)
                    self.assertEqual(receipt["reason"], reason)
                    self.assertEqual(run.call_count, 1)
        with patch.object(direct.subprocess, "run") as run:
            self.assertIs(direct.reviewed_document_robots_check("https://example.org/")["allowed"], False)
            run.assert_not_called()

    def test_robots_receipt_stops_document_fetch_and_preserves_attempt_evidence(self):
        spec = next(s for s in self.specs if s["kind"] == "xinlianzjfh")
        receipt = {"allowed": False, "reason": "robots-disallowed", "attempts": [
            {"allowed": False, "reason": "robots-disallowed", "http": "200", "curlExit": 0}]}
        rows, status = direct.collect_one(spec, self.day,
            robots=lambda _: receipt, get=lambda _: self.fail("forbidden document requested"))
        self.assertEqual(rows, [])
        self.assertEqual(status["robotsCheck"], receipt)
        self.assertEqual(status["detailAttempted"], 0)
        self.assertEqual(status["error"], "reviewed-document-robots-unverified-or-disallowed")
        self.assertFalse(status["discoveryComplete"])

    def test_qzb_registered_route_reaches_parser_raw_ledger_and_identity_gate(self):
        spec = next(s for s in self.specs if s["kind"] == "qzb")
        self.assertEqual((spec["company"], spec["family"], spec["sector"], spec["trackSlug"]),
                         ("泉智博", "observation", "机器人", "track-6l9y0y"))
        calls, ledger = [], RawLedger()
        def get(url):
            calls.append(url)
            html = qzb_fixture.index() if url == spec["indexUrl"] else qzb_fixture.detail()
            return html, {"status": "ok", "http": "200"}
        with patch.object(direct, "utc_now", return_value="2026-12-05T10:00:00+00:00"):
            articles, status = direct.collect_one(spec, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(calls, ["https://www.motorevo.cn/news/", qzb_fixture.url()])
        self.assertEqual([status[k] for k in ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted")], [1, 1, 1, 1])
        self.assertEqual(status["scanScope"], "first-index-page-bounded")
        self.assertEqual(status["accepted"], 1)
        article = articles[0]
        self.assertEqual(article["sourceId"], "prelisting-direct-qzb")
        self.assertEqual(article["company"], "泉智博")
        self.assertEqual(crawler.validate_article(article), [])
        self.assertTrue(direct.verified_company_attribution(article))
        self.assertEqual(ledger.rows[0][1]["company_matches"], ["泉智博"])
        self.assertTrue(ledger.rows[0][1]["detail_fetch_succeeded"])
        self.assertEqual(ledger.rows[0][0][3], article["source"]["url"])
        self.assertNotIn("canonicalEventId", article)
        self.assertNotIn("goldEligible", article)
        forged = copy.deepcopy(article)
        forged["source"]["url"] = forged["publicationDateEvidence"]["sourceUrl"] = "https://example.org/news/2026-11-20-1.html"
        self.assertFalse(direct.verified_company_attribution(forged))
        forged = copy.deepcopy(article)
        forged["company"] = "沐创集成电路"
        self.assertFalse(direct.verified_company_attribution(forged))

    def test_qzb_historical_index_creates_no_current_candidate_or_detail_request(self):
        spec = next(s for s in self.specs if s["kind"] == "qzb")
        html = qzb_fixture.index(qzb_fixture.card("2026-06-15", 2) + qzb_fixture.card("2026-05-20", 3))
        calls, ledger = [], RawLedger()
        def get(url):
            calls.append(url)
            self.assertEqual(url, spec["indexUrl"], "old detail must never be requested")
            return html, {"status": "ok", "http": "200"}
        articles, status = direct.collect_one(spec, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual((articles, ledger.rows, calls), ([], [], [spec["indexUrl"]]))
        self.assertEqual(status["status"], "empty")
        self.assertEqual(status["scanScope"], "first-index-page-bounded")
        self.assertTrue(status["discoveryComplete"])
        self.assertEqual(status["indexSummary"]["indexOutsideWindow"], 2)
        self.assertEqual([status[k] for k in ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted", "accepted")], [0, 0, 0, 0, 0])

    def test_thor_detail_date_recovery_is_not_automatic_recency(self):
        spec = next(s for s in self.specs if s["kind"] == "thor")
        detail_url = direct.third.scoped_url("thor", "/about/news_detail/69fab1eda723c74c0dfec468")
        index = ('<div class="_page__news_content__2JB1z">'
                 '<a class="_page__news_item__1H2z7" href="' + detail_url + '">'
                 '2026-12-01 技术活动</a></div>')
        def html(day):
            return ('<div class="_id__details_main__1T892">'
                    '<h3 class="_id__title__2USLj">速显微业务进展</h3>'
                    '<div class="_id__time__7w2ez">发布日期：' + day + '</div>'
                    '<div class="_id__text__3qBLJ">' + "速显微产品研发进展。" * 20
                    + '</div></div>')
        def scan(detail):
            return direct.collect_one(spec, self.day,
                get=lambda url: (index if url == spec["indexUrl"] else detail,
                                 {"status": "ok", "http": "200"}),
                sleep=lambda _: None)
        recent, current_status = scan(html("2026/11/28"))
        self.assertEqual(current_status["indexDateMissing"], 1)
        self.assertEqual(current_status["detailDateRecoveredFromUndatedIndex"], 1)
        self.assertEqual(current_status["detailOutsideWindowCount"], 0)
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]["publicationDateEvidence"]["method"], "detail_only")
        old, historical_status = scan(html("2026/04/28"))
        self.assertEqual(old, [])
        self.assertEqual(historical_status["detailDateRecoveredFromUndatedIndex"], 1)
        self.assertEqual(historical_status["detailOutsideWindowCount"], 1)
        self.assertEqual(historical_status["accepted"], 0)

    def test_actual_details_have_independent_stage_counters_and_raw_identities(self):
        get, calls = self.fetcher()
        ledger = RawLedger()
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(len(calls), 2)
        self.assertEqual([status[k] for k in ("discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted")], [1, 1, 1, 1])
        article = articles[0]
        args, kwargs = ledger.rows[0]
        self.assertEqual(args[3], article["source"]["url"])
        self.assertEqual(args[5]["id"], article["id"])
        self.assertTrue(kwargs["detail_fetch_succeeded"])
        self.assertEqual(kwargs["company_matches"], ["微纳核芯"])
        self.assertEqual(article["publishedAt"], "2026-11-17")
        self.assertNotIn("canonicalEventId", article)
        self.assertNotIn("goldEligible", article)
        self.assertEqual(crawler.validate_article(article), [])

    def test_date_conflict_is_fetched_but_not_accepted(self):
        get, _ = self.fetcher(self.fixture.article.replace("2026-11-17", "2026-11-18"))
        ledger = RawLedger()
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(articles, [])
        self.assertEqual(status["detailFetchSucceeded"], 1)
        self.assertEqual(status["detailParsedAccepted"], 0)
        self.assertEqual(status["status"], "partial")
        self.assertTrue(ledger.rows[0][1]["detail_fetch_succeeded"])

    def test_dated_company_profile_is_not_new_event_news(self):
        get, _ = self.fetcher(self.fixture.article.replace("微纳核芯完成股份制改造", "微纳核芯公司简介"))
        ledger = RawLedger()
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(articles, [])
        self.assertEqual(status["detailFetchSucceeded"], 1)
        self.assertEqual(status["rejectedByReason"], {"evergreen_company_profile": 1})
        self.assertTrue(ledger.rows[0][1]["detail_fetch_succeeded"])
        # Also migrate already ingested profile-like rows at the shared gate.
        checked = direct.legacy.verify("微纳核芯", "nano", {"url": self.fixture.detail, "indexDate": "2026-11-17"}, self.fixture.article, self.day)
        article = direct.make_article(self.nano, checked, "2026-12-05T08:00:00+00:00")
        article["title"] = "微纳核芯公司简介"
        self.assertEqual(crawler.repair_media_company_attribution([article]), [])

    def test_index_failure_is_unknown_discovery_and_never_reads_history(self):
        with patch.object(direct, "discover", side_effect=AssertionError("must not parse history")):
            articles, status = direct.collect_one(self.nano, self.day,
                get=lambda _: (None, {"status": "access_limited", "http": "429"}))
        self.assertEqual(articles, [])
        self.assertEqual(status["status"], "error")
        self.assertFalse(status["discoveryComplete"])
        self.assertEqual(status["detailAttempted"], 0)

    def test_access_limit_immediately_stops_other_details(self):
        rows = [{"url": self.fixture.detail.replace("67", str(i)), "indexDate": "2026-11-17"} for i in (67, 68, 69)]
        calls, ledger = [], RawLedger()
        def get(url):
            calls.append(url)
            return (self.fixture.index, {"status": "ok"}) if len(calls) == 1 else (None, {"status": "access_limited", "http": "429"})
        with patch.object(direct, "discover", return_value=(rows, {"withinWindow": 3, "datedDetailUrls": 3})):
            articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None, ledger=ledger)
        self.assertEqual(articles, [])
        self.assertEqual(len(calls), 2)
        self.assertEqual(status["discovered"], 3)
        self.assertEqual(status["detailAttempted"], 1)
        self.assertEqual([r[1]["detail_fetch_succeeded"] for r in ledger.rows], [False, None, None])

    def test_two_transport_errors_stop_without_retry_storm(self):
        rows = [{"url": self.fixture.detail.replace("67", str(i)), "indexDate": "2026-11-17"} for i in (67, 68, 69)]
        calls = []
        def get(url):
            calls.append(url)
            return (self.fixture.index, {"status": "ok"}) if len(calls) == 1 else (None, {"status": "fetch_error", "http": "500"})
        with patch.object(direct, "discover", return_value=(rows, {"withinWindow": 3, "datedDetailUrls": 3})):
            _, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(len(calls), 3)
        self.assertEqual(status["detailAttempted"], 2)

    def test_outside_window_is_not_downloaded_or_counted_as_current_article(self):
        index = self.fixture.index.replace("2026-11-17", "2026-07-17")
        calls = []
        def get(url):
            calls.append(url)
            return index, {"status": "ok"}
        articles, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(articles, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(status["discovered"], 0)
        self.assertEqual(status["indexSummary"]["outsideWindow"], 1)

    def test_changelog_update_dates_do_not_become_article_dates(self):
        deep = next(s for s in self.specs if s["kind"] == "deep")
        section = {"url": direct.fourth.DEEP + "#时间-2026-12-01", "title": "DeepSeek update", "updateDate": "2026-12-01",
                   "bodySha256": "a" * 64, "htmlSha256": "b" * 64, "receiptType": "official_dated_changelog_section"}
        with patch.object(direct.fourth, "deep_sections", return_value=([section], {"status": "complete_bounded_scan"})):
            articles, status = direct.collect_one(deep, self.day, get=lambda _: ("new fetched HTML", {"status": "ok"}))
        self.assertEqual(articles, [])
        self.assertFalse(status["articleEligible"])
        self.assertEqual(status["datedSectionCount"], 1)
        self.assertEqual(status["accepted"], 0)
        self.assertNotIn("publishedAt", status["datedSections"][0])
        self.assertIn("#时间", status["datedSections"][0]["url"])

    def test_repost_is_not_marked_independent_or_primary(self):
        get, _ = self.fetcher()
        articles, _ = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        verified = direct.legacy.verify("微纳核芯", "nano", {"url": self.fixture.detail, "indexDate": "2026-11-17"}, self.fixture.article, self.day)
        verified["originHint"] = "已注明的媒体"
        article = direct.make_article(self.nano, verified, direct.utc_now())
        self.assertEqual(article["source"]["sourceRole"], "corroboration")
        self.assertEqual(article["collectionEvidence"]["contentRelation"], "repost")
        self.assertEqual(article["collectionEvidence"]["originIndependence"], "unverified")

    def test_repeated_fresh_requests_keep_stable_id_and_last_good_history(self):
        get, calls = self.fetcher()
        first, status = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        second, _ = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(len(calls), 4)
        self.assertEqual(first[0]["id"], second[0]["id"])
        previous = copy.deepcopy(first[0])
        previous["id"] += "-old"
        previous["title"] += "旧动态"
        previous["source"]["url"] += "0"
        status["status"] = "partial"
        merged = crawler.replace_source_batches([previous], first, [status])
        self.assertEqual(len(merged), 2)
        self.assertEqual(len(crawler.replace_source_batches(merged, second, [status])), 2)

    def test_explicit_disable_still_removes_source(self):
        get, _ = self.fetcher()
        rows, _ = direct.collect_one(self.nano, self.day, get=get, sleep=lambda _: None)
        self.assertEqual(crawler.replace_source_batches(rows, [], [{"id": self.nano["id"], "status": "disabled"}]), [])

    def test_full_and_frequent_enter_same_production_adapter(self):
        for source in ("all", "news", "company"):
            self.assertIn("prelisting", crawler._selected_groups(source))
        self.assertEqual(crawler._selected_groups("prelisting"), ("prelisting",))
        self.assertNotIn("prelisting", crawler._selected_groups("papers"))


if __name__ == "__main__":
    unittest.main()
