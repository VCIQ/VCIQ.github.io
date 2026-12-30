import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { coreName } from "../lib/venture-capital";
import { investorContacts } from "../lib/venture-contacts";
import { ventureDirectory } from "../lib/venture-directory";
import { introductions } from "../lib/venture-introductions";
import { ventureNetwork } from "../lib/venture-network";
import type { Entry } from "../lib/venture-pipeline";
import { emptyPool, venturePool } from "../lib/venture-pool";
import { priorityList } from "../lib/venture-priority";

const now = Date.parse("2026-12-30T12:00:00+08:00");
const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const { rows } = venturePool(profiles, contacts, now, emptyPool(), new Set());
const { pairs } = ventureNetwork(profiles, "", now);
const { items } = priorityList(rows, [], now);
const target = (name: string) => items.find(x => x.name === name)!;
const lookup = (name: string, known: string[] = [], entries: Entry[] = []) =>
  introductions(target(name), pairs, contacts, entries, rows, [], now, known);

test("introductions preserve evidence links, source diversity and one option per intermediary", () => {
  const paths = items.map(i => lookup(i.name));
  assert.ok(paths.every(group => group.length <= 6 && new Set(group.map(p => p.via)).size === group.length));
  assert.ok(paths.flat().every(p => !p.known && !coreName(p.via) && new URL(p.url).protocol === "https:"));
  const kai = lookup("凯泰资本");
  assert.deepEqual(new Set(kai.slice(0, 3).map(p => p.kind)), new Set(["共同投资", "已投企业", "团队关系"]));
  assert.ok(kai.some(p => p.via === "华控基金" && p.reason.includes("百曜科技") && p.date === "2026-12-15"));
  assert.ok(kai.some(p => p.via === "段钧锴" && !p.reason.includes("攀峰智能")));
  assert.ok(lookup("云时资本").some(p => p.via === "攀峰智能（K2 Lab）" && p.review));
  assert.ok(lookup("CMC资本").every(p => p.review && p.via !== "LeapMind Growth"));
});

test("only explicit local names establish familiarity, never prior notes or profile mentions", () => {
  const entry: Entry = { name: "华控基金", step: "已约谈", next: "", updated: now, contact: "私人甲", notes: "私人乙" };
  const paths = lookup("凯泰资本", ["华控", "百曜"], [entry]);
  assert.ok(paths.length && !paths.some(p => p.known));
  assert.doesNotMatch(JSON.stringify(paths), /私人|已约谈/u);
  assert.equal(lookup("凯泰资本", ["沈好雨"])[0].via, "沈好雨");
  assert.equal(lookup("云时资本", ["Ｋ２ Lab"])[0].known, true);
  const direct = lookup("初心资本", ["朱啸虎"])[0];
  assert.ok(direct.known && direct.via === "朱啸虎" && direct.kind === "团队关系" && direct.review);
  assert.match(direct.reason, /个人经办轮次待核/u);
  assert.ok(!lookup("初心资本", ["宋春雨"]).some(p => p.via === "宋春雨"));
  for (const step of ["已完成", "暂缓", "不再跟进"] as const) {
    assert.ok(!lookup("凯泰资本", [entry.name], [{ ...entry, step }]).some(p => p.via === entry.name));
  }
});

test("direct rival aliases, paused bridges and a manual C take precedence over a known name", () => {
  const kai = target("凯泰资本");
  assert.deepEqual(introductions(kai, pairs, contacts, [], rows, ["Moras"], now, ["华控基金"]), []);
  const altered = venturePool(profiles, contacts, now, { ...emptyPool(), levels: [["康君资本", "C"]] }, new Set())
    .rows.map(r => r.firm.name === "华控基金" ? { ...r, paused: true } : r);
  const paths = introductions(kai, pairs, contacts, [], altered, [], now, ["华控基金", "康君资本"]);
  assert.ok(paths.length && !paths.some(p => ["华控基金", "康君资本"].includes(p.via)));
  const check = introductions(target("初心资本"), pairs, contacts, [], rows, ["百型"], now, ["金沙江创投"]);
  assert.ok(check.some(p => p.via === "金沙江创投" && p.known && p.review));
});

test("same-round links need reviewed matching parties, roles, dates and sources", () => {
  const kai = target("凯泰资本");
  const pair = pairs.find(p => p.left === "凯泰资本" && p.right === "华控基金")!;
  const edge = pair.deals[0];
  const list = (e: typeof edge) =>
    introductions(kai, [{ ...pair, deals: [e] }], [], [], rows, [], now, []).filter(p => p.kind === "共同投资");
  assert.equal(list(edge).length, 1);
  assert.deepEqual(list({ ...edge, rightRole: "领投" }), []);
  assert.deepEqual(list({ ...edge, rightRole: "参投（已退出）" }), []);
  for (const patch of [{ automatic: true as const }, { round: null }, { dealId: "" }, { coInvestors: [] },
    { url: "javascript:void(0)" }, { date: "2027-01-01" }, { date: "2026-11-31" }]) {
    assert.deepEqual(list({ ...edge, deal: { ...edge.deal, ...patch } }), []);
  }
  const person = contacts.find(p => p.name === "段钧锴")!;
  for (const patch of [{ kind: "author" as const }, { asOf: "2027-01-01" }, { asOf: "2020-01-01" },
    { role: "前合伙人" }, { url: "javascript:void(0)" }]) {
    assert.ok(!introductions(kai, [], [{ ...person, ...patch }], [], rows, [], now, [person.name])
      .some(p => p.kind === "团队关系"));
  }
});
