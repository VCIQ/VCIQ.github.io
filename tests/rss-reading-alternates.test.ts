import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { licensedRssReadingAlternate } from "../lib/rss-verified-reading-alternates";

const article = {
  id: "rss-261e248fd9f6238716ecf8ea",
  title: "创业方向靠不靠谱？这12条原则帮你看清真相",
  publisher: "哈佛商业评论",
};

test("a verified licensed republication is shown only for an exact article and publisher", () => {
  const licensed = licensedRssReadingAlternate(article);
  assert.ok(licensed);
  assert.equal(licensed.href, "https://eu.36kr.com/zh/p/4102822538348040");
  assert.equal(licensed.label, "36氪授权转载");
  assert.equal(new URL(licensed.href).hostname, "eu.36kr.com");
  for (const different of [
    { ...article, id: "rss-" + "0".repeat(24) },
    { ...article, title: "另一篇文章" },
    { ...article, publisher: "未经确认的公众号" },
  ]) {
    assert.equal(licensedRssReadingAlternate(different), null);
  }
  assert.equal(licensedRssReadingAlternate({
    id: "rss-bdb171b3f448f051d1da00af",
    title: "出海千亿美元之前，中国创新药先补了三十年的课",
    publisher: "笔记侠",
  }), null, "do not invent a licensed mirror for the second article");
});

test("homepage retains the original WeChat link and mounts fallback actions only for valid RSS links", () => {
  const homepage = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
  const options = readFileSync(new URL("../components/rss-reading-options.tsx", import.meta.url), "utf8");
  assert.match(homepage, /<SourceArticleLink href=\{item\.source\.url\} unavailableText="原文链接待更新">/u);
  assert.match(homepage, /isReviewedRssArticle\(item\) && !sourceLinkUnavailable/u);
  assert.match(homepage, /<RssReadingOptions/u);
  assert.match(options, /navigator\.clipboard\.writeText\(originalHref\)/u);
  assert.match(options, /data-rss-reading-alternate="licensed-republication"/u);
  assert.match(options, /rel="noopener noreferrer"/u);
});
