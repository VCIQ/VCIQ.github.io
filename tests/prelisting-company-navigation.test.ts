import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  buildPrelistingCollectionSummary, configuredPrelistingCompanies, prelistingCompanyHref,
} from "../lib/prelisting-collection-summary";

const tracking = JSON.parse(readFileSync(new URL("../config/user_tracking.json", import.meta.url), "utf8"));
const registry = JSON.parse(readFileSync(new URL("../config/company_registry.json", import.meta.url), "utf8"));
const companies = configuredPrelistingCompanies(tracking, registry);
const generatedAt = "2026-12-01T10:00:00Z";
const hash = "b".repeat(64);

function archive(articles: Record<string, unknown>[]) {
  return { tracking, registry, articles: { articles, articleCount: articles.length, generatedAt }, publicSummary: null };
}

test("all 42 company names have distinct direct destinations, including companies with no articles", () => {
  const { rows } = buildPrelistingCollectionSummary(archive([]));
  assert.equal(rows.length, 42);
  assert.equal(new Set(rows.map(row => row.href)).size, 42);
  for (const row of rows) {
    const url = new URL(row.href, "https://vciq.github.io");
    assert.equal(url.pathname, row.companySlug ? `/companies/${row.companySlug}/` : "/search/");
    if (!row.companySlug) assert.equal(url.searchParams.get("q"), row.company);
    assert.deepEqual(row.history, []);
    assert.equal(row.snapshotRetained.value, 0);
    assert.equal(row.retainedNew.value, null);
    assert.equal(row.displayed.value, null);
  }
  const name = "A+B 研究 & 开发#1";
  const url = new URL(prelistingCompanyHref({ ...companies[0], companySlug: null, company: name }), "https://vciq.github.io");
  assert.deepEqual([...url.searchParams], [["q", name]]);
  assert.equal(url.hash, "");
});

test("the archive preview shows the latest three attributed reports without title-only or conflicting matches", () => {
  const base = { company: "DeepSeek", title: "Announcement", source: { name: "Official", url: "https://example.org/post" } };
  const input = archive([
    { ...base, id: "first", publishedAt: "2026-11-01" },
    { ...base, id: "third", publishedAt: "2026-11-20", source: { url: "javascript:alert(1)" } },
    { ...base, id: "second", publishedAt: "2026-11-16", source: { url: "https://user:password@example.org/post" } },
    { ...base, id: "fourth", publishedAt: "2026-11-28T12:00:00Z", privateText: "never include" },
    { id: "mentioned", publishedAt: "2026-11-30", title: "DeepSeek is mentioned in an unrelated article" },
    { ...base, id: "conflict", publishedAt: "2026-11-29", companySlug: "another-company" },
  ]);
  const row = buildPrelistingCollectionSummary(input).rows.find(row => row.company === "DeepSeek")!;
  assert.equal(row.snapshotRetained.value, 4);
  assert.deepEqual(row.history.map(item => item.date), ["2026-11-28", "2026-11-20", "2026-11-16"]);
  assert.deepEqual(row.history[0], { title: base.title, source: "Official", href: base.source.url, date: "2026-11-28" });
  assert.deepEqual(row.history.slice(1).map(item => item.href), [null, null]);
  assert.equal(row.retained.value, null);
  assert.equal(row.displayed.value, null);
});

test("unconfirmed publication dates and missing snapshots do not manufacture history", () => {
  const article = { id: "one", company: "DeepSeek", title: "Public report", publishedAt: "2026-02-30" };
  const row = buildPrelistingCollectionSummary(archive([article])).rows.find(row => row.company === article.company)!;
  assert.equal(row.history[0].date, null);
  const invalid = buildPrelistingCollectionSummary(archive([article, article])).rows;
  assert.ok(invalid.every(row => !row.history.length && row.snapshotRetained.value === null));
});

test("newly retained counts require a matching run, company totals and a valid baseline count", () => {
  const data = archive([{ id: "a", company: "DeepSeek", title: "Already known article" }]);
  const view = (count: unknown, sha = hash) => buildPrelistingCollectionSummary({
    ...data, articlesSha256: sha, publicSummary: {
      schemaVersion: 1, kind: "prelisting-company-collection-summary", snapshotGeneratedAt: generatedAt,
      snapshotArticlesSha256: hash, batchObservedAt: "2026-12-01T09:30:00Z",
      evidence: { currentRunKind: "runtime-final-snapshot" },
      summary: { currentRunLedgerBound: true, companyCount: 42, snapshotArticleCount: 1 },
      companies: companies.map(company => ({
        ...company, snapshotRetainedCount: company.company === "DeepSeek" ? 1 : 0,
        verification: { currentRunBound: true },
        currentRun: { crawlAcceptedCount: 1, retainedCount: 1, retainedNewIdentityCount: count },
      })),
    },
  }).rows.find(row => row.company === "DeepSeek")!;
  assert.equal(view(0).retained.value, 1);
  assert.equal(view(0).retainedNew.value, 0);
  assert.equal(view(1).retainedNew.value, 1);
  for (const malformed of [null, undefined, "1", -1, 2]) assert.equal(view(malformed).retainedNew.value, null);
  assert.equal(view(1, "a".repeat(64)).retainedNew.value, null);
  assert.equal(view(1, "a".repeat(64)).history.length, 1);
});
