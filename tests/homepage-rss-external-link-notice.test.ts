import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const feed = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
const css = readFileSync(new URL("../components/homepage-news-feed.module.css", import.meta.url), "utf8");

test("RSS card labels external access risk without claiming a structurally valid link is reachable", () => {
  assert.match(feed, /isReviewedRssArticle\(item\) \? \(\s*<p className=\{styles\.wechatAccessNotice\}>/u);
  assert.match(feed, /部分地区可能因微信公众号运营者认证或平台访问限制出现 403/u);
  assert.match(feed, /尚未验证可访问性/u);
  assert.match(css, /\.wechatAccessNotice\s*\{/u);
});

test("RSS access warning does not bypass the source link validity gate", () => {
  assert.match(feed, /<SourceArticleLink href=\{item\.source\.url\} unavailableText="原文链接待更新">/u);
  assert.match(feed, /const sourceLinkUnavailable = isNonDurableWeChatArticleUrl\(item\.source\.url\)/u);
});
