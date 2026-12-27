import { DailyBriefQuickActions } from "@/components/daily-brief-actions";
import {
  HomepageNewsFeed,
  type HomepageFeedBootstrap,
} from "@/components/homepage-news-feed";
import { HomepageTopicBriefs } from "@/components/homepage-topic-briefs";
import { HomepageTrackingActions } from "@/components/homepage-tracking-actions";
import unifiedStyles from "@/components/homepage-unified-inbox.module.css";
import { applyArticleMetadataReviews } from "@/lib/article-metadata-reviews";
import { admitHomepageEvents } from "@/lib/homepage-publication-quality";
import { companies } from "@/lib/catalog-data";
import { getChannelUpdateDirectory } from "@/lib/channel-updates";
import { companyEntities } from "@/lib/company-entity-registry";
import { coreResearchObjectStats } from "@/lib/core-research-objects";
import { buildInvestorHomepagePublication } from "@/lib/homepage-investor-publication";
import { projectHomepageCompanyDisclosureEvents } from "@/lib/homepage-company-disclosure-events";
import {
  uniqueHomepageEntityKeys,
  uniqueHomepageEntitySlugs,
  type HomepageEntityChannelIndex,
} from "@/lib/homepage-entity-channels";
import {
  buildHomepageInnovationCapitalIndex,
  matchesHomepageInnovationCapitalChannel,
  type InnovationCapitalFeedProjection,
} from "@/lib/homepage-innovation-capital-channel";
import {
  mergeHomepagePersonChannelEvents,
  projectHomepagePersonDirectoryEvents,
} from "@/lib/homepage-person-channel-events";
import { aggregatePeopleUpdateDirectory } from "@/lib/people-event-updates";
import { researchPeople } from "@/lib/people-data";
import {
  mergeRankedIntelligenceIntoArticlePayload,
  RANKED_INTELLIGENCE_FALLBACK_SECTOR,
} from "@/lib/ranked-intelligence";
import { formatTaipeiDate } from "@/lib/snapshot-freshness";
import {
  globalInnovationInvestors,
  investorEvidenceRecords,
} from "@/lib/innovation-investor-research";
import { excludeDisplayedHomepageEvents, homepageMaterialUrl } from "@/lib/homepage-event-identity";
import { projectBusinessArchiveWithRetention } from "@/lib/business-archive-projection";
import { mergePriorityCandidates } from "@/lib/priority-intelligence";
import { isReviewedRssArticle, parseReviewedRssFeed } from "@/lib/reviewed-rss";
import { combinedRssItems, mergeRssChannelArticles, parseAutomaticRssFeed, rssChannelBootstrap, rssChannelItemToArticle } from "@/lib/automatic-rss";
import { projectOfficialWebsiteRss } from "@/lib/official-website-rss";
import companyRegistry from "@/config/company_registry.json";
import { configuredPrelistingCompanies } from "@/lib/prelisting-collection-summary";
import { loadPrelistingCollectionSummary } from "@/lib/prelisting-collection-summary-loader";
import { projectPrelistingCoverage } from "@/lib/prelisting-coverage-projection";
import { recentInnovationNodes } from "@/lib/innovation-recent-nodes";
import rawUserTracking from "@/config/user_tracking.json";
import { trackedSectors } from "@/lib/tracked-sectors";
import type { ArticlePayload, LiveIntelligenceEvent } from "@/lib/use-articles";
import rawArticles from "@/public/data/articles.json";
import rawInnovationCapitalFeed from "@/public/data/innovation-capital-feed.json";
import rawRankedIntelligence from "@/public/data/ranked-intelligence.json";
import rawReviewedRss from "@/public/data/reviewed-rss.json";
import rawAutomaticRss from "@/public/data/automatic-rss.json";

const INITIAL_KEY_EVENTS_LIMIT = 36;
const reviewedRssFeed = parseReviewedRssFeed(rawReviewedRss);
const rssTracks = rawUserTracking.tracks.filter((track) => track.enabled).map((track) => track.name);
const automaticRssFeed = parseAutomaticRssFeed(rawAutomaticRss, rssTracks);
const rssChannelItems = combinedRssItems(reviewedRssFeed, automaticRssFeed);
const snapshot = applyArticleMetadataReviews(
  mergeRankedIntelligenceIntoArticlePayload(
    rawArticles as unknown as ArticlePayload,
    rawRankedIntelligence,
  ),
);
const trackedSectorAliases = [
  ...new Set([
    ...trackedSectors.flatMap((sector) => sector.aliases),
    RANKED_INTELLIGENCE_FALLBACK_SECTOR,
  ]),
];
const trackedSectorNames = new Set(trackedSectorAliases);
const reviewedInvestorPublication = buildInvestorHomepagePublication(
  investorEvidenceRecords,
  globalInnovationInvestors,
  Date.now(),
);
const investorEvents = reviewedInvestorPublication.events;
// Compose into the existing homepage channel, without creating a second news writer.
const investorFeedProjection = rawInnovationCapitalFeed as unknown as InnovationCapitalFeedProjection;
const innovationCapitalFeed: InnovationCapitalFeedProjection = {
  ...investorFeedProjection,
  items: [...investorFeedProjection.items, ...reviewedInvestorPublication.innovationItems],
  eventCount: investorFeedProjection.items.length + reviewedInvestorPublication.innovationItems.length,
};
const innovationCapitalIndex = buildHomepageInnovationCapitalIndex(innovationCapitalFeed);
// Preserve the raw evidence archive. Only the public display projection is
// admitted and narrowly reclassified before ranking and first-paint rendering.
const activeArticles = mergePriorityCandidates(
  admitHomepageEvents(mergeRssChannelArticles(snapshot.articles, rssChannelItems)).filter(
    (item) =>
      item.curated
      || isReviewedRssArticle(item)
      || trackedSectorNames.has(item.sector)
      || matchesHomepageInnovationCapitalChannel(item, innovationCapitalIndex),
  ),
  investorEvents,
);

const formalCompanySlugs = new Set(companies.map((company) => company.slug));
const homepageEntityChannelIndex: HomepageEntityChannelIndex = {
  people: {
    slugs: uniqueHomepageEntitySlugs(researchPeople.map((person) => person.slug)),
    keys: uniqueHomepageEntityKeys(
      researchPeople.flatMap((person) => [
        person.name,
        person.englishName,
        ...person.aliases,
      ]),
    ),
  },
  companies: {
    slugs: uniqueHomepageEntitySlugs(companies.map((company) => company.slug)),
    keys: uniqueHomepageEntityKeys([
      ...companies.map((company) => company.name),
      ...companyEntities
        .filter((entity) => formalCompanySlugs.has(entity.slug))
        .flatMap((entity) => [entity.name, ...entity.aliases]),
    ]),
  },
};

const projectedPeopleChannelEvents = projectHomepagePersonDirectoryEvents(
  aggregatePeopleUpdateDirectory(getChannelUpdateDirectory("people")).items,
  researchPeople,
);
// Use the complete server-side canonical article pool before the browser's first
// interaction. Otherwise a same-URL directory projection can briefly expose its
// fallback importance/sector until useArticles finishes loading the full archive.
const peopleChannelEvents = admitHomepageEvents(mergeHomepagePersonChannelEvents(
  [],
  projectedPeopleChannelEvents,
  activeArticles,
));
const companyChannelEvents = admitHomepageEvents(projectHomepageCompanyDisclosureEvents(36));

function compactHomepageArticle(item: LiveIntelligenceEvent): LiveIntelligenceEvent {
  return {
    id: item.id,
    title: item.title,
    summary: item.summary,
    type: item.type,
    region: item.region,
    sector: item.sector,
    company: item.company,
    companySlug: item.companySlug,
    personSlug: item.personSlug,
    sourceId: item.sourceId,
    publishedAt: item.publishedAt,
    importance: item.importance,
    source: item.source,
    curated: item.curated,
    qualityScore: item.qualityScore,
    qualityStatus: item.qualityStatus,
    qualitySignals: item.qualitySignals?.slice(0, 4),
    duplicateCount: item.duplicateCount,
    eventClusterId: item.eventClusterId,
    wechatAccount: item.wechatAccount,
    mentionedCompanies: item.mentionedCompanies?.slice(0, 4),
    mentionedPeople: item.mentionedPeople?.slice(0, 4),
    matchedTrackingTerms: item.matchedTrackingTerms?.slice(0, 6),
  };
}

const rankedFirstPaint = [...activeArticles]
  .filter((item) => item.qualityStatus !== "低可信")
  .sort(
    (left, right) =>
      right.importance - left.importance ||
      right.publishedAt.localeCompare(left.publishedAt),
  )
  .slice(0, INITIAL_KEY_EVENTS_LIMIT);
const investorMaterialUrls = new Set(investorEvents.map((item) => homepageMaterialUrl(item.source.url)));
// Keep source-backed investor items available on first paint, before the full
// archive is loaded; prefer existing canonical article metadata on URL collisions.
const investorFirstPaint = activeArticles.filter((item) =>
  investorMaterialUrls.has(homepageMaterialUrl(item.source.url)),
);
// Preserve recent approved website RSS in first-paint data even when it
// falls outside the generic ranking bootstrap. Keep the existing article ID.
const websiteRssFirstPaint = projectOfficialWebsiteRss(
  activeArticles, rssChannelItems.map(rssChannelItemToArticle), rssTracks, Date.parse(snapshot.generatedAt),
);
const businessArchiveFirstPaint = excludeDisplayedHomepageEvents(
  projectBusinessArchiveWithRetention(activeArticles, rssTracks, Date.parse(snapshot.generatedAt), snapshot.articles),
  [...rssChannelItems.map(rssChannelItemToArticle), ...websiteRssFirstPaint],
);
const initialArticles: LiveIntelligenceEvent[] = mergePriorityCandidates(
  mergePriorityCandidates(
    mergePriorityCandidates(rankedFirstPaint, investorFirstPaint),
    websiteRssFirstPaint,
  ),
  businessArchiveFirstPaint,
).map(compactHomepageArticle);

function marketSourceCount(market: "中国" | "美国") {
  return new Set(
    activeArticles
      .filter((item) => item.region === market)
      .map((item) => item.source.url),
  ).size;
}

function topSector(market: "中国" | "美国") {
  const counts = new Map<string, number>();
  activeArticles
    .filter((item) => item.region === market)
    .forEach((item) => counts.set(item.sector, (counts.get(item.sector) ?? 0) + 1));
  return [...counts.entries()].sort((left, right) => right[1] - left[1])[0]?.[0] ?? "持续更新";
}

const initialPayload: ArticlePayload = {
  schemaVersion: snapshot.schemaVersion,
  generatedAt: snapshot.generatedAt,
  articleCount: activeArticles.length,
  articles: initialArticles,
  sourceStatus: snapshot.sourceStatus,
  qualityGate: snapshot.qualityGate,
  refreshAudit: snapshot.refreshAudit,
};

const taipeiToday = formatTaipeiDate(new Date());
const bootstrap: HomepageFeedBootstrap = {
  trackedSectorAliases,
  prelistingCompanies: configuredPrelistingCompanies(rawUserTracking, companyRegistry),
  prelistingCoverage: projectPrelistingCoverage(loadPrelistingCollectionSummary()),
  recentNodes: recentInnovationNodes(),
  todayArticleCount: activeArticles.filter((item) => item.publishedAt.slice(0, 10) === taipeiToday).length,
  sectorCount: trackedSectors.length,
  activeArticleCount: activeArticles.length,
  sourceCount: new Set(activeArticles.map((item) => item.source.url)).size,
  platformCount: new Set(
    activeArticles.map((item) => item.source.platform).filter(Boolean),
  ).size,
  latestPublishedAt: activeArticles.reduce(
    (latest, item) => (item.publishedAt > latest ? item.publishedAt : latest),
    "",
  ),
  chinaCount: activeArticles.filter((item) => item.region === "中国").length,
  usCount: activeArticles.filter((item) => item.region === "美国").length,
  marketSourceCounts: {
    中国: marketSourceCount("中国"),
    美国: marketSourceCount("美国"),
  },
  topSectors: {
    中国: topSector("中国"),
    美国: topSector("美国"),
  },
  researchObjectStats: coreResearchObjectStats,
  entityChannelIndex: homepageEntityChannelIndex,
  innovationCapitalFeed,
};

export default function Home() {
  return (
    <main className="page-shell">
      <div className={unifiedStyles.root}>
        <HomepageNewsFeed
          bootstrap={bootstrap}
          initialPayload={initialPayload}
          investorChannelEvents={investorEvents}
          peopleChannelEvents={peopleChannelEvents}
          companyChannelEvents={companyChannelEvents}
          initialRssChannel={rssChannelBootstrap(reviewedRssFeed, automaticRssFeed)}
          rssTracks={rssTracks}
        />
        <HomepageTopicBriefs />
        <DailyBriefQuickActions
          initialPayload={initialPayload}
          trackedSectorAliases={trackedSectorAliases}
        />
      </div>
      <HomepageTrackingActions />
    </main>
  );
}
