import assert from "node:assert/strict";
import test from "node:test";
import { projectPrelistingCoverage } from "../lib/prelisting-coverage-projection";
import type { CollectionCount } from "../lib/prelisting-collection-summary";

const exact = (value: number): CollectionCount => ({ value, kind: "exact", explanation: "" });
const unknown: CollectionCount = { value: null, kind: "unknown", explanation: "" };

function fixture(values: CollectionCount[]) {
  return {
    rows: values.map(retained => ({ retained })),
    snapshotState: "matched" as const,
    snapshotGeneratedAt: "2026-12-27T18:42:33Z",
    batchObservedAt: "2026-12-27T18:37:18Z",
    retainedCompanyCount: 4,
    indexCoverage: { counts: new Map(Array.from({length: 26}, (_, i) => [String(i), 1] as const)), articleCount: 61 },
  };
}

test("three independent coverage scopes remain distinct, with only a serializable compact projection", () => {
  const view = projectPrelistingCoverage(fixture([exact(2), exact(0), ...Array(40).fill(unknown)]));
  assert.equal(view.currentRunLabel, "≥ 1 / 42 家");
  assert.equal(view.snapshotLabel, "4 / 42 家");
  assert.equal(view.indexLabel, "26 / 42 家 · 61 篇");
  assert.equal(view.snapshotGeneratedAt, "2026-12-27T18:42:33Z");
  assert.deepEqual(JSON.parse(JSON.stringify(view)), view);
});

test("missing receipts and invalid index are unknown; a verified empty scope is zero", () => {
  const report = fixture([exact(0), ...Array(41).fill(unknown)]);
  assert.equal(projectPrelistingCoverage(report).currentRunLabel, "待核验");
  assert.equal(projectPrelistingCoverage({...report, snapshotState: "stale", indexCoverage: null}).indexLabel, "待核验");
  assert.equal(projectPrelistingCoverage({...report, batchObservedAt: null}).currentRunLabel, "待核验");
  const empty = projectPrelistingCoverage({...report, rows: Array.from({length: 42}, () => ({retained: exact(0)})), retainedCompanyCount: 0, indexCoverage: {counts: new Map(), articleCount: 0}});
  assert.equal(empty.currentRunLabel, "0 / 42 家");
  assert.equal(empty.snapshotLabel, "0 / 42 家");
  assert.equal(empty.indexLabel, "0 / 42 家 · 0 篇");
  assert.equal(projectPrelistingCoverage({...report, snapshotState: "stale", rows: [{retained: exact(7)}]}).currentRunLabel, "待核验");
});
