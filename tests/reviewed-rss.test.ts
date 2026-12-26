import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs";
import test from "node:test";
import { innovationReviewedRssArticles, isInnovationReviewedRssArticle, isReviewedRssArticle, mergeReviewedRssArticles,
  parseReviewedRssFeed, readReviewedRssResponse, REVIEWED_RSS_MAX_BYTES, reviewedRssBootstrap,
  reviewedRssItemToArticle, verifyReviewedRssFeed, type ReviewedRssFeed, type ReviewedRssItem } from "../lib/reviewed-rss";
import type { LiveIntelligenceEvent } from "../lib/use-articles";

function stable(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stable).join(",")}]`;
  if (value && typeof value === "object") return `{${Object.entries(value).sort(([a], [b]) => a.localeCompare(b, "en"))
    .map(([key, item]) => `${JSON.stringify(key)}:${stable(item)}`).join(",")}}`;
  return JSON.stringify(value);
}
function item(code = "story-one", innovation = true): ReviewedRssItem {
  const href = `https://mp.weixin.qq.com/s/${code}`;
  return { id: `rss-${createHash("sha256").update(href).digest("hex").slice(0, 24)}`, revision: 1,
    title: "编辑确认的标题", summary: "该文章的公开简短摘要。", href, source: "示例公众号",
    publishedAt: "2026-12-07T03:00:00.000Z", track: "AI / AGI", eventType: "", innovation };
}
function feed(items = [item()]): ReviewedRssFeed {
  const body = { items, tombstones: [] };
  return { schemaVersion: 1, source: "wechat-rss-editorial", generatedAt: "2026-12-07T04:00:00.000Z",
    contentHash: createHash("sha256").update(stable(body)).digest("hex"), ...body };
}

test("reviewed Business articles verify with original identity and cannot enter innovation", async () => {
  const business = { ...item("business-reviewed", false), track: "商业" };
  const parsed = await verifyReviewedRssFeed(feed([business]));
  assert.deepEqual(parsed.items, [business]);
  await assert.rejects(verifyReviewedRssFeed(feed([{ ...business, innovation: true }])), /editorial selection/u);
});

test("empty seed is visibly unpublished and matches the Python feed hash contract", async () => {
  const seed = Object.freeze({
    schemaVersion: 1, source: "wechat-rss-editorial", generatedAt: "",
    contentHash: "8446f1b9b818fba769a8a53af9c60db3ec985f0afcbc12814ebb8e55991b2a55",
    items: Object.freeze([]), tombstones: Object.freeze([]),
  });
  const value = await verifyReviewedRssFeed(seed);
  assert.equal(value.generatedAt, "");
  assert.equal(value.items.length, 0);
  assert.equal(value.contentHash, "8446f1b9b818fba769a8a53af9c60db3ec985f0afcbc12814ebb8e55991b2a55");
});

test("committed RSS publication data satisfies the feed contract at any publication count", async () => {
  const committed = JSON.parse(fs.readFileSync(new URL("../public/data/reviewed-rss.json", import.meta.url), "utf8"));
  const verified = await verifyReviewedRssFeed(committed);
  assert.deepEqual(verified, committed);
});

test("RSS consumer preserves publisher metadata and never infers companies or verified facts", async () => {
  const parsed = await verifyReviewedRssFeed(feed());
  const event = reviewedRssItemToArticle(parsed.items[0]);
  assert.equal(event.source.platform, "微信 RSS");
  assert.equal(event.source.name, "示例公众号");
  assert.equal(event.source.level, "待交叉验证");
  assert.equal(event.company, "");
  assert.deepEqual(event.mentionedCompanies, []);
  assert.equal(isReviewedRssArticle(event), true);
  assert.equal(isInnovationReviewedRssArticle(event), true);
  assert.equal(isInnovationReviewedRssArticle(reviewedRssItemToArticle(item("other", false))), false);
});

test("private fields, noncanonical links and stale hashes are rejected", async () => {
  assert.throws(() => parseReviewedRssFeed({ ...feed(), receipt: "private" }));
  assert.throws(() => parseReviewedRssFeed(feed([{ ...item(), company: "候选公司" } as ReviewedRssItem])));
  for (const href of ["https://rss.example/feed", "https://mp.weixin.qq.com/s/story?scene=1",
    "https://mp.weixin.qq.com/s?mid=1&__biz=a&idx=1", "https://mp.weixin.qq.com/s?__biz=a&mid=1&idx=1&sn=x"]) {
    assert.throws(() => parseReviewedRssFeed(feed([{ ...item(), href }])));
  }
  const invalid = feed();
  invalid.items[0].title = "修改后未更新校验值";
  await assert.rejects(verifyReviewedRssFeed(invalid), /hash/u);
});

test("signed long-form WeChat RSS links retain the source signature with strict validation", async () => {
  const href = "https://mp.weixin.qq.com/s?__biz=ABC%3D%3D&mid=123&idx=2&sn=0123456789abcdef0123456789abcdef";
  const unsigned = href.replace(/&sn=.*$/u, "");
  const signed: ReviewedRssItem = { ...item(), href,
    id: `rss-${createHash("sha256").update(unsigned).digest("hex").slice(0, 24)}` };
  assert.equal((await verifyReviewedRssFeed(feed([signed]))).items[0].href, href);
  const legacy: ReviewedRssItem = { ...item(), href: unsigned,
    id: `rss-${createHash("sha256").update(unsigned).digest("hex").slice(0, 24)}` };
  assert.throws(() => parseReviewedRssFeed(feed([signed, legacy])), /Duplicate RSS identity/u);
  for (const invalid of [
    href.replace("&sn=", "&scene=1&sn="),
    href.replace(/&sn=.*$/u, "&sn=nothex"),
    href.replace(/&sn=.*$/u, "&sn=0123456789abcdef"),
    href.replace("&sn=", "&sn=0123456789abcdef0123456789abcdef&sn="),
    href.replace("&sn=", "&chksm=1&sn="),
  ]) {
    assert.throws(() => parseReviewedRssFeed(feed([{ ...signed, href: invalid }])));
  }
});

test("canonical URL duplicate keeps canonical quality in shared channels while RSS keeps reviewed editorial fields", () => {
  const rss = item();
  const canonical: LiveIntelligenceEvent = { id: "canonical", sourceId: "official", title: "原有正式标题", summary: "原有正式摘要",
    company: "正式公司", type: "公司动态", region: "中国", sector: "半导体", publishedAt: "2026-12-07", importance: 88,
    source: { name: "正式发布方", url: rss.href, level: "官方披露", platform: "公司官网" } };
  const merged = mergeReviewedRssArticles([canonical], [rss]);
  assert.equal(merged.length, 1);
  assert.equal(merged[0].id, canonical.id);
  assert.deepEqual(merged[0].source, canonical.source);
  assert.equal(merged[0].importance, 88);
  assert.equal(isInnovationReviewedRssArticle(merged[0]), true);
  const sourceView = reviewedRssItemToArticle(rss);
  assert.equal(sourceView.title, "编辑确认的标题");
  assert.equal(sourceView.company, "");
  assert.equal(sourceView.source.level, "待交叉验证");
  const innovationView = innovationReviewedRssArticles(merged, [rss]);
  assert.equal(innovationView.length, 1);
  assert.deepEqual(innovationView[0], sourceView);
  assert.equal(innovationView[0].summary, rss.summary);
  assert.equal(innovationView[0].sector, rss.track);
  assert.equal(innovationView[0].company, "");
  assert.deepEqual(innovationReviewedRssArticles([canonical], [{ ...rss, innovation: false }]), [canonical]);
  assert.deepEqual(innovationReviewedRssArticles([canonical], []), [canonical]);
  assert.equal(isReviewedRssArticle(canonical), false);
});

test("withdrawals remove RSS-only rows and prior RSS annotations without deleting canonical articles", () => {
  const initial = mergeReviewedRssArticles([], [item()]);
  assert.equal(mergeReviewedRssArticles(initial, []).length, 0);
  const canonical = { ...reviewedRssItemToArticle(item()), id: "canonical", sourceId: "official" };
  const merged = mergeReviewedRssArticles([canonical], []);
  assert.equal(merged.length, 1);
  assert.equal(isReviewedRssArticle(merged[0]), false);
});

test("server bootstrap is bounded and does not serialize withdrawal history", () => {
  const value = feed(Array.from({ length: 50 }, (_, index) => item(`story-${index}`)));
  const bootstrap = reviewedRssBootstrap(value);
  assert.equal(bootstrap.items.length, 24);
  assert.equal(bootstrap.totalCount, 50);
  assert.equal("tombstones" in bootstrap, false);
});

test("streamed RSS responses are bounded before decoding and valid responses are verified", async () => {
  const valid = await readReviewedRssResponse(new Response(JSON.stringify(feed())));
  assert.equal(valid.items.length, 1);
  let cancelled = false;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) { controller.enqueue(new Uint8Array(REVIEWED_RSS_MAX_BYTES + 1)); },
    cancel() { cancelled = true; },
  });
  await assert.rejects(readReviewedRssResponse(new Response(stream)), /byte limit/u);
  assert.equal(cancelled, true);
});

test("homepage RSS navigation follows innovation and links to the distinct source view", () => {
  const component = fs.readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
  assert.ok(component.indexOf('{ id: "rss", label: "RSS" }') > component.indexOf('{ id: "innovation", label: "科创" }'));
  assert.ok(component.indexOf('{ id: "rss", label: "RSS" }') < component.indexOf('{ id: "ai", label: "AI / AGI"'));
  assert.match(component, /channel === "rss" \? rssArticles/u);
  assert.match(component, /searchParams\.set\("channel", nextChannel\)/u);
  assert.match(component, /URLSearchParams\(window\.location\.search\)\.get\("channel"\)/u);
  assert.match(component, /尚无已收录的 RSS 文章/u);
});
