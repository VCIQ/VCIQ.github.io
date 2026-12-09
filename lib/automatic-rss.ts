import {
  materialUrl, parseReviewedRssFeed, readRssResponseJson, reviewedRssItemToArticle,
  verifyReviewedRssFeed, REVIEWED_RSS_BOOTSTRAP_LIMIT, REVIEWED_RSS_SOURCE,
  type ReviewedRssFeed, type ReviewedRssItem, type RssEvent,
} from "./reviewed-rss";
import type { LiveIntelligenceEvent } from "./use-articles";

export const AUTOMATIC_RSS_SOURCE = "wechat-rss-automatic" as const;
export type AutomaticRssFeed = Omit<ReviewedRssFeed, "source"> & { source: typeof AUTOMATIC_RSS_SOURCE };
export type RssChannelItem = ReviewedRssItem & { selection: "manual" | "automatic" };
export type RssChannelBootstrap = {
  items: RssChannelItem[]; totalCount: number; manualCount: number; automaticCount: number;
  generatedAt: string; manualHash: string; automaticHash: string;
};

function automaticInput(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Invalid automatic RSS feed");
  const row = value as Record<string, unknown>;
  if (row.source !== AUTOMATIC_RSS_SOURCE || !Array.isArray(row.tombstones) || row.tombstones.length !== 0) {
    throw new Error("Invalid automatic RSS provenance or withdrawal history");
  }
  return { ...row, source: REVIEWED_RSS_SOURCE };
}

export function parseAutomaticRssFeed(value: unknown, tracks: readonly string[]): AutomaticRssFeed {
  const input = automaticInput(value);
  const feed = parseReviewedRssFeed(input, historicalTrackNames(input, tracks));
  return { ...feed, source: AUTOMATIC_RSS_SOURCE };
}
export async function verifyAutomaticRssFeed(value: unknown, tracks: readonly string[]): Promise<AutomaticRssFeed> {
  const input = automaticInput(value);
  const feed = await verifyReviewedRssFeed(input, historicalTrackNames(input, tracks));
  return { ...feed, source: AUTOMATIC_RSS_SOURCE };
}
function historicalTrackNames(input: Record<string, unknown>, tracks: readonly string[]): ReadonlySet<string> {
  // Readers validate historical public names even after a track is disabled.
  // The writer separately gates new inputs against the current enabled list.
  const historical = Array.isArray(input.items) ? input.items.flatMap((item) =>
    item && typeof item === "object" && typeof item.track === "string" ? [item.track] : []) : [];
  return new Set([...tracks, ...historical]);
}
export async function readAutomaticRssResponse(response: Response, tracks: readonly string[]): Promise<AutomaticRssFeed> {
  return verifyAutomaticRssFeed(await readRssResponseJson(response), tracks);
}

export function combinedRssItems(manual: ReviewedRssFeed, automatic: AutomaticRssFeed): RssChannelItem[] {
  const manualIds = new Set([...manual.items, ...manual.tombstones].map((row) => row.id));
  const manualUrls = new Set(manual.items.map((row) => materialUrl(row.href)));
  return [
    ...manual.items.map((row) => ({ ...row, selection: "manual" as const })),
    ...automatic.items.filter((row) => !manualIds.has(row.id) && !manualUrls.has(materialUrl(row.href)))
      .map((row) => ({ ...row, selection: "automatic" as const })),
  ].sort((a, b) => b.publishedAt.localeCompare(a.publishedAt) || a.id.localeCompare(b.id));
}
export function rssChannelBootstrap(manual: ReviewedRssFeed, automatic: AutomaticRssFeed, limit = REVIEWED_RSS_BOOTSTRAP_LIMIT): RssChannelBootstrap {
  const items = combinedRssItems(manual, automatic);
  return {
    items: items.slice(0, limit), totalCount: items.length,
    manualCount: items.filter((row) => row.selection === "manual").length,
    automaticCount: items.filter((row) => row.selection === "automatic").length,
    generatedAt: [manual.generatedAt, automatic.generatedAt].sort().at(-1) || "",
    manualHash: manual.contentHash, automaticHash: automatic.contentHash,
  };
}
export function rssChannelItemToArticle(item: RssChannelItem): RssEvent {
  const article = reviewedRssItemToArticle(item);
  return { ...article, sourceId: item.selection === "automatic" ? AUTOMATIC_RSS_SOURCE : REVIEWED_RSS_SOURCE,
    curated: item.selection === "manual", rssSelection: item.selection,
    matchedTrackingTerms: item.selection === "manual" ? article.matchedTrackingTerms : [] };
}
// Channel membership comes from validated RSS editorial metadata, not publisher names or arbitrary keyword matches.
const BUSINESS_RSS_TRACKS = new Set(["商业", "商业模式创新", "新消费"]);
export function isBusinessRssArticle(item: LiveIntelligenceEvent): boolean {
  return Boolean((item as RssEvent).reviewedRss) && BUSINESS_RSS_TRACKS.has(item.sector);
}
export function rssSelectionLabel(item: LiveIntelligenceEvent): string {
  return (item as RssEvent).rssSelection === "automatic" ? "自动筛选" : "人工确认";
}
export function mergeRssChannelArticles(base: LiveIntelligenceEvent[], items: RssChannelItem[]): RssEvent[] {
  const result: RssEvent[] = base.filter((row) => row.sourceId !== REVIEWED_RSS_SOURCE && row.sourceId !== AUTOMATIC_RSS_SOURCE)
    .map((row) => { const clean = { ...row } as RssEvent; delete clean.reviewedRss; delete clean.rssSelection; return clean; });
  const positions = new Map(result.map((row, index) => [materialUrl(row.source.url), index]));
  for (const item of items) {
    const key = materialUrl(item.href);
    const index = positions.get(key);
    if (index !== undefined) result[index] = { ...result[index], reviewedRss: { innovation: item.innovation }, rssSelection: item.selection };
    else { positions.set(key, result.length); result.push(rssChannelItemToArticle(item)); }
  }
  return result;
}
export function innovationRssChannelArticles(base: LiveIntelligenceEvent[], items: RssChannelItem[]): RssEvent[] {
  const selected = new Map(items.filter((item) => item.innovation).map((item) => [materialUrl(item.href), item]));
  const seen = new Set<string>();
  const result = base.map((article) => {
    const key = materialUrl(article.source.url); seen.add(key);
    return selected.has(key) ? rssChannelItemToArticle(selected.get(key)!) : article;
  });
  for (const [key, item] of selected) if (!seen.has(key)) result.push(rssChannelItemToArticle(item));
  return result;
}
