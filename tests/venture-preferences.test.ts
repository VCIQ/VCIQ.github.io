import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import type { VentureDisclosure } from "../lib/venture-disclosures";
import { venturePreferences, ventureStage } from "../lib/venture-preferences";

const now = Date.parse("2026-12-28T16:00:00Z");
const profiles = ventureActivity(ventureDirectory(), [], new Map(), "").profiles;
const firm = profiles.find(f => f.name === "君联资本")!;
const deal = {
  kind: "investment", date: "2026-12-29", title: "同一项目", institutionId: "legend-capital",
  role: "领投", round: "A1 轮", sector: "半导体", publisher: "公告", url: "https://example.org/one",
} as const;
const sample = (disclosures: VentureDisclosure[], q = "") =>
  venturePreferences([{ ...firm, disclosures }], q, now).rows;

test("preferences use 90 inclusive Beijing publication days and only project disclosures", () => {
  const { window } = venturePreferences([], "", now);
  assert.deepEqual([window.start, window.end], ["2026-10-01", "2026-12-29"]);
  assert.equal(venturePreferences([], "", now - 1).window.start, "2026-09-30");
  const excluded: VentureDisclosure[] = [
    ...["2026-09-30", "2026-11-31", "2026-12-30", "2026-11", ""].map(date => ({ ...deal, date })),
    { ...deal, kind: "fund", stage: "终关" },
  ];
  assert.deepEqual(sample(excluded), []);
  const [row] = sample([...excluded, { ...deal, date: window.start, title: "旧项目" }, deal]);
  assert.deepEqual(row.events.map(d => d.date), [window.end, window.start]);
  assert.equal(row.events[0].url, deal.url);
});

test("round labels retain numbered and plus modifiers even in a single announcement", () => {
  const identified = { ...deal, dealId: "project-a1" };
  const [row] = sample([
    deal, identified, { ...identified, date: "2026-12-28", url: "https://example.org/repost" },
    { ...deal, round: "Series A1" }, { ...deal, round: "A2 轮" }, { ...deal, round: "A+ 轮" },
    { ...deal, round: "A 轮" }, { ...deal, round: "Pre-A轮" },
  ]);
  assert.equal(row.events.length, 5);
  assert.equal(row.events[0].dealId, identified.dealId);
  assert.deepEqual(row.sectors, [{ name: "半导体", count: 5 }]);
  assert.deepEqual(row.stages, { 早期: 5, 成长: 0, 后期: 0, 未分类: 0 });
});

test("classify only explicit Chinese or English rounds, including subrounds", () => {
  const examples = {
    早期: ["种子轮", "Pre-seed", "Angel", "天使＋轮", "天使系列（本次增资）", "Pre-A", "Series A首次交割", "Ａ１ 轮"],
    成长: ["Pre-Series B", "Series B+", "C3 轮"],
    后期: ["Pre-D", "D轮", "Series H", "Pre-IPO"],
    未分类: [null, "新一轮（未注明阶段）", "战略投资", "first round (stage unspecified)", "A1 和 A2 轮", "Series A/B"],
  };
  for (const [stage, rounds] of Object.entries(examples)) {
    for (const round of rounds) assert.equal(ventureStage(round), stage, String(round));
  }
});

test("search respects round boundaries and preserves the full matching profile distribution", () => {
  const deals = [
    { ...deal, title: "AI 新药", sector: undefined, round: null },
    { ...deal, title: "芯片甲", round: "A 轮" },
    { ...deal, title: "Chip Beta", round: "Series B" },
  ];
  const [row] = sample(deals);
  assert.deepEqual(row.sectors, [{ name: "半导体", count: 2 }, { name: "未分类", count: 1 }]);
  assert.deepEqual(row.stages, { 早期: 1, 成长: 1, 后期: 0, 未分类: 1 });
  for (const query of ["君联 Ａ 轮", "LeGeNd Capital,芯片甲 Series A", "君联 成长 CHIP", "growth stage 半导体"]) {
    assert.deepEqual(sample(deals, query), [row], query);
  }
  for (const query of ["芯片甲 B 轮", "AI 新药 半导体", "Chip Beta 早期", "后期"]) {
    assert.deepEqual(sample(deals, query), [], query);
  }
  assert.deepEqual(sample([{ ...deal, round: "Pre-A轮" }], "A 轮"), []);
});

test("co-investors get only their own rounds and no other parties' stages", () => {
  const find = (query: string) => venturePreferences(profiles, query, now).rows;
  const rounds = (q: string) => find(q)[0].events.filter(d => d.title.includes("燃元科技")).map(d => d.round).sort();
  assert.deepEqual(rounds("君联资本"), ["天使轮", "种子轮"]);
  assert.deepEqual(rounds("银杏谷资本"), ["种子轮"]);
  assert.deepEqual(rounds("蚂蚁集团"), ["天使轮"]);
  assert.deepEqual(find("银杏谷资本 燃元科技 天使轮"), []);
});
