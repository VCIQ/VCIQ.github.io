import assert from "node:assert/strict";
import test from "node:test";
import { combinedRssItems, type AutomaticRssFeed } from "../lib/automatic-rss";
import { materialUrl, type ReviewedRssFeed, type ReviewedRssItem } from "../lib/reviewed-rss";
import { homepageMaterialUrl } from "../lib/homepage-event-identity";

const baseHref = "https://mp.weixin.qq.com/s?__biz=ABC%3D%3D&mid=123&idx=2";
const signedHref = `${baseHref}&sn=0123456789abcdef0123456789abcdef`;
const article: ReviewedRssItem = {
  id: "rss-" + "a".repeat(24), revision: 1, title: "人工确认的文章",
  summary: "", href: baseHref, source: "合成公众号",
  publishedAt: "2026-12-09T00:00:00.000Z",
  track: "AI / AGI", eventType: "", innovation: true,
};

test("a signed WeChat article and its legacy URL have one stable display identity", () => {
  assert.equal(materialUrl(signedHref), materialUrl(baseHref));
  assert.equal(homepageMaterialUrl(signedHref), homepageMaterialUrl(baseHref));
  assert.equal(materialUrl("https://example.org/s?__biz=x&mid=1&idx=2&sn=hello").includes("sn=hello"), true);
});

test("manual editorial provenance wins when its legacy URL matches an automatic signed URL", () => {
  const manual: ReviewedRssFeed = { schemaVersion: 1, source: "wechat-rss-editorial", generatedAt: "",
    contentHash: "a".repeat(64), items: [article], tombstones: [] };
  const automatic: AutomaticRssFeed = { ...manual, source: "wechat-rss-automatic",
    items: [{ ...article, id: "rss-" + "b".repeat(24), href: signedHref }] };
  const merged = combinedRssItems(manual, automatic);
  assert.equal(merged.length, 1);
  assert.equal(merged[0].selection, "manual");
  assert.equal(merged[0].href, baseHref);
  assert.equal(automatic.items[0].href, signedHref, "do not mutate the navigable signed original");
});
