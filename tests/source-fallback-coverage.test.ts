import assert from "node:assert/strict";
import test from "node:test";
import { parseFallbackCoverage } from "@/lib/source-fallback-coverage";

const known = new Set(["original", "another"]);
const valid = () => ({
  schemaVersion: 1,
  kind: "alternate-source-shadow-coverage",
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
  assert.equal(parseFallbackCoverage(undefined, known), null);
  assert.equal(parseFallbackCoverage({}, known), null);
});

test("validated fallback coverage remains shadow-only and summarizes without URLs", () => {
  assert.deepEqual(parseFallbackCoverage(valid(), known), {
    observed: 2, ignored: 1, shadowEligible: 1,
    targets: [{targetSourceId:"original", alternateCount:2, observed:2, shadowEligible:1}],
  });
});

test("fallback view rejects publication or recovery promotion", () => {
  assert.equal(parseFallbackCoverage({...valid(), publicationEnabled:true}, known), null);
  assert.equal(parseFallbackCoverage({...valid(), originalSourceRecoveryUpdated:true}, known), null);
});

test("fallback view rejects inconsistent counters and identity", () => {
  assert.equal(parseFallbackCoverage({...valid(), observed:3}, known), null);
  assert.equal(parseFallbackCoverage({...valid(), targets:[{...valid().targets[0], targetSourceId:"unknown"}]}, known), null);
  assert.equal(parseFallbackCoverage({...valid(), targets:[{...valid().targets[0], alternateSourceIds:["a","a"]}]}, known), null);
});

test("fallback view refuses fabricated empty coverage with positive counts", () => {
  assert.equal(parseFallbackCoverage({...valid(), targets:[]}, known), null);
});
