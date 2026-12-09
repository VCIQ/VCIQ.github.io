import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const component = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
const polish = readFileSync(new URL("../components/homepage-news-feed-polish.module.css", import.meta.url), "utf8");

test("major cards use the actual event metadata, not a fixed blank pseudo-card", () => {
  assert.match(component, /: major \? \(\s*<div className=\{polishStyles\.majorSignal\}>/u);
  assert.match(component, /<span>\{item\.sector\}<\/span>\s*<strong>\{item\.importance\}<\/strong>\s*<small>重要度 · \{eventTypeLabel\(item\)\}<\/small>/u);
  assert.doesNotMatch(polish, /content:\s*"重点信号/u);
});

test("major signal cards are desktop-only and do not crowd later items", () => {
  assert.match(polish, /\.majorSignal \{\s*display: none;/u);
  assert.match(polish, /article\[class\*="majorCard"\]\) > \.majorSignal \{/u);
  assert.match(polish, /article\[class\*="majorCard"\]:nth-child\(n\+6\)\) > \.majorSignal \{\s*display: none;/u);
});
