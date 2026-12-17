import assert from "node:assert/strict";
import test from "node:test";
import { parseArticleSearchIndex } from "../lib/search-index";

test("article search index restores the constant event discriminator", () => {
  const payload = parseArticleSearchIndex({
    schemaVersion: 1,
    generatedAt: "2026-12-17T13:24:26.000Z",
    recordCount: 1,
    records: [{
      title: "测试事件",
      text: "公司 · 2026-12-17 · 摘要",
      href: "/companies/test",
      region: "中国",
    }],
  });

  assert.deepEqual(payload.records[0], {
    type: "事件",
    title: "测试事件",
    text: "公司 · 2026-12-17 · 摘要",
    href: "/companies/test",
    region: "中国",
  });
});

test("article search index rejects a non-event discriminator", () => {
  assert.throws(() => parseArticleSearchIndex({
    schemaVersion: 1,
    generatedAt: "2026-12-17T13:24:26.000Z",
    recordCount: 1,
    records: [{
      type: "公司",
      title: "错误记录",
      text: "",
      href: "/companies/test",
      region: "中国",
    }],
  }), /类型无效/);
});
