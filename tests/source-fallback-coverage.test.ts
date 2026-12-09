import assert from "node:assert/strict";
import test from "node:test";
import { fallbackRuntimeLabels, parseFallbackCoverage } from "@/lib/source-fallback-coverage";

const known = new Set(["original", "another"]);
const NOW = new Date("2026-12-08T15:30:00Z");
const valid = () => ({
  schemaVersion: 1,
  kind: "alternate-source-shadow-coverage",
  observedAt: "2026-12-08T15:00:00Z",
  observed: 2,
  ignored: 1,
  shadowEligible: 1,
  originalSourceRecoveryUpdated: false,
  publicationEnabled: false,
  states: {
    blocked: 0, waf_challenge: 0, identity_pending: 0,
    date_unverified: 0, stale: 1, listing_only: 0, shadow_eligible: 1,
  },
  targets: [{
    targetSourceId: "original",
    alternateSourceIds: ["media-a", "media-b"],
    observed: 2,
    shadowEligible: 1,
  }],
});

test("fallback projection is absent until approved observations are materialized", () => {
  assert.equal(parseFallbackCoverage(undefined, known, NOW), null);
  assert.equal(parseFallbackCoverage({}, known, NOW), null);
});

test("validated fallback coverage remains shadow-only and summarizes without URLs", () => {
  assert.deepEqual(parseFallbackCoverage(valid(), known, NOW), {
    observed: 2, observedAt: "2026-12-08T15:00:00.000Z", ignored: 1, shadowEligible: 1,
    states: valid().states,
    targets: [{targetSourceId:"original", alternateCount:2, observed:2, shadowEligible:1}],
  });
});

test("read-only shadow state reasons come from validated counts", () => {
  const parsed = parseFallbackCoverage(valid(), known, NOW);
  assert.equal(parsed?.states.stale, 1);
  assert.equal(parsed?.states.shadow_eligible, 1);
  assert.equal(parsed?.states.blocked, 0);
  assert.equal(parseFallbackCoverage({...valid(), states:{...valid().states, blocked: -1}}, known, NOW), null);
  assert.equal(parseFallbackCoverage({...valid(), states:{...valid().states, waf_challenge: 3}}, known, NOW), null);
});

test("fallback view rejects publication or recovery promotion", () => {
  assert.equal(parseFallbackCoverage({...valid(), publicationEnabled:true}, known, NOW), null);
  assert.equal(parseFallbackCoverage({...valid(), originalSourceRecoveryUpdated:true}, known, NOW), null);
});

test("fallback view rejects inconsistent counters and identity", () => {
  assert.equal(parseFallbackCoverage({...valid(), observed:3}, known, NOW), null);
  assert.equal(parseFallbackCoverage({...valid(), targets:[{...valid().targets[0], targetSourceId:"unknown"}]}, known, NOW), null);
  assert.equal(parseFallbackCoverage({...valid(), targets:[{...valid().targets[0], alternateSourceIds:["a","a"]}]}, known, NOW), null);
});

test("fallback view refuses fabricated empty coverage with positive counts", () => {
  assert.equal(parseFallbackCoverage({...valid(), targets:[]}, known, NOW), null);
});

test("stale, missing, and future observation timestamps are never displayed", () => {
  assert.equal(parseFallbackCoverage({...valid(), observedAt: undefined}, known, NOW), null);
  assert.equal(parseFallbackCoverage({...valid(), observedAt: "2026-12-05T15:00:00Z"}, known, NOW), null);
  assert.equal(parseFallbackCoverage({...valid(), observedAt: "2026-12-09T00:00:00Z"}, known, NOW), null);
});

test("fallback target IDs are runtime endpoint IDs, not Source Entity IDs", () => {
  const labels = fallbackRuntimeLabels([
    {name: "媒体 A", endpoints: [{sourceIds: ["collector-a", "collector-a-2"]}]},
    {name: "媒体 B", endpoints: [{sourceIds: ["collector-b"]}]},
  ]);
  assert.deepEqual([...labels.keys()].sort(), ["collector-a", "collector-a-2", "collector-b"]);
  assert.equal(labels.get("collector-a"), "媒体 A");
  assert.equal(parseFallbackCoverage({
    ...valid(), targets:[{targetSourceId:"collector-a", alternateSourceIds:["mirror"], observed:2, shadowEligible:1}],
  }, new Set(labels.keys()), NOW)?.targets[0].targetSourceId, "collector-a");
  assert.equal(parseFallbackCoverage(valid(), new Set(labels.keys()), NOW), null);
});

test("ambiguous runtime mapping fails closed rather than choosing an incorrect publisher", () => {
  const labels = fallbackRuntimeLabels([
    {name: "媒体 A", endpoints: [{sourceIds: ["shared-id"]}]},
    {name: "媒体 B", endpoints: [{sourceIds: ["shared-id"]}]},
  ]);
  assert.equal(labels.has("shared-id"), false);
});

test("same display name cannot hide shared runtime ownership across distinct entities", () => {
  const labels = fallbackRuntimeLabels([
    {name: "同名媒体", endpoints: [{sourceIds: ["shared-id", "entity-a-only"]}]},
    {name: "同名媒体", endpoints: [{sourceIds: ["shared-id", "entity-b-only"]}]},
  ]);
  assert.equal(labels.has("shared-id"), false);
  assert.equal(labels.get("entity-a-only"), "同名媒体");
  assert.equal(labels.get("entity-b-only"), "同名媒体");
});

test("repeated endpoints within one entity retain their unambiguous mapping", () => {
  const labels = fallbackRuntimeLabels([
    {name: "媒体 A", endpoints: [{sourceIds: ["collector-a"]}, {sourceIds: ["collector-a"]}]},
  ]);
  assert.equal(labels.get("collector-a"), "媒体 A");
});
