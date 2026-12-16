import assert from "node:assert/strict";
import test from "node:test";
import { readSearchLocation, searchPath, searchTimeline, type SearchRecord } from "../lib/search-index";

test("enterprise links restore the query and type, even with punctuation or an unrelated parameter", () => {
  for (const query of ["后摩智能", "青禾晶元", "开源中国", "脑虎科技", "A+B & 成长#1"]) {
    const state = { query, type: "事件" as const };
    const path = searchPath("https://vciq.github.io/search/?from=project#results", state);
    const url = new URL(path, "https://vciq.github.io");
    assert.equal(url.pathname, "/search/");
    assert.equal(url.searchParams.get("from"), "project");
    assert.equal(url.hash, "#results");
    assert.deepEqual(readSearchLocation(url.search), state);
    assert.equal(searchPath(url.href, { query: "", type: "全部" }), "/search/?from=project#results");
  }
  assert.deepEqual(readSearchLocation("?q=后摩智能&type=unknown"), { query: "后摩智能", type: "全部" });
  assert.deepEqual(readSearchLocation(""), { query: "", type: "全部" });
});

function event(title: string, text: string, href = "/companies/sample"): SearchRecord {
  return { type: "事件", title, text, href, region: "中国" };
}

test("different articles on one company profile survive, newest publication first", () => {
  const first = event("获受理", "某公司 · 监管公告 · 2026-11-04 · 受理材料");
  const second = event("获问询", "某公司 · 监管公告 · 2026-11-20");
  const third = event("获问询", "某公司 · 监管公告 · 2026-12-10");
  const coverage = event("跟进报道", "媒体 · 2026-11-20 · 跟进", "https://example.org/news/01");
  const rows = searchTimeline([first, second, third, coverage, first, coverage]);
  assert.deepEqual(rows.map((item) => item.record), [third, second, coverage, first]);
  assert.deepEqual(rows.map((item) => item.day), ["2026-12-10", "2026-11-20", "2026-11-20", "2026-11-04"]);
});

test("missing or invalid days are undated and do not inherit dates in prose", () => {
  const rows = searchTimeline([
    event("2026-12-18 投资者会", "公司 · 预计 2026-12-18 举行"),
    event("错误元数据", "公司 · 2026-02-30 · 摘要"),
    event("已披露", "2026-01-01 · 摘要提到 2026-12-19"),
  ]);
  assert.deepEqual(rows.map((item) => item.day), ["2026-01-01", "", ""]);
});
