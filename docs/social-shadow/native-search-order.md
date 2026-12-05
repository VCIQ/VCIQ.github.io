# Explicit ordering for repeated native searches

The first bounded acceptance observations proved collection and storage could
run. XHS returned an October recruitment post; Bilibili returned an old video
without a matched query term. Those remain valid discovery observations with
their real dates and relevance limitations. They are not current company news.

The previous bootstrap calls omitted the pinned client's ordering arguments.
With a one-page, one-record acceptance budget, the default relevance result can
recur on later runs. The committed policy now explicitly sets
`nativeSearchOrder: "latest"`. The planner copies it into native jobs as
`searchOrder`, and each bootstrap passes the existing upstream enum. Old policies
and recorded jobs without this optional field retain relevance ordering.

## Exact pinned API mapping

The reviewed source is MediaCrawler commit
`8f583999006d5b692272c608440e193ca282e73b`; no upstream patch is applied.

| Platform | Native argument | `latest` enum/value | Previous relevance value |
| --- | --- | --- | --- |
| XHS | `sort` | `SearchSortType.LATEST` / `time_descending` | `general` |
| Bilibili | `order` | `SearchOrderType.LAST_PUBLISH` / `pubdate` | empty string |
| Weibo | `search_type` | `SearchType.REAL_TIME` / `61` | `1` |
| Zhihu | `sort` | `SearchSort.CREATE_TIME` / `created_time` | empty string |

The source declarations are in the pinned
[XHS](https://github.com/NanmiCoder/MediaCrawler/blob/8f583999006d5b692272c608440e193ca282e73b/media_platform/xhs/field.py),
[Bilibili](https://github.com/NanmiCoder/MediaCrawler/blob/8f583999006d5b692272c608440e193ca282e73b/media_platform/bilibili/field.py),
[Weibo](https://github.com/NanmiCoder/MediaCrawler/blob/8f583999006d5b692272c608440e193ca282e73b/media_platform/weibo/field.py), and
[Zhihu](https://github.com/NanmiCoder/MediaCrawler/blob/8f583999006d5b692272c608440e193ca282e73b/media_platform/zhihu/field.py)
modules and the corresponding `client.py` methods. These are existing upstream
API arguments, not a claim that the platforms guarantee perfect chronological
ranking or expose an officially supported public collection API.

Each transport accepts only the selected job's exact order. The other endpoints,
query text, page sizes, native time arguments, delays, response limits and request
budgets remain constrained. XHS also checks the exact serialized search payload
before any HTTP request. Unsupported or conflicting ordering fails closed;
there is no retry using a different order.

## State and evidence boundaries

Ordering is execution policy: `queryId` and `jobId` stay unchanged. The policy
hash, explicit job field and pinned code identify the new execution. Existing
query `nextDueAt`, leases, backoff, and platform pauses continue to apply. In
particular, an authentication pause is not removed by choosing latest or by
changing the policy. No scheduler state or historical acceptance receipt is
migrated or rewritten.

This change does not add a publication date filter. Job `window` values and
normalizer semantics remain unchanged; latest ordering can still return older
or unrelated content. Such observations retain their actual source dates and
matched-term results and need the existing review/publication gates. It does
not promote observations to articles or change the production 45-day window.
WeChat collection, authentication behavior and grants are unchanged.

The activation defaults remain disabled and publication remains false. Bounded
acceptance still caps each invocation at one registered query, one page, and one
record. Tests use injected clients and synthetic responses; live results must
be reported from separate actual run receipts after the due-time and pause
checks permit an execution.
