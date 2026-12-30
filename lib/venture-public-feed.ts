import ledger from "@/public/data/research_event_ledger.json";
import articles from "@/public/data/articles.json";
import ranked from "@/public/data/ranked-intelligence.json";
import reviewed from "@/public/data/reviewed-rss.json";
import automatic from "@/public/data/automatic-rss.json";
import tracking from "@/config/user_tracking.json";
import { applyArticleMetadataReview, applyArticleMetadataReviews } from "./article-metadata-reviews";
import { combinedRssItems, mergeRssChannelArticles, parseAutomaticRssFeed } from "./automatic-rss";
import { mergeRankedIntelligenceIntoArticlePayload } from "./ranked-intelligence";
import { parseResearchLedgerEvent } from "./research-event-ledger";
import { parseReviewedRssFeed } from "./reviewed-rss";
import type { ArticlePayload } from "./use-articles";
import { retainedFunds } from "./venture-fundraising";
import { ventureDirectory } from "./venture-directory";
import saved from "@/config/venture_archive.json";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { mergeSources, retainedInvestments, sourceEvents, withdrawals, type VentureArchive } from "./venture-retention";
import type { LiveIntelligenceEvent } from "./use-articles";

export const ventureArchive = saved as unknown as VentureArchive;
export const tracks = tracking.tracks.filter(t => t.enabled).map(t => t.name);
const manual = parseReviewedRssFeed(reviewed);
const rejected = Object.values(ledger.events).filter(row => row.status !== "active");
const blockedIds = new Set([...manual.tombstones.map(r => r.id), ...rejected.map(r => r.eventId)]);
const blockedUrls = new Set(rejected.map(r => homepageMaterialUrl(r.event?.source?.url ?? "")));
export const removed = withdrawals(blockedIds, blockedUrls);

// No network or writes in the Pages build. A daily archive and live feeds are
// merged on the server so the browser receives only the small public projection.
export function venturePublicFeed(archive = ventureArchive, replay: LiveIntelligenceEvent[] = []) {
  const data = ventureDirectory();
  const snapshot = applyArticleMetadataReviews(mergeRankedIntelligenceIntoArticlePayload(
    articles as unknown as ArticlePayload, ranked));
  const rss = combinedRssItems(manual, parseAutomaticRssFeed(automatic, tracks));
  const current = mergeRssChannelArticles(snapshot.articles, rss);
  const ids = new Set(current.map(item => item.id));
  const history = Object.keys(ledger.events).flatMap(id => {
    if (ids.has(id)) return [];
    const item = parseResearchLedgerEvent(ledger, id);
    return item ? [applyArticleMetadataReview(item)] : [];
  });
  data.sourceArchive = mergeSources([], archive.items, archive.checked, removed);
  // Company announcements are kept separate from investment and fund extraction.
  data.peerItems = mergeSources([], archive.peerItems ?? [], archive.checked, removed);
  data.peerScans = archive.peerScans ?? [];
  data.lastScan = archive.checked;
  data.scanTotal = archive.sources.length;
  data.scanOK = archive.sources.filter(s => s.ok).length;
  const articlesByUrl = new Map<string, LiveIntelligenceEvent>();
  for (const row of [...current, ...history, ...replay, ...sourceEvents(data.sourceArchive)]) {
    const key = homepageMaterialUrl(row.source.url);
    if (key && !articlesByUrl.has(key)) articlesByUrl.set(key, row);
  }
  data.automatic = retainedInvestments(data, archive.investments, [...articlesByUrl.values()], removed);
  data.fundLeads = retainedFunds(data, archive.funds ?? [], [...articlesByUrl.values()], removed);
  return data;
}
