import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { parsePrelistingReviewedEvents, reviewedEventPlatformLabel, reviewedEventPublicationLabel } from "../lib/prelisting-reviewed-events";

const manifest = () => JSON.parse(fs.readFileSync(new URL("../config/prelisting_reviewed_events.json", import.meta.url), "utf8"));
const invalid = (change: (data: ReturnType<typeof manifest>) => void) => {
  const data = manifest();
  change(data);
  assert.throws(() => parsePrelistingReviewedEvents(data), /Invalid reviewed prelisting event snapshot/u);
};

test("reviewed real case retains official event date, platform originals and this-run observations", () => {
  const [event] = parsePrelistingReviewedEvents(manifest());
  assert.equal(event.id, "neuroxess-20261116-life-scenario-validation");
  assert.equal(event.eventDate, "2026-11-16");
  assert.equal(event.firstObservedAt, "2026-12-05T07:51:59Z");
  assert.equal(event.verificationMethod, "manual_public_sources");
  assert.equal(event.sources.length, 3);
  assert.equal(event.sources[1].url, "https://weibo.com/2/detail/5366190159433181");
  assert.equal(event.sources[1].publication.publishedAt, null);
  assert.match(reviewedEventPublicationLabel(event.sources[1].publication), /年份未显示/u);
  const publisher = event.sources[2];
  assert.equal(publisher.id, "xkb-538254-20261116");
  assert.equal(publisher.platform, "publisher_website");
  assert.equal(publisher.role, "media_restatement");
  assert.equal(publisher.url, "https://www.xkb.com.cn/articleDetail/538254");
  assert.deepEqual(publisher.publication, {
    precision: "day", raw: "2026-11-16 17:28", publishedAt: "2026-11-16",
    basis: "original_page_explicit_date",
  });
  assert.equal(publisher.observedAt, "2026-12-05T10:48:54Z");
  assert.equal(event.sources[0].observedAt, event.firstObservedAt);
  assert.equal(event.sources[1].observedAt, event.firstObservedAt);
  assert.ok(Date.parse(event.review.reviewedAt) >= Date.parse(publisher.observedAt));
  const tracking = JSON.parse(fs.readFileSync(new URL("../config/user_tracking.json", import.meta.url), "utf8"));
  const track = tracking.tracks.find((row: {slug: string}) => row.slug === event.trackSlug);
  assert.ok(track.sampleCompanies.includes(event.company));
});

test("partial platform dates cannot acquire an invented absolute publication date", () => {
  invalid((data) => { data.events[0].sources[1].publication.publishedAt = "2026-11-17"; });
  invalid((data) => { data.events[0].sources[1].publication.raw = "02-30 10:34"; });
  invalid((data) => { data.events[0].sources[1].publication.yearContext = 2025; });
  invalid((data) => { data.events[0].sources[1].publication.basisSourceId = "unrelated-source"; });
});

test("reviewed relationships require exact original source and every distinct secondary", () => {
  invalid((data) => { data.events[0].relation.originalSourceId = "wrong-original"; });
  invalid((data) => { data.events[0].relation.secondarySourceIds = ["missing-secondary"]; });
  invalid((data) => { data.events[0].relation.secondarySourceIds = ["weibo-5366190159433181"]; });
  invalid((data) => { data.events[0].sources.push(data.events[0].sources[1]); });
  invalid((data) => { data.events[0].eventDate = "2026-12-05"; });
  invalid((data) => { data.events.push(data.events[0]); });
});

test("repost pages, platform searches, unsafe URLs and private fields cannot become public source evidence", () => {
  for (const url of ["https://finance.sina.com.cn/a.shtml", "https://weibo.com/search?q=test",
    "https://weibo.com.evil.test/2/detail/5366190159433181",
    "https://weibo.com/2/detail/5366190159433181?token=private",
    "https://weibo.com/2/detail/5366190159433181\n", "javascript:alert(1)"])
    invalid((data) => { data.events[0].sources[1].url = url; });
  invalid((data) => { data.events[0].sources[1].cookie = "private"; });
  invalid((data) => { data.events[0].sources[1].evidence.kind = "search_snippet"; });
  invalid((data) => { data.events[0].summary = "<script>unsafe</script>"; });
  invalid((data) => { data.events[0].eventType = "financing"; });
});

test("publisher originals keep a narrow host and numeric article path without weakening Weibo", () => {
  for (const url of ["https://www.xkb.com.cn/", "https://www.xkb.com.cn/search?q=538254",
    "http://www.xkb.com.cn/articleDetail/538254", "https://xkb.com.cn/articleDetail/538254",
    "https://www.xkb.com.cn.evil.test/articleDetail/538254",
    "https://www.xkb.com.cn@evil.test/articleDetail/538254",
    "https://www.xkb.com.cn/articleDetail/not-an-id", "https://www.xkb.com.cn/articleDetail/0",
    "https://www.xkb.com.cn/articleDetail/538254/", "https://www.xkb.com.cn/articleDetail/538254?token=private",
    "https://www.xkb.com.cn/articleDetail/538254#article", "https://www.xkb.com.cn/articleDetail/538254\n",
    " https://www.xkb.com.cn/articleDetail/538254", "https://finance.sina.com.cn/a.shtml"])
    invalid((data) => { data.events[0].sources[2].url = url; });
  invalid((data) => { data.events[0].sources[2].platform = "weibo"; });
  invalid((data) => { data.events[0].sources[1].platform = "publisher_website"; });
  invalid((data) => { data.events[0].sources[2].role = "issuer_original"; });
});

test("publisher dates retain only the explicit day and raw local clock", () => {
  invalid((data) => { data.events[0].sources[2].publication.publishedAt = "2026-11-17"; });
  for (const raw of ["2025-11-16 17:28", "2026-11-16 24:00", "2026-11-16 17:60",
    "2026-11-16 17:28Z", "2026-11-16 17:28+08:00", "2026-11-16 17:28 北京时间"])
    invalid((data) => { data.events[0].sources[2].publication.raw = raw; });
  invalid((data) => { data.events[0].sources[2].publication.timezone = "Asia/Shanghai"; });
  invalid((data) => { data.events[0].sources[2].publication = structuredClone(data.events[0].sources[1].publication); });
  invalid((data) => { data.events[0].review.reviewedAt = "2026-12-05T10:48:53Z"; });
  invalid((data) => { data.events[0].sources[2].observedAt = "2026-12-05T07:00:00Z"; });
});

test("source labels distinguish publisher pages and preserve the unconfirmed clock timezone", () => {
  const [event] = parsePrelistingReviewedEvents(manifest());
  assert.deepEqual(event.sources.map((row) => reviewedEventPlatformLabel(row.platform)), ["官网", "微博", "媒体网站"]);
  assert.equal(reviewedEventPublicationLabel(event.sources[0].publication), "原文发布日期 2026-11-16");
  assert.equal(reviewedEventPublicationLabel(event.sources[2].publication),
    "原文发布日期 2026-11-16；页面显示 2026-11-16 17:28（时区未标明）");
  assert.match(reviewedEventPublicationLabel(event.sources[1].publication), /年份未显示，时区未标明/u);
});

test("observation and review timestamps cannot backdate discovery or impersonate automated collection", () => {
  invalid((data) => { data.events[0].firstObservedAt = "2026-11-16T00:00:00Z"; });
  invalid((data) => { data.events[0].review.reviewedAt = "2026-12-05T07:00:00Z"; });
  invalid((data) => { data.events[0].verificationMethod = "automated_worker"; });
  invalid((data) => { data.events[0].sources[0].observedAt = "2026-11-15T00:00:00Z"; });
});

test("reviewed cases sort by original event date instead of fresh review time", () => {
  const data = manifest();
  const previous = structuredClone(data.events[0]);
  previous.id = "synthetic-earlier-event";
  previous.eventDate = "2026-10-16";
  previous.sources[0].publication.publishedAt = "2026-10-16";
  previous.firstObservedAt = "2026-12-06T00:00:00Z";
  previous.review.reviewedAt = "2026-12-06T00:01:00Z";
  for (const source of previous.sources) source.observedAt = previous.firstObservedAt;
  data.events.unshift(previous);
  assert.equal(parsePrelistingReviewedEvents(data)[0].id, "neuroxess-20261116-life-scenario-validation");
});
