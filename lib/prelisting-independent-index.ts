import { createHash } from "node:crypto";
import type { IntelligenceEvent } from "./intelligence-data";
import type { PrelistingCompany } from "./prelisting-collection-summary";

type RecordValue = Record<string, unknown>;
const record = (value: unknown): RecordValue => value && typeof value === "object" && !Array.isArray(value) ? value as RecordValue : {};
const dayMs = 86400000;
const maxBytes = 8 * 1024 * 1024;
const day = (value: unknown): number => {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/u.test(value)) return NaN;
  const time = Date.parse(value);
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value ? time : NaN;
};

export type IndependentRow = { company: string; trackSlug: string; origin: "snapshot" | "capacity" | "history"; article: IntelligenceEvent };

/** A missing, stale or malformed index is never an authority for extra articles. */
export function readIndependentRows(snapshotBytes: Uint8Array, indexBytes: Uint8Array,
  companies: PrelistingCompany[], classify: (article: RecordValue, companies: PrelistingCompany[]) => string | null,
  materialUrl: (url: string) => string, today: string, governanceSha256: string): IndependentRow[] | null {
  try {
    if (indexBytes.byteLength > maxBytes || companies.length !== 42) return null;
    const decode = (bytes: Uint8Array) => JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    const snapshot = record(decode(snapshotBytes));
    const index = record(decode(indexBytes));
    const now = day(today), asOf = day(index.asOf);
    if (!Number.isFinite(now) || !Number.isFinite(asOf) || asOf > now || asOf < now - 45 * dayMs
      || index.schemaVersion !== 2 || index.windowDays !== 45 || index.companyCount !== 42
      || !/^[a-f0-9]{64}$/u.test(governanceSha256) || index.governanceSha256 !== governanceSha256
      || record(snapshot.qualityGate).passed !== true || !Array.isArray(snapshot.articles)
      || snapshot.articleCount !== snapshot.articles.length || typeof snapshot.generatedAt !== "string"
      || index.snapshotGeneratedAt !== snapshot.generatedAt
      || index.snapshotSha256 !== createHash("sha256").update(snapshotBytes).digest("hex")
      || !Array.isArray(index.rows) || index.rows.length > 4200 || index.articleCount !== index.rows.length) return null;
    const currentIds = new Map(snapshot.articles.map((raw: unknown) => [record(raw).id, record(raw)]));
    const currentUrls = new Set(snapshot.articles.map((raw: unknown) => materialUrl(String(record(record(raw).source).url ?? ""))));
    const currentClusters = new Set(snapshot.articles.map((raw: unknown) => record(raw).eventClusterId).filter(Boolean));
    const ids = new Set(), urls = new Set(), clusters = new Set();
    const rows: IndependentRow[] = [];
    for (const raw of index.rows) {
      const row = record(raw), article = record(row.article), source = record(article.source);
      const target = companies.find(item => item.company === row.company && item.trackSlug === row.trackSlug);
      const published = day(article.publishedAt);
      const url = typeof source.url === "string" ? materialUrl(source.url) : "";
      const cluster = article.eventClusterId;
      if (!target || classify(article, companies) !== target.company || !url
        || typeof row.origin !== "string" || !["snapshot", "capacity", "history"].includes(row.origin)
        || ![article.id, article.title, article.summary, article.company, article.type, article.region, article.sector, source.name, source.level].every(v => typeof v === "string" && v.trim())
        || typeof article.importance !== "number" || !Number.isFinite(article.importance) || article.importance < 0 || article.importance > 100
        || !Number.isFinite(published) || published < asOf - 45 * dayMs || published > asOf
        || ids.has(article.id) || urls.has(url) || (cluster && clusters.has(cluster))) return null;
      if (row.origin === "snapshot") {
        const current = currentIds.get(article.id);
        if (!current || JSON.stringify(current) !== JSON.stringify(article)) return null;
      } else if (currentIds.has(article.id) || currentUrls.has(url) || (cluster && currentClusters.has(cluster))) return null;
      ids.add(article.id); urls.add(url); if (cluster) clusters.add(cluster);
      // A static build can happen after the index's observation date. Never
      // display an extra article whose original publication has since expired.
      if (published >= now - 45 * dayMs) rows.push({ company: target.company, trackSlug: target.trackSlug,
        origin: row.origin as IndependentRow["origin"], article: article as unknown as IntelligenceEvent });
    }
    return rows;
  } catch { return null; }
}

/** The raw static file may be served only if every row remains eligible for display.
 * Unlike the page reader, a raw export cannot hide individual expired rows. */
export function rawIndependentIndexIsCurrent(...args: Parameters<typeof readIndependentRows>): boolean {
  try {
    const rows = readIndependentRows(...args);
    return rows !== null && rows.length === JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(args[1])).articleCount;
  } catch { return false; }
}
