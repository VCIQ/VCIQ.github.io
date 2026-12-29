import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import type { VentureDisclosure } from "../lib/venture-disclosures";
import { ventureLinkage } from "../lib/venture-linkage";

const now = Date.parse("2026-12-28T16:00:00Z");
const profiles = ventureActivity(ventureDirectory(), [], new Map(), "").profiles;
const firm = profiles.find(p => p.name === "君联资本")!;
const close = {
  kind: "fund", institutionId: "legend-capital", title: "一号基金", stage: "终关",
  date: "2026-12-13", url: "https://example.org/close", publisher: "公告",
} as const;
const deal = {
  kind: "investment", institutionId: "legend-capital", title: "测试光电", role: "领投",
  round: "A 轮", sector: "光学", date: "2026-12-29", url: "https://example.org/a", publisher: "企业",
} as const;
const sample = (disclosures: VentureDisclosure[], q = "") => ventureLinkage([{ ...firm, disclosures }], q, now);

test("only explicit reviewed final closes in the last 180 Beijing dates qualify", () => {
  const { funding, activity, recent } = sample([]);
  assert.deepEqual([funding.start, activity.start, recent.start, recent.end],
    ["2026-07-03", "2026-10-01", "2026-11-30", "2026-12-29"]);
  for (const stage of ["首关", "备案", "基金公告", "已募 · 未区分首关或终关", "拟终关", "募集计划"]) {
    assert.equal(sample([deal, { ...close, stage }]).rows.length, 0);
  }
  for (const date of ["2026-07-02", "2026-11-31", "2026-12", "2026-12-30", ""]) {
    assert.equal(sample([deal, { ...close, date }]).rows.length, 0);
  }
  const row = sample([{ ...close, date: funding.start, stage: "募集完成" }, close, deal]).linked[0];
  assert.equal(row.funds.length, 1);
  assert.equal(row.funds[0].date, close.date);
  assert.equal(sample([{ ...close, date: funding.start }, deal]).linked.length, 1);
});

test("activity counts distinct projects, normalizes rounds, and excludes automatic and future deals", () => {
  const one = [close, deal, { ...deal, round: "Series A", date: "2026-12-28", url: "https://example.org/b" },
    { ...deal, round: "A+轮" }, { ...deal, title: "未经核对", automatic: true as const },
    { ...deal, title: "未来", date: "2026-12-30" }];
  const row = sample(one).linked[0];
  assert.deepEqual([row.count30, row.rounds30, row.leads, row.busy], [1, 2, 2, false]);
  const more = sample([...one, { ...deal, title: "另一家", role: "跟投", date: "2026-11-30" }]).busy[0];
  assert.deepEqual([more.count30, more.rounds30, more.leads], [2, 3, 2]);
});

test("the two windows are independent and same-day deals do not imply a later disclosure", () => {
  const result = sample([close, { ...deal, date: close.date },
    { ...deal, date: "2026-10-01", title: "旧项目" }, { ...deal, title: "过期项目", date: "2026-09-30" }]);
  assert.deepEqual([result.linked[0].after, result.linked[0].count30, result.linked[0].count90], [0, 1, 2]);
  assert.equal(sample([close]).linked.length, 0);
  assert.equal(sample([close]).rows.length, 1);
  assert.equal(sample([deal]).rows.length, 0);
});

test("search keeps the full matched portfolio and never combines project details across rows", () => {
  const events = [close, deal, { ...deal, title: "风电", sector: "新能源", role: "跟投" }];
  assert.equal(sample(events, "Legend Capital 一号基金 光学").busy[0].count30, 2);
  assert.equal(sample(events, "风电 领投").linked.length, 0);
});

test("live evidence connects exact profiles including co-investors and leaves unrelated funds out", () => {
  const result = ventureLinkage(profiles, "", now);
  const legend = result.busy.find(r => r.firm.name === "君联资本")!;
  assert.ok(legend.deals.some(d => d.title === "暖芯迦" && d.role === "追加"));
  assert.equal(legend.deals.filter(d => d.title.includes("燃元科技")).length, 2);
  assert.ok(result.busy.some(r => r.firm.name === "华控基金"));
  assert.ok(result.busy.some(r => r.firm.name === "联想之星"));
  assert.ok(result.linked.some(r => r.firm.name === "博原资本" && r.deals.some(d => d.title === "奇算光启")));
  assert.ok(!result.linked.some(r => ["联想创投", "博世集团", "博世创投"].includes(r.firm.name)));
  assert.ok(result.rows.every(r => [...r.funds, ...r.deals].every(d => d.url.startsWith("https://"))));
});
