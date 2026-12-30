import assert from "node:assert/strict";
import test from "node:test";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureActivity } from "../lib/venture-activity";
import { findContacts, investorContacts, projectRoles } from "../lib/venture-contacts";
import { matchesPeer, peerDirectory, peerNames, peerSearch, peerSources } from "../lib/venture-peers";
import { emptyPool, venturePool } from "../lib/venture-pool";

const now = Date.parse("2026-12-30T10:00:00+08:00");
const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const people = investorContacts(profiles, data.contactSources);
const rows = peerDirectory(profiles, people, data.acquisitions, now);
const get = (q: string) => rows.find(r => matchesPeer(r.aliases, q))!;

test("combine sourced products and reviewed rounds, keeping acquisitions separate", () => {
  assert.ok(peerSources.filter(s => s.region === "国内").length >= 20);
  assert.ok(peerSources.filter(s => s.region === "海外").length >= 24);
  assert.equal(new Set(rows.map(p => p.name)).size, rows.length);
  for (const s of peerSources) {
    assert.ok(s.areas.length && s.detail && s.publisher && s.url.startsWith("https://"));
    assert.equal(get(s.name).url, s.url);
    assert.ok(peerSearch(get(s.name), s.product));
  }
  assert.ok(rows.filter(p => p.rounds.length).length >= 31);
  assert.ok(rows.reduce((n, p) => n + p.rounds.length, 0) >= 37);
  assert.ok(new Set(rows.flatMap(p => p.firms)).size >= 101);
  for (const d of data.acquisitions) {
    const row = get(d.target);
    assert.ok(row.acquisitions.some(t => t.id === d.id));
    assert.ok(!row.firms.includes(d.buyer));
    assert.ok(!row.rounds.some(r => r.deal.url === d.url));
  }
});

test("same-day disclosures do not transfer firms or roles between rounds", () => {
  const k2 = get("Ｋ２ Ｌａｂ");
  assert.equal(k2.rounds.length, 3);
  assert.equal(k2.rounds.find(r => r.deal.round === "种子轮")?.firms.get("云时资本"), "独家投资");
  assert.equal(k2.rounds.find(r => r.deal.round === "天使轮")?.firms.get("云时资本"), "跟投");
  const aha = get("AhaCreator");
  assert.ok(aha.rounds.some(r => r.firms.has("锦秋基金") && !r.firms.has("蓝色光标")));
  assert.ok(aha.rounds.some(r => r.firms.has("蓝色光标") && !r.firms.has("锦秋基金")));
  assert.ok(peerSearch(aha, "杨洁 锦秋"));
  assert.ok(peerSearch(get("DeepZero"), "投放 深演"));
});

test("private matching is exact, and product-only records do not invent a conflict", () => {
  assert.ok(matchesPeer(peerNames("LeapMind Growth"), " ＧｒｏｗｔｈGPT "));
  assert.ok(!matchesPeer(peerNames("LeapMind Growth"), "Growth"));
  assert.ok(!matchesPeer(peerNames("清蓝（PureblueAI）"), "Mark"));
  assert.ok(!matchesPeer(peerNames("物自体科技（Noumena）"), "BOOT"));
  assert.ok(matchesPeer(peerNames("AdsGo.ai"), "易点天下"));
  assert.ok(matchesPeer(peerNames("GrowthGPT"), "LeapMind Growth"));
  const pool = venturePool(profiles, people, now, { ...emptyPool(), rivals: ["AdAmigo.ai"] }, new Set());
  assert.ok(pool.rows.every(r => !r.direct.length));
  const firm = profiles.find(f => f.name === "CMC资本")!;
  const d = get("GrowthGPT").rounds[0].deal;
  const unsafe = [{ ...d, automatic: true as const }, { ...d, date: "2027-01-01" },
    { ...d, date: "2026-02-30" }, { ...d, url: "javascript:void(0)" }];
  for (const deal of unsafe)
    assert.equal(peerDirectory([{ ...firm, disclosures: [deal] }], [], [], now, []).length, 0);
});

test("deal responsibility needs stronger evidence than a quote, bio entry or board seat", () => {
  const cases = findContacts(people, "", "case");
  assert.ok(cases.length >= 28);
  for (const c of cases) {
    assert.ok(Object.hasOwn(projectRoles, c.project!.evidence));
    assert.ok(c.project!.url.startsWith("https://"));
    assert.ok(get(c.project!.name).people.includes(c));
  }
  assert.ok(findContacts(people, "AhaCreator", "lead").some(c => c.name === "杨洁"));
  assert.ok(findContacts(people, "宋春雨", "comment").length);
  assert.ok(!findContacts(people, "宋春雨", "lead").length);
  assert.ok(findContacts(people, "Lisa Xu", "board").length);
  assert.ok(!findContacts(people, "Lisa Xu", "lead").length);
  assert.ok(findContacts(people, "杨洁", "management").length);
});
