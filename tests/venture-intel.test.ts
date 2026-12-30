import test from "node:test";
import assert from "node:assert/strict";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureActivity } from "../lib/venture-activity";
import { peerDirectory, matchesPeer, peerSearch } from "../lib/venture-peers";
import { domestic, abroad, dossiers, evidence, axisKeys, comparison, blankAssessment, parseAssessment } from "../lib/venture-intel";
import { fromArticle, peerEvents, discover } from "../lib/venture-peer-events";
import { retainPeerNews } from "../lib/venture-peer-retention";
import type { LiveIntelligenceEvent } from "../lib/use-articles";
import type { VentureSource } from "../lib/venture-retention";

const now = Date.parse("2026-12-30T15:30:00+08:00");
const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const peers = peerDirectory(profiles, [], data.acquisitions, now);
const article = (title: string, id = "1", publishedAt = "2026-12-30"): LiveIntelligenceEvent => ({
  id, title, publishedAt, type: "公司动态", summary: "", region: "中国", sector: "广告", company: "", importance: 80,
  source: { name: "示例", url: "https://example.org/articles/" + id, level: "媒体报道" },
});
const story = (s: string) => fromArticle(article(s))!;

test("ten profiles and comparison claims point to an identified source on the correct card", () => {
  assert.equal(domestic.length, 5);
  assert.ok(abroad.length >= 5);
  assert.equal(new Set(dossiers.map(d => d.name)).size, dossiers.length);
  for (const d of dossiers) {
    assert.equal(peers.filter(p => p.name === d.name).length, 1);
    assert.ok(d.experiment && d.hypothesis && d.events.length);
    assert.equal(Object.keys(d.facts).length, 6);
    for (const s of d.sources) assert.ok(s.label && new URL(s.url).protocol === "https:");
    for (const [text, ...indices] of Object.values(d.facts)) {
      assert.ok(text && indices.length && indices.every(n => d.sources[n - 1]?.label));
    }
    for (const e of d.events) assert.ok(d.sources[e.source - 1] && new Date(e.date).toISOString().startsWith(e.date));
    for (const [, n] of Object.values(evidence[d.name])) assert.ok(d.sources[n - 1]?.url);
  }
  const halo = peers.find(p => p.name === "LeapMind Growth")!;
  assert.ok(peerSearch(halo, "Halo") && matchesPeer(halo.aliases, "GrowthGPT"));
  assert.ok(!matchesPeer(halo.aliases, "Halo"));
  assert.deepEqual(halo.firms, ["CMC资本"]);
});

test("only named, dated, concrete actions become leads, without creating verified events", () => {
  const candidates = [
    article("深演智能宣布任命首席运营官", "1", "2026-12-29T16:00:00Z"),
    article("易点天下与示例公司签署协议", "2"),
    article("AdsGo.ai launches new creative tests", "3"),
    article("GrowthGPT 完成 B 轮融资", "4"),
    article("Skai TV launches a series", "5"), article("Halo 发布广告产品", "6"),
    article("SuperAdsGo.ai launches an app", "7"), article("深演智能拟推出新功能", "8"),
    article("深演智能上线新产品", "9", "2026-12-30T16:00:00Z"),
    article("飞书深诺宣布新产品上线", "10", "2026-02-30"),
    { ...article("易点天下发布产品", "11"), qualityStatus: "低可信" as const },
    { ...article("易点天下发布产品", "12"), source: { ...article("").source, url: "javascript:void(0)" } },
    article("易点天下和飞书深诺发布广告产品", "13"),
  ];
  const rows = peerEvents(peers, data, candidates, now);
  const leads = rows.filter(e => e.origin === "报道线索");
  assert.deepEqual(leads.map(e => e.kind).sort(), ["产品", "客户", "团队", "融资"].sort());
  assert.ok(leads.every(e => e.date === "2026-12-30"));
  assert.equal(rows.filter(e => e.origin === "已核对披露").length, peerEvents(peers, data, [], now).length);
});

test("shared changelog dates survive while round recaps and syndicated links are suppressed", () => {
  const rows = peerEvents(peers, data, [
    article("物自体科技完成数千万元 Pre-A 轮融资", "a"),
    article("深演智能与BytePlus达成深度合作，联合推出海外社交媒体营销方案", "b", "2026-12-28"),
    article("深演智能发布新的素材工具", "c"), article("深演智能发布新的素材工具", "d"),
    { ...article("GrowthGPT 发布全新工具"), source: { ...article("").source, url: "https://growthgpt.com/growthGPT?utm_source=other" } },
  ], now);
  assert.equal(rows.filter(r => r.origin === "报道线索").length, 1);
  assert.ok(rows.filter(r => r.name === "Ryze AI").length >= 2);
  assert.ok(rows.find(r => r.name === "LeapMind Growth" && r.kind === "融资"));
});

test("newsroom and replay retention handles outages, corrections and tombstones", () => {
  const official: VentureSource = { ...story("Create ads from the AI chat"), kind: "official",
    publisher: "Madgicx", url: "https://madgicx.com/changelog/feature" };
  assert.ok(!discover({ ...official, url: "https://other.org/feature" }, true));
  assert.ok(!discover({ ...official, publisher: "LeapMind Growth", title: "TikTok Agentic Hub 上线了",
    url: "https://docs.growthgpt.com/zh/blog/a" }, true));
  const press = article("深演智能新增自动化投放能力", "press");
  const first = retainPeerNews([], [official], [press], "2026-12-30", () => false);
  assert.equal(first.length, 2);
  const saved = retainPeerNews(first, [], [], "2026-12-31", () => false);
  assert.deepEqual(saved, first);
  assert.equal(retainPeerNews(first, [], [article("无关", "press"), press], "2026-12-31", () => false).length, 1);
  assert.equal(retainPeerNews(first, [], [], "2026-12-31", (_, id) => id === "press").length, 1);
  assert.equal(retainPeerNews(first, [], [], "2027-12-31", () => false).length, 0);
});

test("assessment import validates the entire private draft and never imputes a missing capability", () => {
  const initial = blankAssessment();
  assert.ok(axisKeys.every(k => initial.rows[k].status === "待核实"));
  assert.equal(comparison("lift", domestic, initial).finding, "资料待补");
  initial.rows.deep = { status: "已有描述", note: "本地示例" };
  assert.equal(comparison("deep", domestic, initial).finding, "补充对照结果");
  assert.equal(comparison("deep", abroad, initial).finding, "优先验证差异");
  assert.deepEqual(parseAssessment(JSON.stringify(initial)), initial);
  for (const s of ["", "null", "{}", '{"version":2}', JSON.stringify(initial).replace("已有描述", "自定状态"),
    JSON.stringify(initial).replace("本地示例", "a".repeat(361))]) assert.equal(parseAssessment(s), null);
});
