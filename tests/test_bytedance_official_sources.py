from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools import bytedance_official_sources as target
from tools import crawl_articles as native
from tools import crawl_official_companies as official
from tools import validate_bytedance_official_live as live
from tools.core_official_adapters import CORE_OFFICIAL_SOURCES


def spec(slug: str, name: str) -> official.CompanySpec:
    homepage = {
        "bytedance": "https://www.bytedance.com/zh/",
        "doubao": "https://www.doubao.com/about",
        "volcengine": "https://www.volcengine.com/",
    }[slug]
    return official.CompanySpec(
        slug=slug,
        name=name,
        region="中国",
        sector="AI / AGI",
        homepage=homepage,
        news_urls=(homepage,),
        sitemap_urls=(),
        aliases=(),
        entity_aliases=(name,),
        article_url_patterns=(),
        require_entity_match=False,
        max_items=8,
        max_candidate_links=12,
        max_age_days=3650,
        request_timeout=10,
    )


def router_page(loader_data: dict) -> str:
    return (
        "<html><script>window._ROUTER_DATA = "
        + json.dumps({"loaderData": loader_data}, ensure_ascii=False)
        + ";</script></html>"
    )


class ByteDanceOfficialSourcesTests(unittest.TestCase):
    def assert_paths_agree(self, slug, name, index, url, detail, date):
        source = native.NewsSource(**next(row for row in CORE_OFFICIAL_SOURCES if row["id"] == slug))
        pages = {source.index_url: index, url: detail}
        with patch.object(native, "fetch_text", side_effect=lambda link, ua: pages[link]) as fetch:
            rows, _ = native.crawl_news_source(source, "test")
        self.assertEqual(fetch.call_count, 2)
        with patch.object(official, "fetch_text", return_value=index):
            structured, _ = target.crawl_structured_company(spec(slug, name), "test", official)
        self.assertEqual((len(rows), len(structured)), (1, 1))
        for row in rows + structured:
            self.assertEqual((row["source"]["url"], row["publishedAt"]), (url, date))
        for first, second in ((rows, structured), (structured, rows)):
            self.assertEqual(len(native.merge_articles(first, second)), 1)
        return source

    def test_native_newsroom_keeps_locale_and_only_heading_date(self):
        index = (
            '<article><h2><a href="/newsroom/anniversary">字节跳动公布十周年活动</a></h2>'
            '<p class="meta-one"><span>2026年9月25日</span></p></article>'
            '<a href="/newsroom/anniversary?locale=zh">详情</a>'
            '<a href="/newsroom/off-topic?locale=en">其他语言</a>'
            '<a href="/newsroom/unrelated/nested">其他路径</a>'
        )
        url = "https://www.bytedance.com/newsroom/anniversary?locale=zh"
        detail = (
            '<h1>字节跳动公布十周年活动</h1><p class="articleMeta-abc">2026年9月25日</p>'
            '<p>第一届活动于2016年9月25日举行。</p>'
        )
        source = self.assert_paths_agree("bytedance", "字节跳动", index, url, detail, "2026-09-25")
        for body in (detail.replace("articleMeta-", "other-"), detail.replace("2026年", "2999年"),
                     detail.replace("</h1>", "</h1><hr>"), detail + detail):
            self.assertIsNone(native.parse_news_article(source, url, body))

    def test_seed_alias_merge_requires_matching_blog_detail(self):
        record = {
            "ArticleMeta": {"ArticleType": 2, "PublishDate": 1785859200000},
            "ArticleSubContentZh": {"TitleKey": "测试-模型", "Title": "豆包模型测试正式发布"},
            "ArticleSubContentEn": {"TitleKey": "demo-model"},
        }
        index = (
            '<a href="/zh/blog/测试-模型?view_from=content_recommend">中文</a>'
            '<a href="/zh/blog/demo-model">同一篇</a>'
            '<a href="/zh/blog/unknown">无法核对</a>'
            + router_page({"(locale$)/research/page": {"blogFeeds": {"models": [record]}}})
        )
        url = "https://seed.bytedance.com/zh/blog/demo-model"
        detail = (
            '<h1>豆包模型测试正式发布</h1><p>2026年8月7日</p>'
            + router_page({"(locale$)/blog/(id)/page": {"data": {"article": {"SubArticle": record}}}})
        )
        source = self.assert_paths_agree("doubao", "豆包", index, url, detail, "2026-08-05")
        for body in (detail.replace("PublishDate", "UpdateTime"),
                     detail.replace("demo-model", "other-model"),
                     detail.replace('"ArticleType": 2', '"ArticleType": 1')):
            self.assertIsNone(native.parse_news_article(source, url, body))

    def test_newsroom_requires_same_card_headline_and_publication_date(self) -> None:
        card = (
            '<article><h2><a href="/newsroom/doubao-work">字节跳动发布豆包工作</a></h2>'
            '<p class="meta-p0hvPO"><span>2026年8月25日</span>'
            '<a href="https://other.example/">外部链接</a></p>'
            '<p class="articleSummary-rD5uSn">项目于2026年1月1日启动。</p></article>'
        )
        body = (
            card + card
            + card.replace("/newsroom/doubao-work", "https://other.example/newsroom/x")
            + card.replace("/newsroom/doubao-work", "/newsroom/../other")
            + card.replace("2026年8月25日", "2099年1月1日")
            + card.replace("2026年8月25日", "2026年2月31日")
            + card.replace("2026年8月25日", "更新时间")
            + card.replace("</h2>", "</h2></article><article>")
        )
        with patch.object(official, "fetch_text", return_value=body) as fetch:
            articles, status = target.crawl_structured_company(
                spec("bytedance", "字节跳动"), "ua", official
            )
        fetch.assert_called_once_with(
            "https://www.bytedance.com/newsroom?locale=zh", "ua", timeout=10, attempts=2
        )
        self.assertEqual((status["accepted"], status["transportRequests"]), (1, 1))
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["publishedAt"], "2026-08-25")
        url = articles[0]["source"]["url"]
        self.assertEqual(url, "https://www.bytedance.com/newsroom/doubao-work?locale=zh")
        self.assertTrue(live._matches_original(url, *live.EXPECTED["bytedance"]))
        for invalid in (
            url.replace("www.", "other."),
            url.replace("doubao-work", ""),
            url.replace("doubao-work", "nested/path"),
            url + "&next=other",
        ):
            self.assertFalse(live._matches_original(invalid, *live.EXPECTED["bytedance"]))

    def test_seed_grouped_blogs_only_use_model_and_research_publications(self) -> None:
        def item(slug, kind=2, published=1785859200000):
            return {
                "ArticleMeta": {"ArticleType": kind, "PublishDate": published,
                                "UpdateTime": 1785859200000},
                "ArticleSubContentZh": {"Title": "豆包 Seed 团队发布技术博客"},
                "ArticleSubContentEn": {"TitleKey": slug},
            }

        body = router_page({"(locale$)/research/page": {
            "article_list": [item("paper")],
            "blogFeeds": {
                "models": [item("model"), item("not-blog", kind=1), None],
                "research": [item("study"), item("model"), item("undated", published=None)],
                "other": [item("other")],
            },
        }})
        rows = target.parse_doubao_seed_page(body, spec("doubao", "豆包"), official)
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["publishedAt"] for row in rows}, {"2026-08-05"})
        self.assertEqual(
            {row["source"]["url"] for row in rows},
            {"https://seed.bytedance.com/zh/blog/model", "https://seed.bytedance.com/zh/blog/study"},
        )
        self.assertEqual(target._structured_record_count("doubao", body), 4)

    def test_replacement_research_page_uses_blogs_not_papers(self) -> None:
        blog = {
            "ArticleMeta": {"ArticleType": 2, "PublishDate": 1785859200000},
            "ArticleSubContentZh": {"Title": "SeedRealtime 大模型发布", "Abstract": "音视频交互模型。", "TitleKey": "中文路径"},
            "ArticleSubContentEn": {"TitleKey": "seedrealtime-released"},
        }
        paper = {**blog, "ArticleMeta": {"ArticleType": 1, "PublishDate": 1785859200000}}
        body = router_page({"(locale$)/research/page": {"article_list": [paper], "feedList": [blog, paper]}})
        rows = target.parse_doubao_seed_page(body, spec("doubao", "豆包"), official)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source"]["url"], "https://seed.bytedance.com/zh/blog/seedrealtime-released")
        self.assertEqual(rows[0]["publishedAt"], "2026-08-05")
        self.assertEqual(target._structured_record_count("doubao", body), 1)
        no_blog = router_page({"(locale$)/research/page": {"article_list": [paper], "feedList": []}})
        self.assertEqual(target.parse_doubao_seed_page(no_blog, spec("doubao", "豆包"), official), [])

    def test_parse_bytedance_public_article_api(self) -> None:
        body = json.dumps(
            {
                "statusCode": 0,
                "data": {
                    "data": [
                        {
                            "_id": "article-1",
                            "published": 1752969600000,
                            "title": "字节跳动发布企业社会责任报告",
                            "abstract": "报告披露年度社会责任实践。",
                        }
                    ],
                    "total": 1,
                },
            },
            ensure_ascii=False,
        )

        articles = target.parse_bytedance_payload(
            body, spec("bytedance", "字节跳动"), official
        )

        self.assertEqual(len(articles), 1)
        article = articles[0]
        self.assertEqual(article["sourceId"], "official-bytedance")
        self.assertEqual(article["companySlug"], "bytedance")
        self.assertEqual(article["source"]["platform"], "字节跳动官网")
        self.assertEqual(
            article["source"]["url"],
            "https://www.bytedance.com/zh/news/article-1",
        )

    def test_parse_doubao_seed_router_data(self) -> None:
        body = router_page(
            {
                "(locale$)/blog/page": {
                    "article_list": [
                        {
                            "ArticleMeta": {
                                "PublishDate": 1752969600000,
                                "ResearchArea": [
                                    {"ResearchAreaNameZh": "模型发布"}
                                ],
                            },
                            "ArticleSubContentZh": {
                                "Title": "豆包 Seed 新模型发布",
                                "Abstract": "面向多模态理解与生成。",
                                "TitleKey": "豆包-seed-新模型发布",
                            },
                        }
                    ]
                }
            }
        )

        articles = target.parse_doubao_seed_page(
            body, spec("doubao", "豆包"), official
        )

        self.assertEqual(len(articles), 1)
        article = articles[0]
        self.assertEqual(article["type"], "产品发布")
        self.assertEqual(article["source"]["platform"], "豆包 Seed")
        self.assertTrue(
            article["source"]["url"].startswith(
                "https://seed.bytedance.com/zh/blog/"
            )
        )

    def test_parse_volcengine_router_data_and_deduplicate_banner(self) -> None:
        body = router_page(
            {
                "__ssr_without_user/news/page": {
                    "banner": [
                        {
                            "title": "火山引擎方舟发布新能力",
                            "category": "产品迭代",
                            "tag": "机器学习",
                            "date": "2025-10-16",
                            "link": "https://www.volcengine.com/news/detail/23",
                        }
                    ],
                    "listOnlineArticle": {
                        "List": [
                            {
                                "DocumentID": 23,
                                "Title": "火山引擎方舟发布新能力",
                                "VersionTitle": "火山引擎方舟发布新能力",
                                "CreatedTime": "2025-10-16T09:00:00+08:00",
                                "TagName": "产品迭代",
                                "CategoryCodeName": "机器学习",
                            },
                            {
                                "DocumentID": 24,
                                "Title": "豆包大模型服务升级",
                                "CreatedTime": "2025-10-17T09:00:00+08:00",
                                "TagName": "新功能",
                                "CategoryCodeName": "机器学习",
                            },
                        ]
                    },
                }
            }
        )

        articles = target.parse_volcengine_page(
            body, spec("volcengine", "火山引擎"), official
        )

        self.assertEqual(len(articles), 2)
        self.assertEqual(target._structured_record_count("volcengine", body), 3)
        self.assertEqual(
            {article["source"]["url"] for article in articles},
            {
                "https://www.volcengine.com/news/detail/23",
                "https://www.volcengine.com/news/detail/24",
            },
        )
        self.assertTrue(
            all(
                article["source"]["platform"] == "火山引擎发布中心"
                for article in articles
            )
        )

    def test_status_keeps_transport_requests_separate_from_record_scan_counts(self) -> None:
        status = target._status(
            spec("volcengine", "火山引擎"),
            accepted=8,
            scanned=1,
            failed=0,
            platform="火山引擎发布中心",
            transport_requests=1,
        )

        self.assertEqual(status["accepted"], 8)
        self.assertEqual(status["scanned"], 8)
        self.assertEqual(status["transportRequests"], 1)
        self.assertLessEqual(status["accepted"], status["scanned"])

    def test_install_routes_only_supported_slugs(self) -> None:
        original = Mock(return_value=([{"id": "generic"}], {"status": "ok"}))
        original._bytedance_structured_sources = False
        module = SimpleNamespace(crawl_company=original)
        structured = Mock(return_value=([{"id": "structured"}], {"status": "ok"}))

        target.install(module)
        with unittest.mock.patch.object(
            target, "crawl_structured_company", structured
        ):
            supported = module.crawl_company(spec("doubao", "豆包"), "ua")
            generic_spec = spec("bytedance", "字节跳动")
            object.__setattr__(generic_spec, "slug", "other")
            generic = module.crawl_company(generic_spec, "ua")

        self.assertEqual(supported[0][0]["id"], "structured")
        self.assertEqual(generic[0][0]["id"], "generic")
        structured.assert_called_once()
        original.assert_called_once()


if __name__ == "__main__":
    unittest.main()
