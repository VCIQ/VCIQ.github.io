import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import { marketingFacet, marketingView } from "../lib/venture-marketing";
import { marketingDeals } from "../lib/venture-marketing-deals";
import { supplementalMarketingDeals } from "../lib/venture-marketing-supplement";
import { inferRound, matchProject, projectRounds } from "../lib/venture-project";

// Exercise the reviewed cohort independently of future additions to the feed.
const directory = ventureDirectory();
const ids = new Set([...marketingDeals, ...supplementalMarketingDeals].map(d => d.url));
const data = { ...directory, disclosures: directory.disclosures.filter(d => ids.has(d.url) ||
  (d.kind === "investment" && d.sector === "AI 制药")) };
const activity = (q = "") => ventureActivity(data, [], new Map(), q);
const { profiles, investments } = activity();
const matches = (brief: string, round = "") => matchProject(profiles, { brief, round, track: "" },
  Date.parse("2026-12-30T00:00:00+08:00"));
const projects = (rows: ReturnType<typeof matches>["detail"]) =>
  [...new Set(rows.flatMap(row => row.cases.map(c => c.deal.title)))].sort();

test("AI4广告 aliases accept exact round and firm qualifiers without cross-round leakage", () => {
  const expected = marketingView(investments, "marketing");
  for (const q of ["AI4广告", "ＡＩ ４ 广告", "AI for Ads", "AI广告", "广告与营销"]) {
    const hit = activity(q);
    assert.deepEqual(hit.investments.map(c => c.url), expected.cards.map(c => c.url), q);
    assert.deepEqual(new Set(hit.directory.map(p => p.name)), new Set(expected.cards.flatMap(c => c.names)));
    assert.equal(hit.acquisitions.length, 0);
  }
  assert.equal(activity("AI4广告，天使轮").investments.length, 7);
  assert.equal(activity("AI4广告 天使+轮").investments.length, 3);
  assert.equal(activity("AI4广告 A 轮").investments.length, 10);
  assert.deepEqual(activity("AI4广告 媒仓 时代影业 天使轮").investments.map(c => c.title), ["媒仓"]);
  assert.equal(activity("AI4广告 AhaCreator Pre-A+ 轮").investments.length, 1);
  assert.equal(activity("AI4广告 AhaCreator 天使轮").directory.length, 0);
  assert.equal(activity("LeapMind Growth").investments.length, 1);
});

test("one primary segment per reviewed round, unique companies and investors, independent facet links", () => {
  const all = marketingView(investments, "marketing");
  assert.deepEqual([all.total, all.companies, all.investors], [37, 31, 101]);
  assert.equal(all.focuses.reduce((n, item) => n + item.count, 0), all.total);
  assert.equal(all.focuses.some(x => x.id === "other"), false);
  const geo = marketingView(investments, marketingFacet("geo", ""));
  assert.deepEqual([geo.cards.length, geo.companies], [11, 9]);
  const focus = marketingView(investments, marketingFacet("dialogue", "a"));
  assert.deepEqual(focus.cards.map(c => c.title).sort(), ["Gravity", "Koah"]);
  assert.equal(focus.investors, 3);
  assert.equal(focus.rounds.find(i => i.id === "seed")?.count, 0);
  assert.equal(marketingView(investments, marketingFacet("", "preaplus")).cards.length, 1);
  assert.equal(marketingFacet("", ""), "marketing");
});

test("fine matches use the primary service of the same financing, not other features in its notes", () => {
  assert.deepEqual(projects(matches("AI 对话广告，A轮").precise), ["Gravity", "Koah"]);
  assert.deepEqual(projects(matches("广告效果测量，A轮").precise), ["Uncover"]);
  assert.deepEqual(projects(matches("广告投放").detail), ["Concord", "LeapMind Growth", "Vector"]);
  assert.deepEqual(projects(matches("自动投放优化，天使轮").detail), ["LeapMind Growth"]);
  assert.equal(matches("自动投放优化，天使轮").precise.length, 0);
  assert.deepEqual(projects(matches("不做对话广告，而是线下广告位交易，天使轮").precise), ["媒仓"]);
  assert.deepEqual(projects(matches("AI 搜索优化，A轮").precise), ["Brandlight"]);
});

test("Pre-Seed, Pre-A+ and F retain their own round keys", () => {
  for (const r of ["Pre-Seed", "Pre-A+ 轮", "F 轮"]) {
    assert.ok(projectRounds.includes(r));
    assert.equal(inferRound("拟融资 " + r), r);
  }
  assert.deepEqual(projects(matches("广告创意，Pre-Seed").precise), ["Bigged", "GIGR（Playad）"]);
  assert.deepEqual(matches("达人营销 Pre-A+ 轮").precise.map(r => r.firm.name), ["蓝色光标"]);
  assert.deepEqual(projects(matches("电商营销 F轮").precise), ["兔展智能"]);
});
