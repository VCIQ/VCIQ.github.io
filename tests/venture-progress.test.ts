import assert from "node:assert/strict";
import test from "node:test";
import { parsePipeline, pipelineMetrics, pipelineRows, saveEntry, type Entry } from "../lib/venture-pipeline";

const now = Date.parse("2026-12-30T10:00:00+08:00");
const old: Entry = { name: "机构甲", step: "已联系", contact: "联系人", notes: "旧备注",
  updated: now - 100, next: "2026-12-31T12:00" };

test("migration keeps local notes and milestones through repeated edits and backward moves", () => {
  const state = parsePipeline(JSON.stringify({ version: 1, entries: [old] }))!;
  assert.deepEqual(state.entries, [old]);
  const a = saveEntry(state, old.name, old.updated, { ...old, step: "已约谈" }, now)!;
  const b = saveEntry(a, old.name, now, { ...old, step: "尽调中" }, now + 1)!;
  const c = saveEntry(b, old.name, now + 1, old, now + 2)!;
  assert.deepEqual(c.entries[0].reached, ["已联系", "已约谈", "尽调中"]);
  assert.equal(c.entries[0].notes, old.notes);
  assert.equal(saveEntry(c, old.name, now, old, now + 3), null);
  const summary = pipelineMetrics(c.entries, now);
  assert.equal(summary.stages.find(s => s.step === "已联系")?.count, 1);
  assert.deepEqual(summary.conversions.map(s => s.percent), [100, 100, 0]);
  const removed = saveEntry(c, old.name, now + 2, null, now + 3)!;
  assert.ok(pipelineMetrics(removed.entries, now).conversions.every(r => r.percent === null));
});

test("no interpolation for skipped, reversed or previously unrecorded stages", () => {
  const rows: Entry[] = [old,
    { ...old, name: "乙", step: "已约谈", reached: ["已联系", "已约谈"] },
    { ...old, name: "丙", step: "已联系", reached: ["已约谈", "已联系"] },
    { ...old, name: "丁", step: "尽调中" },
    { ...old, name: "戊", step: "已完成", reached: ["已联系", "尽调中", "已完成"] }];
  const summary = pipelineMetrics(rows, now);
  assert.deepEqual(summary.conversions.map(s => [s.base, s.converted, s.percent]), [[4, 1, 25], [2, 0, 0], [2, 1, 50]]);
  assert.equal(summary.attention, 4);
  assert.equal(pipelineRows(rows, now, "", "", "attention").matched.length, 4);
  assert.equal(pipelineRows(rows, now, "", "已联系", "attention").matched.length, 2);
  assert.equal(summary.stages.reduce((n, s) => n + s.count, 0), rows.length);
});

test("invalid stage histories are rejected before any write", () => {
  for (const reached of [[], null, ["已联系", "已联系"], ["未记录", "已联系"], ["已约谈"]])
    assert.equal(parsePipeline(JSON.stringify({ version: 1, entries: [{ ...old, reached }] })), null);
});
