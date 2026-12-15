#!/usr/bin/env python3
"""Structured official-source adapters for ByteDance, Doubao Seed and Volcengine.

ByteDance publishes server-rendered Chinese newsroom cards. Doubao Seed and
Volcengine embed ``window._ROUTER_DATA``. All three are public first-party sources.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any, Callable, Sequence
from urllib.parse import quote


BYTEDANCE_SLUG = "bytedance"
DOUBAO_SLUG = "doubao"
VOLCENGINE_SLUG = "volcengine"
SUPPORTED_SLUGS = {BYTEDANCE_SLUG, DOUBAO_SLUG, VOLCENGINE_SLUG}

BYTEDANCE_NEWSROOM_URL = "https://www.bytedance.com/newsroom?locale=zh"
DOUBAO_SEED_BLOG_URL = "https://seed.bytedance.com/zh/research"
VOLCENGINE_NEWS_URL = "https://www.volcengine.com/news"


def extract_router_data(body: str) -> dict[str, Any]:
    """Decode the JSON object assigned to ``window._ROUTER_DATA``."""

    marker = "window._ROUTER_DATA"
    start = body.find(marker)
    if start < 0:
        raise ValueError("official page did not expose window._ROUTER_DATA")
    assignment = body.find("=", start + len(marker))
    if assignment < 0:
        raise ValueError("official page ROUTER_DATA assignment is malformed")
    payload = body[assignment + 1 :].lstrip()
    value, _ = json.JSONDecoder().raw_decode(payload)
    if not isinstance(value, dict):
        raise ValueError("official page ROUTER_DATA is not an object")
    return value


def _clean(official: Any, value: Any, limit: int) -> str:
    return official.clean_text(str(value or ""))[:limit]


def _published_at(official: Any, value: Any) -> str | None:
    return official.normalize_date(value)


def _inside_age_window(published_at: str, max_age_days: int) -> bool:
    try:
        published = date.fromisoformat(published_at)
    except ValueError:
        return False
    return published >= datetime.now(UTC).date() - timedelta(days=max_age_days)


def _build_article(
    official: Any,
    spec: Any,
    *,
    title: Any,
    summary: Any,
    published: Any,
    url: str,
    platform: str,
    forced_type: str | None = None,
) -> dict[str, Any] | None:
    clean_title = _clean(official, title, 220)
    clean_summary = _clean(official, summary, 500)
    published_at = _published_at(official, published)
    if not clean_title or len(clean_title) < 6 or not published_at:
        return None
    if not _inside_age_window(published_at, int(spec.max_age_days)):
        return None
    if not clean_summary:
        clean_summary = f"{spec.name} 发布“{clean_title}”；完整内容见官方原文。"
    event_type, importance = official.infer_event_type(
        clean_title,
        clean_summary,
        forced_type=forced_type,
    )
    canonical_url = official.normalize_url(url)
    return {
        "id": official.article_id(spec.source_id, canonical_url),
        "sourceId": spec.source_id,
        "title": clean_title,
        "summary": clean_summary,
        "type": event_type,
        "region": spec.region,
        "sector": spec.sector,
        "company": spec.name,
        "companySlug": spec.slug,
        "publishedAt": published_at,
        "importance": max(importance, 80),
        "source": official._source(
            spec.name,
            canonical_url,
            "官方披露",
            platform,
        ),
    }


def _deduplicate_and_limit(
    articles: Sequence[dict[str, Any]], limit: int
) -> list[dict[str, Any]]:
    by_url: dict[str, dict[str, Any]] = {}
    for article in articles:
        source = article.get("source") if isinstance(article.get("source"), dict) else {}
        key = str(source.get("url", "")) or str(article.get("id", ""))
        if key:
            by_url[key] = article
    return sorted(
        by_url.values(),
        key=lambda item: (
            str(item.get("publishedAt", "")),
            int(item.get("importance", 0) or 0),
            str(item.get("id", "")),
        ),
        reverse=True,
    )[: max(1, limit)]


def _newsroom_records(body: str) -> list[dict[str, str]]:
    """Bind each headline to its own adjacent publication metadata and summary."""
    records = []
    for card in re.findall(r"<article\b[^>]*>(.*?)</article>", body, re.S):
        headline = re.search(
            r'<h2>\s*<a href="(/newsroom/[a-z0-9]+(?:-[a-z0-9]+)*)">([^<]+)</a>\s*</h2>'
            r'\s*<p class="meta-[\w-]+">\s*<span>(\d{4}年\d{1,2}月\d{1,2}日)</span>',
            card,
        )
        if not headline:
            continue
        path, title, published = headline.groups()
        summary = re.search(r'<p class="articleSummary-[\w-]+">([^<]+)</p>', card)
        records.append({
            "url": f"https://www.bytedance.com{path}?locale=zh",
            "title": title,
            "summary": summary.group(1) if summary else "",
            "published": published,
        })
    return records


def parse_bytedance_newsroom(
    body: str, spec: Any, official: Any
) -> list[dict[str, Any]]:
    articles = []
    for record in _newsroom_records(body):
        article = _build_article(official, spec, **record, platform="字节跳动官网")
        if article:
            articles.append(article)
    return _deduplicate_and_limit(articles, spec.max_items)


def parse_bytedance_payload(
    body: str, spec: Any, official: Any
) -> list[dict[str, Any]]:
    """Read archived article API fixtures. Live collection uses the newsroom."""
    payload = json.loads(body)
    container = payload.get("data") if isinstance(payload, dict) else None
    records = container.get("data", []) if isinstance(container, dict) else []
    articles: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        identity = _clean(official, record.get("theme") or record.get("_id"), 160)
        if not identity:
            continue
        article = _build_article(
            official,
            spec,
            title=record.get("title"),
            summary=record.get("abstract"),
            published=record.get("published"),
            url=f"https://www.bytedance.com/zh/news/{quote(identity, safe='-._~')}",
            platform="字节跳动官网",
        )
        if article:
            articles.append(article)
    return _deduplicate_and_limit(articles, spec.max_items)


def _seed_forced_type(record: dict[str, Any]) -> str | None:
    metadata = record.get("ArticleMeta")
    metadata = metadata if isinstance(metadata, dict) else {}
    areas = metadata.get("ResearchArea")
    areas = areas if isinstance(areas, list) else []
    labels = " ".join(
        str(area.get("ResearchAreaNameZh", ""))
        for area in areas
        if isinstance(area, dict)
    )
    if "研究" in labels:
        return "技术突破"
    if "模型发布" in labels:
        return "产品发布"
    return None


def _seed_blog_records(body: str) -> tuple[list[dict[str, Any]], bool]:
    """Read the legacy blog or the verified replacement research-page blog feed.

    The research page's article_list contains papers. Only the dedicated
    blogFeeds categories and the previous feedList contain blog posts.
    """
    router_data = extract_router_data(body)
    loader_data = router_data.get("loaderData")
    loader_data = loader_data if isinstance(loader_data, dict) else {}
    research = loader_data.get("(locale$)/research/page")
    if isinstance(research, dict):
        groups = research.get("blogFeeds")
        if isinstance(groups, dict):
            blogs = [row for key in ("models", "research")
                     if isinstance(groups.get(key), list) for row in groups[key]]
        else:
            blogs = research.get("feedList")
        if not isinstance(blogs, list):
            return [], True
        return [row for row in blogs if isinstance(row, dict)
                and isinstance(row.get("ArticleMeta"), dict)
                and row["ArticleMeta"].get("ArticleType") == 2], True
    page = loader_data.get("(locale$)/blog/page")
    page = page if isinstance(page, dict) else {}
    records = page.get("article_list")
    return [row for row in records if isinstance(row, dict)] if isinstance(records, list) else [], False


def _seed_publication_date(value: Any) -> Any:
    # Seed's observed CMS timestamps encode midnight China time (e.g. the
    # 2026-08-05 blog is 1785859200000), not the preceding UTC calendar date.
    # Only the source's PublishDate is used; UpdateTime is never substituted.
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            seconds = value / 1000 if value > 100_000_000_000 else value
            return datetime.fromtimestamp(seconds, timezone(timedelta(hours=8))).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    return value


def seed_blog_aliases(body: str) -> dict[str, str]:
    """Resolve visible research-page links to the same first-party blog slugs."""
    records, use_english = _seed_blog_records(body)
    aliases: dict[str, set[str]] = {}
    if not use_english:
        return {}
    for record in records:
        zh, en = record.get("ArticleSubContentZh"), record.get("ArticleSubContentEn")
        if not isinstance(zh, dict) or not isinstance(en, dict):
            continue
        key = str(en.get("TitleKey") or "")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key):
            continue
        for slug in (zh.get("TitleKey"), key):
            if isinstance(slug, str) and re.fullmatch(r"[\w-]+", slug):
                aliases.setdefault(slug, set()).add(key)
    return {slug: next(iter(keys)) for slug, keys in aliases.items() if len(keys) == 1}


def seed_blog_detail_date(body: str, url: str) -> Any:
    """Use the fetched blog's own CMS publication date only for its exact slug."""
    try:
        node = extract_router_data(body)
    except ValueError:
        return None
    for name in ("loaderData", "(locale$)/blog/(id)/page", "data", "article", "SubArticle"):
        node = node.get(name)
        if not isinstance(node, dict):
            return None
    meta, english = node.get("ArticleMeta"), node.get("ArticleSubContentEn")
    if not isinstance(meta, dict) or meta.get("ArticleType") != 2 or not isinstance(english, dict):
        return None
    key = str(english.get("TitleKey") or "")
    if (re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key)
            and url == f"https://seed.bytedance.com/zh/blog/{key}"):
        return _seed_publication_date(meta.get("PublishDate"))
    return None


def parse_doubao_seed_page(
    body: str, spec: Any, official: Any
) -> list[dict[str, Any]]:
    records, canonical_english_slug = _seed_blog_records(body)
    articles: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        metadata = record.get("ArticleMeta")
        metadata = metadata if isinstance(metadata, dict) else {}
        content = record.get("ArticleSubContentZh")
        if not isinstance(content, dict) or not content.get("Title"):
            content = record.get("ArticleSubContentEn")
        content = content if isinstance(content, dict) else {}
        title_key = _clean(official, content.get("TitleKey"), 320)
        if canonical_english_slug:
            english = record.get("ArticleSubContentEn")
            english = english if isinstance(english, dict) else {}
            title_key = _clean(official, english.get("TitleKey"), 320) or title_key
        if not title_key:
            continue
        article = _build_article(
            official,
            spec,
            title=content.get("Title"),
            summary=content.get("Abstract"),
            published=_seed_publication_date(metadata.get("PublishDate")),
            url=(
                "https://seed.bytedance.com/zh/blog/"
                f"{quote(title_key, safe='-._~')}"
            ),
            platform="豆包 Seed",
            forced_type=_seed_forced_type(record),
        )
        if article:
            articles.append(article)
    return _deduplicate_and_limit(articles, spec.max_items)


def _volcengine_page(body: str) -> dict[str, Any]:
    router_data = extract_router_data(body)
    loader_data = router_data.get("loaderData")
    loader_data = loader_data if isinstance(loader_data, dict) else {}
    page = loader_data.get("__ssr_without_user/news/page")
    return page if isinstance(page, dict) else {}


def parse_volcengine_page(
    body: str, spec: Any, official: Any
) -> list[dict[str, Any]]:
    page = _volcengine_page(body)
    articles: list[dict[str, Any]] = []

    banners = page.get("banner")
    banners = banners if isinstance(banners, list) else []
    for record in banners:
        if not isinstance(record, dict):
            continue
        link = _clean(official, record.get("link"), 500)
        if not link.startswith("https://www.volcengine.com/news/detail/"):
            continue
        summary = " · ".join(
            value
            for value in (
                _clean(official, record.get("category"), 80),
                _clean(official, record.get("tag"), 80),
            )
            if value
        )
        article = _build_article(
            official,
            spec,
            title=record.get("title"),
            summary=summary,
            published=record.get("date"),
            url=link,
            platform="火山引擎发布中心",
        )
        if article:
            articles.append(article)

    online = page.get("listOnlineArticle")
    online = online if isinstance(online, dict) else {}
    records = online.get("List")
    records = records if isinstance(records, list) else []
    for record in records:
        if not isinstance(record, dict):
            continue
        document_id = record.get("DocumentID")
        if not isinstance(document_id, int) and not str(document_id or "").isdigit():
            continue
        summary = _clean(official, record.get("Summary"), 500)
        if not summary:
            summary = " · ".join(
                value
                for value in (
                    _clean(official, record.get("TagName"), 80),
                    _clean(official, record.get("CategoryCodeName"), 80),
                )
                if value
            )
        article = _build_article(
            official,
            spec,
            title=record.get("VersionTitle") or record.get("Title"),
            summary=summary,
            published=record.get("CreatedTime") or record.get("UpdatedTime"),
            url=f"https://www.volcengine.com/news/detail/{document_id}",
            platform="火山引擎发布中心",
        )
        if article:
            articles.append(article)

    return _deduplicate_and_limit(articles, spec.max_items)


def _structured_record_count(slug: str, body: str) -> int:
    """Count article records evaluated inside one structured transport payload."""

    if slug == BYTEDANCE_SLUG:
        return len(_newsroom_records(body))
    if slug == DOUBAO_SLUG:
        return len(_seed_blog_records(body)[0])
    if slug == VOLCENGINE_SLUG:
        page = _volcengine_page(body)
        banners = page.get("banner")
        banners = banners if isinstance(banners, list) else []
        online = page.get("listOnlineArticle")
        online = online if isinstance(online, dict) else {}
        records = online.get("List")
        records = records if isinstance(records, list) else []
        return sum(1 for record in (*banners, *records) if isinstance(record, dict))
    return 0


def _status(
    spec: Any,
    *,
    accepted: int,
    scanned: int,
    failed: int,
    platform: str,
    transport_requests: int = 1,
    error: str = "",
) -> dict[str, Any]:
    state = "ok" if accepted and not failed else "partial" if accepted else "empty"
    # `scanned` and `accepted` are both record-level counters. The structured
    # adapters fetch one transport payload that can contain many article records;
    # keep that HTTP/request count separate so unlike units cannot be compared.
    scanned_records = max(int(scanned), int(accepted))
    result: dict[str, Any] = {
        "id": spec.source_id,
        "name": f"{spec.name} 官方动态",
        "company": spec.name,
        "companySlug": spec.slug,
        "coverage": "attempted",
        "status": state,
        "configuredIndexes": 1,
        "discovered": accepted,
        "scanned": scanned_records,
        "accepted": accepted,
        "failed": failed,
        "transportRequests": max(0, int(transport_requests)),
        "platform": platform,
    }
    if error:
        result["error"] = error[:240]
    return result


def crawl_structured_company(
    spec: Any, user_agent: str, official: Any
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    route: tuple[str, Callable[[str, Any, Any], list[dict[str, Any]]], str]
    if spec.slug == BYTEDANCE_SLUG:
        route = (BYTEDANCE_NEWSROOM_URL, parse_bytedance_newsroom, "字节跳动官网")
    elif spec.slug == DOUBAO_SLUG:
        route = (DOUBAO_SEED_BLOG_URL, parse_doubao_seed_page, "豆包 Seed")
    elif spec.slug == VOLCENGINE_SLUG:
        route = (VOLCENGINE_NEWS_URL, parse_volcengine_page, "火山引擎发布中心")
    else:
        raise ValueError(f"unsupported structured company: {spec.slug}")

    url, parser, platform = route
    try:
        body = official.fetch_text(
            url,
            user_agent,
            timeout=spec.request_timeout,
            attempts=2,
        )
        articles = parser(body, spec, official)
        return articles, _status(
            spec,
            accepted=len(articles),
            scanned=_structured_record_count(spec.slug, body),
            failed=0,
            platform=platform,
            transport_requests=1,
            error="" if articles else "official structured payload returned no eligible articles",
        )
    except Exception as exc:
        return [], _status(
            spec,
            accepted=0,
            scanned=0,
            failed=1,
            platform=platform,
            transport_requests=1,
            error=f"{type(exc).__name__}: {exc}",
        )


def install(official: Any) -> None:
    """Route the three JavaScript official sites through structured parsers."""

    original = official.crawl_company
    if getattr(original, "_bytedance_structured_sources", False):
        return

    def crawl_company(spec: Any, user_agent: str):
        if spec.slug in SUPPORTED_SLUGS:
            return crawl_structured_company(spec, user_agent, official)
        return original(spec, user_agent)

    setattr(crawl_company, "_bytedance_structured_sources", True)
    official.crawl_company = crawl_company
