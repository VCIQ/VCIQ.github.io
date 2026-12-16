type RecordValue = Record<string, unknown>;

const TARGETS = [
  { slug: "track-jq5v2n", name: "拟上市重点企业", count: 20 },
  { slug: "track-6l9y0y", name: "拟上市观察企业", count: 22 },
] as const;

export function isPrelistingCollectionTrack(slug: string): boolean {
  return TARGETS.some((target) => target.slug === slug);
}

const STAGES = ["discovered", "detailAttempted", "detailFetchSucceeded", "detailParsedAccepted"] as const;
type StageName = typeof STAGES[number];
const record = (value: unknown): RecordValue => value !== null && typeof value === "object" && !Array.isArray(value)
  ? value as RecordValue : {};
const records = (value: unknown) => Array.isArray(value) ? value.map(record) : [];
const normalize = (value: unknown) => typeof value === "string" ? value.normalize("NFKC").trim().toLowerCase() : "";
const integer = (value: unknown): number | null => typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
const timestamp = (value: unknown): string | null => typeof value === "string"
  && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/u.test(value)
  && Number.isFinite(Date.parse(value)) ? value : null;

// Match the public Python projection, including its three conserved totals.
// Do not read private candidate details or infer rejection reasons from scores.
const QUALITY_FIELDS = ["irrelevantOnlyCount", "belowMinimumOnlyCount", "bothCount", "unknownCount"] as const;
const QUALITY_SCOPE = "observed-tracking-quality-rejection-evidence-not-publication-verdict";
const REMOVAL_SCOPE = "first-observed-crawler-stage-loss-not-rejection-cause";
const REMOVAL_FIELDS = [
  "source-quarantine", "wechat-link-policy", "source-window-preservation",
  "source-policy", "classification-repair", "classification-and-publication",
  "tracking-quality", "article-publication-gate", "canonical-url-dedup",
  "snapshot-url-dedup", "title-dedup", "event-dedup",
  "adaptive-source-retention", "capacity-retention", "unknown",
] as const;
const DISPOSITION_SCOPE = "observed-crawl-accepted-identity-fates-not-quality-or-financing-adjudication";
const DISPOSITION_FIELDS = [
  "acceptedIdentityCount", "retainedIdentityCount", "retainedAsOriginalCompanyCount",
  "retainedElsewhereOrUnattributedCount", "deduplicatedIdentityCount",
  "deduplicatedToOriginalCompanyCount", "deduplicatedElsewhereOrUnattributedCount",
  "notRetainedByCrawlerCount", "removedDownstreamOrIdentityChangedCount",
] as const;

export type QualityReasonCounts = Record<typeof QUALITY_FIELDS[number], number> & { total: number };

function exactKeys(row: RecordValue, keys: readonly string[]): boolean {
  return Object.keys(row).length === keys.length && keys.every((key) => Object.hasOwn(row, key));
}
function countFields<K extends string>(row: RecordValue, keys: readonly K[]): Record<K, number> | null {
  if (keys.some((key) => integer(row[key]) === null)) return null;
  return Object.fromEntries(keys.map((key) => [key, row[key]])) as Record<K, number>;
}
function exactSum(values: number[]): number | null {
  const sum = values.reduce((a, b) => a + b, 0);
  return integer(sum);
}

function qualityReasonCounts(current: RecordValue, snapshotCount: number): QualityReasonCounts | null {
  const disposition = record(current.candidateDisposition);
  if (disposition.scope !== DISPOSITION_SCOPE || !exactKeys(disposition, ["scope", ...DISPOSITION_FIELDS])) return null;
  const d = countFields(disposition, DISPOSITION_FIELDS);
  if (!d || d.acceptedIdentityCount !== current.crawlAcceptedCount
    || d.retainedAsOriginalCompanyCount !== current.retainedCount
    || d.retainedAsOriginalCompanyCount > snapshotCount
    || d.retainedIdentityCount !== exactSum([d.retainedAsOriginalCompanyCount, d.retainedElsewhereOrUnattributedCount])
    || d.deduplicatedIdentityCount !== exactSum([d.deduplicatedToOriginalCompanyCount, d.deduplicatedElsewhereOrUnattributedCount])
    || d.acceptedIdentityCount !== exactSum([d.retainedIdentityCount, d.deduplicatedIdentityCount, d.notRetainedByCrawlerCount, d.removedDownstreamOrIdentityChangedCount])) return null;

  const removal = record(current.crawlerRemovalStages);
  const removalCounts = record(removal.counts);
  if (removal.scope !== REMOVAL_SCOPE || !exactKeys(removal, ["scope", "counts"])
    || !exactKeys(removalCounts, REMOVAL_FIELDS)) return null;
  const stages = countFields(removalCounts, REMOVAL_FIELDS);
  if (!stages || exactSum(Object.values(stages)) !== d.notRetainedByCrawlerCount) return null;

  const quality = record(current.trackingQualityReasonCounts);
  const qualityCounts = record(quality.counts);
  if (quality.scope !== QUALITY_SCOPE || !exactKeys(quality, ["scope", "counts"])
    || !exactKeys(qualityCounts, QUALITY_FIELDS)) return null;
  const counts = countFields(qualityCounts, QUALITY_FIELDS);
  const total = counts ? exactSum(Object.values(counts)) : null;
  if (!counts || total === null || total !== stages["tracking-quality"]) return null;
  return { ...counts, total };
}

export type PrelistingCompany = {
  company: string; companySlug: string | null; trackSlug: string; trackName: string; aliases: string[];
};
export type CollectionCount = { value: number | null; kind: "exact" | "lower-bound" | "unknown"; explanation: string };
export type CompanyHistoryItem = {
  date: string | null;
  title: string;
  source: string;
  href: string | null;
};
export type PrelistingCollectionRow = PrelistingCompany & {
  href: string;
  history: CompanyHistoryItem[];
  discovered: CollectionCount; fetched: CollectionCount; parsed: CollectionCount;
  qualityReasons: QualityReasonCounts | null;
  retained: CollectionCount; retainedNew: CollectionCount; snapshotRetained: CollectionCount; displayed: CollectionCount;
  officialStatus: string; officialDetail: string; officialConnected: boolean | null;
  status: "observed" | "partial" | "pending" | "not-connected";
};
export type PrelistingCollectionView = {
  rows: PrelistingCollectionRow[];
  snapshotState: "matched" | "stale" | "unavailable" | "invalid";
  snapshotGeneratedAt: string | null; batchObservedAt: string | null; displayObservedAt: string | null;
  evidenceKind: "runtime-final-snapshot" | "committed-snapshot" | "unavailable";
  officialConnectedCount: number | null; retainedCompanyCount: number | null; verifiedCompanyPages: number;
};

/** Resolve only the two owner-configured tracks; missing companies must never disappear from the table. */
export function configuredPrelistingCompanies(tracking: unknown, registry: unknown): PrelistingCompany[] {
  const tracks = records(record(tracking).tracks);
  const registered = records(record(registry).companies);
  const seen = new Set<string>();
  return TARGETS.flatMap((target) => {
    const matches = tracks.filter((track) => track.slug === target.slug);
    const track = matches[0];
    if (matches.length !== 1 || track.enabled === false || track.name !== target.name
      || !Array.isArray(track.sampleCompanies) || track.sampleCompanies.length !== target.count)
      throw new Error("Invalid 42-company tracking configuration");
    return track.sampleCompanies.map((name: unknown) => {
      const key = normalize(name);
      if (typeof name !== "string" || !key || seen.has(key)) throw new Error("Invalid or duplicate tracked company");
      seen.add(key);
      const identities = registered.filter((company) => [company.name, ...(Array.isArray(company.aliases) ? company.aliases : [])]
        .some((alias) => normalize(alias) === key));
      const identity = identities.length === 1 ? identities[0] : {};
      const companySlug = typeof identity.slug === "string" && /^[a-z0-9]+(?:-[a-z0-9]+)*$/u.test(identity.slug) ? identity.slug : null;
      const aliases = Array.isArray(identity.aliases) ? identity.aliases.filter((alias): alias is string => typeof alias === "string") : [];
      return { company: name, companySlug, trackSlug: target.slug, trackName: target.name, aliases: [...new Set([name, ...aliases])] };
    });
  });
}

/** Match the report's exact structured-identity contract, never title mentions or candidate entities. */
export function articleCompany(article: RecordValue, companies: PrelistingCompany[]): string | null {
  const slug = typeof article.companySlug === "string" ? article.companySlug : "";
  const name = normalize(article.company);
  const names = companies.filter((company) => name && company.aliases.some((alias) => normalize(alias) === name));
  const slugs = companies.filter((company) => slug && company.companySlug === slug);
  if (slug && names.some((company) => company.companySlug && company.companySlug !== slug)) return null;
  if (slugs.length && names.length && (slugs.length !== names.length || slugs.some((company) => !names.includes(company)))) return null;
  const matches = slugs.length ? slugs : names;
  return matches.length === 1 ? matches[0].company : null;
}

export function prelistingCompanyHref(company: PrelistingCompany): string {
  return company.companySlug ? `/companies/${company.companySlug}/` : `/search/?q=${encodeURIComponent(company.company)}`;
}

// Only show public archive fields. The private crawl ledger is never a source of publication history.
function historyItem(article: RecordValue): CompanyHistoryItem | null {
  const title = typeof article.title === "string" ? article.title.trim() : "";
  if (!title) return null;
  const published = typeof article.publishedAt === "string" ? article.publishedAt : "";
  const day = published.slice(0, 10);
  const validDay = /^\d{4}-\d{2}-\d{2}$/u.test(day) && Number.isFinite(Date.parse(day))
    && new Date(day).toISOString().slice(0, 10) === day;
  // A date-only disclosure must not acquire a guessed time or move across a time-zone boundary.
  const date = validDay && (published === day || timestamp(published)) ? day : null;
  const source = record(article.source);
  let href: string | null = null;
  if (typeof source.url === "string" && /^https?:\/\//iu.test(source.url)) {
    try {
      const url = new URL(source.url);
      if (!url.username && !url.password) href = url.href;
    } catch { /* Keep the title visible even when the public source URL is malformed. */ }
  }
  return {
    date, title: title.length > 100 ? `${title.slice(0, 99)}…` : title,
    source: typeof source.name === "string" ? source.name.trim().slice(0, 60) : "",
    href,
  };
}

const unknownCount = (explanation = "缺少与当前快照绑定的本轮证据"): CollectionCount => ({ value: null, kind: "unknown", explanation });
const exactCount = (value: number, explanation: string): CollectionCount => ({ value, kind: "exact", explanation });
function lowerBound(value: unknown, explanation: string): CollectionCount {
  const count = integer(value);
  // An incomplete observation of zero cannot establish that nothing was discovered or fetched.
  return count !== null && count > 0 ? { value: count, kind: "lower-bound", explanation } : unknownCount(explanation);
}

type StageRow = RecordValue & Record<StageName, number> & { sourceId: string };
function sourceCounters(current: RecordValue, batchAt: string, snapshotEnd: string) {
  const stage = record(current.sourceStageCounters);
  let excluded = integer(stage.excludedSourceCount) ?? 0;
  const seen = new Set<string>();
  const parse = (input: unknown): StageRow[] => records(input).flatMap((source) => {
    const observedAt = timestamp(source.lastAttemptAt);
    if (typeof source.sourceId !== "string" || !source.sourceId || seen.has(source.sourceId)
      || !observedAt || Date.parse(observedAt) < Date.parse(batchAt) || Date.parse(observedAt) > Date.parse(snapshotEnd)
      || STAGES.some((field) => integer(source[field]) === null)
      || Number(source.detailParsedAccepted) > Number(source.detailFetchSucceeded)
      || Number(source.detailFetchSucceeded) > Number(source.detailAttempted)) {
      excluded += 1;
      return [];
    }
    seen.add(source.sourceId);
    return [source as StageRow];
  });
  const articleSources = parse(stage.sources).filter((source) => source.articleEligible !== false);
  const nonArticleSources = parse(stage.nonArticleSources);
  const totals = Object.fromEntries(STAGES.map((field) => [field, articleSources.reduce((sum, row) => sum + row[field], 0)])) as Record<StageName, number>;
  const reportedTotals = record(stage.totals);
  if (articleSources.length && STAGES.some((field) => integer(reportedTotals[field]) !== totals[field])) excluded += 1;
  const partial = excluded > 0 || articleSources.some((source) => source.indexFetchSucceeded !== true
    || source.discoveryComplete !== true || !["ok", "empty"].includes(String(source.status)));
  return { articleSources, nonArticleSources, totals, partial };
}

function officialRoutes(input: unknown, companies: PrelistingCompany[]): Map<string, { id: string; changelog: boolean }[]> | null {
  const config = record(input);
  if (config.schemaVersion !== 1 || !Array.isArray(config.sources)) return null;
  const names = new Set(companies.map((company) => company.company));
  const result = new Map<string, { id: string; changelog: boolean }[]>();
  for (const source of records(config.sources)) {
    if (source.enabled === false) continue;
    if (typeof source.company !== "string" || !names.has(source.company)
      || typeof source.kind !== "string" || !/^[a-z0-9-]+$/u.test(source.kind)) return null;
    const rows = result.get(source.company) ?? [];
    rows.push({ id: `prelisting-direct-${source.kind}`, changelog: source.family === "changelog" });
    result.set(source.company, rows);
  }
  return result;
}

export function buildPrelistingCollectionSummary(input: {
  tracking: unknown; registry: unknown; articles: unknown; publicSummary: unknown;
  articlesSha256?: string | null; officialSources?: unknown;
}): PrelistingCollectionView {
  const companies = configuredPrelistingCompanies(input.tracking, input.registry);
  const snapshot = record(input.articles);
  const generatedAt = timestamp(snapshot.generatedAt);
  const articlesValid = generatedAt !== null && Array.isArray(snapshot.articles)
    && snapshot.articles.every((row) => row !== null && typeof row === "object" && !Array.isArray(row))
    && integer(snapshot.articleCount) === snapshot.articles.length
    && snapshot.articles.every((row) => typeof row.id === "string" && row.id.length > 0)
    && new Set(snapshot.articles.map((row) => row.id)).size === snapshot.articles.length;
  const retained = new Map(companies.map((company) => [company.company, [] as RecordValue[]]));
  if (articlesValid) for (const article of records(snapshot.articles)) {
    const company = articleCompany(article, companies);
    if (company) retained.get(company)?.push(article);
  }
  const report = record(input.publicSummary);
  const summary = record(report.summary);
  const reportRows = records(report.companies);
  const rowsByCompany = new Map(reportRows.map((row) => [row.company, row]));
  const identityValid = report.schemaVersion === 1 && report.kind === "prelisting-company-collection-summary"
    && summary.companyCount === 42 && reportRows.length === 42 && rowsByCompany.size === 42
    && companies.every((company) => {
      const row = rowsByCompany.get(company.company);
      return row?.trackSlug === company.trackSlug && row.trackName === company.trackName
        && row.companySlug === company.companySlug;
    });
  const reportAt = timestamp(report.snapshotGeneratedAt);
  const reportHash = typeof report.snapshotArticlesSha256 === "string" && /^[a-f0-9]{64}$/u.test(report.snapshotArticlesSha256)
    ? report.snapshotArticlesSha256 : null;
  let snapshotState: PrelistingCollectionView["snapshotState"] = "unavailable";
  if (articlesValid && Object.keys(report).length) {
    if (!identityValid || !reportAt || summary.snapshotArticleCount !== snapshot.articleCount) snapshotState = "invalid";
    else if (Date.parse(reportAt) !== Date.parse(generatedAt!) || reportHash && reportHash !== input.articlesSha256) snapshotState = "stale";
    else if (reportHash && reportHash === input.articlesSha256) snapshotState = "matched";
  }
  const batchAt = timestamp(report.batchObservedAt);
  const evidence = record(report.evidence);
  const evidenceKind = ["runtime-final-snapshot", "committed-snapshot"].includes(String(evidence.currentRunKind))
    ? evidence.currentRunKind as PrelistingCollectionView["evidenceKind"] : "unavailable";
  const runBound = snapshotState === "matched" && summary.currentRunLedgerBound === true && batchAt !== null
    && Date.parse(batchAt) <= Date.parse(generatedAt!) && evidence.currentRunKind !== "unavailable";
  const displayAt = timestamp(report.displayObservedAt);
  // Ledger evidence describes collection only. Independent display receipts carry their own deployment checks.
  const displayBound = snapshotState === "matched" && displayAt !== null && Date.parse(displayAt) >= Date.parse(generatedAt!);
  const completedAt = timestamp(record(snapshot.refreshAudit).completedAt);
  const snapshotEnd = completedAt && generatedAt && Date.parse(completedAt) > Date.parse(generatedAt) ? completedAt : generatedAt;
  const routes = officialRoutes(input.officialSources, companies);
  const rows: PrelistingCollectionRow[] = companies.map((company) => {
    const row = rowsByCompany.get(company.company) ?? {};
    const verification = record(row.verification);
    const articles = retained.get(company.company) ?? [];
    const snapshotCount = articles.length;
    const history = articles.map(historyItem).filter((item): item is CompanyHistoryItem => item !== null)
      .sort((a, b) => (b.date ?? "").localeCompare(a.date ?? "")).slice(0, 3);
    const rowSnapshotMatches = integer(row.snapshotRetainedCount) === snapshotCount;
    const current = runBound && rowSnapshotMatches && verification.currentRunBound === true ? record(row.currentRun) : {};
    const counters = Object.keys(current).length && batchAt && snapshotEnd ? sourceCounters(current, batchAt, snapshotEnd) : null;
    const stageCount = (field: StageName, fallback: string): CollectionCount => {
      if (counters?.articleSources.length) return counters.partial
        ? lowerBound(counters.totals[field], "本轮来源阶段计数不完整；该数为已确认下界")
        : exactCount(counters.totals[field], "按本轮已核验来源的扫描范围计数；多来源可能包含同一事件");
      return lowerBound(current[fallback], "仅有本轮候选记录的观察下界，无法确认来源覆盖完整");
    };
    const hasArticleEvidence = Boolean(counters?.articleSources.length)
      || ["observedDiscoveryCountLowerBound", "observedParsedAcceptedCountLowerBound", "crawlAcceptedCount"]
        .some((field) => (integer(current[field]) ?? 0) > 0);
    const retainedCount = integer(current.retainedCount);
    const newCount = integer(current.retainedNewIdentityCount);
    const validRetention = hasArticleEvidence && retainedCount !== null && retainedCount <= snapshotCount;
    const displayedCount = integer(row.displayedCount);
    const companyRoutes = routes?.get(company.company) ?? [];
    const connected = routes ? companyRoutes.length > 0 : null;
    const observations = [...(counters?.articleSources ?? []), ...(counters?.nonArticleSources ?? [])]
      .filter((source) => companyRoutes.some((route) => route.id === source.sourceId));
    const allObserved = companyRoutes.length > 0 && observations.length === companyRoutes.length;
    const routeComplete = allObserved && observations.every((source) => source.indexFetchSucceeded === true
      && source.discoveryComplete === true && ["ok", "empty"].includes(String(source.status)));
    const changelog = companyRoutes.length > 0 && companyRoutes.every((route) => route.changelog);
    const datedSections = observations.reduce((sum, source) => sum + (integer(source.datedSectionCount) ?? 0), 0);
    const officialStatus = connected === false ? "官网未接入" : connected === null ? "官网接入待核验"
      : changelog ? "官网更新日志已接入" : "官网动态已接入";
    const officialDetail = !connected ? "" : routeComplete
      ? changelog ? `本轮核验 ${datedSections} 个带日期条目，单独统计` : "本轮已执行"
      : observations.length ? "本轮部分完成，仍待核验" : "本轮证据待核验";
    return {
      ...company, href: prelistingCompanyHref(company), history,
      discovered: stageCount("discovered", "observedDiscoveryCountLowerBound"),
      fetched: stageCount("detailFetchSucceeded", "observedSuccessfulFetchCountLowerBound"),
      parsed: stageCount("detailParsedAccepted", "observedParsedAcceptedCountLowerBound"),
      qualityReasons: qualityReasonCounts(current, snapshotCount),
      retained: validRetention
        ? exactCount(retainedCount, "本轮采集候选与最终快照的精确交集") : unknownCount(),
      retainedNew: validRetention && newCount !== null && newCount <= retainedCount
        ? exactCount(newCount, "本轮保留中未出现在采集基线的文章标识数") : unknownCount("缺少可对账的本轮新增记录"),
      snapshotRetained: articlesValid ? exactCount(snapshotCount, "当前完整快照中按明确企业身份归属的全部文章，包含历史留存")
        : unknownCount("当前文章快照尚未通过结构校验"),
      displayed: displayBound && rowSnapshotMatches && verification.companyPageObserved === true && displayedCount !== null && displayedCount <= snapshotCount
        ? exactCount(displayedCount, "同一快照对应的生产页面已逐企业核验到的文章") : unknownCount("等待与当前快照一致的生产页面核验"),
      officialStatus, officialDetail, officialConnected: connected,
      status: connected === false ? "not-connected" : routeComplete ? "observed" : observations.length ? "partial" : "pending",
    };
  });
  return {
    rows, snapshotState, snapshotGeneratedAt: articlesValid ? generatedAt : null,
    batchObservedAt: runBound ? batchAt : null, displayObservedAt: displayBound ? displayAt : null,
    evidenceKind: runBound ? evidenceKind : "unavailable",
    officialConnectedCount: routes ? companies.filter((company) => routes.has(company.company)).length : null,
    retainedCompanyCount: articlesValid ? rows.filter((row) => (row.snapshotRetained.value ?? 0) > 0).length : null,
    verifiedCompanyPages: rows.filter((row) => row.displayed.kind === "exact").length,
  };
}

export function collectionCountLabel(count: CollectionCount): string {
  return count.value === null ? "待核验" : `${count.kind === "lower-bound" ? "≥ " : ""}${count.value.toLocaleString("zh-CN")}`;
}
