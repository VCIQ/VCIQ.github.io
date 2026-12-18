import { assessHomepagePublication } from "./homepage-publication-quality";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { WEBSITE_RESEARCH_SOURCE } from "./website-research-links";
import type { LiveIntelligenceEvent } from "./use-articles";

const DAY = 86_400_000;
const CONSERVATIVE_DAY_START = 36 * 3_600_000;
const BCG_ORIGIN = "https://www.bcg.com";
const SECOND_BATCH_APPROVAL = "owner-approved-second-batch-20261214";

export type ApprovedWebsiteResearchRecord = Readonly<{
  id: string;
  href: string;
  publisher: string;
  authors: readonly string[];
  publicationDate: string;
  track: string;
  question: string;
  importance: number;
  qualityScore: number;
  expiresAt: string;
  approval: "approved-link-only" | "held" | "revoked";
  approvalReference: string;
  sourceUse: "noncommercial-link-only" | "held";
  sourceUseCheckedAt: string;
  withdrawn: boolean;
}>;

// Owner-approved second-batch records that remain inside the original seven-day
// window. This projection does not reuse the expired signing session or grant
// any database role. BCG permits noncommercial direct links; the public event
// therefore contains only an independently written question, the real byline,
// date and original URL—never article text, abstracts, images or logos.
export const APPROVED_WEBSITE_RESEARCH = Object.freeze([
  Object.freeze({
    id: "website-research-ab8947a204a63129932b0539",
    href: "https://www.bcg.com/publications/2026/dram-memory-chip-shortage-response",
    publisher: "BCG",
    authors: Object.freeze([
      "Aakash Arora",
      "Jan-Hinnerk Mohr",
      "Iacob Koch-Weser",
      "Marie Jimenez",
      "Shichen Lian",
      "Sohini Kar",
    ]),
    publicationDate: "2026-12-14",
    track: "商业模式创新",
    question: "存储芯片持续短缺时，企业应优先锁定供应、重设计产品，还是减少产品组合？",
    importance: 84,
    qualityScore: 85,
    expiresAt: "2026-12-20T10:00:00.000Z",
    approval: "approved-link-only",
    approvalReference: SECOND_BATCH_APPROVAL,
    sourceUse: "noncommercial-link-only",
    sourceUseCheckedAt: "2026-12-17T14:49:35.000Z",
    withdrawn: false,
  }),
  Object.freeze({
    id: "website-research-e37f15fdf775926143801d63",
    href: "https://www.bcg.com/publications/2026/agentic-ai-retail-line-reviews",
    publisher: "BCG",
    authors: Object.freeze([
      "Jacqueline Martinez",
      "Vahid Rashidi",
      "Charlotte MacDonald",
      "Michael Richardson",
    ]),
    publicationDate: "2026-12-14",
    track: "新消费",
    question: "零售选品智能体可以自动执行哪些决策，哪些仍应由商品经理批准？",
    importance: 84,
    qualityScore: 84,
    expiresAt: "2026-12-20T10:00:00.000Z",
    approval: "approved-link-only",
    approvalReference: SECOND_BATCH_APPROVAL,
    sourceUse: "noncommercial-link-only",
    sourceUseCheckedAt: "2026-12-17T14:49:35.000Z",
    withdrawn: false,
  }),
] satisfies readonly ApprovedWebsiteResearchRecord[]);

export type ApprovedWebsiteResearchInput = Readonly<{
  existing: readonly LiveIntelligenceEvent[];
  enabledTracks: readonly string[];
  nowMs: number;
}>;

function material(href: string) {
  return homepageMaterialUrl(href)
    .replace(/^http:\/\//u, "https://")
    .replace(/^https:\/\/www\./u, "https://");
}

function exactDay(value: string) {
  const parsed = Date.parse(value + "T00:00:00.000Z");
  return /^\d{4}-\d{2}-\d{2}$/u.test(value) && Number.isFinite(parsed)
    && new Date(parsed).toISOString().slice(0, 10) === value;
}

function validRecord(record: ApprovedWebsiteResearchRecord, nowMs: number) {
  if (record.approval !== "approved-link-only" || record.withdrawn
    || record.sourceUse !== "noncommercial-link-only"
    || record.approvalReference !== SECOND_BATCH_APPROVAL
    || record.publisher !== "BCG" || !exactDay(record.publicationDate)
    || !record.question.endsWith("？") || !record.publisher
    || !record.authors.length || record.authors.some(author => !author.trim())
    || !/^website-research-[a-f0-9]{24}$/u.test(record.id)
    || !Number.isFinite(record.importance) || record.importance < 0 || record.importance > 100
    || !Number.isFinite(record.qualityScore) || record.qualityScore < 0 || record.qualityScore > 100) return false;
  let parsed: URL;
  try { parsed = new URL(record.href); } catch { return false; }
  if (parsed.protocol !== "https:" || parsed.origin !== BCG_ORIGIN
    || parsed.username || parsed.password || parsed.search || parsed.hash) return false;
  const day = Date.parse(record.publicationDate + "T00:00:00.000Z");
  const checked = Date.parse(record.sourceUseCheckedAt);
  const expires = Date.parse(record.expiresAt);
  const freshUntil = day - 14 * 3_600_000 + 7 * DAY;
  return Number.isFinite(nowMs) && Number.isFinite(checked) && Number.isFinite(expires)
    && new Date(checked).toISOString() === record.sourceUseCheckedAt
    && new Date(expires).toISOString() === record.expiresAt
    && checked <= nowMs && day + CONSERVATIVE_DAY_START <= nowMs
    && nowMs < expires && nowMs < freshUntil && expires <= freshUntil;
}

export function projectReviewedWebsiteResearch(
  records: readonly ApprovedWebsiteResearchRecord[],
  input: ApprovedWebsiteResearchInput,
): LiveIntelligenceEvent[] {
  if (!Number.isFinite(input.nowMs)) return [];
  const existingIds = new Set(input.existing.map(item => item.id));
  const existingUrls = new Set(input.existing.map(item => material(item.source.url)));
  const idCounts = new Map<string, number>();
  const urlCounts = new Map<string, number>();
  for (const record of records) {
    idCounts.set(record.id, (idCounts.get(record.id) ?? 0) + 1);
    const url = material(record.href);
    urlCounts.set(url, (urlCounts.get(url) ?? 0) + 1);
  }
  const output: LiveIntelligenceEvent[] = [];
  for (const record of records) {
    const url = material(record.href);
    if (!validRecord(record, input.nowMs)
      || !input.enabledTracks.includes(record.track)
      || existingIds.has(record.id) || existingUrls.has(url)
      || idCounts.get(record.id) !== 1 || urlCounts.get(url) !== 1) continue;
    const event: LiveIntelligenceEvent = {
      id: record.id,
      sourceId: WEBSITE_RESEARCH_SOURCE,
      title: record.question,
      summary: "",
      type: "商业进展",
      region: "全球",
      sector: record.track,
      company: "",
      authors: [...record.authors],
      publishedAt: record.publicationDate,
      publicationTimePrecision: "day",
      importance: record.importance,
      qualityScore: record.qualityScore,
      source: {
        name: record.publisher,
        url: record.href,
        level: "待交叉验证",
        platform: "官网研究原文链接",
      },
      curated: false,
      matchedTrackingTerms: [],
    };
    if (!assessHomepagePublication(event).admitted) continue;
    existingIds.add(record.id);
    existingUrls.add(url);
    output.push(event);
  }
  return output;
}

export function projectApprovedWebsiteResearch(input: ApprovedWebsiteResearchInput) {
  return projectReviewedWebsiteResearch(APPROVED_WEBSITE_RESEARCH, input);
}
