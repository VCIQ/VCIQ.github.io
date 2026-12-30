import test from "node:test";
import assert from "node:assert/strict";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import { findContacts, handled, investorContacts } from "../lib/venture-contacts";
import { emptyPool, setLevel, venturePool } from "../lib/venture-pool";
import { priorityList } from "../lib/venture-priority";
import { decisionCN, routesCN } from "../lib/venture-decision-cn";
import { decisionGrowth, routesGrowth } from "../lib/venture-decision-growth";
import { outreachFor } from "../lib/venture-outreach";

const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const people = investorContacts(profiles, data.contactSources);
const now = Date.parse("2026-12-30T10:01:00+08:00");
const pool = (rivals: string[] = []) => venturePool(profiles, people, now, { ...emptyPool(), rivals }, new Set());
const { rows } = pool();

test("priority shortlist is deterministic and filters the full eligible population before taking 30", () => {
  const list = priorityList(rows, [], now);
  const names = list.items.map(r => r.name);
  assert.equal(names.length, 30);
  assert.equal(new Set(names).size, names.length);
  assert.ok(list.items.every((r, i) => r.row.domestic && r.row.level !== "C" && r.total > 0 &&
    r.total <= 100 && (!i || list.items[i - 1].total >= r.total)));
  assert.deepEqual(priorityList([...rows].reverse(), [], now).items.map(r => r.name), names);
  const bp = priorityList(rows, [], now, { filter: "bp" });
  assert.ok(bp.items.every(r => r.row.pitch));
  assert.equal(bp.items.length, Math.min(rows.filter(r => r.domestic && r.level !== "C" && r.pitch).length, 30));
  assert.ok(priorityList(rows, [], now, { filter: "clear" }).items.every(r => !r.review));
  assert.ok(priorityList(rows, [], now, { filter: "handled" }).items.every(r => r.people.some(c => handled(c.person))));
  assert.ok(priorityList(rows, [], now, { region: "all" }).items.some(r => !r.row.domestic));
  assert.ok(priorityList([], [], now).items.length === 0);
});

test("a manual A cannot defeat a rival, and paused, completed or abandoned contacts are excluded", () => {
  const state = setLevel(setLevel(emptyPool(), "凯泰资本", "A"), "联想创投", "C");
  const next = venturePool(profiles, people, now, { ...state, rivals: ["K2 Lab"] }, new Set());
  const prior = next.byFirm.get("凯泰资本")!;
  assert.ok(prior.paused && prior.manual === "A");
  const result = priorityList(next.rows, [{ name: "锦秋基金", step: "暂缓" },
    { name: "祥峰投资", step: "已完成" }, { name: "初心资本", step: "不再跟进" }], now);
  assert.ok(result.excluded.conflict >= 3);
  assert.equal(result.excluded.stopped, 3);
  assert.equal(result.items.length, result.matching);
  assert.ok(!result.items.some(p => ["华控基金", "云时资本", "凯泰资本", "联想创投", "锦秋基金", "祥峰投资", "初心资本"].includes(p.name)));
  assert.ok(!priorityList(rows, [{ name: "凯泰资本", step: "已联系" }], now, { filter: "new" }).items.some(r => r.name === "凯泰资本"));
  assert.ok(priorityList(rows, [], now).items.some(p => p.name === "凯泰资本"));
});

test("only dated, complete fund closes with working URL forms add one signal within 180 Beijing days", () => {
  const base = rows.find(r => r.firm.name === "华控基金")!;
  const valid = base.firm.disclosures.find(d => d.kind === "fund")!;
  const calc = (...details: Partial<typeof valid>[]) => priorityList([{ ...base, firm: { ...base.firm,
    disclosures: details.map(fields => ({ ...valid, ...fields })) } }], [], now).items[0];
  const blank = calc({ date: "2026-07-03" }, { date: "2026-12-31" }, { date: "2026-11-31" },
    { stage: "首关" }, { stage: "备案" }, { url: "javascript:void(0)" });
  assert.equal(blank.close, undefined);
  assert.equal(blank.points.funds, 0);
  assert.equal(calc({ date: "2026-07-04" }).total - blank.total, 10);
  assert.equal(calc({ date: "2026-10-02" }, {}, {}).total - blank.total, 15);
  assert.equal(calc({}).points.access, 8);
  assert.equal(priorityList([base], [], now, { filter: "bp" }).items.length, 0);
});

test("biographical evidence is separate from rounds, official addresses and named project contacts", () => {
  const additions = [...decisionCN, ...decisionGrowth];
  assert.equal(new Set(additions.map(p => p.firm + "/" + p.name)).size, additions.length);
  for (const source of additions) {
    const person = people.find(c => c.name === source.name && c.firm === source.firm)!;
    assert.ok(person && person.experience && person.asOf);
    assert.equal(person.experience.name, source.project?.name);
    assert.equal(new URL(person.experience.url).protocol, "https:");
    assert.ok(findContacts(people, source.firm + " " + person.name, "decision").includes(person));
  }
  for (const r of [...routesCN, ...routesGrowth]) assert.deepEqual(outreachFor(r.firm), r);
  assert.ok(findContacts(people, "源码资本 新潮传媒", "lead").some(c => c.name === "曹毅"));
  assert.ok(!findContacts(people, "常凯斯", "lead").length);
  assert.ok(findContacts(people, "常凯斯", "portfolio").length);
  assert.ok(!findContacts(people, "源码资本 新潮传媒", "case").length);
  assert.ok(findContacts(people, "凯泰资本", "manager").some(c => c.name === "沈好雨"));
  const a = rows.find(r => r.firm.name === "金沙江创投")!;
  const base = priorityList([a], [], now).items[0];
  const check = priorityList([a], [], now, {rivals: ["Fancy Tech"]}).items[0];
  assert.ok(check.review && check.resumeHit);
  assert.equal(base.total - check.total, 12);
  assert.equal(check.row.paused, false);
});
