import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { investorContacts } from "../lib/venture-contacts";
import { ventureDirectory } from "../lib/venture-directory";
import { pipelineUpdates, withEvidence } from "../lib/venture-followup";
import { pipelineRows, type Entry } from "../lib/venture-pipeline";
import { emptyPool, venturePool } from "../lib/venture-pool";

const now = Date.parse("2026-12-30T08:45+08:00");
const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const state = emptyPool();
const pool = { ...venturePool(profiles, contacts, now, state, new Set()), state, available: true };
function saved(name: string, next = ""): Entry {
  return { name, next, updated: Date.parse("2026-11-01T10:00+08:00"), step: "已联系", notes: "原备注", contact: "本机联系人" };
}
const a = saved("凯泰资本"), b = saved("华控基金");
test("fresh plans respect reserved times, step, revision and existing appointments", () => {
  const existing = saved("云时资本", "2026-12-30T10:00");
  const { byName, fresh } = pipelineUpdates([a, b, existing], pool, now);
  assert.deepEqual(fresh, new Set([a.name, b.name]));
  assert.equal(byName.get(a.name)?.next, "2026-12-30T14:00");
  assert.equal(byName.get(b.name)?.next, "2026-12-30T16:00");
  const event = byName.get(a.name)!;
  const original = { ...a, next: "2026-12-31T09:00" };
  const edit = withEvidence(original, event);
  assert.deepEqual({ ...edit, notes: original.notes }, original);
  assert.ok(edit.notes.startsWith("原备注\n【机构动态】"));
  assert.ok(edit.notes.includes(event.latest!.url));
  assert.deepEqual(withEvidence(edit, event), edit);
  assert.equal(original.notes, "原备注");
  const full = { ...a, notes: "甲".repeat(2999) };
  assert.equal(withEvidence(full, event), full);
  const current = { ...edit, updated: now };
  assert.equal(pipelineUpdates([current], pool, now).fresh.size, 0);
});
test("uncertain settings and direct or related exposure suppress recommendations", () => {
  const pause: Entry = { ...a, next: "2026-12-01T10:00", step: "暂缓" };
  assert.equal(pipelineRows([pause], now).attention, 0);
  const risk = saved("CMC资本");
  const other = saved("无同名机构");
  const result = pipelineUpdates([pause, b, risk, other], pool, now);
  assert.deepEqual(result.blocked, new Set([risk.name, other.name]));
  assert.deepEqual(result.fresh, new Set([b.name]));
  assert.equal(result.byName.has(pause.name), false);
  assert.equal(withEvidence(risk, result.byName.get(risk.name)!), risk);
  for (const variant of [{ ...pool, available: false }, { ...pool, pending: ["待匹配项目"] },
    { ...pool, state: { ...state, rivals: ["K2 Lab"] } }]) {
    const updates = pipelineUpdates([a], variant, now);
    assert.ok(updates.blocked.has(a.name));
    assert.ok(!updates.fresh.has(a.name));
    assert.ok(!updates.byName.get(a.name)?.next);
  }
});
