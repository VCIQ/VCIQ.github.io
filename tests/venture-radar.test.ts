import test from "node:test";
import assert from "node:assert/strict";
import type { Signal } from "../lib/venture-peer-events";
import { radarRows, parseRadarRead, markRadarRead } from "../lib/venture-radar";

const now = Date.parse("2026-12-29T16:00:00Z");
const sample: Signal = {
  name: "LeapMind Growth", title: "升级自动投放审批", date: "2026-12-30", kind: "产品",
  url: "https://example.org/news/1", publisher: "示例", origin: "已核对披露",
};

test("radar uses inclusive Beijing dates, safe links and only three event categories", () => {
  const rows = ["2026-12-31", "2026-12-01", "2026-11-30", "2026-02-30", "2026-01-01", "2025-12-30"]
    .map(date => ({ ...sample, date }));
  rows.push({ ...sample, kind: "团队" }, { ...sample, url: "javascript:void(0)" });
  assert.deepEqual(radarRows(rows, now).map(r => r.date), ["2026-12-01"]);
  assert.equal(radarRows(rows, now, 90).length, 2);
  assert.equal(radarRows(rows, now, 365).length, 3);
});

test("pending funding never outranks verified disclosures or changes their status", () => {
  const rows = radarRows([
    { ...sample, kind: "融资", origin: "官网线索" }, { ...sample, kind: "客户" },
    sample, { ...sample, kind: "融资" }, { ...sample, title: "增加新配色" },
  ], now);
  assert.deepEqual(rows.map(r => r.priority), [3, 2, 1, 1, 3]);
  assert.deepEqual(rows.map(r => r.checked), [true, true, true, true, false]);
  assert.match(rows[1].action, /权限/u);
  assert.match(rows[2].action, /新签合同/u);
});

test("only exact reviewed rival names and aliases match", () => {
  const rows = radarRows([sample, { ...sample, name: "易点天下" }], now, 30, ["adsgo.ai", "Growth", "Halo"]);
  assert.deepEqual(rows.map(r => [r.name, r.selected]), [["易点天下", true], ["LeapMind Growth", false]]);
  assert.equal(radarRows([sample], now, 30, ["Ｇrowth GPT"])[0].selected, true);
});

test("read state survives serialization, ignores tracking, separates updates and resurfaces verified leads", () => {
  const items = radarRows([sample, { ...sample, title: "升级自动投放预算" }, { ...sample, origin: "报道线索" }], now);
  const seen = parseRadarRead(markRadarRead(new Set(), items.slice(1), true))!;
  assert.equal(seen.size, 2);
  assert.equal(seen.has(items[0].id), false);
  assert.equal(radarRows([{ ...sample, url: sample.url + "?utm_source=new" }], now)[0].id, items[0].id);
  assert.deepEqual([...parseRadarRead(markRadarRead(seen, [items[2]], false))!], [items[1].id]);
  assert.equal(seen.size, 2);
  assert.deepEqual(parseRadarRead(null), new Set());
  for (const raw of ["", "null", "{}", "[1]"]) assert.equal(parseRadarRead(raw), null);
});
