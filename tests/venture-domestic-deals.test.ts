import test from "node:test";
import assert from "node:assert/strict";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureActivity } from "../lib/venture-activity";
import { investorContacts } from "../lib/venture-contacts";
import { expandedContacts } from "../lib/venture-contact-expansion";
import { marketingDeals } from "../lib/venture-marketing-deals";
import { hardtechDeals } from "../lib/venture-hardtech-deals";
import { softwareDeals } from "../lib/venture-software-deals";
import { ventureWindow } from "../lib/venture-network";
import { roundKey } from "../lib/venture-preferences";
import { matchProject } from "../lib/venture-project";

const data = ventureDirectory();
const { profiles, investments } = ventureActivity(data, [], new Map(), "");
const now = Date.parse("2026-12-29T12:00:00+08:00");

test("domestic batch has a source, date, explicit investors and a distinct project and round for every case", () => {
  const batch = [...marketingDeals, ...hardtechDeals, ...softwareDeals];
  const year = ventureWindow(now, 365);
  const keys = new Set<string>();
  for (const d of batch) {
    assert.ok(d.kind === "investment" && d.sector && d.dealId && d.round && d.publisher && d.role && !d.automatic);
    assert.ok(year.includes(d.date) && new URL(d.url).protocol === "https:");
    const key = JSON.stringify([d.title, roundKey(d.round)]);
    assert.ok(!keys.has(key), key);
    keys.add(key);
    const card = investments.find(row => row.disclosure === d)!;
    assert.equal(card.names.length, 1 + (d.coInvestors?.length ?? 0));
    for (const [name, role] of d.coInvestors ?? []) {
      const firm = profiles.find(p => p.name === name);
      const row = firm?.disclosures.find(x => x.kind === "investment" && x.dealId === d.dealId);
      assert.ok(row?.kind === "investment" && row.role === role && !row.investorAmount);
    }
  }
  assert.ok(keys.size >= 100);
});

test("distinct marketing applications stay separate even with shared AI vocabulary", () => {
  for (const [brief, expected] of [["AI4广告，天使轮", "媒仓"], ["达人营销", "AhaCreator"],
    ["GEO", "深度云海"], ["出海营销", "钛动科技"], ["视频营销", "极致上下文"]]) {
    const result = matchProject(profiles, { brief, track: "", round: "" }, now);
    const cases = result.detail.flatMap(r => r.cases);
    assert.ok(cases.some(c => c.deal.title.includes(expected)), brief);
    assert.ok(cases.every(c => /广告|营销/u.test(c.deal.sector ?? "")));
  }
});

test("public personal focus is explicit, unique per firm and person, and independent of institution sectors", () => {
  const people = investorContacts(profiles, data.contactSources);
  assert.ok(expandedContacts.length >= 76);
  assert.equal(new Set(expandedContacts.map(p => JSON.stringify([p.firm, p.name]))).size, expandedContacts.length);
  for (const source of expandedContacts) {
    assert.match(source.url, /^https:\/\//u);
    const hits = people.filter(p => p.name === source.name && p.firm === source.firm);
    assert.equal(hits.length, 1, source.name);
    assert.deepEqual(hits[0].sectors, source.sectors);
    if (/合伙人/u.test(source.role)) assert.equal(hits[0].kind, "partner");
    else if (/投资.*总监|执行董事|董事总经理/u.test(source.role)) assert.equal(hits[0].kind, "director");
  }
});
