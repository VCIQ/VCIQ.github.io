import rawResearchReports from "@/public/data/research_reports.json";

export type ResearchReportAsset = {
  id: string;
  slug: string;
  title: string;
  publishedAt: string;
  institution: string;
  analysts: string[];
  reportType: "个股研报" | "行业研报" | "策略报告" | "宏观研究" | "公司资料" | "年度报告" | "招股书" | "投资者演示";
  companySlug?: string;
  companyName?: string;
  ticker?: string;
  market?: "A股" | "港股" | "美股";
  sector: string;
  rating?: string;
  ratingChange?: string;
  summary: string;
  sourceName: string;
  sourcePageUrl: string;
  originalPdfUrl: string;
  storageMode: "external";
  indexedAt: string;
  aliases?: string[];
  alternatePdfUrls?: string[];
  // Historical metadata; external files are not stored by the website.
  fileSizeBytes?: number;
  contentGitBlobSha1?: string;
};

type ResearchReportSnapshot = {
  schemaVersion: number;
  storageMode: "external-links";
  generatedAt: string;
  reports: ResearchReportAsset[];
  historicalReports?: ResearchReportAsset[];
  excludedReports?: {
    slug: string;
    title: string;
    reason: string;
  }[];
  sourceStatus?: {
    source: string;
    status: string;
    fetched: number;
    indexed: number;
    error?: string;
  }[];
};

const snapshot = rawResearchReports as ResearchReportSnapshot;

export const researchReportGeneratedAt = snapshot.generatedAt || "";
export const researchReports = [...(snapshot.reports ?? [])].sort((a, b) =>
  (b.publishedAt || b.indexedAt).localeCompare(a.publishedAt || a.indexedAt),
);
export const researchReportSourceStatus = snapshot.sourceStatus ?? [];
export const historicalResearchReports = snapshot.historicalReports ?? [];
const routableReports = [...researchReports, ...historicalResearchReports];
export const researchReportSlugs = Array.from(new Set(routableReports.flatMap(
  (report) => [report.slug, ...(report.aliases ?? [])],
).concat((snapshot.excludedReports ?? []).map((report) => report.slug))));
export const excludedResearchReportBySlug = new Map(
  (snapshot.excludedReports ?? []).map((report) => [report.slug, report]),
);
export const researchReportBySlug = new Map(
  routableReports.flatMap((report) => [report.slug, ...(report.aliases ?? [])]
    .map((slug) => [slug, report] as const)),
);

export function safeReportExternalUrl(value: unknown): string {
  if (typeof value !== "string") return "";
  try {
    const url = new URL(value.trim());
    return url.protocol === "https:" && !url.username && !url.password
      ? url.href
      : "";
  } catch {
    return "";
  }
}

export function getResearchReportLinks(report: Pick<ResearchReportAsset,
  "originalPdfUrl" | "sourcePageUrl" | "alternatePdfUrls"
>) {
  const original = safeReportExternalUrl(report.originalPdfUrl);
  const source = safeReportExternalUrl(report.sourcePageUrl) || original;
  const alternatives = Array.from(new Set((report.alternatePdfUrls ?? [])
    .map(safeReportExternalUrl)
    .filter((url) => url && url !== original && url !== source)));
  return { original, source, alternatives };
}

export function relatedResearchReports({
  companySlug,
  ticker,
  market,
  sector,
  limit = 8,
}: {
  companySlug?: string;
  ticker?: string;
  market?: ResearchReportAsset["market"];
  sector?: string;
  limit?: number;
}) {
  const normalizedTicker = ticker?.replace(/\D/gu, "").replace(/^0+/u, "");
  return researchReports
    .map((report) => {
      const reportTicker = report.ticker?.replace(/\D/gu, "").replace(/^0+/u, "");
      const companyMatch = Boolean(companySlug && report.companySlug === companySlug);
      // Digit-only tickers collide across exchanges (港股 02228 vs A股
      // 002228), so a known market on both sides must agree.
      const marketCompatible = !market || !report.market || report.market === market;
      const tickerMatch = Boolean(
        normalizedTicker && reportTicker === normalizedTicker && marketCompatible,
      );
      const sectorMatch = Boolean(sector && report.sector === sector);
      return {
        report,
        score: companyMatch || tickerMatch ? 3 : sectorMatch ? 1 : 0,
      };
    })
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score ||
      (b.report.publishedAt || b.report.indexedAt).localeCompare(a.report.publishedAt || a.report.indexedAt))
    .slice(0, limit)
    .map((item) => item.report);
}

export function formatReportFileSize(bytes?: number) {
  if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes <= 0) return "原文 PDF";
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
