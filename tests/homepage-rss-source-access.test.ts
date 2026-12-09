import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { classifyWeChatArticleUrl } from "../lib/wechat-link-policy";

const feed = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../components/homepage-news-feed.module.css", import.meta.url), "utf8");

test("business and RSS pages explain original-link access without claiming a format check is a live probe", () => {
  assert.match(feed, /\(channel === "rss" \|\| channel === "business"\)/u);
  assert.match(feed, /RSS 链接格式有效不代表任何地区、浏览器均能打开/u);
  assert.match(feed, /若仍受限，须以原平台的访问提示为准/u);
  assert.match(feed, /这条 RSS 仅有标题及来源，尚无可核实的事件摘要/u);
  assert.match(css, /\.rssAccessNotice \{[^}]*border: 1px solid var\(--border-soft\)/u);
});

test("copy button only exists for vetted original WeChat RSS URLs and confirms clipboard outcome", () => {
  assert.match(feed, /isReviewedRssArticle\(item\)\s*&& classifyWeChatArticleUrl\(item\.source\.url\) === "durable"/u);
  assert.match(feed, /\{canCopyWechatSource \? \(/u);
  assert.match(feed, /await navigator\.clipboard\.writeText\(item\.source\.url\)/u);
  assert.match(feed, /setSourceCopyFeedback\(\{ key: eventKey, status: "copied" \}\)/u);
  assert.match(feed, /setSourceCopyFeedback\(\{ key: eventKey, status: "failed" \}\)/u);
});

test("the original published three-part article URLs remain structurally durable, not proven reachable", () => {
  const original = "https://mp.weixin.qq.com/s?__biz=MjM5NzY4MzQyMQ%3D%3D&mid=2650154409&idx=1";
  const unsafe = "https://mp.weixin.qq.com/s?__biz=MjM5NzY4MzQyMQ%3D%3D&mid=2650154409&idx=1&signature=temporary";
  assert.equal(classifyWeChatArticleUrl(original), "durable");
  assert.equal(classifyWeChatArticleUrl(unsafe), "temporary");
});
