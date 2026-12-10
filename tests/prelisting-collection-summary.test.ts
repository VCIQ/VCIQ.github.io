import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  buildPrelistingCollectionSummary, collectionCountLabel, configuredPrelistingCompanies,
} from "../lib/prelisting-collection-summary";

const tracking = JSON.parse(readFileSync(new URL("../config/user_tracking.json", import.meta.url), "utf8"));
const registry = JSON.parse(readFileSync(new URL("../config/company_registry.json", import.meta.url), "utf8"));
const companies = configuredPrelistingCompanies(tracking, registry);
const HASH = "a".repeat(64);
const START = "2026-12-05T09:00:00Z";
const END = "2026-12-05T09:10:00Z";

function fixture() {
  return {
    tracking, registry, articlesSha256: HASH,
    articles: { generatedAt: END, articleCount: 2, articles: [
      { id: "kept-current", company: "DeepSeek", companySlug: "deepseek", title: "Current article" },
      { id: "kept-historical", company: "DeepSeek", companySlug: "deepseek", title: "Historical article" },
    ] },
    officialSources: { schemaVersion: 1, sources: [
      { company: "DeepSeek", kind: "deep", family: "changelog" },
      { company: "脑虎科技", kind: "neuro", family: "legacy" },
    ] },
    publicSummary: {
      schemaVersion: 1, kind: "prelisting-company-collection-summary",
      snapshotGeneratedAt: END, snapshotArticlesSha256: HASH, batchObservedAt: START,
      displayObservedAt: "2026-12-05T09:20:00Z" as string | null,
      evidence: { currentRunKind: "committed-snapshot", publicationVerified: true, deploymentVerified: true },
      summary: { companyCount: 42, snapshotArticleCount: 2, currentRunLedgerBound: true },
      companies: companies.map((company) => ({
        company: company.company, companySlug: company.companySlug, trackSlug: company.trackSlug, trackName: company.trackName,
        snapshotRetainedCount: company.company === "DeepSeek" ? 2 : 0,
        displayedCount: company.company === "DeepSeek" ? 1 : null as number | null,
        verification: { currentRunBound: true, companyPageObserved: company.company === "DeepSeek" },
        currentRun: {
          discoveredCount: 0, observedDiscoveryCountLowerBound: 0, discoveryComplete: false,
          fetchSucceededCount: null, observedSuccessfulFetchCountLowerBound: 0,
          parsedAcceptedCount: 0, observedParsedAcceptedCountLowerBound: 0,
          crawlAcceptedCount: 0, retainedCount: 0,
          sourceStageCounters: null as null | {
            totals: Record<string, unknown> | null; sources: Record<string, unknown>[];
            nonArticleSources: Record<string, unknown>[]; excludedSourceCount: number;
          },
        },
      })),
    },
  };
}

function addStage(data: ReturnType<typeof fixture>, name = "DeepSeek", change: Record<string, unknown> = {}) {
  const company = data.publicSummary.companies.find((row) => row.company === name)!;
  const source = {
    sourceId: name === "DeepSeek" ? "prelisting-direct-deep" : "prelisting-direct-neuro",
    lastAttemptAt: "2026-12-05T09:05:00Z", discovered: 8, detailAttempted: 5,
    detailFetchSucceeded: 4, detailParsedAccepted: 3,
    status: "ok", indexFetchSucceeded: true, discoveryComplete: true, ...change,
  };
  company.currentRun.sourceStageCounters = {
    totals: Object.fromEntries(["discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted"].map((key) => [key, source[key as keyof typeof source]])),
    sources: [source], nonArticleSources: [], excludedSourceCount: 0,
  };
  return company;
}

test("all 42 configured companies remain visible without any collection summary", () => {
  const data = fixture();
  const view = buildPrelistingCollectionSummary({ ...data, publicSummary: null });
  assert.equal(view.rows.length, 42);
  assert.equal(new Set(view.rows.map((row) => row.company)).size, 42);
  assert.equal(view.rows.filter((row) => row.trackSlug === "track-jq5v2n").length, 20);
  assert.equal(view.rows.filter((row) => row.trackSlug === "track-6l9y0y").length, 22);
  assert.equal(view.rows[0].snapshotRetained.value, 2);
  assert.ok(view.rows.every((row) => row.discovered.value === null && row.retained.value === null && row.displayed.value === null));
  assert.equal(view.rows.find((row) => row.company === "蓝点触控")!.officialStatus, "官网未接入");
  assert.equal(view.rows[0].officialStatus, "官网更新日志已接入");
});

test("stage counts, current-run retained and historical snapshot retained remain distinct", () => {
  const data = fixture();
  const source = addStage(data);
  source.currentRun.retainedCount = 1;
  const view = buildPrelistingCollectionSummary(data);
  const row = view.rows[0];
  assert.equal(view.snapshotState, "matched");
  assert.deepEqual([row.discovered.value, row.fetched.value, row.parsed.value, row.retained.value, row.snapshotRetained.value, row.displayed.value], [8, 4, 3, 1, 2, 1]);
  assert.equal(row.discovered.kind, "exact");
  assert.equal(view.verifiedCompanyPages, 1);
  assert.equal(view.officialConnectedCount, 2);
  assert.equal(view.rows[1].retained.value, null, "a bound ledger alone cannot pretend an unattempted company was crawled");
});

test("a changed timestamp or byte hash invalidates run and display evidence without hiding live snapshot totals", () => {
  for (const change of [
    (data: ReturnType<typeof fixture>) => { data.publicSummary.snapshotGeneratedAt = START; },
    (data: ReturnType<typeof fixture>) => { data.articlesSha256 = "b".repeat(64); },
    (data: ReturnType<typeof fixture>) => { data.publicSummary.snapshotArticlesSha256 = ""; },
  ]) {
    const data = fixture();
    addStage(data).currentRun.retainedCount = 1;
    change(data);
    const view = buildPrelistingCollectionSummary(data);
    assert.notEqual(view.snapshotState, "matched");
    assert.equal(view.batchObservedAt, null);
    assert.equal(view.displayObservedAt, null);
    assert.deepEqual([view.rows[0].discovered.value, view.rows[0].retained.value, view.rows[0].displayed.value], [null, null, null]);
    assert.equal(view.rows[0].snapshotRetained.value, 2);
  }
});

test("duplicated, missing, extra or incorrectly assigned summary rows cannot impersonate complete 42-company coverage", () => {
  for (const change of [
    (data: ReturnType<typeof fixture>) => { data.publicSummary.companies.pop(); },
    (data: ReturnType<typeof fixture>) => { data.publicSummary.companies[1] = data.publicSummary.companies[0]; },
    (data: ReturnType<typeof fixture>) => { data.publicSummary.companies[0].company = "Untracked Company"; },
    (data: ReturnType<typeof fixture>) => { data.publicSummary.companies[0].trackSlug = "unrelated-track"; },
    (data: ReturnType<typeof fixture>) => { data.publicSummary.companies[0].companySlug = "another-company"; },
  ]) {
    const data = fixture(); addStage(data); change(data);
    const view = buildPrelistingCollectionSummary(data);
    assert.equal(view.snapshotState, "invalid");
    assert.equal(view.rows.length, 42);
    assert.ok(view.rows.every((row) => row.discovered.value === null && row.displayed.value === null));
  }
});

test("incomplete source counters show a lower bound and failed empty indexes remain unknown", () => {
  const data = fixture();
  const source = addStage(data, "DeepSeek", { status: "partial", discoveryComplete: false });
  let row = buildPrelistingCollectionSummary(data).rows[0];
  assert.equal(collectionCountLabel(row.discovered), "≥ 8");
  assert.equal(collectionCountLabel(row.fetched), "≥ 4");
  source.currentRun.sourceStageCounters!.excludedSourceCount = 1;
  assert.equal(buildPrelistingCollectionSummary(data).rows[0].parsed.kind, "lower-bound");
  addStage(data, "DeepSeek", { status: "error", discoveryComplete: false, indexFetchSucceeded: false,
    discovered: 0, detailAttempted: 0, detailFetchSucceeded: 0, detailParsedAccepted: 0 });
  row = buildPrelistingCollectionSummary(data).rows[0];
  assert.equal(collectionCountLabel(row.discovered), "待核验");
  assert.equal(row.fetched.value, null);
  assert.equal(row.parsed.value, null);
});

test("confirmed empty scoped discovery can show zero while unknown index evidence cannot", () => {
  const data = fixture();
  addStage(data, "脑虎科技", { status: "empty", discovered: 0, detailAttempted: 0, detailFetchSucceeded: 0, detailParsedAccepted: 0 });
  const row = buildPrelistingCollectionSummary(data).rows.find((row) => row.company === "脑虎科技")!;
  assert.equal(row.discovered.value, 0);
  assert.equal(row.retained.value, 0);
  assert.equal(row.discovered.kind, "exact");
  assert.equal(row.officialDetail, "本轮已执行");
});

test("parser acceptance cannot become body-fetch success and unattributed records remain lower bounds", () => {
  const data = fixture();
  const current = data.publicSummary.companies[0].currentRun;
  current.observedDiscoveryCountLowerBound = 5;
  current.parsedAcceptedCount = 3;
  current.observedParsedAcceptedCountLowerBound = 3;
  current.retainedCount = 1;
  const row = buildPrelistingCollectionSummary(data).rows[0];
  assert.equal(row.discovered.kind, "lower-bound");
  assert.equal(row.parsed.value, 3);
  assert.equal(row.parsed.kind, "lower-bound");
  assert.equal(row.fetched.value, null);
  assert.equal(row.retained.value, 1);
});

test("DeepSeek dated changelog sections are separate from article discovery and retention", () => {
  const data = fixture();
  const company = addStage(data, "DeepSeek", { discovered: 0, detailAttempted: 0, detailFetchSucceeded: 0,
    detailParsedAccepted: 0, articleEligible: false, datedSectionCount: 4 });
  const counters = company.currentRun.sourceStageCounters!;
  counters.nonArticleSources = counters.sources;
  counters.sources = [];
  counters.totals = null;
  const row = buildPrelistingCollectionSummary(data).rows[0];
  assert.deepEqual([row.discovered.value, row.fetched.value, row.parsed.value, row.retained.value], [null, null, null, null]);
  assert.equal(row.snapshotRetained.value, 2);
  assert.equal(row.officialStatus, "官网更新日志已接入");
  assert.match(row.officialDetail, /4 个带日期条目/u);
});

test("snapshot identity excludes title mentions, candidate entities and conflicting structured slugs", () => {
  const data = fixture();
  data.articles.articles = [
    { id: "valid", company: "DeepSeek", companySlug: "deepseek", title: "Valid" },
    { id: "title-only", company: "", companySlug: "", title: "DeepSeek appeared here" },
    { id: "conflicting", company: "DeepSeek", companySlug: "unrelated-company", title: "Wrong slug" },
  ];
  data.articles.articleCount = 3;
  const view = buildPrelistingCollectionSummary(data);
  assert.equal(view.rows[0].snapshotRetained.value, 1);
  assert.equal(view.rows[0].displayed.value, null);
  assert.equal(view.retainedCompanyCount, 1);
});

test("malformed numeric counters and old source attempts are never coerced into successful observations", () => {
  for (const change of [
    { discovered: "8" }, { detailFetchSucceeded: null }, { detailParsedAccepted: -1 },
    { detailParsedAccepted: 6 }, { lastAttemptAt: "2026-12-04T09:05:00Z" },
  ]) {
    const data = fixture(); addStage(data, "DeepSeek", change);
    const row = buildPrelistingCollectionSummary(data).rows[0];
    assert.equal(row.discovered.value, null);
    assert.equal(row.fetched.value, null);
    assert.equal(row.parsed.value, null);
  }
});

test("runtime retention reconciliation cannot imply production-page verification", () => {
  const data = fixture();
  addStage(data).currentRun.retainedCount = 1;
  data.publicSummary.evidence = { currentRunKind: "runtime-final-snapshot", publicationVerified: false, deploymentVerified: false };
  data.publicSummary.displayObservedAt = null;
  const view = buildPrelistingCollectionSummary(data);
  assert.equal(view.evidenceKind, "runtime-final-snapshot");
  assert.equal(view.rows[0].retained.value, 1);
  assert.equal(view.rows[0].displayed.value, null);
  assert.equal(view.verifiedCompanyPages, 0);
});

test("a separate valid company-page receipt can verify display independently of ledger evidence", () => {
  const data = fixture();
  data.publicSummary.evidence = { currentRunKind: "runtime-final-snapshot", publicationVerified: false, deploymentVerified: false };
  const view = buildPrelistingCollectionSummary(data);
  assert.equal(view.rows[0].displayed.value, 1);
  assert.equal(view.verifiedCompanyPages, 1);
});

test("row-level snapshot disagreements do not reuse current-run or display counts", () => {
  const data = fixture();
  addStage(data).currentRun.retainedCount = 1;
  data.publicSummary.companies[0].snapshotRetainedCount = 1;
  const row = buildPrelistingCollectionSummary(data).rows[0];
  assert.equal(row.snapshotRetained.value, 2);
  assert.equal(row.retained.value, null);
  assert.equal(row.displayed.value, null);
});

test("invalid article snapshots cannot fabricate a zero-retention denominator", () => {
  const data = fixture();
  data.articles.articles.push(data.articles.articles[0]);
  data.articles.articleCount = 3;
  const view = buildPrelistingCollectionSummary(data);
  assert.equal(view.retainedCompanyCount, null);
  assert.ok(view.rows.every((row) => row.snapshotRetained.value === null));
});

test("a missing route manifest remains unknown rather than declaring 42 official sources absent", () => {
  const view = buildPrelistingCollectionSummary({ ...fixture(), officialSources: null });
  assert.equal(view.officialConnectedCount, null);
  assert.ok(view.rows.every((row) => row.officialConnected === null && row.officialStatus === "官网接入待核验"));
});


function qualityFixture() {
  const data = fixture();
  const current = data.publicSummary.companies[0].currentRun;
  current.crawlAcceptedCount = 5;
  current.retainedCount = 1;
  const disposition = {
    scope: "observed-crawl-accepted-identity-fates-not-quality-or-financing-adjudication",
    acceptedIdentityCount: 5, retainedIdentityCount: 1, retainedAsOriginalCompanyCount: 1,
    retainedElsewhereOrUnattributedCount: 0, deduplicatedIdentityCount: 0,
    deduplicatedToOriginalCompanyCount: 0, deduplicatedElsewhereOrUnattributedCount: 0,
    notRetainedByCrawlerCount: 4, removedDownstreamOrIdentityChangedCount: 0,
  };
  const stage = { scope: "first-observed-crawler-stage-loss-not-rejection-cause", counts: {
    "source-quarantine": 0, "wechat-link-policy": 0, "source-window-preservation": 0,
    "source-policy": 0, "classification-repair": 0, "classification-and-publication": 0,
    "tracking-quality": 3, "article-publication-gate": 1, "canonical-url-dedup": 0,
    "snapshot-url-dedup": 0, "title-dedup": 0, "event-dedup": 0,
    "adaptive-source-retention": 0, "capacity-retention": 0, unknown: 0,
  } };
  const quality = { scope: "observed-tracking-quality-rejection-evidence-not-publication-verdict", counts: {
    irrelevantOnlyCount: 0, belowMinimumOnlyCount: 1, bothCount: 1, unknownCount: 1,
  } };
  Object.assign(current, { candidateDisposition: disposition, crawlerRemovalStages: stage, trackingQualityReasonCounts: quality });
  return { data, current, disposition, stage, quality };
}

test("quality reasons project only four conserved counts from the exact bound current run", () => {
  const f = qualityFixture();
  const view = buildPrelistingCollectionSummary(f.data);
  assert.deepEqual(view.rows[0].qualityReasons, f.quality.counts);
  assert.equal(view.rows[1].qualityReasons, null);
  assert.equal(view.rows[0].snapshotRetained.value, 2);
  assert.equal(view.rows[0].displayed.value, 1);
});

test("quality reason evidence fails closed on missing, stale, unbound, malformed and nonconserved data", () => {
  for (const change of [
    (f: ReturnType<typeof qualityFixture>) => { f.data.articlesSha256 = "b".repeat(64); },
    (f: ReturnType<typeof qualityFixture>) => { f.data.publicSummary.summary.currentRunLedgerBound = false; },
    (f: ReturnType<typeof qualityFixture>) => { f.data.publicSummary.companies[0].verification.currentRunBound = false; },
    (f: ReturnType<typeof qualityFixture>) => { f.data.publicSummary.companies[0].snapshotRetainedCount = 1; },
    (f: ReturnType<typeof qualityFixture>) => { f.data.publicSummary.evidence.currentRunKind = "unknown"; },
    (f: ReturnType<typeof qualityFixture>) => { Object.assign(f.current, { trackingQualityReasonCounts: null }); },
    (f: ReturnType<typeof qualityFixture>) => { f.quality.scope = "private"; },
    (f: ReturnType<typeof qualityFixture>) => { Object.assign(f.quality.counts, { rawScore: 19 }); },
    (f: ReturnType<typeof qualityFixture>) => { f.quality.counts.belowMinimumOnlyCount = -1; },
    (f: ReturnType<typeof qualityFixture>) => { Object.assign(f.quality.counts, { bothCount: true }); },
    (f: ReturnType<typeof qualityFixture>) => { f.quality.counts.unknownCount = 2; },
    (f: ReturnType<typeof qualityFixture>) => { f.stage.counts["tracking-quality"] = 4; },
    (f: ReturnType<typeof qualityFixture>) => { f.disposition.notRetainedByCrawlerCount = 5; },
    (f: ReturnType<typeof qualityFixture>) => { Object.assign(f.quality, { privateTitle: "not public" }); },
  ]) {
    const f = qualityFixture(); change(f);
    assert.equal(buildPrelistingCollectionSummary(f.data).rows[0].qualityReasons, null);
  }
});

test("observed zero quality removals is distinct from unavailable evidence", () => {
  const f = qualityFixture();
  f.stage.counts["tracking-quality"] = 0;
  f.stage.counts["article-publication-gate"] = 4;
  f.quality.counts.belowMinimumOnlyCount = 0;
  f.quality.counts.bothCount = 0;
  f.quality.counts.unknownCount = 0;
  assert.deepEqual(buildPrelistingCollectionSummary(f.data).rows[0].qualityReasons, f.quality.counts);
  Object.assign(f.current, { trackingQualityReasonCounts: null });
  assert.equal(buildPrelistingCollectionSummary(f.data).rows[0].qualityReasons, null);
});
