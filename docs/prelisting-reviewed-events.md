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
and repeats the same task scenarios and selected reported metrics. This supports
**same-event media restatement**, rather than an independent later experiment.
This is a comparison of company disclosure and media coverage, not independent
validation of clinical effectiveness.

| Source | Original URL | Publication evidence |
| --- | --- | --- |
| Company original | https://www.neuroxess.com/news/naohukejidazaomonirenshengweilaishiyanchangtuijinnaodiandashujuzhenshiwulishijiemoxingai/ | Both page heading and body explicitly state 2026-11-16; day precision. |
| Business School magazine on Weibo | https://weibo.com/2/detail/5366190159433181 | Original platform page displays `11-17 10:34`; year and timezone are not displayed. `publishedAt` remains null. The referenced official event supplies 2026 as context only. |

Both originals were opened and their bodies inspected during this review. The
recorded first observation for this review is **2026-12-05T07:51:59Z**; the review
record is **2026-12-05T07:53:59Z**. Neither date is backdated to November. This
does not claim that these URLs were first discovered anywhere on that date.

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
news paths and canonical Weibo post URLs; expanding it requires a code review.

Run the focused checks with:

```sh
node --import tsx --test tests/prelisting-reviewed-events.test.ts tests/innovation-wechat-media.test.ts
```

The page orders cases by the official event date. The published case is labelled
as a public-source review and does not claim completed collection from WeChat,
Xiaohongshu, Zhihu, Bilibili, or all 42 companies. Existing WeChat public records
keep their own schema and are not rewritten by this feature.
