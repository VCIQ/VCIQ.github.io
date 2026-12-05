import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { parsePrelistingReviewedEvents, reviewedEventPublicationLabel } from "../lib/prelisting-reviewed-events";

const manifest = () => JSON.parse(fs.readFileSync(new URL("../config/prelisting_reviewed_events.json", import.meta.url), "utf8"));
const invalid = (change: (data: ReturnType<typeof manifest>) => void) => {
  const data = manifest();
  change(data);
  assert.throws(() => parsePrelistingReviewedEvents(data), /Invalid reviewed prelisting event snapshot/u);
};

test("reviewed real case retains official event date, platform originals and this-run observations", () => {
  const [event] = parsePrelistingReviewedEvents(manifest());
  assert.equal(event.eventDate, "2026-11-16");
  assert.equal(event.firstObservedAt, "2026-12-05T07:51:59Z");
  assert.equal(event.verificationMethod, "manual_public_sources");
  assert.equal(event.sources[1].url, "https://weibo.com/2/detail/5366190159433181");
  assert.equal(event.sources[1].publication.publishedAt, null);
  assert.match(reviewedEventPublicationLabel(event.sources[1].publication), /年份未显示/u);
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
  invalid((data) => { data.events[0].sources.push(data.events[0].sources[1]); });
  invalid((data) => { data.events[0].eventDate = "2026-12-05"; });
  invalid((data) => { data.events.push(data.events[0]); });
});

test("repost pages, platform searches, unsafe URLs and private fields cannot become public source evidence", () => {
  for (const url of ["https://finance.sina.com.cn/a.shtml", "https://weibo.com/search?q=test",
    "https://weibo.com.evil.test/2/detail/5366190159433181",
    "https://weibo.com/2/detail/5366190159433181?token=private", "javascript:alert(1)"])
    invalid((data) => { data.events[0].sources[1].url = url; });
  invalid((data) => { data.events[0].sources[1].cookie = "private"; });
  invalid((data) => { data.events[0].sources[1].evidence.kind = "search_snippet"; });
  invalid((data) => { data.events[0].summary = "<script>unsafe</script>"; });
  invalid((data) => { data.events[0].eventType = "financing"; });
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
