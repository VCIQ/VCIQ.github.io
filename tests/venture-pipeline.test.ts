import assert from "node:assert/strict";
import test from "node:test";
import { due, parsePipeline, pipelineRows, saveEntry, validMeeting, type Entry } from "../lib/venture-pipeline";

const now = Date.parse("2026-12-29T15:05:55Z");
const sample: Entry = {
  name: "测试资本", step: "跟进中", notes: "预备材料", contact: "李经理", next: "2026-12-29T23:05", updated: now,
};

test("local entries survive reload, never duplicate, reject stale edits and require a matching revision for removal", () => {
  const start = parsePipeline(null)!;
  const added = saveEntry(start, sample.name, null, sample, now)!;
  assert.deepEqual(parsePipeline(JSON.stringify(added))?.entries, [sample]);
  assert.equal(saveEntry(added, sample.name, null, sample, now), null);
  const later = saveEntry(added, sample.name, now, { ...sample, notes: "会议\n确认", step: "已约谈" }, now)!;
  assert.equal(later.entries[0].notes, "会议\n确认");
  assert.equal(later.entries[0].step, "已约谈");
  assert.equal(saveEntry(later, sample.name, now, sample, now), null);
  assert.equal(saveEntry(later, sample.name, now, null, now), null);
  const other = saveEntry(later, "另一家", null, sample, now)!;
  const result = saveEntry(other, sample.name, later.entries[0].updated, null, now)!;
  assert.deepEqual(result.entries.map(e => e.name), ["另一家"]);
});

test("malformed or incompatible storage and nonexistent calendar times are not silently replaced", () => {
  for (const raw of ["", "null", "{", "[]", '{"version":2,"entries":[]}']) assert.equal(parsePipeline(raw), null);
  for (const entries of [[sample, sample], [null], [{ ...sample, step: "未知" }], [{ ...sample, next: 0 }],
    [{ ...sample, contact: "字".repeat(121) }], [{ ...sample, notes: "字".repeat(3001) }]]) {
    assert.equal(parsePipeline(JSON.stringify({ version: 1, entries })), null);
  }
  for (const invalid of ["2026-02-29T18:00", "2026-01-01T24:30", "2026-03-03T00:10Z"]) assert.ok(!validMeeting(invalid));
  assert.ok(validMeeting("2028-02-29T20:10"));
  assert.ok(validMeeting(""));
});

test("reminders use Beijing calendar days and minute precision, hiding ended conversations", () => {
  const times = ["2026-12-29T23:04", "2026-12-29T23:05", "2026-12-30T00:00", "2027-01-01T23:59", "2027-01-02T00:00", ""];
  const list = times.map((next, i) => ({ ...sample, next, name: sample.name + i }));
  assert.deepEqual(list.map(e => due(e, now)), ["overdue", "today", "soon", "soon", "later", "none"]);
  assert.equal(due({ ...sample, step: "已完成" }, now), "closed");
  assert.equal(due({ ...sample, step: "不再跟进" }, now), "closed");
  const rows = pipelineRows([...list].reverse(), now);
  assert.deepEqual(rows.matched.map(x => x.entry), list);
  assert.deepEqual([rows.attention, rows.overdue, rows.today, rows.soon], [4, 1, 1, 2]);
  assert.equal(pipelineRows(list, now, "李经理 预备 资本１", "跟进中", "today").matched.length, 1);
  assert.equal(pipelineRows(list, now, "", "已约谈").matched.length, 0);
});
