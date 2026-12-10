# Venture media original-page discovery

## Purpose and integration

Supplement the existing investment-media RSS routes with verifiable publisher originals.
The configured source registry, source IDs, evidence levels and publication gates are unchanged.

| Existing runtime source | Supplemental discovery |
| --- | --- |
| `user-source-source-track-rcvvao-2` | Visible detail links on `https://news.pedaily.cn/` plus the reviewed chip-sector index, at most its first five pages |
| `user-source-source-track-c6s6ma` | Anonymous native ChinaVenture search for the configured 42-company scope |

The category adapter invokes the supplement only for the exact existing ID, source URL, media category and RSS adapter. The original RSS crawl still runs. Verified details take precedence over duplicate RSS URLs and the final batch keeps the original `maxItems` limit. All downstream source-evidence, tracking-quality, publication and quarantine handling remains in place. In particular, native search does not create a new `prelisting-direct-*` source or change the source's evidence grade/role.

## Discovery and detail contracts

The public mobile search page exposes its search contract in:

- https://m.chinaventure.com.cn/js/page/searchword_mob.js
- https://m.chinaventure.com.cn/js/page/search_mob.js
- https://m.chinaventure.com.cn/js/common.js
- https://m.chinaventure.com.cn/js/utils.js

The mobile template links directly to returned `item.url`; only the observed relative `/news/...html` shape or its exact mobile-host absolute equivalent is accepted. The anonymous JSON request carries no user token or cookie. Its search date is used only to prioritize detail requests. It never supplies `publishedAt`.

Each run permits at most 42 first-page company queries, 16 details, and 60 requests including robots and failures. Each request is limited to 12 seconds and 512 KiB. After 180 seconds the adapter starts no further discovery/detail requests; an already running bounded request may finish. Company order rotates daily to avoid permanent starvation if a deadline is reached. Discovery is always reported as incomplete because pagination and detail budgets are bounded.

Transport honors per-origin robots rules and uses HTTPS without redirects, authentication, cookies, automatic retries or TLS bypass. Robots 404/410 means no published policy; any other unavailable or ambiguous robots response holds that origin. A local curl configuration is disabled explicitly.

The detail parser requires:

- Pedaily: one article headline matching `newstitle`, a unique timezone-bearing `article:published_time`, and the scoped `news-content` body.
- ChinaVenture: one `article_content_mob` article container; exactly one `h1.maintitle_mob` inside it; date from its `article_resource`; body from its `article_container`. Related-story and comment headings outside the article are excluded. Extra article-scope headlines or conflicting dates remain errors.
- The same configured company or supplied alias in both headline and visible body.
- At least 80 body characters and a verified publication day from today through 45 days ago, inclusive.

Scripts, styles, templates, explicitly hidden nodes and Pedaily AI summaries cannot contribute body evidence. URL dates, modified timestamps and search snippets cannot repair missing detail evidence. The parser does not extract round amounts, assign quality scores or assert independent financing confirmation.

## Read-only validation on 2026-12-10

Using the same production modules in an isolated Mac overlay:

| Probe | Result |
| --- | --- |
| ChinaVenture queries for 蓝点触控、墨芯人工智能、天链测控、聚时科技 | 4 queries, 7 returned candidate rows |
| Strict detail requests | 4 |
| Recent verified original | 1: 聚时科技, 2026-11-05 |
| Old details held | 3 |
| Unrelated search rows held before detail fetch | 3 |
| Requests including robots | 10 |
| Pedaily homepage | 20 real detail anchors; none mentioning these four companies |

The automatically discovered ChinaVenture original is:

https://m.chinaventure.com.cn/news/114-20261105-393927.html

- Body SHA256: `9d181a2ad3f8d4a4a47cca91d297cbce7f0c5c60e6dfa7bd11f0114c2b102860`
- HTML SHA256 at replay: `139df2cc50433f4d70ad2da3ec4d6370ae07a582d536cc0634eb7a3fecf946b9`
- Source ID: `user-source-source-track-c6s6ma`
- Inherited source level: `待交叉验证`
- The read-only replay did not modify production articles, statuses or health.

Three known Pedaily originals separately passed the new parser as **controls**, not automatic discovery:

| Company | Detail publication day | Control URL |
| --- | --- | --- |
| 蓝点触控 | 2026-11-17 | https://news.pedaily.cn/202611/571956.shtml |
| 墨芯人工智能 | 2026-11-03 | https://news.pedaily.cn/202611/571246.shtml |
| 天链测控 | 2026-11-02 | https://news.pedaily.cn/202611/571210.shtml |

These URLs are absent from production seeds. Pedaily's observed search-domain robots and the homepage's second-page link returned HTTP 403 during investigation; those surfaces were not bypassed. At the initial #811 implementation, the Pedaily supplement stayed homepage-only. The follow-up bounded chip-sector discovery is documented below. Three parser controls do not establish historical automatic recall.

## Reproduce

Run local regression tests:

```sh
python3 -B -m unittest discover -s tests -p 'test_venture_media_*.py'
```

Run a read-only live audit (JSON is written only to stdout):

```sh
python3 -B tools/audit_venture_media_discovery.py \
  --publisher both --company 蓝点触控 --company 墨芯人工智能 \
  --company 天链测控 --company 聚时科技
```

Only names already in the configured 42-company scope are accepted by the audit CLI. Its `publicationEligible=false` is deliberate: this report proves discovery/detail behavior, not publication permission or a source-health recovery run.

## Follow-up: bounded Pedaily chip-sector discovery (2026-12-10)

The public publisher category `https://news.pedaily.cn/i-chip/` was verified separately from the previously forbidden general archive/search surfaces. The existing adapter follows only unique visible sequential “下一页” links on this exact HTTPS category, at most five index pages starting at the root. No search, general archive retry, guessed pagination, alternative host, or seeded article URL is used. Existing robots, TLS, transport limits, detail budget, 45-day date check, source identity, final cap, source quarantine and publication policy remain in place. Every discovery receipt remains incomplete; this is not exhaustive historical recall.

A read-only Mac156888 replay of the revised runtime, using the configured 42 company names without inferred aliases and the existing strict detail parser, returned 13 successful requests (one robots, one homepage, five category pages, six detail pages), 120 discovery links, 114 unrelated title holds and six verified details, all using the existing source ID and evidence level. The six detail URLs are recorded in #696, not seeded in runtime. Four of those companies had zero formal retention in the 727-article baseline; their evidence is not automatically publishable. One detail was on the inclusive 45-day boundary. The replay was not a production source-health recovery probe and did not write articles, source status or source health.

Local parser, transport and new bounded-pagination regressions: 49 passed. Full repository runtime and CI validation remain required before merging.
