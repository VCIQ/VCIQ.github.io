import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { capitalFacet, capitalName, corePeers, asReported, holding } from "../lib/venture-capital";
import { capitalPaths, peerHistory, peerContacts } from "../lib/venture-capital-data";
import { investorContacts } from "../lib/venture-contacts";
import { ventureDirectory } from "../lib/venture-directory";
import { dossiers } from "../lib/venture-intel";
import { peerDirectory } from "../lib/venture-peers";
import { emptyPool, setLevel, venturePool } from "../lib/venture-pool";
import { peerEvents } from "../lib/venture-peer-events";

const now = Date.parse("2026-12-30T16:15:00+08:00");
const data = ventureDirectory();
const { profiles, investments } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const peers = peerDirectory(profiles, contacts, data.acquisitions, now);
const run = (rivals: string[], firm = "基石资本") =>
  venturePool(profiles, contacts, now, { ...setLevel(emptyPool(), firm, "A"), rivals }, new Set());

test("ten core companies have public routes, scoped evidence and a complete pool join", () => {
  assert.deepEqual(corePeers, dossiers.map(p => p.name));
  const pool = run([]);
  for (const name of corePeers) assert.equal(capitalName(capitalFacet(name)), name);
  assert.equal(capitalFacet("any private label"), "capital");
  assert.equal(capitalName("capital:unknown"), undefined);
  for (const p of capitalPaths) {
    assert.ok(corePeers.includes(p.peer));
    assert.ok(p.refs.length && p.refs.every(ref => new URL(ref).protocol === "https:"));
    assert.equal(new Date(p.asOf).toISOString().slice(0,10), p.asOf);
    if (p.firm) assert.ok(pool.byFirm.get(p.firm)?.exposure.includes(p.peer), p.firm);
  }
  assert.equal(asReported("2025-12-31").some(p => p.peer === "LeapMind Growth"), false);
  for (const c of peerContacts) assert.ok(peers.find(p => p.name === c.project?.name)?.people.some(p =>
    p.firm === c.firm && p.name === c.name && p.project?.evidence === c.project?.evidence));
});

test("each historical round has a single ledger entry and separate role per co-investor", () => {
  assert.equal(new Set(peerHistory.map(d => d.dealId)).size, peerHistory.length);
  for (const d of peerHistory) {
    assert.ok(d.date < "2026-01-01" && d.url.startsWith("https://"));
    assert.equal(investments.filter(c => c.disclosure === d).length, 1);
    const r = peers.find(p => p.name === d.title)!.rounds.filter(r => r.deal.dealId === d.dealId);
    assert.equal(r.length, 1);
    assert.deepEqual(r[0].firms, new Map([[d.institutionId, d.role], ...d.coInvestors ?? []]));
  }
  assert.equal(peers.find(p => p.name === "Triple Whale")!.rounds.length, 3);
  const old = new Set(peerHistory.map(d => d.url));
  assert.ok(!peerEvents(peers, data, [], now).some(e => old.has(e.url)));
});

test("exact names pause only documented direct relationships and a manual tier is reversible", () => {
  const pool = run(["AdsGo.ai", "Marvy 2.0", "DeepZero", "Kenshoo", "GrowthGPT", "Noumena", "Madgicx", "Triple Whale"]);
  assert.deepEqual(pool.pending, []);
  for (const name of ["达晨财智", "洪泰基金", "绿洲资本", "基石资本", "中移基金", "深创投集团", "靖亚资本",
    "天津金星创投", "PeakSpan Capital", "Shopify", "Sequoia Capital", "O.R.T. Technologies"]) {
    assert.equal(pool.byFirm.get(name)?.level, "C", name);
    assert.equal(pool.byFirm.get(name)?.paused, true, name);
  }
  for (const name of ["起点创投", "金浦投资", "国投创新", "红杉中国", "珠海达安", "品友传奇", "深圳协和聚翔", "红土创新红石51号新三板资产管理计划", "高鹄资本", "小米"])
    assert.ok(!pool.byFirm.get(name)?.paused, name);
  assert.equal(pool.byFirm.get("基石资本")!.manual, "A");
  assert.equal(run([]).byFirm.get("基石资本")!.level, "A");
  assert.equal(pool.byFirm.get("达晨财智")!.direct[0].role, "领投");
  assert.equal(pool.byFirm.get("洪泰基金")!.direct[0].role, "跟投");
  assert.equal(pool.byFirm.get("绿洲资本")!.active, 0);
  assert.equal(pool.byFirm.get("中移基金")!.active, 0);
});

test("unverified claims do not change a tier, produce a holding or resolve missing evidence", () => {
  const check = run(["Ryze AI", "AdAmigo.ai", "Halo", "BOOT"], "Andreessen Horowitz");
  assert.deepEqual(check.pending, ["Ryze AI", "AdAmigo.ai", "Halo", "BOOT"]);
  const firm = check.byFirm.get("Andreessen Horowitz")!;
  assert.equal(firm.level, "A");
  assert.ok(firm.paths.length && !firm.paths.some(holding) && !firm.direct.length);
  assert.ok(!peers.find(p => p.name === "Ryze AI")!.firms.length);
});
