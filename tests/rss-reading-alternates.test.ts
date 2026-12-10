import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const homepage = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");

test("one reviewed licensed republication is matched by ID, exact title and publisher", () => {
  assert.match(homepage, /isReviewedRssArticle\(item\) && !sourceLinkUnavailable/u);
  assert.match(homepage, /item\.id === "rss-261e248fd9f6238716ecf8ea"/u);
  assert.match(homepage, /item\.title === "创业方向靠不靠谱？这12条原则帮你看清真相"/u);
  assert.match(homepage, /item\.source\.name === "哈佛商业评论"/u);
  assert.match(homepage, /href="https:\/\/eu\.36kr\.com\/zh\/p\/4102822538348040"/u);
  assert.match(homepage, /36氪授权转载/u);
  assert.match(homepage, /target="_blank" rel="noopener noreferrer"/u);
  assert.doesNotMatch(homepage, /<RssReadingOptions|rss-verified-reading-alternates/u);
});

test("the original WeChat source and existing safety gates are untouched", () => {
  assert.match(homepage, /<SourceArticleLink href=\{item\.source\.url\} unavailableText="原文链接待更新">/u);
  assert.match(homepage, /const sourceLinkUnavailable = isNonDurableWeChatArticleUrl\(item\.source\.url\)/u);
  assert.match(homepage, /微信原文链接已按 RSS 元数据收录/u);
  assert.doesNotMatch(homepage, /出海千亿美元之前，中国创新药先补了三十年的课/u);
});
