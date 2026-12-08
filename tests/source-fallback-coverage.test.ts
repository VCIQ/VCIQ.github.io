import assert from "node:assert/strict";
import test from "node:test";
import { parseFallbackCoverage } from "@/lib/source-fallback-coverage";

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
    targets: [{targetSourceId:"original", alternateCount:2, observed:2, shadowEligible:1}],
  });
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
