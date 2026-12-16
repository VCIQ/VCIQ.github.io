const routes = [
  ["google-cn", "Google 新闻中文"],
  ["google-us", "Google 新闻英文"],
  ["bing", "Bing"],
  ["toutiao", "今日头条"],
] as const;
const fields = ["scanned", "accepted", "candidateCount", "publishedCount", "duplicateCount", "droppedCount", "withheldCount"] as const;
type Counts = Record<typeof fields[number], number>;
type Row = Record<string, unknown>;
function record(value: unknown): Row {
  return value && typeof value === "object" && !Array.isArray(value) ? value as Row : {};
}
function count(value: unknown) {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
}
function timestamp(value: unknown) {
  return typeof value === "string" && /(?:Z|[+-]\d{2}:\d{2})$/u.test(value)
    && Number.isFinite(Date.parse(value)) ? value : null;
}
function receipt(row: Row) {
  const at = timestamp(row.lastAttemptAt);
  if (!at || !["ok", "empty"].includes(String(row.status)) || row.candidateMetricEstimated
    || row.retainedPrevious || (row.failed !== undefined && row.failed !== 0)
    || fields.some(key => count(row[key]) === null)) return null;
  const metrics = Object.fromEntries(fields.map(key => [key, row[key]])) as Counts;
  const { candidateCount, publishedCount, duplicateCount, droppedCount, withheldCount } = metrics;
  if (publishedCount + duplicateCount + droppedCount + withheldCount !== candidateCount) return null;
  return { at, metrics };
}

// Project only whitelisted public counts. Never send raw source errors or article data to the client.
export function discoveryReceipt(input: unknown) {
  const snapshot = record(input);
  const statuses = Array.isArray(snapshot.sourceStatus) ? snapshot.sourceStatus.map(record) : [];
  const coverage = record(record(snapshot.trackCoverage)["innovation-capital"]);
  const rows = routes.map(([suffix, name]) => {
    const matches = statuses.filter(row => row.id === "user-track-innovation-capital-" + suffix);
    return { name, result: matches.length === 1 ? receipt(matches[0]) : null };
  });
  const at = rows[0].result?.at;
  const sameBatch = at && rows.every(row => row.result?.at === at);
  const total = sameBatch ? Object.fromEntries(fields.map(key =>
    [key, rows.reduce((sum, row) => sum + (row.result?.metrics[key] ?? 0), 0)])) as Counts : null;
  const estimates = coverage.sourceCountBasis === "publisher-domain-estimate";
  return {
    rows, total, attemptAt: sameBatch ? at : null, snapshotAt: timestamp(snapshot.generatedAt),
    matched: count(coverage.matchedArticles), urls: count(coverage.distinctSourceUrls),
    domains: estimates ? count(coverage.publisherDomainGroups) : null,
    unresolved: estimates ? count(coverage.publisherUnresolvedArticles) : null,
  };
}
