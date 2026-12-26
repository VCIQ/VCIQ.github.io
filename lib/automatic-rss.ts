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
  return combineReviewedAndAutomaticItems(manual, automatic.items);
}

function combineReviewedAndAutomaticItems(manual: ReviewedRssFeed, automatic: readonly ReviewedRssItem[]): RssChannelItem[] {
  const manualIds = new Set([...manual.items, ...manual.tombstones].map((row) => row.id));
  const manualUrls = new Set(manual.items.map((row) => materialUrl(row.href)));
  return [
    ...manual.items.map((row) => ({ ...row, selection: "manual" as const })),
    ...automatic.filter((row) => !manualIds.has(row.id) && !manualUrls.has(materialUrl(row.href)))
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
// First, narrow display-only pilot backed by the private #467 shadow result.
// Derive from the original verified automatic item, never from a merged base
// article, a private subscription registry, an unselected web article, or a
// summary. This does not modify the feed, the primary sector or the score.
const BUSINESS_RSS_TRACKS = new Set(["商业", "商业模式创新", "新消费"]);
const COMMERCIAL_PILOT_SOURCE = "华尔街见闻";
const CAPITAL_SUBJECT = /资本开支|资本支出|资本投入/u;
const CAPITAL_OUTCOME = /经营现金流|债务危机|融资成本|资本回报率|现金流压力|投资回报率|资本效率/u;
const COMMERCIAL_NOISE = /报名|招募学员|训练营|招生|直播预告|扫码|限时优惠|广告专稿|商业推广|品牌合作|赞助内容|网传|传闻|内幕消息|稳赚|保证收益|荐股|荐基|股票推荐|盘前必读|盘后复盘|涨停板|主力资金|财经日日评|(?:A股|港股|美股|沪深|大盘)(?:收评|午评|早评)/iu;

function rssEditorialMetadata(item: RssChannelItem): NonNullable<RssEvent["reviewedRss"]> {
  const title = item.title.normalize("NFKC").trim();
  const subject = title.match(CAPITAL_SUBJECT)?.[0], outcome = title.match(CAPITAL_OUTCOME)?.[0];
  const cross = item.selection === "automatic" && item.innovation && !BUSINESS_RSS_TRACKS.has(item.track)
    && item.source === COMMERCIAL_PILOT_SOURCE && Array.from(title).length >= 10
    && !COMMERCIAL_NOISE.test(title) && subject && outcome && !subject.includes(outcome) && !outcome.includes(subject);
  return cross ? { innovation: item.innovation, businessCrossEvidence: "corporate-capital" } : { innovation: item.innovation };
}
export function rssChannelItemToArticle(item: RssChannelItem): RssEvent {
  const article = reviewedRssItemToArticle(item);
  return { ...article, sourceId: item.selection === "automatic" ? AUTOMATIC_RSS_SOURCE : REVIEWED_RSS_SOURCE,
    curated: item.selection === "manual", rssSelection: item.selection, reviewedRss: rssEditorialMetadata(item),
    matchedTrackingTerms: item.selection === "manual" ? article.matchedTrackingTerms : [] };
}
// Membership inherits verified editorial selection and manual withdrawal. The
// cross-channel flag is a display route, not a second article or a new track.
export function isBusinessRssCrossArticle(item: LiveIntelligenceEvent): boolean {
  const rss = item as RssEvent;
  return rss.rssSelection === "automatic" && rss.reviewedRss?.innovation === true
    && rss.reviewedRss.businessCrossEvidence === "corporate-capital";
}
export function isBusinessRssArticle(item: LiveIntelligenceEvent): boolean {
  return Boolean((item as RssEvent).reviewedRss)
    && (BUSINESS_RSS_TRACKS.has(item.sector) || isBusinessRssCrossArticle(item));
}

// The reviewed feed is the durable publication authority. Use its full active
// set, including revisions and withdrawals, even while the rolling feed is
// unavailable. Before refresh, bootstrap rows already share a coherent snapshot.
export function businessRssItems(
  reviewed: ReviewedRssFeed | null,
  recent: readonly RssChannelItem[],
): RssChannelItem[] {
  const items = reviewed
    ? combineReviewedAndAutomaticItems(reviewed, recent.filter(row => row.selection === "automatic"))
    : recent;
  return items.filter(row => isBusinessRssArticle(rssChannelItemToArticle(row)));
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
    if (index !== undefined) result[index] = { ...result[index], reviewedRss: rssEditorialMetadata(item), rssSelection: item.selection };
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
