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
import { ventureDirectory } from "./venture-directory";
import { extractVentureInvestments } from "./venture-extraction";

// Static export only. Rebuild from the public snapshots on each Pages build,
// without a client-side ledger download, credentials or a separate scheduler.
export function venturePublicFeed() {
  const data = ventureDirectory();
  const snapshot = applyArticleMetadataReviews(mergeRankedIntelligenceIntoArticlePayload(
    articles as unknown as ArticlePayload, ranked));
  const tracks = tracking.tracks.filter(t => t.enabled).map(t => t.name);
  const rss = combinedRssItems(parseReviewedRssFeed(reviewed), parseAutomaticRssFeed(automatic, tracks));
  const current = mergeRssChannelArticles(snapshot.articles, rss);
  const ids = new Set(current.map(item => item.id));
  const history = Object.keys(ledger.events).flatMap(id => {
    if (ids.has(id)) return [];
    const item = parseResearchLedgerEvent(ledger, id);
    return item ? [applyArticleMetadataReview(item)] : [];
  });
  data.automatic = extractVentureInvestments([...current, ...history], data);
  return data;
}
