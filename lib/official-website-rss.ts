/** Project already published, source-verified website RSS articles.
 * Keep their canonical article identity. Do not inject them into the
 * WeChat editorial/automatic feed or relax its original-link contract.
 */
import type { LiveIntelligenceEvent } from "./use-articles";

export const CENA_RSS_SOURCE_ID = "cena-official-rss";
const TRACKS = new Set(["AI / AGI", "机器人", "半导体"]);
const DAY_MS = 86_400_000;

type PublisherEvidence = {
  publisherRssPublishedAt?: unknown;
  publisherDateEvidence?: unknown;
};

export function websiteRssPublishedAt(item: LiveIntelligenceEvent): string | null {
  const source = item.source as LiveIntelligenceEvent["source"] & PublisherEvidence;
  if (item.sourceId !== CENA_RSS_SOURCE_ID || !source
    || source.name !== "电子信息产业网" || source.level !== "媒体报道"
    || source.platform !== "专业媒体" || !TRACKS.has(item.sector)
    || item.qualityStatus === "低可信"
    || source.publisherDateEvidence !== "rss-timezone-and-original-local-minute"
    || typeof source.publisherRssPublishedAt !== "string"
    || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/u.test(source.publisherRssPublishedAt)
    || !/^\d{4}-\d{2}-\d{2}$/u.test(item.publishedAt)) return null;
  if (!/^https:\/\/www\.cena\.com\.cn\/[A-Za-z0-9_-]+\/\d{8}\/\d+\.html$/u.test(source.url)) return null;
  const stamp = Date.parse(source.publisherRssPublishedAt);
  const day = Date.parse(item.publishedAt);
  if (!Number.isFinite(stamp) || !Number.isFinite(day)
    || new Date(day).toISOString().slice(0, 10) !== item.publishedAt
    || Math.abs(stamp - day) >= 2 * DAY_MS) return null;
  return source.publisherRssPublishedAt;
}

function titleKey(value: string): string {
  return value.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
}

function duplicateOf(item: LiveIntelligenceEvent, other: LiveIntelligenceEvent): boolean {
  if (item.id === other.id || item.source.url === other.source.url
    || (item.eventClusterId && item.eventClusterId === other.eventClusterId)) return true;
  const title = titleKey(item.title);
  const left = Date.parse(item.publishedAt), right = Date.parse(other.publishedAt);
  // Exact normalized titles, within a three-day window. Not a semantic
  // event classifier; distinct titles require server-side event evidence.
  return title.length >= 8 && title === titleKey(other.title)
    && Number.isFinite(left) && Number.isFinite(right) && Math.abs(left - right) <= 3 * DAY_MS;
}

export function projectOfficialWebsiteRss(
  archive: readonly LiveIntelligenceEvent[],
  wechat: readonly LiveIntelligenceEvent[],
  enabledTracks: readonly string[],
  nowMs: number,
): LiveIntelligenceEvent[] {
  if (!Number.isFinite(nowMs) || nowMs <= 0) return [];
  const enabled = new Set(enabledTracks);
  const eligible = archive.flatMap(item => {
    const stamp = websiteRssPublishedAt(item);
    if (!stamp || !enabled.has(item.sector)) return [];
    const age = nowMs - Date.parse(stamp);
    if (age < 0 || age > 7 * DAY_MS) return [];
    return [{item, stamp}];
  }).sort((a, b) => Date.parse(b.stamp) - Date.parse(a.stamp) || a.item.id.localeCompare(b.item.id));
  const selected: LiveIntelligenceEvent[] = [];
  for (const {item} of eligible) {
    if (wechat.some(other => duplicateOf(item, other))
      || selected.some(other => duplicateOf(item, other))) continue;
    selected.push(item);
  }
  return selected;
}
