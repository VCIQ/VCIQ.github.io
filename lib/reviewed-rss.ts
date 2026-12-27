import { mappedEventType, publicEventImportance } from "./ranked-intelligence";
import type { LiveIntelligenceEvent } from "./use-articles";

export const REVIEWED_RSS_SOURCE = "wechat-rss-editorial" as const;
export const REVIEWED_RSS_MAX_ITEMS = 500;
export const REVIEWED_RSS_MAX_BYTES = 2 * 1024 * 1024;
export const REVIEWED_RSS_BOOTSTRAP_LIMIT = 24;
const TRACKS = new Set(["AI / AGI", "机器人", "半导体", "AI网络通信", "风险投资", "金融科技",
  "量子计算", "生物科技", "新能源", "商业航天", "跨赛道精选", "商业"]);
const EVENTS = new Set(["", "Product", "Technology", "Research", "Funding", "M&A", "IPO",
  "Policy", "Personnel", "Partnership", "Production", "Order", "Market"]);
const ITEM_KEYS = ["id", "revision", "title", "summary", "href", "source", "publishedAt", "track", "eventType", "innovation"];

export type ReviewedRssItem = {
  id: string; revision: number; title: string; summary: string; href: string; source: string;
  publishedAt: string; track: string; eventType: string; innovation: boolean;
};
export type ReviewedRssTombstone = { id: string; revision: number; withdrawn: true };
export type ReviewedRssFeed = {
  schemaVersion: 1; source: typeof REVIEWED_RSS_SOURCE; generatedAt: string;
  contentHash: string; items: ReviewedRssItem[]; tombstones: ReviewedRssTombstone[];
};
export type ReviewedRssBootstrap = {
  items: ReviewedRssItem[]; totalCount: number; generatedAt: string; contentHash: string;
};
export type RssEvent = LiveIntelligenceEvent & { reviewedRss?: { innovation: boolean; businessCrossEvidence?: "corporate-capital" }; rssSelection?: "manual" | "automatic" };

function exactRecord(value: unknown, keys: string[]): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)
    || Object.keys(value).sort().join("|") !== [...keys].sort().join("|")) throw new Error("Invalid public RSS fields");
  return value as Record<string, unknown>;
}
function boundedText(value: unknown, limit: number, empty = false): string {
  if (typeof value !== "string" || (!empty && !value) || [...value].length > limit
    || value.trim().replace(/\s+/gu, " ") !== value || /[<>\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(value)
    || /(?:\/(?:Users|home|workspace|tmp|private)\/|file:\/\/|(?:cookie|token|password|authorization)\s*[:=])/iu.test(value)) {
    throw new Error("Invalid public RSS text");
  }
  return value;
}
function revision(value: unknown): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 1 || value > 2_147_483_647) throw new Error("Invalid RSS revision");
  return value;
}
function timestamp(value: unknown): string {
  const text = boundedText(value, 80);
  const time = Date.parse(text);
  if (!Number.isFinite(time) || new Date(time).toISOString() !== text) throw new Error("Invalid RSS timestamp");
  return text;
}
function articleId(value: unknown): string {
  if (typeof value !== "string" || !/^rss-[a-f0-9]{24}$/u.test(value)) throw new Error("Invalid RSS article ID");
  return value;
}
function canonicalWechatUrl(value: string): boolean {
  if (!value.startsWith("https://mp.weixin.qq.com/") || /[\s\\#]/u.test(value)) return false;
  try {
    const url = new URL(value);
    if (url.username || url.password || url.port || url.hostname !== "mp.weixin.qq.com" || url.href !== value) return false;
    if (/^\/s\/[A-Za-z0-9_-]+$/u.test(url.pathname)) return !value.includes("?");
    const entries = [...url.searchParams.entries()];
    const names = entries.map(([name]) => name).join("|");
    // Retain legacy three-field URLs for existing published feeds. New signed
    // four-field links preserve the article-specific `sn` from the RSS source.
    if (url.pathname !== "/s" || !["__biz|mid|idx", "__biz|mid|idx|sn"].includes(names)
      || entries.some(([, text]) => !text || /[\s\\\u0000-\u001f\u007f-\u009f]/u.test(text))
      || !/^[0-9]+$/u.test(entries[1][1]) || !/^[0-9]+$/u.test(entries[2][1])
      || (entries.length === 4 && !/^[a-f0-9]{32}$/u.test(entries[3][1]))) return false;
    return value === `https://mp.weixin.qq.com/s?${new URLSearchParams(entries).toString()}`;
  } catch { return false; }
}
function parseItem(value: unknown, allowedTracks: ReadonlySet<string> = TRACKS): ReviewedRssItem {
  const row = exactRecord(value, ITEM_KEYS);
  const href = boundedText(row.href, 1600);
  if (!canonicalWechatUrl(href)) {
    throw new Error("Invalid public RSS article URL");
  }
  const track = boundedText(row.track, 80);
  const eventType = boundedText(row.eventType, 40, true);
  if (!allowedTracks.has(track) || !EVENTS.has(eventType) || typeof row.innovation !== "boolean" || (track === "商业" && row.innovation)) throw new Error("Invalid RSS editorial selection");
  return { id: articleId(row.id), revision: revision(row.revision), title: boundedText(row.title, 240),
    summary: boundedText(row.summary, 700, true), href, source: boundedText(row.source, 160),
    publishedAt: timestamp(row.publishedAt), track, eventType, innovation: row.innovation };
}

export function parseReviewedRssFeed(value: unknown, allowedTracks: ReadonlySet<string> = TRACKS): ReviewedRssFeed {
  const root = exactRecord(value, ["schemaVersion", "source", "generatedAt", "contentHash", "items", "tombstones"]);
  if (root.schemaVersion !== 1 || root.source !== REVIEWED_RSS_SOURCE || !Array.isArray(root.items)
    || root.items.length > REVIEWED_RSS_MAX_ITEMS || !Array.isArray(root.tombstones) || root.tombstones.length > 5000
    || typeof root.contentHash !== "string" || !/^[a-f0-9]{64}$/u.test(root.contentHash)) throw new Error("Invalid RSS feed contract");
  const items = root.items.map((row) => parseItem(row, allowedTracks));
  const tombstones = root.tombstones.map((value) => {
    const row = exactRecord(value, ["id", "revision", "withdrawn"]);
    if (row.withdrawn !== true) throw new Error("Invalid RSS withdrawal");
    return { id: articleId(row.id), revision: revision(row.revision), withdrawn: true as const };
  });
  const ids = [...items, ...tombstones].map((row) => row.id);
  if (new Set(ids).size !== ids.length || new Set(items.map((row) => materialUrl(row.href))).size !== items.length) throw new Error("Duplicate RSS identity");
  const generatedAt = root.generatedAt === "" && !items.length && !tombstones.length ? "" : timestamp(root.generatedAt);
  return { schemaVersion: 1, source: REVIEWED_RSS_SOURCE, generatedAt, contentHash: root.contentHash, items, tombstones };
}

function stableJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
  if (value && typeof value === "object") {
    const row = value as Record<string, unknown>;
    return `{${Object.keys(row).sort().map((key) => `${JSON.stringify(key)}:${stableJson(row[key])}`).join(",")}}`;
  }
  const encoded = JSON.stringify(value);
  if (typeof encoded !== "string") throw new Error("Invalid RSS JSON value");
  return encoded;
}
async function sha256(value: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return [...new Uint8Array(digest)].map((part) => part.toString(16).padStart(2, "0")).join("");
}
export async function verifyReviewedRssFeed(value: unknown, allowedTracks: ReadonlySet<string> = TRACKS): Promise<ReviewedRssFeed> {
  const feed = parseReviewedRssFeed(value, allowedTracks);
  const hash = await sha256(stableJson({ items: feed.items, tombstones: feed.tombstones }));
  if (hash !== feed.contentHash) throw new Error("RSS feed content does not match its hash");
  const identities = await Promise.all(feed.items.map(async (row) => `rss-${(await sha256(rssArticleIdentityHref(row.href))).slice(0, 24)}`));
  if (identities.some((id, index) => id !== feed.items[index].id)) throw new Error("RSS article ID does not match its URL");
  return feed;
}

export async function readRssResponseJson(response: Response): Promise<unknown> {
  if (!response.ok || !response.body || Number(response.headers.get("content-length") ?? 0) > REVIEWED_RSS_MAX_BYTES) {
    throw new Error("RSS read failed or exceeds its byte limit");
  }
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > REVIEWED_RSS_MAX_BYTES) {
        await reader.cancel();
        throw new Error("RSS feed exceeds its byte limit");
      }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
  const raw = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  return JSON.parse(raw);
}
export async function readReviewedRssResponse(response: Response): Promise<ReviewedRssFeed> {
  return verifyReviewedRssFeed(await readRssResponseJson(response));
}

export function reviewedRssBootstrap(feed: ReviewedRssFeed, limit = REVIEWED_RSS_BOOTSTRAP_LIMIT): ReviewedRssBootstrap {
  return { items: feed.items.slice(0, limit), totalCount: feed.items.length, generatedAt: feed.generatedAt, contentHash: feed.contentHash };
}
export function reviewedRssItemToArticle(item: ReviewedRssItem): RssEvent {
  const type = mappedEventType(item.eventType ? [item.eventType] : []);
  return { id: item.id, sourceId: REVIEWED_RSS_SOURCE, title: item.title, summary: item.summary,
    type, region: "全球", sector: item.track, company: "", publishedAt: item.publishedAt,
    importance: publicEventImportance(type), source: { name: item.source, url: item.href, level: "待交叉验证", platform: "微信 RSS" },
    curated: true, mentionedCompanies: [], mentionedPeople: [], matchedTrackingTerms: [item.track],
    reviewedRss: { innovation: item.innovation } };
}
/** Hash identity without `sn` so old saved RSS IDs survive signed-link upgrades.
 * Only the validated long-form WeChat URL ends in the permitted signature.
 * Keep the actual, signed article href unchanged for navigation.
 */
export function rssArticleIdentityHref(value: string): string {
  if (value.startsWith("https://mp.weixin.qq.com/s?") && /&sn=[a-f0-9]{32}$/u.test(value)) {
    return value.slice(0, value.lastIndexOf("&sn="));
  }
  return value;
}

export function materialUrl(value: string): string {
  try {
    const url = new URL(value);
    url.hash = "";
    for (const key of [...url.searchParams.keys()]) if (/^utm_/iu.test(key)) url.searchParams.delete(key);
    // Only the comparison key drops `sn`; retain the full signed URL in
    // the article's href so clicking still uses the original publisher link.
    if (url.hostname === "mp.weixin.qq.com" && url.pathname === "/s"
      && ["__biz", "mid", "idx", "sn"].every((key) => url.searchParams.has(key))) {
      url.searchParams.delete("sn");
    }
    url.searchParams.sort();
    return url.toString();
  } catch { return value; }
}
export function mergeReviewedRssArticles(base: LiveIntelligenceEvent[], items: ReviewedRssItem[]): RssEvent[] {
  // Remove prior display annotations and prior RSS-only rows before applying the
  // current feed, so a withdrawal also takes effect after hydration/refresh.
  const articles: RssEvent[] = base.filter((row) => row.sourceId !== REVIEWED_RSS_SOURCE).map((row) => {
    const clean = { ...row } as RssEvent;
    delete clean.reviewedRss;
    return clean;
  });
  const positions = new Map(articles.map((row, index) => [materialUrl(row.source.url), index]));
  for (const item of items) {
    const key = materialUrl(item.href);
    const index = positions.get(key);
    if (index !== undefined) articles[index] = { ...articles[index], reviewedRss: { innovation: item.innovation } };
    else {
      positions.set(key, articles.length);
      articles.push(reviewedRssItemToArticle(item));
    }
  }
  return articles;
}
export function isReviewedRssArticle(value: LiveIntelligenceEvent): boolean {
  return Boolean((value as RssEvent).reviewedRss);
}
export function innovationReviewedRssArticles(base: LiveIntelligenceEvent[], items: ReviewedRssItem[]): RssEvent[] {
  const selected = new Map(items.filter((item) => item.innovation).map((item) => [materialUrl(item.href), item]));
  const seen = new Set<string>();
  const result: RssEvent[] = [];
  for (const article of base) {
    const key = materialUrl(article.source.url);
    if (seen.has(key)) continue;
    seen.add(key);
    const reviewed = selected.get(key);
    result.push(reviewed ? reviewedRssItemToArticle(reviewed) : article);
  }
  for (const [key, item] of selected) if (!seen.has(key)) result.push(reviewedRssItemToArticle(item));
  return result;
}
export function isInnovationReviewedRssArticle(value: LiveIntelligenceEvent): boolean {
  return (value as RssEvent).reviewedRss?.innovation === true;
}
