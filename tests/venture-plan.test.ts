import test from "node:test";
import assert from "node:assert/strict";
import { ventureActivity } from "../lib/venture-activity";
import { investorContacts } from "../lib/venture-contacts";
import { ventureDirectory } from "../lib/venture-directory";
import { introductions } from "../lib/venture-introductions";
import { ventureNetwork } from "../lib/venture-network";
import { emptyPool, venturePool } from "../lib/venture-pool";
import { priorityList } from "../lib/venture-priority";
import { addSchedule, parsePipeline, saveEntry, type Entry } from "../lib/venture-pipeline";
import { conversation, parseKnown, planSchedule } from "../lib/venture-plan";

const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const now = Date.parse("2026-12-30T08:45:00+08:00");
const { rows } = venturePool(profiles, contacts, now, emptyPool(), new Set());
const { items } = priorityList(rows, [], now);
const { pairs } = ventureNetwork(profiles, "", now);
const kai = items.find(p => p.name === "凯泰资本")!;
const entry: Entry = { name: kai.name, contact: "私有联系人", notes: "内部备注", step: "已约谈",
  updated: now - 86400000, next: "2026-12-30T10:10" };

test("the plan keeps existing appointments, avoids other reservations and never inserts a reminder by itself", () => {
  const list = [entry, { ...entry, name: "已在清单", next: "2026-12-30T14:00" }];
  const plans = planSchedule(items, list, now);
  assert.equal(plans.length, 30);
  assert.equal(list.length, 2);
  assert.deepEqual(plans.map(p => p.item.name), items.map(p => p.name));
  const saved = plans.find(p => p.item.name === kai.name)!;
  assert.equal(saved.when, "today");
  assert.equal(saved.next, entry.next);
  const proposals = plans.filter(p => !p.entry);
  assert.equal(proposals[0].next, "2026-12-30T16:00");
  assert.equal(new Set(proposals.map(p => p.next)).size, proposals.length);
  for (const p of proposals) {
    assert.equal(p.when, "none");
    assert.ok(![0, 6].includes(new Date(p.next + ":00Z").getUTCDay()));
  }
  const expired = planSchedule([kai], [{ ...entry, next: "2026-12-29T10:00" }], now)[0];
  assert.equal(expired.when, "overdue");
  assert.equal(expired.next, "2026-12-29T10:00");
});

test("Beijing weekday cutoffs and stage-based waiting periods apply only to unbooked meetings", () => {
  for (const [eve, expected] of [["2026-12-31", "2027-01-04"], ["2027-02-04", "2027-02-15"],
    ["2027-09-30", "2027-10-08"]]) {
    assert.equal(planSchedule([kai], [], Date.parse(eve + "T18:00:00+08:00"))[0].next, expected + "T10:00");
  }
  const friday = Date.parse("2026-12-25T15:51:00+08:00");
  assert.equal(planSchedule([kai], [], friday)[0].next, "2026-12-28T10:00");
  const e = { ...entry, updated: friday, next: "" };
  assert.equal(planSchedule([kai], [{ ...e, step: "已联系" }], friday)[0].next, "2026-12-30T10:00");
  assert.equal(planSchedule([kai], [{ ...e, step: "跟进中" }], friday)[0].next, "2026-12-29T10:00");
  assert.equal(planSchedule([kai], [{ ...e, step: "暂缓" }], friday)[0].next, "");
});

test("a batch is atomic and cannot replace saved records, duplicate a slot or book in the past", () => {
  const prior = saveEntry(parsePipeline(null)!, entry.name, null, entry, entry.updated)!;
  const slots = planSchedule(items.filter(i => i.name !== entry.name).slice(0, 3), prior.entries, now)
    .map(p => ({ name: p.item.name, next: p.next, contact: p.item.person?.name ?? "" }));
  const result = addSchedule(prior, slots, now)!;
  assert.deepEqual(result.entries[0], entry);
  assert.equal(result.entries.length, 4);
  assert.ok(result.entries.slice(1).every(e => e.step === "待联系" && !e.notes));
  assert.equal(addSchedule(prior, [slots[0], { ...slots[1], name: entry.name }], now), null);
  assert.equal(addSchedule(prior, [slots[0], { ...slots[1], next: slots[0].next }], now), null);
  assert.equal(addSchedule(prior, [{ ...slots[0], next: "2026-12-30T10:05" }], now), null);
  assert.equal(addSchedule(prior, slots, now + 86400000), null);
  assert.equal(addSchedule(prior, [], now), null);
  assert.deepEqual(prior.entries, [entry]);
});

test("conversation prompts use the correct stage, segment and contact channel without disclosing private data", () => {
  const paths = introductions(kai, pairs, contacts, [entry], rows, [], now, ["华控基金"]);
  const normal = conversation(kai, []);
  assert.match(normal.topic, /成交/u);
  assert.match(normal.reason, /攀峰智能/u);
  assert.match(conversation(kai, paths).action, /引荐/u);
  const risk = conversation(kai, paths, true);
  assert.match(risk.action, /冲突/u);
  assert.match(risk.script, /隔离/u);
  assert.doesNotMatch(risk.script, /私有联系人|内部备注|华控基金/u);
  assert.match(conversation({ ...kai, step: "已联系" }, paths).action, /约谈/u);
  assert.match(conversation({ ...kai, step: "尽调中" }, paths).script, /尽调/u);
  assert.match(conversation(items.find(i => i.name === "华控基金")!, []).action, /确认项目接收渠道/u);
  for (const item of items) {
    const talk = conversation(item, []);
    assert.ok(talk.contact && talk.topic && talk.action && talk.reason && talk.next);
    if (!item.row.best) assert.doesNotMatch(talk.script, /贵机构对/u);
  }
});

test("bad local intermediary data is never silently replaced with an empty list", () => {
  assert.deepEqual(parseKnown(null), []);
  assert.deepEqual(parseKnown(JSON.stringify({ version: 1, names: ["测试基金"] })), ["测试基金"]);
  for (const s of ["", "{", "null", '{"version":2,"names":[]}', '{"version":1,"names":["同名","同名"]}',
    '{"version":1,"names":[null]}']) assert.equal(parseKnown(s), null);
});
