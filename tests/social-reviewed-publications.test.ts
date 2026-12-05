import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { parseSocialReviewedPublications, socialPublicationsForArticle, socialPlatformLabel, socialPublicationDateLabel } from "../lib/social-reviewed-publications";

// Every publication below is synthetic and is never included in the public manifest.
function sample() {
  const item = {id: "social-reviewed-synthetic", sourceId: "user-source-social-reviewed-xhs",
    title: "艾利特机器人发布离线测试样机（仅测试）", summary: "合成材料，不代表真实事件。",
    publishedAt: "2026-12-04", company: "艾利特机器人", firstSeenAt: "2026-12-05T08:00:00Z",
    source: {name: "合成媒体", url: "https://www.xiaohongshu.com/explore/000000000000000000000001",
      platform: "小红书", level: "待交叉验证", sourceRole: "discovery", evidenceGrade: "D"}};
  const row = {releaseId: "a".repeat(64), mode: "article", article: {
    id: item.id, sourceId: item.sourceId, url: item.source.url, title: item.title,
    summarySha256: createHash("sha256").update(item.summary).digest("hex"), publishedAt: item.publishedAt,
    company: item.company, companySlug: null, sourceName: item.source.name, sourcePlatform: item.source.platform,
    sourceLevel: item.source.level, sourceRole: "discovery", evidenceGrade: "D"}, trackSlug: "track-jq5v2n",
    source: {platform: "xhs", url: item.source.url, title: item.title, titleOrigin: "upstream", publisher: "合成媒体",
      publishedAt: "2026-12-04T09:30:00+08:00", publishedPrecision: "second", publishedAtRaw: "2026-12-04 09:30"},
    firstSeenAt: item.firstSeenAt,
    collection: {method: "bounded_worker", provider: "mediacrawler", observedAt: "2026-12-05T09:00:00Z",
      batchSha256: "b".repeat(64), firstSeenBatchSha256: "c".repeat(64), receiptSha256: "d".repeat(64)},
    review: {method: "project_authorized_assistant", reviewedBy: "synthetic-reviewer", reviewedAt: "2026-12-05T10:00:00Z",
      sourceCheckedAt: "2026-12-05T09:40:00Z", evidenceSha256: "e".repeat(64)},
    event: {date: "2026-12-04", relationship: "originality_unresolved"}};
  return {item, row, manifest: {schemaVersion: 1, kind: "social-reviewed-publications", records: [row]}};
}

test("only exact reviewed article material exposes separately dated public provenance", () => {
  const {item, row, manifest} = sample();
  assert.equal(parseSocialReviewedPublications(manifest).length, 1);
  assert.deepEqual(socialPublicationsForArticle(item, manifest), [row]);
  for (const changed of [{...item, company: "脑虎科技"}, {...item, summary: "later material"},
    {...item, firstSeenAt: "2026-12-05T10:00:00Z"}, {...item, curated: true},
    {...item, source: {...item.source, evidenceGrade: "B"}}])
    assert.deepEqual(socialPublicationsForArticle(changed, manifest), []);
  assert.notEqual(row.firstSeenAt, row.review.reviewedAt);
  assert.equal(socialPlatformLabel("wb"), "微博");
  assert.deepEqual(socialPublicationsForArticle(item), []);
});

test("source platform URL scope, private fields, date precision and attribution stay strict", () => {
  const cases: ((row: ReturnType<typeof sample>["row"]) => void)[] = [
    row => { row.source.url += "?xsec_token=secret"; },
    row => { row.source.url += "\n"; },
    row => { row.source.url = row.source.url.replace(".com/", ".com.evil/ "); },
    row => { row.source.platform = "wb"; },
    row => { row.source.publishedAt = "12-04"; },
    row => { row.source.publishedAtRaw = "2026-12-04 17:30"; },
    row => { row.source.publishedAtRaw = "2026-12-04"; },
    row => { row.source.publishedPrecision = "unknown"; },
    row => { row.review.reviewedBy = "/Users/private/operator"; },
    row => { row.collection.method = "operator_html"; },
    row => { row.article.company = "未登记的合成测试企业"; },
    row => { row.article.evidenceGrade = "B"; },
    row => { row.event.date = "2026-12-05"; },
    row => { row.event.relationship = "issuer_original"; },
  ];
  for (const change of cases) {
    const {item, row, manifest} = sample(); change(row);
    assert.throws(() => parseSocialReviewedPublications(manifest));
    assert.deepEqual(socialPublicationsForArticle(item, manifest), []);
  }
});

test("same-event source requires an actual related link and never changes the target firstSeen", () => {
  const {item, row, manifest} = sample();
  row.mode = "related_source"; row.event.relationship = "same_event_restatement";
  row.source.url = "https://www.xiaohongshu.com/explore/000000000000000000000002";
  row.firstSeenAt = "2026-12-05T08:30:00Z";
  assert.deepEqual(socialPublicationsForArticle(item, manifest), []);
  const withRelated = {...item, relatedSources: [{url: row.source.url}]};
  assert.equal(socialPublicationsForArticle(withRelated, manifest).length, 1);
  assert.equal(withRelated.firstSeenAt, "2026-12-05T08:00:00Z");
  assert.equal(row.firstSeenAt, "2026-12-05T08:30:00Z");
});

test("normalized second precision does not imply the source supplied a timezone", () => {
  const [row] = parseSocialReviewedPublications(sample().manifest);
  const label = socialPublicationDateLabel(row.source);
  assert.match(label, /原文时间字段 2026-12-04 09:30（时区未标明）/u);
  assert.match(label, /归一化时间 2026-12-04 09:30:00\+08:00/u);
  assert.doesNotMatch(label, /原文发布时间/u);
});

test("explicit source offsets and native timestamps keep their original fields", () => {
  const [row] = parseSocialReviewedPublications(sample().manifest);
  const zoned = socialPublicationDateLabel({...row.source, publishedAtRaw: "2026-12-04T09:30:00+08:00"});
  assert.match(zoned, /原文发布时间 2026-12-04T09:30:00\+08:00/u);
  assert.doesNotMatch(zoned, /时区未标明/u);
  const epoch = String(Date.parse(row.source.publishedAt) / 1000);
  const native = socialPublicationDateLabel({...row.source, publishedAtRaw: epoch});
  assert.ok(native.includes(`原文时间戳 ${epoch}`));
  assert.match(native, /归一化时间 2026-12-04 09:30:00\+08:00/u);
  assert.doesNotMatch(native, /时区未标明/u);
});

test("day precision preserves a raw clock without inventing midnight or a timezone", () => {
  const source = {publishedAt: "2026-12-04", publishedPrecision: "day" as const, publishedAtRaw: "2026-12-04 09:30"};
  assert.equal(socialPublicationDateLabel(source),
    "原文日期字段 2026-12-04 09:30（时区未标明）；归一化发布日期 2026-12-04");
  const dayOnly = socialPublicationDateLabel({...source, publishedAtRaw: "2026.12.04"});
  assert.equal(dayOnly, "原文日期字段 2026.12.04；归一化发布日期 2026-12-04");
});
