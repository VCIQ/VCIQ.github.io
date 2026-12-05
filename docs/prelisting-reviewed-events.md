# Reviewed cross-platform company events

This public snapshot records an explicitly reviewed relationship between original
public source pages. It is rendered on the innovation channel under
`#reviewed-company-events`. It does not enter the automatic article ledger,
source-health yield, company-coverage count, candidate queue, financing data, or
Gold data.

## NeuroXess: continuous life-task validation

The reviewed event date is **2026-11-16**. The company's original page describes
the “模拟人生” test environment and four categories of continuous life tasks.
The Business School magazine Weibo post refers to the November 16 announcement
and repeats the same task scenarios and selected reported metrics. Xinkuaibao's
own news page explicitly displays November 16, 2026 and describes the same
participant, four categories of tasks, core latency and completion metric.
The three sources support **same-event media restatement**. This is a comparison
of company disclosure and media coverage, not independent validation of clinical
effectiveness, a newly observed follow-up experiment, or proof of verbatim republication.
The role `issuer_original` identifies the subject company's firsthand disclosure,
not the earliest publication within that day. The company's page gives no time
of day, so no ordering between its publication and the publisher's 17:28 is asserted.

| Source | Original URL | Publication evidence |
| --- | --- | --- |
| Company original | https://www.neuroxess.com/news/naohukejidazaomonirenshengweilaishiyanchangtuijinnaodiandashujuzhenshiwulishijiemoxingai/ | Both page heading and body explicitly state 2026-11-16; day precision. |
| Business School magazine on Weibo | https://weibo.com/2/detail/5366190159433181 | Original platform page displays `11-17 10:34`; year and timezone are not displayed. `publishedAt` remains null. The referenced official event supplies 2026 as context only. |
| Xinkuaibao on its publisher website | https://www.xkb.com.cn/articleDetail/538254 | Original publisher page explicitly displays `2026-11-16 17:28`. `publishedAt` is `2026-11-16` with day precision. The raw local clock is retained without assigning a timezone or converting it to UTC. |

The initial two originals were opened and inspected at
**2026-12-05T07:51:59Z**, with their initial review at **2026-12-05T07:53:59Z**.
The Xinkuaibao original was first opened and inspected in the supplemental review
at **2026-12-05T10:48:54Z**; it had previously appeared only as a search lead.
The existing event ID, event date and `firstObservedAt` remain unchanged.
The three-source review is recorded at **2026-12-05T10:55:44Z**. The page separately
shows each source's observation time. These are this-review observations, not
claims about the first time the URLs were discovered anywhere, and none is
backdated to the November publication date.

A corroborating Shanghai Securities News original Weibo post was also opened:
https://weibo.com/2/detail/5365924577148961 . Its retrieved page exposed only a
cached relative time, so it was not assigned an absolute publication date or
added as another independently dated event. Mention of its WeChat account in
the body does not prove retrieval of a WeChat original.

## Validation and display

`config/prelisting_reviewed_events.json` is a strict public manifest. The parser
requires the original source to supply the event date, matches every secondary
source to the reviewed relation, rejects duplicate sources and private fields,
preserves partial platform dates, and keeps observation/review timestamps
separate. The current URL allowlist is limited to the reviewed NeuroXess official
news paths, canonical Weibo post URLs, and HTTPS `www.xkb.com.cn/articleDetail/<positive-numeric-id>`
publisher pages. Publisher URLs cannot add queries, fragments, host aliases or
credentials. Publisher evidence must retain an explicit full calendar date whose
raw display agrees with `publishedAt`; an optional displayed local clock does not
authorize an invented timezone. The component labels these three platform types
as company website, publisher website and Weibo. Expanding the allowlist requires
a code review.

Run the focused checks with:

```sh
node --import tsx --test tests/prelisting-reviewed-events.test.ts tests/innovation-wechat-media.test.ts
```

The page orders cases by the official event date. The published case is labelled
as a public-source review and does not claim completed collection from WeChat,
Xiaohongshu, Zhihu, Bilibili, or all 42 companies. Existing WeChat public records
keep their own schema and are not rewritten by this feature.
