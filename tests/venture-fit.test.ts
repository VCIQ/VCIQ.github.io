import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import type { VentureDisclosure } from "../lib/venture-disclosures";
import { fitTracks, ventureFit } from "../lib/venture-fit";

const now = Date.parse("2026-12-28T16:00:00Z");
const profiles = ventureActivity(ventureDirectory(), [], new Map(), "").profiles;
const sample = (disclosures: VentureDisclosure[], sectors: string[] = [], name = "示例") =>
  ({ ...profiles[0], name, aliases: [name], sectors, disclosures });
const deal = {
  kind: "investment", title: "星火科技", sector: "AI 制药", round: "A1 轮", role: "领投",
  date: "2026-12-29", institutionId: "示例", publisher: "投资公告", url: "https://example.org/a1",
} as const;

test("only dated, verified sector evidence enters the inclusive Beijing window", () => {
  const bad = ["2026-09-30", "2026-12-30", "2026-11-31", "2026-10", ""]
    .map(date => ({ ...deal, title: "测试 " + date, date }));
  const firm = sample([...bad, { ...deal, title: "自动", automatic: true },
    { ...deal, kind: "fund", stage: "终关" },
    { ...deal, title: "AI 芯片制造", sector: undefined },
    { ...deal, title: "未知", sector: "科技" },
    { ...deal, title: "首日", date: "2026-10-01" }, deal]);
  const { verified, window } = ventureFit([firm], "", now, "ai");
  assert.deepEqual([window.start, window.end], ["2026-10-01", "2026-12-29"]);
  assert.deepEqual(verified[0].events.map(event => event.title), ["星火科技", "首日"]);
  assert.equal(verified[0].recent, 1);
  assert.equal(ventureFit([firm], "", now - 1, "ai").verified[0].recent, 0);
});

test("stage and sector must be in the same round; a matching interest is only a fallback", () => {
  const firm = sample([deal, { ...deal, sector: "硅光芯片", round: "B 轮" }], ["脑机接口", "硬科技"]);
  assert.equal(ventureFit([firm], "", now, "chips", "early").rows.length, 0);
  const result = ventureFit([firm], "", now, "chips", "growth");
  assert.equal(result.verified[0].events[0].round, "B 轮");
  const interest = ventureFit([firm], "", now, "bci");
  assert.deepEqual(interest.verified, []);
  assert.deepEqual(interest.profiles[0].sectors, ["脑机接口"]);
  assert.equal(interest.rows[0].profileOnly, true);
  assert.equal(interest.rows[0].projects, 0);
  assert.deepEqual(interest.rows[0].events, []);
  assert.equal(ventureFit([firm], "", now, "bci", "early").rows.length, 0);
  assert.equal(ventureFit([firm], "AI B轮", now).rows.length, 0);
});

test("AI requires a standalone token or specific direction; custom directions remain searchable", () => {
  const firm = sample([
    { ...deal, sector: "Rail", title: "AI" }, { ...deal, sector: "光互联", title: "甲" },
    { ...deal, sector: "视频大模型", title: "乙" }, { ...deal, sector: "工业ＡＩ", title: "丙" }, deal,
  ], ["科技", "硬科技", "企业科技"], "Trail");
  for (const query of ["AI", "ＡＩ", "ai"]) {
    const result = ventureFit([firm], query, now);
    assert.deepEqual(result.verified[0].sectors, ["视频大模型", "工业ＡＩ", "AI 制药"]);
  }
  assert.equal(ventureFit([firm], "Trail 光互联", now).verified[0].events[0].title, "甲");
  assert.equal(ventureFit([firm], "AI制药", now).verified[0].events[0].title, "星火科技");
  assert.equal(ventureFit([firm], "AI 芯片", now).rows.length, 0);
  assert.equal(ventureFit([sample([], ["硬科技"])], "", now, "chips").rows.length, 0);
});

test("short rounds and stage keywords cannot fall through to alias or title substrings", () => {
  const firm = sample([deal, { ...deal, round: "B 轮", title: "成长机器人", sector: "灵巧手" }],
    ["AI", "机器人"], "Capital B");
  for (const q of ["A", "Ａ轮", "D", "x", "科技", "AI 成长"]) {
    assert.deepEqual(ventureFit([firm], q, now).rows, [], q);
  }
  for (const q of ["B", "B轮", "growth", "机器人", "具身智能 成长"]) {
    assert.deepEqual(ventureFit([firm], q, now).verified[0].events.map(d => d.round), ["B 轮"], q);
  }
  assert.equal(ventureFit([firm], "人工智能", now).verified[0].projects, 1);
});

test("distinct rounds stay visible but repeated reports and adjacent rounds count as one project", () => {
  const first = { ...deal, title: "星火科技（Fire Tech）", date: "2026-11-29" };
  const firm = sample([deal, first, { ...deal, round: "Series A1", url: "https://example.org/reprint" },
    { ...deal, round: "A2轮", role: "追加" }, { ...deal, round: "A+ 轮" }]);
  const [r] = ventureFit([firm], "", now).verified;
  assert.deepEqual([r.projects, r.leads, r.recent, r.events.length], [1, 1, 1, 3]);
  assert.ok(r.events.includes(first));
  const old = { ...first, date: "2026-09-27" };
  assert.equal(ventureFit([sample([old, deal])], "", now).verified.length, 0);
  assert.deepEqual(firm.disclosures[0], deal);
});

test("project count, recent projects and leading roles rank ahead of interests", () => {
  const old = { ...deal, date: "2026-11-29" };
  const ranked = ventureFit([
    sample([], ["AI"], "方向"), sample([old], [], "较早"),
    sample([{ ...deal, role: "参投" }], [], "参与"), sample([deal], ["AI"], "领投"),
    sample([old, { ...old, title: "星河" }], [], "多个项目"),
  ], "", now, "ai");
  assert.deepEqual(ranked.rows.map(row => row.firm.name), ["多个项目", "领投", "参与", "较早", "方向"]);
  assert.equal(ranked.profiles.length, 1);
});

test("real profiles retain co-investor roles and count only their own reviewed projects", () => {
  const linked = ventureFit(profiles, "君联资本", now, "bci").verified[0];
  assert.equal(linked.firm.name, "君联资本");
  assert.ok(linked.events.some(e => e.title === "暖芯迦" && e.role === "追加"));
  assert.equal(linked.events.filter(e => e.title.startsWith("燃元科技")).length, 2);
  assert.equal(linked.projects, new Set(linked.events.map(e => e.title)).size);
  for (const { id } of fitTracks) {
    const fit = ventureFit(profiles, "", now, id);
    assert.equal(fit.rows.length, new Set(fit.rows.map(row => row.firm.name)).size);
    assert.ok(fit.verified.every(row => row.events.every(d => !!d.sector && !d.automatic)));
  }
});
