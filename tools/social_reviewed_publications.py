"""Public, material-bound social review records; no private-store or network I/O.

An accepted shadow lead is not an entry in this manifest. Only the separate
read-only release command can prepare a reviewed projection. Repository review
and the ordinary article publication/retention gates remain necessary.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

try:
    from .prelisting_company_scope import configured_companies
except ImportError:
    from prelisting_company_scope import configured_companies

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config/social_reviewed_publications.json"
PREFIX = "user-source-social-reviewed-"
PLATFORMS = {"wechat": "微信", "xhs": "小红书", "wb": "微博", "bili": "B站", "zhihu": "知乎"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
PRIVATE = re.compile(r"(?i)(?:/(?:Users|home|workspace|tmp|private)/|file://|(?:cookie|token|password|authorization)\s*[:=]|bearer\s+|github_pat_|gh[pousr]_[a-z0-9]{20,})")


class ReleaseError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(value, code):
    if not value:
        raise ReleaseError(code)


def exact(value, fields, code="social_release_fields"):
    require(isinstance(value, dict) and set(value) == set(fields), code)


def text(value, limit=500):
    require(isinstance(value, str) and 0 < len(value) <= limit and value == value.strip()
            and not re.search(r"[<>\x00-\x1f\x7f]", value) and not PRIVATE.search(value), "social_release_public_text")
    return value


def sha(value):
    require(isinstance(value, str) and HEX.fullmatch(value), "social_release_hash")
    return value


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def moment(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value), "social_release_timestamp")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        raise ReleaseError("social_release_timestamp") from None


def day(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "social_release_date")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ReleaseError("social_release_date") from None


def public_url(value):
    text(value, 2048)
    try:
        p = urlsplit(value)
        require(p.scheme == "https" and bool(p.hostname) and p.port is None
                and not p.username and not p.password and not p.fragment
                and p.hostname == p.hostname.lower() and not p.hostname.endswith((".local", ".internal"))
                and p.hostname not in {"localhost", "127.0.0.1", "::1"}
                and not re.search(r"[\s\\]", value), "social_release_url")
        return p
    except ValueError as exc:
        if isinstance(exc, ReleaseError):
            raise
        raise ReleaseError("social_release_url") from None


def platform_url(platform, value):
    require(platform in PLATFORMS, "social_release_platform")
    p = public_url(value)
    patterns = {
        "xhs": ("www.xiaohongshu.com", r"/explore/[a-fA-F0-9]{24}"),
        "wb": ("m.weibo.cn", r"/detail/[1-9][0-9]{5,39}"),
        "bili": ("www.bilibili.com", r"/video/(?:av[1-9][0-9]{0,39}|BV[A-Za-z0-9]{10})"),
        "zhihu": ("www.zhihu.com", r"/(?:question/[1-9][0-9]*/answer/[1-9][0-9]*|zvideo/[1-9][0-9]*)"),
    }
    if platform == "wechat":
        require(p.hostname == "mp.weixin.qq.com", "social_release_platform_url")
        if re.fullmatch(r"/s/[A-Za-z0-9_-]{1,200}", p.path) and not p.query:
            return value
        pairs = parse_qsl(p.query, keep_blank_values=True)
        fields = dict(pairs)
        require(p.path == "/s" and len(pairs) == 3 and set(fields) == {"__biz", "mid", "idx"}
                and re.fullmatch(r"[A-Za-z0-9+/=_-]{1,200}", fields["__biz"])
                and re.fullmatch(r"[0-9]+", fields["mid"]) and re.fullmatch(r"[0-9]+", fields["idx"])
                and value == "https://mp.weixin.qq.com/s?" + urlencode([(k, fields[k]) for k in ("__biz", "mid", "idx")]),
                "social_release_platform_url")
        return value
    if platform == "zhihu" and p.hostname == "zhuanlan.zhihu.com":
        require(not p.query and re.fullmatch(r"/p/[1-9][0-9]*", p.path), "social_release_platform_url")
        return value
    host, pattern = patterns[platform]
    require(p.hostname == host and not p.query and re.fullmatch(pattern, p.path), "social_release_platform_url")
    return value


def article_identity(article):
    require(isinstance(article, dict) and isinstance(article.get("source"), dict), "social_release_article_identity")
    source = article["source"]
    return {"id": article.get("id"), "sourceId": article.get("sourceId"), "url": source.get("url"),
            "title": article.get("title"), "summarySha256": hashlib.sha256(str(article.get("summary", "")).encode()).hexdigest(),
            "publishedAt": article.get("publishedAt"), "company": article.get("company"),
            "companySlug": article.get("companySlug"), "sourceName": source.get("name"),
            "sourcePlatform": source.get("platform"), "sourceLevel": source.get("level"),
            "sourceRole": source.get("sourceRole") or article.get("sourceRole"),
            "evidenceGrade": source.get("evidenceGrade")}


def publication_field(source):
    """Bind the retained original date field without assigning a source timezone."""
    raw, value = source["publishedAtRaw"], source["publishedAt"]
    if re.fullmatch(r"[0-9]{10}(?:[0-9]{3})?", raw):
        require(source["publishedPrecision"] == "second", "social_release_publication_field")
        observed = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
            milliseconds=int(raw) if len(raw) == 13 else int(raw) * 1000)
        require(observed == moment(value), "social_release_publication_field")
        return
    match = re.fullmatch(r"(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})(?:日)?"
                         r"(?:[ T](\d{2}):(\d{2})(?::(\d{2})(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})?)?", raw)
    require(match is not None, "social_release_publication_field")
    year, month, number, hour, minute, second, fraction, zone = match.groups()
    calendar = f"{year}-{month.zfill(2)}-{number.zfill(2)}"
    raw_day = day(calendar)
    if source["publishedPrecision"] == "day" or not zone:
        require(raw_day == day(value[:10]), "social_release_publication_field")
    if hour is not None:
        clock = f"{calendar}T{hour}:{minute}:{second or '00'}{fraction or ''}"
        try:
            parsed = datetime.fromisoformat(clock + (zone or "").replace("Z", "+00:00"))
        except ValueError:
            raise ReleaseError("social_release_publication_field") from None
    if source["publishedPrecision"] == "second":
        require(hour is not None, "social_release_publication_field")
        actual = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(parsed.astimezone(UTC) == moment(value) if zone
                else parsed == actual.replace(tzinfo=None), "social_release_publication_field")


def validate_record(record, companies=None):
    exact(record, ("releaseId", "mode", "article", "trackSlug", "source", "firstSeenAt", "collection", "review", "event"))
    sha(record["releaseId"])
    require(record["mode"] in {"article", "related_source"}, "social_release_mode")
    a, source, collection, review, event = (record[k] for k in ("article", "source", "collection", "review", "event"))
    exact(a, ("id", "sourceId", "url", "title", "summarySha256", "publishedAt", "company", "companySlug",
              "sourceName", "sourcePlatform", "sourceLevel", "sourceRole", "evidenceGrade"))
    for field in ("id", "sourceId", "title", "company", "sourceName", "sourcePlatform", "sourceLevel"):
        text(a[field], 500)
    require(a["sourceRole"] in {"primary", "corroboration", "discovery"} and a["evidenceGrade"] in {"A", "B", "C", "D"}, "social_release_article_evidence")
    public_url(a["url"]); day(a["publishedAt"]); sha(a["summarySha256"])
    scope = list(companies if companies is not None else configured_companies())
    matches = [c for c in scope if c["company"] == a["company"] and c["companySlug"] == a["companySlug"]
               and c["trackSlug"] == record["trackSlug"]]
    require(len(matches) == 1, "social_release_company_scope")
    exact(source, ("platform", "url", "title", "titleOrigin", "publisher", "publishedAt", "publishedPrecision", "publishedAtRaw"))
    platform_url(source["platform"], source["url"])
    text(source["title"], 220); text(source["publisher"], 200); text(source["publishedAtRaw"], 100)
    require(source["titleOrigin"] in {"upstream", "derived"}, "social_release_title_origin")
    require(source["publishedPrecision"] in {"day", "second"}, "social_release_date_required")
    source_day = day(source["publishedAt"]) if source["publishedPrecision"] == "day" else None
    if source_day is None:
        moment(source["publishedAt"])
    publication_field(source)
    # Keep the original source date/time verbatim; never assign a timezone to a day.
    exact(collection, ("method", "provider", "observedAt", "batchSha256", "firstSeenBatchSha256", "receiptSha256"))
    require(collection["method"] in {"bounded_worker", "operator_html"}, "social_release_collection_method")
    require(collection["provider"] in {"sogou-weixin", "bing-rss", "public-wechat-index", "mediacrawler", "operator-html"}, "social_release_provider")
    require((collection["method"] == "operator_html") == (collection["provider"] == "operator-html"), "social_release_collection_method")
    require((source["platform"] == "wechat") == (collection["provider"] != "mediacrawler"), "social_release_provider")
    for field in ("batchSha256", "firstSeenBatchSha256", "receiptSha256"):
        sha(collection[field])
    exact(review, ("method", "reviewedBy", "reviewedAt", "sourceCheckedAt", "evidenceSha256"))
    require(review["method"] in {"human", "project_authorized_assistant"}, "social_release_review_method")
    text(review["reviewedBy"], 100); sha(review["evidenceSha256"])
    require(moment(record["firstSeenAt"]) <= moment(collection["observedAt"]) <= moment(review["sourceCheckedAt"]) <= moment(review["reviewedAt"]), "social_release_time_order")
    # Day-only publishers have no asserted timezone. Allow the latest possible
    # civil day (UTC+14) at the check instant, without inventing a midnight/timezone.
    checked = moment(review["sourceCheckedAt"])
    require(source_day <= (checked + timedelta(hours=14)).date() if source_day is not None
            else moment(source["publishedAt"]) <= checked, "social_release_future_publication")
    exact(event, ("date", "relationship"))
    require(day(event["date"]) <= day(source["publishedAt"][:10]), "social_release_future_event")
    require(event["relationship"] in {"originality_unresolved", "same_event_restatement"}, "social_release_relationship")
    require((record["mode"] == "related_source") == (event["relationship"] == "same_event_restatement"), "social_release_relationship")
    if record["mode"] == "article":
        require(a["id"].startswith("social-reviewed-") and a["sourceId"] == PREFIX + source["platform"]
                and a["url"] == source["url"] and a["title"] == source["title"]
                and a["publishedAt"] == source["publishedAt"][:10]
                and a["sourceName"] == source["publisher"] and a["sourcePlatform"] == PLATFORMS[source["platform"]]
                and a["sourceLevel"] == "待交叉验证" and a["sourceRole"] == "discovery" and a["evidenceGrade"] == "D",
                "social_release_article_binding")
    return record


def validate_manifest(payload, companies=None):
    exact(payload, ("schemaVersion", "kind", "records"))
    require(type(payload["schemaVersion"]) is int and payload["schemaVersion"] == 1 and payload["kind"] == "social-reviewed-publications"
            and isinstance(payload["records"], list) and len(payload["records"]) <= 500, "social_release_manifest")
    seen, urls = set(), set()
    for row in payload["records"]:
        validate_record(row, companies)
        require(row["releaseId"] not in seen and row["source"]["url"] not in urls, "social_release_duplicate")
        seen.add(row["releaseId"]); urls.add(row["source"]["url"])
    return payload


@lru_cache(maxsize=1)
def load_manifest():
    require(not MANIFEST.is_symlink(), "social_release_manifest_symlink")
    raw = MANIFEST.read_bytes()
    require(len(raw) <= 2 * 1024 * 1024, "social_release_manifest_size")
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "social_release_duplicate_key")
            result[key] = value
        return result
    return validate_manifest(json.loads(raw, object_pairs_hook=pairs))


def verified_publication(article, manifest=None):
    """Return a precisely reviewed new-article record, or fail closed.

    Related-source reviews never authorize changing the representative's company
    or source grade. Quality/type/importance remain controlled by ordinary gates.
    """
    if not isinstance(article, dict) or not str(article.get("sourceId", "")).startswith(PREFIX):
        return None
    try:
        selected = load_manifest() if manifest is None else validate_manifest(manifest)
        rows = [r for r in selected["records"] if r["mode"] == "article" and r["article"] == article_identity(article)]
        if len(rows) == 1 and not article.get("curated") and moment(article.get("firstSeenAt")) == moment(rows[0]["firstSeenAt"]):
            return rows[0]
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def restore_reviewed_links(article, manifest=None):
    """Restore only reviewed links on a still-existing, materially identical row.

    A successful source-batch replacement may return the same representative
    without its manually reviewed relatedSources. This projection never creates
    an article, changes its clock/grade/company, or applies to changed material.
    """
    try:
        selected = load_manifest() if manifest is None else validate_manifest(manifest)
        rows = [r for r in selected["records"] if r["mode"] == "related_source"
                and r["article"] == article_identity(article)]
        related = article.get("relatedSources", [])
        if not rows or not isinstance(related, list) or not all(isinstance(s, dict) for s in related):
            return
        result = list(related)
        for row in rows:
            source = row["source"]
            if not any(s.get("url") == source["url"] for s in result):
                result.append({"name": source["publisher"], "url": source["url"],
                               "platform": PLATFORMS[source["platform"]], "title": source["title"]})
        if result != related:
            article["relatedSources"] = result
    except (OSError, ValueError, TypeError, KeyError):
        return
