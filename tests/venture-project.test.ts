import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import { inferRound, matchProject, projectIntent, summarizeCases } from "../lib/venture-project";
import type { VentureDisclosure } from "../lib/venture-disclosures";

const now = Date.parse("2026-12-28T16:00:00Z");
const profiles = ventureActivity(ventureDirectory(), [], new Map(), "").profiles;
const fields = (brief: string, track = "", round = "") => ({ brief, track, round });
const sample = (name: string, disclosures: VentureDisclosure[], sectors: string[] = []) =>
  ({ ...profiles[0], name, aliases: [name], sectors, disclosures });
const deal = {
  kind: "investment", title: "样例", sector: "AI 制药", round: "A 轮", role: "跟投",
  date: "2026-12-29", institutionId: "示例", publisher: "公开报道", url: "https://example.org/1",
} as const;

test("extract a round from plain text, ignoring past rounds, incidental letters and ambiguity", () => {
  assert.equal(inferRound("已完成 A 轮，本轮拟融 B 轮"), "B 轮");
  assert.equal(inferRound("面向ToB的AI SaaS产品，Ａ＋轮"), "A+ 轮");
  assert.equal(inferRound("首轮，天使投资人关注，A股上市伙伴"), "");
  assert.equal(inferRound("计划进行A轮或B轮"), "");
  assert.equal(inferRound("Seeking Series B funding"), "B 轮");
  assert.equal(inferRound("下一轮 Pre-A 轮"), "Pre-A 轮");
  assert.equal(inferRound("本轮为Pre-IPO"), "Pre-IPO");
});

test("explicit overrides win, negative clauses, names and empty briefs cannot imply a sector", () => {
  assert.deepEqual(projectIntent(fields("不做芯片，而是开发数据库")).topics.map(x => x.id), ["enterprise"]);
  assert.equal(matchProject(profiles, fields(""), now).ready, false);
  assert.equal(matchProject(profiles, fields("中国互联网投资基金，创新，A轮"), now).ready, false);
  const goal = projectIntent(fields("AI 制药 A 轮", "space", "B 轮"));
  assert.deepEqual(goal.topics.map(x => x.id), ["space"]);
  assert.deepEqual(goal.labels, []);
  assert.equal(goal.round, "B 轮");
  assert.equal(projectIntent(fields("芯片 B 轮", "", "any")).round, "");
});

test("sector and phase must coincide on one dated verified round", () => {
  const mixed = sample("混合", [{ ...deal, round: "B 轮" }, { ...deal, sector: "量子计算", title: "其他" }], ["AI"]);
  const invalid = sample("未知", [{ ...deal, automatic: true }, { ...deal, date: "2026-12-30" },
    { ...deal, title: "AI 制药", sector: undefined }, { ...deal, date: "2025-12-29" },
    { ...deal, round: "首轮（未注明阶段）" }]);
  const reference = sample("标签", [], ["生物医药"]);
  const r = matchProject([mixed, invalid, reference], fields("AI 制药，A 轮"), now);
  assert.equal(r.rows.length, 0);
  assert.equal(r.otherPhase, 2);
  assert.deepEqual(r.references.map(x => x.firm.name), ["标签"]);
  const unknown = matchProject([invalid], fields("制药"), now);
  assert.equal(unknown.rows[0].cases.length, 1);
});

test("subfields outrank generic matches, distinct rounds and narrow views count the right projects", () => {
  const one = sample("同方向", [deal, { ...deal, url: deal.url + "?ref=x" },
    { ...deal, title: "另一项目", role: "领投", round: "A1 轮" }]);
  const two = sample("同阶段", [{ ...deal, round: "种子轮" }]);
  const three = sample("仅大类", [{ ...deal, sector: "AI 新材料" }]);
  const r = matchProject([three, two, one], fields("AI 制药 A 轮"), now);
  assert.deepEqual(r.rows.map(x => x.firm.name), ["同方向", "同阶段", "仅大类"]);
  assert.equal(r.rows[0].projects, 2);
  assert.equal(r.rows[0].cases.length, 2);
  assert.equal(r.rows[2].cases[0].labels.length, 0);
  const exact = summarizeCases(r.rows[0].cases.filter(c => c.exact), r.recent);
  assert.deepEqual([exact.projects, exact.leads, exact.recent], [1, 0, 1]);
});

test("representative briefs return original reviewed cases and co-investors with independent roles", () => {
  for (const [brief, title, firm] of [
    ["AI 制药，种子轮", "生鹜医药", "启明创投"], ["硅光芯片 A 轮", "映讯芯光", "中芯聚源"],
    ["视觉脑机接口 C+ 轮", "暖芯迦", ""], ["灵巧手 C3 轮", "因时科技", ""],
    ["AI 新材料 Pre-A 轮", "开物纪", ""],
  ]) {
    const r = matchProject(profiles, fields(brief), now);
    assert.ok(r.rows.length && r.rows[0].cases[0].deal.title.includes(title), brief);
    assert.ok(r.rows.some(row => (!firm || row.firm.name === firm) &&
      row.cases.some(c => c.labels.length && c.exact && c.deal.title.includes(title) && c.deal.url.startsWith("https:"))), brief);
  }
  const medicine = matchProject(profiles, fields("AI 制药，种子轮"), now);
  assert.equal(medicine.detail.find(r => r.firm.name === "元禾控股")?.projects, 1);
  assert.equal(medicine.detail[0].firm.name, "启明创投");
  const ads = matchProject(profiles, fields("AI4广告，天使轮"), now);
  assert.ok(ads.precise.some(r => r.cases.some(c => c.deal.title === "媒仓")));
  assert.ok(ads.detail.some(r => r.cases.some(c => c.deal.title === "LeapMind Growth" && !c.exact)));
  assert.ok(ads.precise.every(r => r.cases.every(c => c.exact && c.deal.sector?.includes("广告"))));
  const broad = matchProject([sample("仅大类", [{ ...deal, sector: "AI 智能体", round: "天使轮" }])],
    fields("广告投放智能体，天使轮"), now);
  assert.ok(broad.rows.length && broad.rows.every(r => !r.cases[0].labels.length));
});
