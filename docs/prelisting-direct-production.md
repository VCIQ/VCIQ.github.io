# Direct collection for the 42-company watchlist

`config/prelisting_direct_sources.json` enables 48 reviewed
direct routes without adding companies to the independent 104-company
profile registry. Forty-seven routes can yield dated news articles. DeepSeek's
explicitly dated changelog sections remain a separate receipt type.

The `prelisting` group is part of the existing full, news and company crawler
entry points. It uses the same publication, quarantine, deduplication and
rolling-retention pipeline. Existing scheduled full/frequent workflows execute
it automatically; no additional paid service, scheduler or account is needed.

For a targeted acceptance run, use the ordinary production wrapper and a
private ledger outside the checkout:

```sh
VCIQ_CANDIDATE_LEDGER="$VCIQ_PRIVATE_ROOT/current-raw.json" \
  python -m tools.crawl_with_wechat_registry --source prelisting --rolling-retention
```

## Actual request limits

Two companies at most run concurrently. Each ordinary index route reads one fixed HTTPS index and
at most 8 detail pages (12 for the two original routes, 2 for QZB), with a one-second
inter-request interval. Only observed, exact-host detail links are eligible.
Requests have a 12-second curl timeout and a 1.5 MB limit; redirects are not
followed. TLS verification stays enabled. A 403/429 stops remaining requests to
that source; two consecutive transport failures also stop it. Index/detail
date conflicts, unknown publishers, ambiguous bodies and missing exact company
identity are held. The window is 45 days, with future dates excluded.

The Gong blog's observed listing URL ends in `/`, while its detail page declares
the otherwise identical canonical without that slash. That exact variant is
accepted only for this route. Other canonical paths, domains, query strings,
fragments and conflicting canonical values are still held; the existing fetched
body checks for genuinely different alias paths remain required.

QZB (泉智博) is registered as `prelisting-direct-qzb` in the `observation`
parser family. It uses only the first `/news/` index page and exact-host,
explicitly dated detail links. Visible index/detail dates and JSON-LD publication,
headline, publisher, author and page identity must agree. A URL date cannot fill
a missing or month-only publication field. The 2026-12-05 bounded validation
found 10 old index links and no eligible link in the 45-day window. Two historical
details validated the parser; neither becomes a new production article. This
zero applies only to the observed first-index scope, not every archive page.
The [route evidence note](prelisting-observation-route.md) records response hashes,
the independent company identity evidence and the investor domain-link cache
limitation. Normal production runs fetch a new index; they never import those
historical receipts or their counts.

Historical research JSON, route-only examples, parent-company context and
manual samples are not consumed by this adapter. The audit modules supply pure
parsing code for freshly fetched pages. The original audit commands keep their
research-only semantics. New articles include source evidence and fresh
observation metadata, then pass the existing publication gates. This code does
not write financing events, canonical event IDs, or Gold data.

## Count semantics

Each source status has the exact canonical company name and UTC attempt time:

* `discovered`: eligible detail links before the per-route request cap;
* `detailAttempted`: actual detail requests;
* `detailFetchSucceeded`: successful HTML detail responses, even if rejected;
* `detailParsedAccepted`: validated article candidates returned to the pipeline;
* `accepted`: same adapter-stage count, never a claim of final publication.

`indexSummary` separately retains older links, date conflicts, missing index
dates and cap omissions. A failed or unrecognized index sets
`discoveryComplete=false`; its numeric zeros do not prove no available news.
`articleEligible=false` and `datedSectionCount` distinguish DeepSeek changelog
evidence from article output. Company-site reposts retain their explicit origin
and are not classified as independent primary corroboration.

The raw ledger records each selected URL and its actual fetch result. A circuit
stop records a missing result, not a failed request. Final company retained
counts come from an exact bound snapshot, and displayed counts require observed
article links in the deployed page. Neither source `accepted` nor parser tests
can substitute for that website receipt.

A bounded scan never deletes earlier good source articles merely because the
latest index omits them. Normal snapshot retention still expires old material;
explicitly disabling a source still removes its generated records.

## Exact reviewed publisher documents

Thirty-two time-limited document routes for thirty-one companies use the same crawler transaction. They read only the already-reviewed fixed HTTPS URLs,
check robots rules before fetching the document, require the original headline,
explicit publication date, scoped body and source markers, and stop requesting
when the existing 45-day window ends. The government portal repost, investor participant report, professional-media
report and university participant report are grade C corroboration, not issuer
disclosure or independent confirmation of a new financing round. The Moxin and Hanxu
routes bind exactly the 投资界 article dated 2026-11-03 (墨芯人工智能, C+ round,
not cumulative financing) and the university article dated 2026-11-13
(寒序科技, exact closing date and investors unresolved). The historical March
university article and the separate CLS article remain audit-only. No new domain
or future document is implicitly authorized. On 2026-12-13 the two proposed
routes passed the existing robots, HTML transport, publication-date and scoped
body gates; CLS did not pass the existing production transport contract.
The next two routes bind the 投资界 articles dated 2026-11-17 (蓝点触控,
D3 round, not cumulative financing) and 2026-11-02 (天链测控,
B+ round, amount undisclosed). Both passed existing production robots,
HTML transport, date and scoped-body checks on 2026-12-13. The latter
expires after 2026-12-17 under the inclusive 45-day rule. No later
publication or expiry override is authorized. Two additional exact sources are the
2026-11-05 投中网 article about 聚时科技 (C round, not the earlier B round)
and 2026-11-21 德和衡 transaction-adviser report about 北辰航天 (reported
angel++ round, not independently verified closing date). The adviser metadata
is read as inert JSON; title and body evidence must agree with the script-stripped
scoped fields. Both retain grade C/corroboration, with no exact event date.
The former expires after 2026-12-20, the latter after 2027-01-05.
The next two fixed documents are non-round news: 新浪财经 on 2026-11-24
(知行机器人, one investor's contribution and stake, not a whole-round total,
classified as 产业投资) and 华控基金 on 2026-11-04 (诺瓦聚变, a portfolio
visit with historical cumulative context, classified as 公司动态).
These preserve C/corroboration and explicit scope notes rather than
claiming a new financing round. The exact visible body must also contain
the entity and required source-specific facts; no expiry extension
(知行 after 2027-01-08, 诺瓦 after 2026-12-19).
No financing-ledger or Gold fields are
created. Their document attempts and successes are reported separately from index
fetches. No third-party body is stored or republished. Initial real acquisition,
source attribution and native article checks do not by themselves authorize live
publication; full refresh and public display checks remain necessary.

The next batched exact routes cover 后摩智能 (投资界, 2026-11-04, reported B round; not a cumulative total or closing date) and 开源中国 (投中网, 2026-12-07, reported D round; round amount undisclosed). Both reuse the existing publisher parsers and grade C corroboration gates. The additional 后摩智能 document complements its existing official index. No new company, source-policy bypass, publication-date override, financing-ledger or Gold data is created.

The November 10 证券时报e公司 report concerns the ST 三木 restructuring
agreement signed through 芯峰光泓, the entity designated by the consortium led
by 芯峰光电. See the [issuer disclosure](https://static.cninfo.com.cn/finalpage/2026-11-11/1225665118.PDF).
The November 30 新浪财经 bulletin cites 企查查 on 欣旺达动力 registered capital.
Neither establishes a new financing round or a closing date. The last eligible
days are December 25, 2026 and January 14, 2027 respectively.

Two additional fixed URLs use the original headline and publication day, a
short editorial scope note, C/corroboration and the existing 45-day check.
They do not generate financing or Gold events.

- 欣旺达动力 (南京日报 via 新浪财经, Dec 14). The Dec 11 milestone
  counts cumulative HEV cells produced. The last eligible day is Jan 28, 2027.
- 霖鼎光学 (江苏省公共资源交易网, Dec 10). The R2026058 result records a
  Dec 9 land award only. The parser checks the heading, stated origin, calendar
  day in both date fields, and adjacent keys and values in the single results
  table. Last eligible day is Jan 24, 2027. Do not count a city mirror twice.

辉羲智能: only the HUIXI-AI/RhinoForge v1.3.0 release page is eligible. Check the exact repository, tag, publication time, visible date and source revision. This covers a source update only, independent of any controller shipments. No asset downloads or runtime distribution.

The 原力无限 (INFIFORCE) route binds the [投资界 report](https://news.pedaily.cn/202611/572086.shtml) dated 2026-11-19. It reports a Pre-B round led by 杭州资本 (stated as the sole investor), not the previous October funding or a cumulative amount. The [robotics industry alliance report](https://www.cdra.com.cn/news/66233) is editorial corroboration, not an independently confirmed closing date. 2026-12-21 read-only Mac evidence: robots allowed, HTTP 200 text/html, source-specific title/date and all five body markers verified by the existing parser. The approved window ends on 2027-01-03. Grade C/corroboration; no new financing-ledger or Gold record.

### Research, signing, technical exchange and operating-site reports

Each URL is bound to a single article. Preserve the original headline and the
publisher's date. Related sources below support editorial review only. These
four articles retain the 45-day window and grade C corroboration role. They
do not establish financing or Gold events.

- 青禾晶元, November 27. Retain only the PKU Physics account of the team's
  support. The November 20 paper and December 10 company update cover the
  same research. Do not infer sole authorship, orders or production.
  Grade C, through January 11, 2027.
- 亿铸科技, November 21. The printed masthead and issue index must agree.
  Require the signing list and full corporate identity inside the same story.
  The [Wuhan weekly report](https://tc.wuhan.gov.cn/sy/gzdt/202611/t20261123_2883268.shtml)
  corroborates the November 20 signing. No order value or plant opening is
  inferred. Grade C, through January 5, 2027.
- 九天睿芯, November 23. Require the author, time and speaker in the article
  about the [November 12 session](https://p.eda.cn/e-1435880667798831105).
  Describe a proposed architecture only. Grade C, through January 7, 2027.
- 零一万物, November 29. The existing mobile parser checks both author fields.
  The [original report](https://m.21jingji.com/article/20261129/herald/8a7696c6fa09a51df27999c75c3a0139.html)
  describes the November 25 opening in Neijiang. The figure refers to overall
  project scale. Grade C, through January 13, 2027.

### December 16 review of two fixed publications

[诺顶智能](https://www.top-leading.com/newsinfo-296.html) published a technical
explanation of MCU handling and sorting on December 11. The headline does
not name the issuer. Require the full company name within the article body
and the passage explaining which functions depend on the test system.
Grade B, corroboration, 公司动态. This provides technical context only.
The last eligible day is January 25, 2027.

The candidate binds only the [December 14 supplier report](https://www.weaver.com.cn/subpage/aboutus/news/32594.html).
泛微 reports a management software collaboration with 东莞普莱信智能技术有限公司.
The evidence covers the supplier's statement only. It establishes no equipment
order, financing, contract amount or completed implementation. Grade C,
corroboration, 公司动态. The last eligible date is January 28, 2027.
The visible date and headline must match the publisher's structured metadata.
The exact URL, publisher, customer and scoped body digest must also match.
Page views and neighboring articles are excluded. Any change to the reviewed
body requires fresh review. Both documents require a separate editorial decision.

### December 15 review of seven individual documents

Use the reviewed article URL, original title, date, publisher and a short
editorial note. Keep publisher text out of the public archive. Each case uses
the existing robots check, HTTPS fetch, 45-day window, identity validation,
deduplication and ordinary quality and retention checks. A blocked or changed
page produces no substitute article. These reports are corroboration only.

| Company | Publication | What the source establishes | Last eligible day |
| --- | --- | --- | --- |
| 趋境科技 | 2026-11-24, 北京日报 via NCSTI | An interview on metered inference and multi-site computing. The earlier funding story is separate. | 2027-01-08 |
| 泉智博 | 2026-11-11, 雷达财经 via 新浪财经 | Registry changes only. Registered capital does not measure proceeds. | 2026-12-26 |
| 邦芯半导体 | 2026-12-11, Shanghai municipal commission | Public consultation, entry 74 and its associated equipment. Final recognition remains unconfirmed. | 2027-01-25 |
| 沐创集成电路 | 2026-12-14, IT时代网 | The publication attributes the designation to the company. It provides no separate ministry confirmation. | 2027-01-28 |
| 瑞启深空 | 2026-11-29, 苏州日报 via 苏州新闻网 | Model introduction at the Shenzhen fair, with a way to review the underlying evidence. | 2027-01-13 |
| 中科卓尔 | 2026-11-07, 金融投资报 | Participation in a group signing. The six-party total cannot be attributed to one company. | 2026-12-22 |
| 仁烁光能 | 2026-12-14, 通威集团 | Technical standards proposed at the [November 17 meeting](https://www.tongwei.com/index.php/news/detail/171925.html). This is separate from any procurement or production announcement. | 2027-01-28 |

The newspaper masthead prints its issue date using a fixed string. Read only
that date without executing JavaScript, require the same issue in the article
link, and remove scripts from all article text. The NCSTI article reuses the
existing three-date check. Other layouts match the visible publication fields
and constrain the evidence to the corresponding article or announcement.

### Shanghai superconductivity project notification and schedule

For 量晶科技 the commission published the [notice](https://stcsm.sh.gov.cn/zwgk/tzgs/gsgg/bsgsgg/kjjhxmjggb/20261112/c1436dbbce1e44bca38402d8a88de4d7.html)
on November 12, 2026. Its signature date is November 9. The last eligible
publication day is December 27. Only the [attached project list](https://stcsm.sh.gov.cn/cmsres/08/08a7845e20ed4040be04b50266249ddf/cff3616623816a430202aee4af36f47d.pdf)
identifies the contractor. Row 2 binds project 26DZ3008200 to 上海量晶万维科技有限公司.
The listed amount covers ten projects. No individual amount or production
milestone can be inferred.

Each attempt checks both exact URLs under the same HTTPS and robots rules.
The attachment must match the reviewed 120,070-byte PDF (SHA-256
`2c823a3ce3d9185337bd2939e8e32b150cfacea4e6de0b2619092efce23ca658`).
A changed file, missing link or failed request holds the item for review.
Store the digest as evidence and link to the notice. Never serve the PDF.
