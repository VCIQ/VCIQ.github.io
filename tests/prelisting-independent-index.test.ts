import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import test from "node:test";
import { articleCompany, configuredPrelistingCompanies } from "../lib/prelisting-collection-summary";
import { readIndexCoverage } from "../lib/prelisting-collection-summary-loader";
import { readIndependentRows, rawIndependentIndexIsCurrent } from "../lib/prelisting-independent-index";
import { governanceSha256 } from "../lib/prelisting-index-governance";

const config = (file: string) => JSON.parse(readFileSync(new URL(`../config/${file}`, import.meta.url), "utf8"));
const companies = configuredPrelistingCompanies(config("user_tracking.json"), config("company_registry.json"));
const target = companies[0];
const today = "2026-12-17";
const governance = governanceSha256(path => readFileSync(new URL(`../${path}`, import.meta.url)));
const event = (id: string, overrides = {}) => ({ id, title: "Verified example", summary: "Test fixture", company: target.company,
  companySlug: target.companySlug, type: "公司动态", region: "中国", sector: "科技", publishedAt: today, importance: 84,
  source: { name: "Test source", level: "官方披露", url: `https://example.org/${id}` }, ...overrides });
const row = (article: ReturnType<typeof event>, origin = "capacity") => ({ company: target.company, trackSlug: target.trackSlug, origin, article });
const encode = (value: unknown) => Buffer.from(JSON.stringify(value));
const snapshot = (articles: unknown[]) => encode({ generatedAt: `${today}T01:00:00Z`, qualityGate: { passed: true }, articleCount: articles.length, articles });
function index(bytes: Uint8Array, rows: unknown[], overrides = {}) {
  return encode({ schemaVersion: 2, governanceSha256: governance, windowDays: 45, companyCount: 42, asOf: today, snapshotGeneratedAt: `${today}T01:00:00Z`,
    snapshotSha256: createHash("sha256").update(bytes).digest("hex"), articleCount: rows.length, rows, ...overrides });
}
const urlKey = (value: string) => { try { const u = new URL(value); return /^https?:$/.test(u.protocol) && !u.username && !u.password ? u.href : ""; } catch { return ""; } };
const read = (bytes: Uint8Array, input: Uint8Array, date = today) => readIndependentRows(bytes, input, companies, articleCompany, urlKey, date, governance);

test("matching snapshot and independent capacity rows preserve identity and original links", () => {
  const first = event("current"), second = event("extra"), bytes = snapshot([first]);
  const rows = read(bytes, index(bytes, [row(first, "snapshot"), row(second)]));
  assert.deepEqual(rows?.map(r => r.article.source.url), [first.source.url, second.source.url]);
  assert.deepEqual(JSON.parse(bytes.toString()).articles, [first]);
  assert.deepEqual(read(bytes, index(bytes, [])), []);
});

test("stale snapshot, corrupted version or unverified origin fail closed", () => {
  const bytes = snapshot([]), rows = [row(event("extra"))];
  assert.equal(read(snapshot([event("new")]), index(bytes, rows)), null);
  for (const overrides of [{ schemaVersion: 1 }, { governanceSha256: "0".repeat(64) }, { articleCount: 2 }, { companyCount: 41 }, { snapshotGeneratedAt: "other" }]) {
    assert.equal(read(bytes, index(bytes, rows, overrides)), null);
  }
  assert.equal(read(bytes, index(bytes, [row(event("extra"), "raw")])), null);
  assert.equal(read(bytes, Buffer.from("not json")), null);
});

test("a governance-only change invalidates an otherwise unchanged snapshot", () => {
  const bytes = snapshot([]), input = index(bytes, [row(event("extra"))]);
  const changed = governanceSha256(path => {
    const raw = readFileSync(new URL(`../${path}`, import.meta.url));
    return path === "config/source_health_policy.json" ? Buffer.concat([raw, Buffer.from("\n")]) : raw;
  });
  assert.notEqual(changed, governance);
  assert.equal(readIndependentRows(bytes, input, companies, articleCompany, urlKey, today, changed), null);
  assert.throws(() => governanceSha256(path => {
    if (path === "config/source_quality_reviews.json") throw new Error("missing");
    return readFileSync(new URL(`../${path}`, import.meta.url));
  }));
});

test("wrong attribution, invalid links, duplicate identities and corrected snapshot rows are rejected", () => {
  const current = event("current"), bytes = snapshot([current]);
  const extra = event("extra");
  for (const rows of [[row(extra), row(extra)], [row(current)], [row(event("current", { title: "Changed" }), "snapshot")],
    [row(event("bad", { company: "Unrelated", companySlug: "wrong" }))],
    [row(event("bad", { source: { ...extra.source, url: "javascript:alert(1)" } }))],
    [row(event("bad", { source: current.source }))], [{ ...row(extra), trackSlug: "ai" }]]) {
    assert.equal(read(bytes, index(bytes, rows)), null);
  }
});

test("original dates enforce 45 days, including build-time expiry and future dates", () => {
  const bytes = snapshot([]), old = event("old", { publishedAt: "2026-11-02" });
  assert.equal(read(bytes, index(bytes, [row(old)]))?.length, 1);
  assert.deepEqual(read(bytes, index(bytes, [row(old)]), "2026-12-18"), []);
  for (const date of ["2026-11-01", "2026-12-18", "2026-11-31"]) {
    assert.equal(read(bytes, index(bytes, [row(event("bad", { publishedAt: date }))])), null);
  }
});

test("raw static export rejects stale versions and even partially expired indexes", () => {
  const bytes = snapshot([]), old = event("old", { publishedAt: "2026-11-02" });
  const input = index(bytes, [row(old), row(event("new"))]);
  const valid = (date: string, payload = bytes, policy = governance, raw = input) =>
    rawIndependentIndexIsCurrent(payload, raw, companies, articleCompany, urlKey, date, policy);
  assert.equal(valid(today), true);
  assert.equal(valid("2026-12-18"), false);
  assert.equal(valid(today, snapshot([event("different")])), false);
  assert.equal(valid(today, bytes, "0".repeat(64)), false);
  assert.equal(valid(today, bytes, governance, Buffer.from("invalid")), false);
  assert.equal(valid(today, bytes, governance, index(bytes, [])), true);
});

test("the collection report counts each indexed company once and keeps the snapshot separate", () => {
  const other = companies[1];
  const first = event("kept");
  const bytes = snapshot([first]);
  const extra = event("off-snapshot", { company: other.company, companySlug: other.companySlug });
  const rows = [row(first, "snapshot"), row(event("another")), {
    company: other.company, trackSlug: other.trackSlug, origin: "capacity", article: extra,
  }];
  const readFile = (data: Uint8Array) => (path: string) => path === "public/data/prelisting_independent_index.json"
    ? data : readFileSync(new URL(`../${path}`, import.meta.url));
  const coverage = readIndexCoverage(bytes, companies, today, readFile(index(bytes, rows)));
  assert.equal(coverage?.counts.size, 2);
  assert.equal(coverage?.counts.get(target.company), 2);
  assert.equal(coverage?.counts.get(other.company), 1);
  assert.equal(coverage?.articleCount, 3);
  assert.equal(JSON.parse(bytes.toString()).articleCount, 1);
  assert.equal(readIndexCoverage(bytes, companies, today, readFile(index(bytes, [])))?.articleCount, 0);
  assert.equal(readIndexCoverage(bytes, companies, today, readFile(index(bytes, rows, { governanceSha256: "0".repeat(64) }))), null);
  assert.equal(readIndexCoverage(snapshot([]), companies, today, readFile(index(bytes, rows))), null);
  assert.equal(readIndexCoverage(bytes, companies, today, () => { throw new Error("missing"); }), null);
  const old = row(event("older", { publishedAt: "2026-11-02" }));
  assert.equal(readIndexCoverage(bytes, companies, "2026-12-18", readFile(index(bytes, [old])))?.counts.size, 0);
});
