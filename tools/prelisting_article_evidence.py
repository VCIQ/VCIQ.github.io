"""Bounded, best-effort extraction of public publisher article evidence."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit


_TEXT_BLOCK_TAGS = {
    "article", "main", "section", "div", "p", "h1", "h2", "h3", "h4", "h5", "h6",
    "blockquote", "li", "ul", "ol", "dl", "dt", "dd", "table", "tr", "td", "th",
    "figure", "figcaption", "pre", "br", "hr",
}
_CHALLENGE_PHRASES = (
    "正在进行安全检测", "为保障您的访问安全", "系统正在检测当前网络环境",
    "该过程通常需要几秒钟", "请耐心等待",
)
_CHALLENGE_PAGE = re.compile(
    r"^(?:火山引擎\s*)?正在进行安全检测[.。…\s]*"
    r"为保障您的访问安全[，,\s]*系统正在检测当前网络环境[，,\s]*"
    r"该过程通常需要几秒钟[，,\s]*请耐心等待[.。…!！\s]*$"
)
_TEMPLATE_FIELD = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}\}")
_SHOBSERVER_TEMPLATE_NOTICE = "此文章不存在或已下线"
_SHOBSERVER_TEMPLATE_CHROME = {
    "来源：上观新闻 作者：", "以上内容由AI生成，仅供参考",
    "： 文字编辑： 题图来源： 图片来源： 图片编辑： 编辑邮箱：",
    "【原创】未经正式授权严禁转载本文，侵权必究",
    "收藏", "微信 微博 QQ空间", "作者", "更多内容", _SHOBSERVER_TEMPLATE_NOTICE,
}
_EASTMONEY_APP_PREFIX = (
    "评论", "点击阅读全文", "前往东方财富APP阅读全文", "取消 前往",
    "分享成功", "热门推荐", "即将前往东方财富APP查看原文", "取消 确定",
    "分享至：", "微信", "朋友圈", "微博",
    "郑重声明：东方财富发布此内容旨在传播更多信息，与本站立场无关，"
    "不构成投资建议。据此操作，风险自担。", "热点阅读",
)
_EASTMONEY_APP_FOOTER = (
    "点击查看更多内容", "立即下载", "写评论 ...", "点赞", "举报", "打开APP 读海量资讯",
)


def _observed_shell_reason(body: str, method: str, html_title: str | None) -> tuple[str | None, list[str]]:
    """Recognize two observed empty shells, not general template/app vocabulary.

    The preserved visible text must match the whole observed page structure.
    Extra article text, technical examples, and JSON-LD article bodies are not
    rejected merely for mentioning placeholders, a removal notice, or an app.
    """
    if method == "jsonld_articleBody":
        return None, []
    lines = [" ".join(line.split()) for line in body.splitlines() if line.strip()]
    fields = set(_TEMPLATE_FIELD.findall(body))
    residual = [" ".join(_TEMPLATE_FIELD.sub("", line).split()) for line in lines]
    if (
        lines and lines[0] == "{{title}}" and lines[-1] == _SHOBSERVER_TEMPLATE_NOTICE
        and {"title", "summary", "author"}.issubset(fields)
        and "来源：上观新闻 作者：" in residual
        and all(not line or line in _SHOBSERVER_TEMPLATE_CHROME for line in residual)
    ):
        return "unrendered_article_template", [
            "{{title}}", "{{summary}}", "{{author}}", _SHOBSERVER_TEMPLATE_NOTICE,
            "only_observed_template_chrome_after_field_removal",
        ]
    if method != "visible_text_fallback" or html_title != "东方财富资讯":
        return None, []
    prefix_count, footer_count = len(_EASTMONEY_APP_PREFIX), len(_EASTMONEY_APP_FOOTER)
    if tuple(lines[:prefix_count]) != _EASTMONEY_APP_PREFIX or tuple(lines[-footer_count:]) != _EASTMONEY_APP_FOOTER:
        return None, []
    middle = lines[prefix_count:-footer_count]
    divider = "打开东方财富APP查看更多内容"
    if middle.count(divider) != 1:
        return None, []
    divider_at = middle.index(divider)
    recommended, ranked = middle[:divider_at], middle[divider_at + 1:]
    # The observed recommendation area consists only of headline/source-count
    # pairs, followed by the ranking heading and short headline rows.
    if (
        not recommended or len(recommended) % 2 or len(recommended) > 12
        or not all(len(line) <= 120 for line in recommended[::2])
        or not all(re.fullmatch(r".+\s+\d+评论", line) for line in recommended[1::2])
        or not ranked or ranked[0] != "24小时点击排行"
        or not 1 <= len(ranked[1:]) <= 10
        or not all(len(line) <= 120 for line in ranked[1:])
    ):
        return None, []
    return "app_redirect_shell", [
        "generic_html_title:东方财富资讯", "前往东方财富APP阅读全文",
        "即将前往东方财富APP查看原文", "热点阅读", "24小时点击排行",
        "打开APP 读海量资讯", "only_observed_app_chrome_and_recommendation_rows",
    ]


def _body_availability(body: str, method: str, html_title: str | None = None) -> dict[str, Any]:
    """Flag observed interstitial/shell signatures, preserving all page text.

    This is not a general article-quality verdict. JSON-LD article evidence and
    news stories quoting the interstitial remain available for review.
    """
    if not body.strip():
        return {
            "bodyAvailability": "unavailable",
            "bodyUnavailableReason": "empty_body",
            "bodyAvailabilityEvidence": [],
        }
    compact = " ".join(body.split())
    if method != "jsonld_articleBody" and len(compact) <= 300 and _CHALLENGE_PAGE.fullmatch(compact):
        return {
            "bodyAvailability": "unavailable",
            "bodyUnavailableReason": "security_challenge",
            "bodyAvailabilityEvidence": [phrase for phrase in _CHALLENGE_PHRASES if phrase in compact],
        }
    shell_reason, shell_evidence = _observed_shell_reason(body, method, html_title)
    if shell_reason:
        return {
            "bodyAvailability": "unavailable",
            "bodyUnavailableReason": shell_reason,
            "bodyAvailabilityEvidence": shell_evidence,
        }
    return {
        "bodyAvailability": "available",
        "bodyUnavailableReason": None,
        "bodyAvailabilityEvidence": [],
    }


def is_safe_public_http_url(url: str) -> bool:
    try:
        parts = urlsplit(str(url or ""))
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            return False
        host = parts.hostname.lower().rstrip(".")
        if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
            return False
        try:
            address = ipaddress.ip_address(host)
            return address.is_global
        except ValueError:
            # Resolve DNS names and reject hosts that resolve to any non-public
            # address. This is a preflight guard; redirects are checked again.
            try:
                infos = socket.getaddrinfo(
                    host,
                    parts.port or (443 if parts.scheme == "https" else 80),
                    type=socket.SOCK_STREAM,
                )
                if not infos:
                    return False
                for info in infos:
                    resolved = ipaddress.ip_address(info[4][0])
                    if not resolved.is_global:
                        return False
                return True
            except (OSError, socket.gaierror, ValueError):
                # Fail closed when DNS cannot be resolved or returns invalid data.
                return False
    except ValueError:
        return False


class _ArticleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.jsonld: list[str] = []
        self.links: dict[str, str] = {}
        self._in_jsonld = False
        self._jsonld_buffer: list[str] = []
        self._in_title = False
        self._title_buffer: list[str] = []
        self._skip_depth = 0
        self._semantic_depth = 0
        self._text_buffer: list[str] = []
        self._semantic_text_buffer: list[str] = []

    def _append_boundary(self) -> None:
        if self._skip_depth:
            return
        for buffer in (self._text_buffer, self._semantic_text_buffer if self._semantic_depth else []):
            if buffer and buffer[-1] != "\n":
                buffer.append("\n")

    @staticmethod
    def _visible_text(buffer: list[str]) -> str:
        # Block boundaries separate article paragraphs and navigation/title text.
        # Inline elements must not insert a break (or a space) inside names.
        lines = [" ".join(line.split()) for line in "".join(buffer).split("\n")]
        return "\n".join(line for line in lines if line)[:12000]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in _TEXT_BLOCK_TAGS:
            self._append_boundary()
        attrs_map = {k.lower(): (v or "") for k, v in attrs}
        if tag.lower() == "link" and attrs_map.get("rel", "").lower() == "canonical":
            href = attrs_map.get("href", "").strip()
            if href:
                self.links["canonicalUrl"] = href[:2000]
        if tag.lower() == "meta":
            key = (attrs_map.get("property") or attrs_map.get("name") or "").lower()
            value = attrs_map.get("content", "").strip()
            if key and value and key in {
                "og:title", "og:description", "description",
                "article:published_time", "article:modified_time",
                "author", "article:author", "og:site_name",
            }:
                self.meta[key] = value[:2000]
        if tag.lower() == "script" and "ld+json" in attrs_map.get("type", "").lower():
            self._in_jsonld = True
            self._jsonld_buffer = []
        if tag.lower() == "title":
            self._in_title = True
            self._title_buffer = []
        if tag.lower() in {"article", "main"}:
            self._semantic_depth += 1
        if tag.lower() in {"script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "menu", "form"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in _TEXT_BLOCK_TAGS:
            self._append_boundary()
        if tag.lower() == "script" and self._in_jsonld:
            self.jsonld.append("".join(self._jsonld_buffer))
            self._jsonld_buffer = []
            self._in_jsonld = False
        if tag.lower() == "title":
            self._in_title = False
        if tag.lower() in {"script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "menu", "form"} and self._skip_depth:
            self._skip_depth -= 1
        if tag.lower() in {"article", "main"} and self._semantic_depth:
            self._semantic_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_jsonld:
            self._jsonld_buffer.append(data)
        elif self._in_title:
            self._title_buffer.append(data)
        elif not self._skip_depth:
            value = re.sub(r"\s+", " ", data)
            if value:
                self._text_buffer.append(value)
                if self._semantic_depth:
                    self._semantic_text_buffer.append(value)

    def result(self) -> dict[str, Any]:
        title = " ".join(" ".join(self._title_buffer).split())[:500]
        article_bodies: list[str] = []
        jsonld_published: list[str] = []
        jsonld_modified: list[str] = []
        jsonld_authors: list[str] = []
        jsonld_publishers: list[str] = []
        for raw in self.jsonld:
            try:
                parsed = json.loads(raw)
            except (TypeError, json.JSONDecodeError):
                continue
            objects = parsed if isinstance(parsed, list) else [parsed]
            for obj in objects:
                if isinstance(obj, dict):
                    graph = obj.get("@graph", [])
                    objects.extend(graph if isinstance(graph, list) else [])
                    body = obj.get("articleBody")
                    if isinstance(body, str) and body.strip():
                        article_bodies.append(body.strip()[:12000])
                    if isinstance(obj.get("datePublished"), str):
                        jsonld_published.append(obj["datePublished"])
                    if isinstance(obj.get("dateModified"), str):
                        jsonld_modified.append(obj["dateModified"])
                    author = obj.get("author")
                    for item in author if isinstance(author, list) else [author]:
                        if isinstance(item, dict) and item.get("name"):
                            jsonld_authors.append(str(item["name"])[:200])
                        elif isinstance(item, str):
                            jsonld_authors.append(item[:200])
                    publisher = obj.get("publisher")
                    for item in publisher if isinstance(publisher, list) else [publisher]:
                        if isinstance(item, dict) and item.get("name"):
                            jsonld_publishers.append(str(item["name"])[:200])
                        elif isinstance(item, str):
                            jsonld_publishers.append(item[:200])
        body = max(article_bodies, key=len) if article_bodies else ""
        semantic = self._visible_text(self._semantic_text_buffer)
        fallback = self._visible_text(self._text_buffer)
        visible = semantic or fallback
        article_body = body or visible
        method = "jsonld_articleBody" if body else ("semantic_article_text" if semantic else ("visible_text_fallback" if visible else "metadata_only"))
        return {
            "htmlTitle": title or self.meta.get("og:title"),
            "metaDescription": self.meta.get("og:description") or self.meta.get("description"),
            "canonicalUrl": self.links.get("canonicalUrl"),
            "publisherName": self.meta.get("og:site_name") or (jsonld_publishers[0] if jsonld_publishers else None),
            "authorNames": sorted(set(jsonld_authors)) or ([self.meta["author"]] if self.meta.get("author") else []),
            "publishedTime": self.meta.get("article:published_time") or (jsonld_published[0] if jsonld_published else None),
            "modifiedTime": self.meta.get("article:modified_time") or (jsonld_modified[0] if jsonld_modified else None),
            "articleBody": article_body,
            "bodyExtractionMethod": method,
            **_body_availability(article_body, method, title or self.meta.get("og:title")),
        }


def extract_article_evidence(html: str) -> dict[str, Any]:
    parser = _ArticleParser()
    parser.feed(str(html or "")[:1_000_000])
    return parser.result()
