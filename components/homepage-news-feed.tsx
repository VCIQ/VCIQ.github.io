"use client";

import {
  ArrowUpRight,
  BookmarkPlus,
  Bot,
  CircleMinus,
  Clock3,
  Info,
  Radar,
  Search,
  Share2,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import type { VentureDirectory } from "@/lib/venture-directory";
import type { VentureSignal } from "@/lib/homepage-venture-channel";
import { groupInnovationEvents } from "@/lib/innovation-event-groups";
import { recordReadingPosition, restoreReadingPosition } from "@/lib/innovation-reading-position";
import { EVIDENCE, VIEWS, evidenceLabel, linkedEvidence, matchesInnovationView, objectHref, searchHref,
  selection, trackedArticleCompanies } from "@/lib/innovation-reader";
import type { recentInnovationNodes } from "@/lib/innovation-recent-nodes";
import type { PrelistingCompany } from "@/lib/prelisting-collection-summary";
import type { PrelistingCoverageProjection } from "@/lib/prelisting-coverage-projection";
import { PrelistingCoverageStrip } from "@/components/prelisting-coverage-strip";
import { admitHomepageEvents } from "@/lib/homepage-publication-quality";
import { EventQualityIndicator } from "@/components/event-quality-indicator";
import { SourceArticleLink } from "@/components/source-article-link";
import { useFavorites } from "@/components/use-favorites";
import { useHomepagePreferences } from "@/components/use-homepage-preferences";
import { useHotness } from "@/components/use-hotness";
import { usePriorityIntelligence } from "@/components/use-priority-intelligence";
import { useRssChannel } from "@/components/use-rss-channel";
import { useWebsiteResearchLinks } from "@/components/use-website-research-links";
import { WEBSITE_RESEARCH_SOURCE } from "@/lib/website-research-links";
import { projectApprovedWebsiteResearch } from "@/lib/approved-website-research";
import { isInnovationReviewedRssArticle, isReviewedRssArticle } from "@/lib/reviewed-rss";
import { innovationRssChannelArticles, isBusinessRssArticle, isBusinessRssCrossArticle, mergeRssChannelArticles, rssChannelItemToArticle, rssSelectionLabel,
  type RssChannelBootstrap } from "@/lib/automatic-rss";

import { buildHomepageFocusSelection, HOMEPAGE_FOCUS_POLICY } from "@/lib/homepage-focus";
import { FocusDiagnostics } from "@/components/focus-diagnostics";
import { focusPreferenceIdentity } from "@/lib/focus-event-groups";
import { mergePriorityCandidates } from "@/lib/priority-intelligence";
import { toggleFavorite } from "@/lib/favorites";
import {
  interleaveHomepageCompanyDisclosureEvents,
  mergeHomepageCompanyChannelEvents,
} from "@/lib/homepage-company-disclosure-merge";
import {
  buildHomepageEntityChannelSets,
  matchesHomepageCompanyEntityChannel,
  matchesHomepagePersonEntityChannel,
  type HomepageEntityChannelIndex,
  type HomepageEntityChannelSets,
} from "@/lib/homepage-entity-channels";
import {
  excludeDisplayedHomepageEvents,
  homepageEventSummary,
  homepageSourceEvidence,
  homepageMaterialUrl,
} from "@/lib/homepage-event-identity";
import {
  buildHomepageInnovationCapitalIndex,
  homepageInnovationCapitalAnnotation,
  homepageInnovationReasonLabels,
  matchesHomepageInnovationCapitalChannel,
  type HomepageInnovationCapitalIndex,
  type InnovationCapitalFeedProjection,
} from "@/lib/homepage-innovation-capital-channel";
import { mergeHomepagePersonChannelEvents } from "@/lib/homepage-person-channel-events";
import {
  dismissHomepageEvent,
  toggleHomepageSectorFollow,
  undoDismissHomepageEvent,
  type HomepagePreferenceState,
} from "@/lib/homepage-preferences";
import {
  buildHomepageFavoriteAffinityProfile,
  homepageEventKey,
  homepageFeedFavoriteInput,
  homepageFavoriteId,
  homepageRecommendationReasons,
  isHomepageEventDismissed,
  isHomepageSectorFollowed,
  matchesHomepageFollowChannel,
  personalizedHomepageRecommendationScore,
} from "@/lib/homepage-recommendation";
import { canonicalHotnessKey, metricsByHref, recordArticleShare } from "@/lib/hotness";
import { buildResearchInvestigationHref } from "@/lib/research-workspace-handoff";
import { isNonDurableWeChatArticleUrl } from "@/lib/wechat-link-policy";
import { flushPendingSharePreferences, syncSharePreference } from "@/lib/share-preference-sync";
import { buildTrackingCaptureLink } from "@/lib/tracking-admin-link";
import {
  useArticles,
  type ArticlePayload,
  type LiveIntelligenceEvent,
  type Region,
} from "@/lib/use-articles";
import actionStyles from "./homepage-card-utility-actions.module.css";
import styles from "./homepage-news-feed.module.css";
import polishStyles from "./homepage-news-feed-polish.module.css";
import preferenceStyles from "./homepage-preference-controls.module.css";

type ChannelId =
  | "follow"
  | "focus"
  | "recommend"
  | "latest"
  | "innovation"
  | "venture"
  | "rss"
  | "business"
  | "ai"
  | "embodied"
  | "semiconductor"
  | "space"
  | "solid-state"
  | "hbm"
  | "people"
  | "companies";

type RegionFilter = "全部" | Region;
type QualityScope = "trusted" | "all";

type DismissedNotice = {
  eventId: string;
  sector: string;
  title: string;
};

// Homepage channels answer “what topic/object do I want to read?”. Priority (P0/P1/P2)
// stays orthogonal as ranking/filter metadata. Focus is a personal-interest view,
// not an alias for P0/P1 or an unpersonalized high-score channel.
const CHANNELS: ReadonlyArray<{
  id: ChannelId;
  label: string;
  keywords?: readonly string[];
}> = [
  { id: "follow", label: "关注流" },
  { id: "focus", label: "重点" },
  { id: "recommend", label: "推荐" },
  { id: "latest", label: "快讯" },
  { id: "innovation", label: "科创" },
  { id: "venture", label: "创投" },
  { id: "rss", label: "RSS" },
  { id: "business", label: "商业" },
  { id: "ai", label: "AI / AGI", keywords: ["AI", "AGI", "人工智能", "大模型", "基础模型", "算力"] },
  { id: "embodied", label: "具身智能", keywords: ["具身", "人形机器人", "机器人", "灵巧手", "Physical AI", "物理AI"] },
  { id: "semiconductor", label: "半导体", keywords: ["半导体", "芯片", "GPU", "DRAM", "晶圆", "封装", "光刻"] },
  { id: "space", label: "商业航天", keywords: ["商业航天", "航天", "火箭", "卫星", "运载", "太空"] },
  { id: "solid-state", label: "固态电池", keywords: ["固态电池", "全固态", "固态电解质", "电解质"] },
  { id: "hbm", label: "HBM", keywords: ["HBM", "高带宽内存", "高带宽存储"] },
  { id: "people", label: "人物" },
  { id: "companies", label: "公司" },
];

const CHANNEL_LOCATION_EVENT = "vciq:homepage-channel-location";
function channelFromLocation(): ChannelId {
  const requested = new URLSearchParams(window.location.search).get("channel");
  return CHANNELS.some((item) => item.id === requested) ? requested as ChannelId : "focus";
}
function subscribeChannelLocation(listener: () => void) {
  window.addEventListener("popstate", listener);
  window.addEventListener(CHANNEL_LOCATION_EVENT, listener);
  return () => {
    window.removeEventListener("popstate", listener);
    window.removeEventListener(CHANNEL_LOCATION_EVENT, listener);
  };
}

const readerLocation = () => window.location.search;
const emptyLocation = () => "";
const READER_PARAMS = ["q", "view", "facet", "evidence", "region", "quality", "shown"] as const;

function updateReader(params: Partial<Record<typeof READER_PARAMS[number], string>>) {
  const url = new URL(window.location.href);
  for (const [key, value] of Object.entries(params)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  if (!("shown" in params)) url.searchParams.delete("shown");
  window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
  window.dispatchEvent(new Event(CHANNEL_LOCATION_EVENT));
}

const REGIONS: readonly RegionFilter[] = ["全部", "中国", "美国", "全球"];
const INITIAL_FEED_LIMIT = 24;
const FEED_BATCH = 24;
const DISCOVERY_SIGNAL_LIMIT = 10;
const DISCOVERY_WINDOW_DAYS = 45;
const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;
const SHARE_REQUEST_EVENT = "vciq:favorite-share-request";

const CHINA_DATE_TIME_FORMATTER = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const CHINA_CLOCK_FORMATTER = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export type HomepageFeedBootstrap = {
  prelistingCompanies?: PrelistingCompany[];
  prelistingCoverage?: PrelistingCoverageProjection;
  recentNodes?: ReturnType<typeof recentInnovationNodes>;
  trackedSectorAliases: string[];
  todayArticleCount: number;
  sectorCount: number;
  activeArticleCount: number;
  sourceCount: number;
  platformCount: number;
  latestPublishedAt: string;
  chinaCount: number;
  usCount: number;
  marketSourceCounts: { 中国: number; 美国: number };
  topSectors: { 中国: string; 美国: string };
  researchObjectStats: {
    technologyCount: number;
    trackCount: number;
    personCount: number;
    companyCount: number;
  };
  entityChannelIndex: HomepageEntityChannelIndex;
  innovationCapitalFeed: InnovationCapitalFeedProjection;
};

function itemSearchText(item: LiveIntelligenceEvent) {
  return [
    item.title,
    item.summary,
    item.company,
    item.sector,
    item.type,
    item.region,
    item.source.name,
    item.source.platform,
    item.wechatAccount,
    ...(item.authors ?? []),
    ...(item.mentionedCompanies ?? []),
    ...(item.mentionedPeople ?? []),
    ...(item.matchedTrackingTerms ?? []),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}

function matchesChannel(
  item: LiveIntelligenceEvent,
  channelId: ChannelId,
  preferences: HomepagePreferenceState,
  entityChannels: HomepageEntityChannelSets,
  innovationCapital: HomepageInnovationCapitalIndex,
  websiteRssIds: ReadonlySet<string>,
  businessArchiveIds: ReadonlySet<string>,
  websiteResearchIds: ReadonlySet<string>,
  ventureSignals: ReadonlyMap<string, VentureSignal>,
) {
  if (channelId === "recommend" || channelId === "latest") return true;
  if (channelId === "follow") {
    return matchesHomepageFollowChannel(item, preferences);
  }
  if (channelId === "innovation") {
    return matchesHomepageInnovationCapitalChannel(item, innovationCapital) || isInnovationReviewedRssArticle(item) || websiteRssIds.has(item.id);
  }
  if (channelId === "venture") return ventureSignals.has(item.id);
  if (channelId === "rss") return isReviewedRssArticle(item) || websiteRssIds.has(item.id);
  if (channelId === "business") return isBusinessRssArticle(item) || businessArchiveIds.has(item.id) || (item.sourceId === WEBSITE_RESEARCH_SOURCE && websiteResearchIds.has(item.id));

  // Entity channels are gated by the published entity libraries. Raw NER-like
  // mentions remain searchable metadata but cannot place an event in these
  // streams unless the mention resolves exactly to a formal profile.
  if (channelId === "people") {
    return matchesHomepagePersonEntityChannel(item, entityChannels);
  }
  if (channelId === "companies") {
    return matchesHomepageCompanyEntityChannel(item, entityChannels);
  }

  const channel = CHANNELS.find((candidate) => candidate.id === channelId);
  if (!channel?.keywords?.length) return true;
  const haystack = itemSearchText(item);
  return channel.keywords.some((keyword) => haystack.includes(keyword.toLowerCase()));
}

function eventTypeLabel(item: LiveIntelligenceEvent) {
  return item.type === "论文" ? "研究 / 论文" : item.type;
}

function compactSummary(summary: string, maxLength: number) {
  const normalized = summary.trim();
  return normalized.length > maxLength
    ? `${normalized.slice(0, maxLength)}…`
    : normalized;
}

function formatAbsolutePublishedAt(timestampMs: number) {
  return CHINA_DATE_TIME_FORMATTER.format(new Date(timestampMs)).replaceAll("/", "-");
}

function formatPublishedAt(publishedAt: string, nowMs: number | null) {
  const timestampMs = Date.parse(publishedAt);
  if (!Number.isFinite(timestampMs)) return publishedAt;

  const absolute = formatAbsolutePublishedAt(timestampMs);
  if (nowMs === null) return absolute;

  const delta = nowMs - timestampMs;
  if (delta < 0 || delta >= 7 * DAY_MS) return absolute;
  if (delta < MINUTE_MS) return "刚刚";
  if (delta < HOUR_MS) return `${Math.max(1, Math.floor(delta / MINUTE_MS))}分钟前`;
  if (delta < DAY_MS) return `${Math.max(1, Math.floor(delta / HOUR_MS))}小时前`;
  if (delta < 2 * DAY_MS) {
    return `昨天 ${CHINA_CLOCK_FORMATTER.format(new Date(timestampMs))}`;
  }
  return `${Math.max(2, Math.floor(delta / DAY_MS))}天前`;
}

function trackingHref(item: LiveIntelligenceEvent) {
  return buildTrackingCaptureLink({
    url: item.source.url,
    title: item.title,
    summary: homepageEventSummary(item),
    keywords: [
      item.type,
      item.region,
      item.sector,
      item.company,
      ...(item.matchedTrackingTerms ?? []),
    ]
      .filter(Boolean)
      .slice(0, 8) as string[],
    source: `${item.source.level} · ${item.source.name}`,
    channel: "homepage-recommendation-feed",
  });
}

function shareHomepageItem(item: LiveIntelligenceEvent) {
  const summary = homepageEventSummary(item);
  recordArticleShare({
    id: item.id,
    href: item.source.url,
    title: item.title,
    summary,
    publishedAt: item.publishedAt.slice(0, 10),
    importance: item.importance,
    sourceName: item.source.name,
    channelLabel: "首页推荐",
  });
  void syncSharePreference(homepageFeedFavoriteInput(item));
  window.dispatchEvent(
    new CustomEvent(SHARE_REQUEST_EVENT, {
      detail: {
        title: item.title,
        summary,
        url: item.source.url,
      },
    }),
  );
}

export function HomepageNewsFeed({
  initialPayload,
  bootstrap,
  peopleChannelEvents,
  companyChannelEvents,
  investorChannelEvents,
  initialRssChannel,
  rssTracks,
}: {
  initialPayload: ArticlePayload;
  bootstrap: HomepageFeedBootstrap;
  peopleChannelEvents: LiveIntelligenceEvent[];
  companyChannelEvents: LiveIntelligenceEvent[];
  investorChannelEvents: LiveIntelligenceEvent[];
  initialRssChannel: RssChannelBootstrap;
  rssTracks: string[];
}) {
  const channel = useSyncExternalStore(subscribeChannelLocation, channelFromLocation, () => "focus" as ChannelId);
  const innovation = channel === "innovation";
  const venture = channel === "venture";
  const reader = innovation || venture;
  const search = useSyncExternalStore(subscribeChannelLocation, readerLocation, emptyLocation);
  const params = new URLSearchParams(reader ? search : "");
  const ventureView = selection(["news", "fundraising", "investments", "adwatch", "security", "peers", "linked", "project", "pool", "pipeline", "fit", "contacts", "watch", "weekly", "directory", "active", "co-investments", "preferences", "opportunities", "calendar", "sources", "research", "holdings"] as const, params.get("view"));
  const ventureFacet = params.get("facet") ?? "";
  const ventureArchive = venture && ventureView !== "news";
  const [ventureResource, setVentureResource] = useState<{
    module: typeof import("./venture-channel"); data: VentureDirectory;
  } | null>(null);
  const [ventureFailed, setVentureFailed] = useState(false);
  useEffect(() => {
    if (!venture || ventureFailed) return;
    const controller = new AbortController();
    let checked = 0;
    let pending = false;
    const refresh = async () => {
      if (pending || (checked && (document.hidden || Date.now() - checked < 60 * MINUTE_MS))) return;
      pending = true;
      try {
        const [ventureModule, response] = await Promise.all([
          import("./venture-channel"),
          fetch("/venture-index.json", { cache: "no-cache", signal: controller.signal }),
        ]);
        if (!response.ok) throw new Error("Venture index unavailable");
        const data: VentureDirectory = await response.json();
        if (data.version !== 1 || ![data.directory, data.research, data.holdings, data.attributed].every(Array.isArray)) {
          throw new Error("Invalid venture index");
        }
        if (!controller.signal.aborted) {
          checked = Date.now();
          setVentureResource({ module: ventureModule, data });
        }
      } catch {
        // Keep the last good snapshot during a temporary outage.
        if (!controller.signal.aborted && !checked) setVentureFailed(true);
      } finally {
        pending = false;
      }
    };
    void refresh();
    const timer = window.setInterval(refresh, 60 * MINUTE_MS);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [venture, ventureFailed]);
  const view = selection(VIEWS, params.get("view"));
  const evidence = selection(EVIDENCE, params.get("evidence"));
  const { articles: archiveArticles, sourceArticles, generatedAt: archiveGeneratedAt, refreshAudit, isLive, isFetching, isError, refetch }
    = useArticles(initialPayload, { enabled: reader ? true : undefined });
  const reviewedRss = useRssChannel(initialRssChannel, rssTracks, channel === "rss" || channel === "innovation" || channel === "business" || venture);
  const readyToRestore = (isLive || isError) && !reviewedRss.loading;
  useEffect(() => {
    if (innovation) return restoreReadingPosition(readyToRestore);
  }, [innovation, search, readyToRestore]);
  const wechatRssArticles = useMemo(() => admitHomepageEvents(reviewedRss.snapshot.items.map(rssChannelItemToArticle)),
    [reviewedRss.snapshot.items]);
  // Preserve the same committed official-source evidence when /data/articles.json
  // is reloaded after interaction. Do not override an existing canonical item.
  const articles = useMemo(
    () => admitHomepageEvents(mergeRssChannelArticles(
      mergePriorityCandidates(archiveArticles, investorChannelEvents), reviewedRss.snapshot.items,
    )),
    [archiveArticles, investorChannelEvents, reviewedRss.snapshot.items],
  );
  const favorites = useFavorites();
  const hotnessItems = useHotness();
  const preferences = useHomepagePreferences();
  const [otherRegion, setRegion] = useState<RegionFilter>("全部");
  const [otherQuality, setQualityScope] = useState<QualityScope>("trusted");
  const [otherQuery, setQuery] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const region = reader ? selection(REGIONS, params.get("region")) : otherRegion;
  const qualityScope = reader ? (params.get("quality") === "all" ? "all" : "trusted") : otherQuality;
  const query = reader ? (params.get("q") ?? "").slice(0, 200) : otherQuery;
  const [rssSort, setRssSort] = useState<"recommend" | "latest">("recommend");
  const [otherLimit, setFeedLimit] = useState(INITIAL_FEED_LIMIT);
  const shown = Number(params.get("shown"));
  const feedLimit = reader
    ? (Number.isSafeInteger(shown) && shown > 0 && shown <= 2400 ? shown : INITIAL_FEED_LIMIT)
    : otherLimit;
  const [clockMs, setClockMs] = useState<number | null>(null);
  // Keep the optional publisher projection out of the initial homepage bundle.
  // The validated server bootstrap still carries the candidate archive rows.
  const [projectWebsiteRss, setProjectWebsiteRss] = useState<typeof import("@/lib/official-website-rss").projectOfficialWebsiteRss | null>(null);
  const hasWebsiteRss = archiveArticles.some(item => item.sourceId === "cena-official-rss");
  useEffect(() => {
    if (hasWebsiteRss) void import("@/lib/official-website-rss").then(module => {
      setProjectWebsiteRss(() => module.projectOfficialWebsiteRss);
    }).catch(() => { /* Preserve the ordinary archive and WeChat feed. */ });
  }, [hasWebsiteRss]);
  const websiteRssArticles = useMemo(() => projectWebsiteRss?.(
    archiveArticles, wechatRssArticles, rssTracks, clockMs ?? Date.parse(archiveGeneratedAt),
  ) ?? [], [projectWebsiteRss, archiveArticles, wechatRssArticles, rssTracks, clockMs, archiveGeneratedAt]);
  const websiteRssIds = useMemo(() => new Set(websiteRssArticles.map(item => item.id)), [websiteRssArticles]);
  const rssArticles = useMemo(() => [...wechatRssArticles, ...websiteRssArticles], [wechatRssArticles, websiteRssArticles]);
  const businessRssArticles = useMemo(() => channel === "business" ? excludeDisplayedHomepageEvents([
    ...admitHomepageEvents(reviewedRss.businessItems.map(rssChannelItemToArticle)),
    ...websiteRssArticles.filter(isBusinessRssArticle),
  ], sourceArticles.filter(item => item.qualityStatus === "低可信")) : [],
  [channel, reviewedRss.businessItems, websiteRssArticles, sourceArticles]);
  const rssTotal = reviewedRss.snapshot.totalCount + websiteRssArticles.length;
  const [expandedReasonKey, setExpandedReasonKey] = useState<string | null>(null);
  const [dismissedNotice, setDismissedNotice] = useState<DismissedNotice | null>(null);
  const priorityFeed = usePriorityIntelligence(channel === "focus");
  const focusSelection = useMemo(
    () => channel === "focus" ? buildHomepageFocusSelection(
      admitHomepageEvents(mergePriorityCandidates(
        articles,
        [...(priorityFeed.snapshot?.items ?? []), ...(priorityFeed.batch6Snapshot?.items ?? [])],
      )),
      preferences, favorites, hotnessItems, clockMs ?? 0,
    ) : null,
    [channel, articles, priorityFeed.snapshot, priorityFeed.batch6Snapshot, preferences, favorites, hotnessItems, clockMs],
  );

  useEffect(() => {
    const updateClock = () => setClockMs(Date.now());
    updateClock();
    const timer = window.setInterval(updateClock, MINUTE_MS);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    void flushPendingSharePreferences();
  }, []);

  const investorSourceUrls = useMemo(
    () => new Set(investorChannelEvents.map((item) => homepageMaterialUrl(item.source.url))),
    [investorChannelEvents],
  );
  const entityChannels = useMemo(
    () => buildHomepageEntityChannelSets(bootstrap.entityChannelIndex),
    [bootstrap.entityChannelIndex],
  );
  const innovationCapital = useMemo(
    () => buildHomepageInnovationCapitalIndex(bootstrap.innovationCapitalFeed),
    [bootstrap.innovationCapitalFeed],
  );
  const favoriteProfile = useMemo(
    () => buildHomepageFavoriteAffinityProfile(favorites),
    [favorites],
  );
  const hotnessByHref = useMemo(
    () => metricsByHref(hotnessItems),
    [hotnessItems],
  );
  const enabledSectorNames = useMemo(
    () => new Set(bootstrap.trackedSectorAliases),
    [bootstrap.trackedSectorAliases],
  );
  const trackedNames = useMemo(() => innovation
    ? trackedArticleCompanies(articles, bootstrap.prelistingCompanies ?? [])
    : new Map<string, string>(), [innovation, articles, bootstrap.prelistingCompanies]);
  const activeArticles = useMemo(
    () => articles.filter(
      (item) =>
        enabledSectorNames.has(item.sector)
        || websiteRssIds.has(item.id)
        || isReviewedRssArticle(item)
        || matchesHomepageInnovationCapitalChannel(item, innovationCapital),
    ),
    [articles, enabledSectorNames, innovationCapital, websiteRssIds],
  );
  const trustedArticles = useMemo(
    () => activeArticles.filter((item) => item.qualityStatus !== "低可信"),
    [activeArticles],
  );
  // The server already includes eligible rows in the initial archive. Load
  // the review text and checks only when someone opens the Business tab.
  const [businessArchive, setBusinessArchive] = useState<typeof import("@/lib/business-archive-projection") | null>(null);
  const [businessLoadFailed, setBusinessLoadFailed] = useState(false);
  useEffect(() => {
    if (channel !== "business" || businessArchive) return;
    let active = true;
    void import("@/lib/business-archive-projection").then(module => {
      if (active) setBusinessArchive(module);
    }).catch(() => {
      if (active) setBusinessLoadFailed(true);
    });
    return () => { active = false; };
  }, [channel, businessArchive]);
  const businessArchiveArticles = useMemo(() => channel === "business" && businessArchive
    ? excludeDisplayedHomepageEvents(
      businessArchive.projectBusinessArchiveWithRetention(trustedArticles, rssTracks, clockMs ?? Date.parse(archiveGeneratedAt), sourceArticles),
      businessRssArticles,
    ) : [], [channel, businessArchive, trustedArticles, rssTracks, clockMs, archiveGeneratedAt, sourceArticles, businessRssArticles]);
  const businessArchiveIds = useMemo(() => new Set(businessArchiveArticles.map(item => item.id)), [businessArchiveArticles]);
  const approvedWebsiteResearchArticles = useMemo(() => channel === "business"
    ? projectApprovedWebsiteResearch({
      existing: [...archiveArticles, ...rssArticles, ...businessRssArticles, ...businessArchiveArticles],
      enabledTracks: rssTracks,
      nowMs: clockMs ?? Date.parse(archiveGeneratedAt),
    }) : [], [channel, archiveArticles, rssArticles, businessRssArticles, businessArchiveArticles, rssTracks, clockMs, archiveGeneratedAt]);
  // The prior signed deployment remains fail-closed after its deadline. Keep
  // its reader for historical compatibility, but never use it to authorize the
  // independently reviewed static links above.
  const signedWebsiteResearch = useWebsiteResearchLinks(channel === "business", rssTracks, clockMs);
  const websiteResearchArticles = useMemo(() => [
    ...approvedWebsiteResearchArticles,
    ...excludeDisplayedHomepageEvents(
      signedWebsiteResearch.map(x => x.event),
      [...archiveArticles, ...rssArticles, ...businessRssArticles, ...businessArchiveArticles, ...approvedWebsiteResearchArticles],
    ),
  ], [approvedWebsiteResearchArticles, signedWebsiteResearch, archiveArticles, rssArticles, businessRssArticles, businessArchiveArticles]);
  const websiteResearchIds = useMemo(() => new Set(websiteResearchArticles.map(x=>x.id)), [websiteResearchArticles]);
  const businessArticles = useMemo(() => [...businessRssArticles, ...businessArchiveArticles, ...websiteResearchArticles],
    [businessRssArticles, businessArchiveArticles, websiteResearchArticles]);
  const liveLatestPublishedAt = useMemo(
    () =>
      activeArticles.reduce(
        (latest, item) => (item.publishedAt > latest ? item.publishedAt : latest),
        "",
      ),
    [activeArticles],
  );
  const latestPublishedAt = isLive
    ? liveLatestPublishedAt
    : bootstrap.latestPublishedAt || liveLatestPublishedAt;
  const normalizedQuery = query.trim().toLowerCase();

  // Keep projection admission independent of typing, paging and changing views.
  const articleBase = useMemo(() => {
    // RSS and explicitly selected innovation entries share the reviewed fields.
    // Other channels retain the stronger canonical record for duplicate URLs.
    // Keep the approved watchlist addition local to this channel.
    const standardBase = innovation
      ? articles.filter(item => (qualityScope === "all" || item.qualityStatus !== "低可信")
        && (trackedNames.has(item.id) || enabledSectorNames.has(item.sector)
          || isReviewedRssArticle(item) || websiteRssIds.has(item.id)
          || matchesHomepageInnovationCapitalChannel(item, innovationCapital)))
      : qualityScope === "trusted" ? trustedArticles : activeArticles;
    return channel === "rss" ? rssArticles : channel === "business" ? businessArticles : channel === "innovation"
      ? admitHomepageEvents(innovationRssChannelArticles(standardBase, reviewedRss.snapshot.items))
      : standardBase;
  }, [
    innovation, articles, qualityScope, trackedNames, enabledSectorNames, websiteRssIds,
    innovationCapital, trustedArticles, activeArticles, channel, rssArticles, businessArticles,
    reviewedRss.snapshot.items,
  ]);

  const ventureSignals = useMemo(() => venture && ventureResource
    ? ventureResource.module.buildVentureSignals(articleBase, ventureResource.data, innovationCapital)
    : new Map<string, VentureSignal>(), [venture, ventureResource, articleBase, innovationCapital]);

  // Build the watch baseline without any transient query or region filter.
  const watchNews = useMemo(() => venture ? articleBase.filter(item =>
    ventureSignals.has(item.id) && item.qualityStatus !== "低可信" &&
    !isHomepageEventDismissed(item, preferences)) : [], [venture, articleBase, ventureSignals, preferences]);
  // Product releases usually lack a funding signal. Preserve the site's
  // trust and dismissal rules, without widening the institution watch feed.
  const adNews = useMemo(() => venture && (ventureView === "adwatch" || ventureView === "security" || ventureView === "peers") ? articleBase.filter(item =>
    item.qualityStatus !== "低可信" && !isHomepageEventDismissed(item, preferences)) : [],
  [venture, ventureView, articleBase, preferences]);

  const visibleArticles = useMemo(() => {
    if (channel === "focus") {
      // The focus policy already applies quality, time and explicit veto gates.
      return (focusSelection?.items ?? [])
        .filter((item) => region === "全部" || item.region === region)
        .filter((item) => !normalizedQuery || itemSearchText(item).includes(normalizedQuery));
    }
    const base = channel === "people"
      ? mergeHomepagePersonChannelEvents(
          articleBase.filter((item) => matchesHomepagePersonEntityChannel(item, entityChannels)),
          peopleChannelEvents,
          articleBase,
        )
      : channel === "companies"
        ? mergeHomepageCompanyChannelEvents(
            articleBase.filter((item) => matchesHomepageCompanyEntityChannel(item, entityChannels)),
            companyChannelEvents,
            articleBase,
          )
        : articleBase;
    const ranked = base
      .filter((item) => !isHomepageEventDismissed(item, preferences))
      .filter((item) => region === "全部" || item.region === region)
      .filter((item) => !venture || region === "全部" || !isReviewedRssArticle(item))
      .filter((item) => !innovation || (
        (region === "全部" || !isReviewedRssArticle(item))
        && (evidence === "全部证据" || evidenceLabel(item, isReviewedRssArticle(item)) === evidence)
        && matchesInnovationView(view, item, homepageInnovationCapitalAnnotation(item, innovationCapital),
          trackedNames.has(item.id), isReviewedRssArticle(item))
      ))
      .filter((item) => (innovation && trackedNames.has(item.id)) || matchesChannel(
        item,
        channel,
        preferences,
        entityChannels,
        innovationCapital,
        websiteRssIds,
        businessArchiveIds,
        websiteResearchIds,
        ventureSignals,
      ))
      .filter((item) =>
        !normalizedQuery ||
        itemSearchText(item).includes(normalizedQuery) ||
        (venture && ventureSignals.get(item.id)?.aliases?.some(alias => alias.includes(normalizedQuery))) ||
        (venture && ventureSignals.get(item.id)?.names.some(name => name.toLowerCase().includes(normalizedQuery))) ||
        (innovation && trackedNames.get(item.id)?.toLowerCase().includes(normalizedQuery)) ||
        (channel === "business" && businessArchive?.matchesBusinessArchiveText(item.id, businessArchiveIds, normalizedQuery))
      )
      .sort((left, right) => {
        if (channel === "recommend" || (channel === "rss" && rssSort === "recommend")) {
          return (
            personalizedHomepageRecommendationScore(right, preferences, favoriteProfile) -
              personalizedHomepageRecommendationScore(left, preferences, favoriteProfile) ||
            right.publishedAt.localeCompare(left.publishedAt)
          );
        }
        if (channel === "innovation") {
          const leftInnovation = homepageInnovationCapitalAnnotation(left, innovationCapital);
          const rightInnovation = homepageInnovationCapitalAnnotation(right, innovationCapital);
          return (
            right.publishedAt.localeCompare(left.publishedAt) ||
            (rightInnovation?.innovationPriority ?? 0) -
              (leftInnovation?.innovationPriority ?? 0) ||
            personalizedHomepageRecommendationScore(right, preferences, favoriteProfile) -
              personalizedHomepageRecommendationScore(left, preferences, favoriteProfile) ||
            right.importance - left.importance
          );
        }
        return (
          right.publishedAt.localeCompare(left.publishedAt) ||
          personalizedHomepageRecommendationScore(right, preferences, favoriteProfile) -
            personalizedHomepageRecommendationScore(left, preferences, favoriteProfile) ||
          right.importance - left.importance
        );
      });
    if (venture && ventureResource) return ventureResource.module.groupVentureEvents(ranked);
    if (channel === "innovation") return groupInnovationEvents(ranked);
    return channel === "companies"
      ? interleaveHomepageCompanyDisclosureEvents(ranked, INITIAL_FEED_LIMIT)
      : ranked;
  }, [
    innovation, venture, ventureResource, ventureSignals, articleBase, evidence, view, trackedNames,
    businessArchive,
    businessArchiveIds,
    websiteResearchIds,
    channel,
    companyChannelEvents,
    entityChannels,
    favoriteProfile,
    focusSelection,
    innovationCapital,
    normalizedQuery,
    peopleChannelEvents,
    preferences,
    region,
    rssSort,
    websiteRssIds,
  ]);

  const displayedArticles = channel === "focus"
    ? visibleArticles.slice(0, Math.max(HOMEPAGE_FOCUS_POLICY.pageSize, feedLimit))
    : visibleArticles.slice(0, feedLimit);
  const latestDate = latestPublishedAt.slice(0, 10);
  const latestDayArticles = trustedArticles.filter(
    (item) =>
      (!latestDate || item.publishedAt.slice(0, 10) === latestDate) &&
      !isHomepageEventDismissed(item, preferences),
  );
  const trustedVisibleArticles = useMemo(() => trustedArticles.filter(
    (item) => !isHomepageEventDismissed(item, preferences),
  ), [trustedArticles, preferences]);
  const discoveryCandidates = useMemo(() => {
    const scores = new Map(trustedVisibleArticles.map(item =>
      [item, personalizedHomepageRecommendationScore(item, preferences, favoriteProfile)] as const));
    const score = (item: LiveIntelligenceEvent) => scores.get(item) ?? 0;
    const recommendationRanked = [...trustedVisibleArticles].sort(
      (left, right) =>
        score(right) -
          score(left) ||
        right.publishedAt.localeCompare(left.publishedAt),
    );
    const recommendationFirstPageIds = new Set(
      recommendationRanked.slice(0, INITIAL_FEED_LIMIT).map((item) => homepageEventKey(item)),
    );
    const discoveryAnchorMs = Date.parse(latestPublishedAt);
    const discoveryCutoffMs = Number.isFinite(discoveryAnchorMs)
      ? discoveryAnchorMs - DISCOVERY_WINDOW_DAYS * DAY_MS
      : Number.NEGATIVE_INFINITY;
    return trustedVisibleArticles
      .filter((item) => Date.parse(item.publishedAt) >= discoveryCutoffMs)
      .filter((item) => !favoriteProfile.favoriteIds.has(homepageFavoriteId(item)))
      .filter((item) => !recommendationFirstPageIds.has(homepageEventKey(item)))
      .filter((item) => {
        const metrics = hotnessByHref.get(canonicalHotnessKey(item.source.url));
        return !metrics || (metrics.opens < 2 && metrics.shares === 0 && !metrics.favorite);
      })
      .sort(
        (left, right) =>
          score(right) -
            score(left) ||
          right.importance - left.importance ||
          right.publishedAt.localeCompare(left.publishedAt),
      );
  }, [trustedVisibleArticles, preferences, favoriteProfile, hotnessByHref, latestPublishedAt]);
  const discoverySignals = excludeDisplayedHomepageEvents(
    discoveryCandidates,
    displayedArticles,
  ).slice(0, DISCOVERY_SIGNAL_LIMIT);

  const trendSource = latestDayArticles.length >= 5
    ? latestDayArticles
    : trustedVisibleArticles;
  const sectorTrendCounts = new Map<string, number>();
  for (const item of trendSource) {
    sectorTrendCounts.set(item.sector, (sectorTrendCounts.get(item.sector) ?? 0) + 1);
  }
  const sectorTrends = [...sectorTrendCounts.entries()]
    .sort((left, right) => right[1] - left[1])
    .slice(0, 6);

  const todayArticleCount = refreshAudit?.todayArticleCount ?? bootstrap.todayArticleCount;
  const newArticleCount = refreshAudit?.newArticleCount ?? "待刷新";
  const activeArticleCount = isLive ? activeArticles.length : bootstrap.activeArticleCount;
  const highPriorityCount = trustedArticles.filter((item) => item.importance >= 90).length;
  const currentChannelLabel =
    CHANNELS.find((candidate) => candidate.id === channel)?.label ?? "推荐";
  const currentChannelDescription = channel === "recommend"
    ? "推荐频道按个性化优先排序；先看最值得知道的变化，再决定是否查看来源、进入追踪、分享或深研此条。"
    : channel === "focus"
      ? "重点按发布时间倒序：追踪、分享、收藏／稍后读决定是否入选，不让旧闻因偏好分高而排在新消息前面；仅日期的来源按日排序，不虚构具体时分。偏好使用本浏览器已有记录与站点追踪命中，不读取其他网站浏览历史。"
    : channel === "innovation"
      ? "涵盖重点券商项目、上市生命周期、硬科技投资机构和成熟期候选。未核验证据不会自动推断辅导券商或上市板块。"
    : venture
      ? "按发布时间倒序汇总投资报道、基金动向、投后消息和投资人观点。报道中的机构关联仍需核对，已核验持股单列。"
    : channel === "rss"
      ? "微信及官网 RSS 独立筛选、统一展示，保留人工确认内容。可按偏好推荐或最新排序；事实与企业归属仍待核对。"
    : channel === "business"
      ? "商业频道汇集通过 RSS 筛选的企业经营、商业模式、管理战略及消费产业资讯；具有独立企业经营证据的已收录科创及正式档案分析可跨频道展示，保留原赛道；计划不等于已实现。按发布时间倒序，同等新鲜度使用现有阅读偏好排序；原文事实仍待核对。"
    : channel === "people"
      ? "人物频道合并已发布人物库材料与正式实体关联事件；仅正式 personSlug 或人物库别名精确匹配可入流，泛化人名识别不会直接触发。"
      : channel === "companies"
        ? "公司频道合并已发布公司库的结构化关联事件与高价值官方监管披露；CNINFO、SSE、SZSE、SEC 仅在正式 companySlug 绑定且通过重要性门槛时入流，首屏对近 45 天的重要监管披露进行受控混排，普通公司名文本命中不会直接触发。"
        : "当前频道按最新文章优先展示，个性化推荐仅用于同等新鲜度下的辅助排序。";

  function changeChannel(nextChannel: ChannelId) {
    setFiltersOpen(false);
    if (nextChannel === channel) return;
    setFeedLimit(INITIAL_FEED_LIMIT);
    const url = new URL(window.location.href);
    if (reader) for (const key of READER_PARAMS) url.searchParams.delete(key);
    url.searchParams.set("channel", nextChannel);
    window.history.replaceState(window.history.state, "", `${url.pathname}${url.search}${url.hash}`);
    window.dispatchEvent(new Event(CHANNEL_LOCATION_EVENT));
  }

  function changeRegion(nextRegion: RegionFilter) {
    if (reader) return updateReader({ region: nextRegion === "全部" ? "" : nextRegion });
    setRegion(nextRegion);
    setFeedLimit(INITIAL_FEED_LIMIT);
  }

  function toggleQualityScope() {
    if (reader) return updateReader({ quality: qualityScope === "trusted" ? "all" : "" });
    setQualityScope((current) => (current === "trusted" ? "all" : "trusted"));
    setFeedLimit(INITIAL_FEED_LIMIT);
  }

  function scrollHome() {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return (
    <section
      className={`${styles.shell} ${polishStyles.mobileSafeArea}`}
      aria-label={venture ? "VCIQ 创投频道" : innovation ? "VCIQ 科创动态" : "VCIQ 今日推荐情报流"}
      onClickCapture={innovation ? recordReadingPosition : undefined}
    >
      <header className={styles.feedHeader}>
        <div className={styles.feedIdentity}>
          <span>VCIQ INTELLIGENCE FEED</span>
          <strong>{venture ? "创投" : innovation ? "科创动态" : "今日推荐"}</strong>
          <p>{venture ? "追踪基金募资、项目投资和投资机构，查阅原始披露。" : innovation ? "按事件日期排列，项目阶段以原始披露为准。" : "重要度、可信度、关联来源、关注赛道与稍后读共同排序。"}</p>
        </div>

        {venture && (ventureView === "adwatch" || ventureView === "security" || ventureView === "peers" || ventureView === "project" || ventureView === "weekly" || ventureView === "pipeline" || ventureView === "pool") ?
          <p>{ventureView === "adwatch" ? "跟踪广告与营销融资、竞品动向及投资机构变化。" :
            ventureView === "security" ? "按原始披露追踪安全投融资，跟进记录仅保存在本机。" :
            ventureView === "peers" ? "比较广告产品、核对融资与投资人。搜索和竞品选择留在本地。" :
            ventureView === "pool" ? "筛选广告项目融资候选，接触前核对竞争性投资。" :
            ventureView === "pipeline" ? "融资跟进和备注仅保存在当前浏览器。" : ventureView === "project" ?
              "请在下方填写项目简介，内容只在浏览器内处理。" : "按公开披露日期汇总已关注机构的动态。"}</p> :
        <label className={styles.searchBox}>
          <Search size={18} aria-hidden="true" />
          <input
            value={query}
            onChange={(event) => {
              if (reader) return updateReader({ q: event.target.value.slice(0, 200) });
              setQuery(event.target.value);
              setFeedLimit(INITIAL_FEED_LIMIT);
            }}
            placeholder={venture ? "搜机构、基金、项目、投资人或赛道" : "搜公司、人物、技术、事件"}
            aria-label="搜索首页情报"
          />
        </label>}
      </header>

      {venture ? <div className={styles.statusStrip} role="status">
        <span>{isError ? "动态更新失败，保留已加载内容" : isLive ? "已加载动态" : "正在加载动态…"}</span>
        {archiveGeneratedAt && <span>资讯快照 {formatPublishedAt(archiveGeneratedAt, null)}</span>}
        {reviewedRss.error && <span>RSS 更新失败，暂用已载入条目</span>}
        {isError && <button type="button" onClick={() => void refetch().catch(() => undefined)}>重试</button>}
      </div> : innovation ? <div className={`${styles.statusStrip} ${styles.innovationStatus}`} role="status" aria-live="polite">
        <span>{isError ? "暂时无法更新，保留已有内容" : isLive ? "完整快照" : "正在加载完整快照"}</span>
        <span>当前筛选 {visibleArticles.length} 条</span>
        {(region !== "全部" || qualityScope === "all" || evidence !== "全部证据") && (
          <span>{region === "全部" ? "全部地区" : region} · {qualityScope === "all" ? "全部质量" : "排除低可信"} · {evidence}</span>
        )}
        {visibleArticles[0] && <span>最新事件 {formatPublishedAt(visibleArticles[0].publishedAt, clockMs)}</span>}
        {archiveGeneratedAt && <span>资料快照 {formatPublishedAt(archiveGeneratedAt, null)}（北京时间）</span>}
        {reviewedRss.error && <span>RSS 更新失败，暂用已载入条目</span>}
        {isError && <button type="button" disabled={isFetching} onClick={() => void refetch().catch(() => undefined)}>重试</button>}
      </div> : <div className={styles.statusStrip} aria-label="今日情报状态">
        <span>今日 {todayArticleCount} 条</span>
        <span>新收录 {newArticleCount}</span>
        <span>高优先级 {highPriorityCount}</span>
        <span>滚动情报库 {activeArticleCount}</span>
        <span className={styles.statusFreshness}>
          {isLive ? "已加载快照" : "页面快照"} · 最新文章{" "}
          {latestPublishedAt ? (
            <time dateTime={latestPublishedAt}>{formatPublishedAt(latestPublishedAt, clockMs)}</time>
          ) : (
            "暂无"
          )}
        </span>
      </div>}

      <div className={styles.channelBar}>
        <nav className={styles.channelRail} aria-label="情报频道（主题、对象与来源；优先级不作为频道）">
          {CHANNELS.map((item) => (
            <button
              type="button"
              key={item.id}
              className={channel === item.id ? styles.channelActive : ""}
              onClick={() => changeChannel(item.id)}
              aria-pressed={channel === item.id}
            >
              {item.label}
            </button>
          ))}
        </nav>

        {!ventureArchive && <><button type="button" className={styles.showFilters} aria-expanded={filtersOpen}
          aria-controls="feed-filters" onClick={() => setFiltersOpen(!filtersOpen)}>
          筛选{region !== "全部" || qualityScope === "all" || evidence !== "全部证据" ? " · 已选" : ""}
        </button>
        <div id="feed-filters" className={styles.filters} data-open={filtersOpen}>
          <label>
            <span>地区</span>
            <select
              value={region}
              onChange={(event) => changeRegion(event.target.value as RegionFilter)}
            >
              {REGIONS.map((item) => (
                <option value={item} key={item}>{item}</option>
              ))}
            </select>
          </label>
          {innovation ? <>
            <label>质量<select value={qualityScope} onChange={e => updateReader({ quality: e.target.value === "all" ? "all" : "" })}>
              <option value="trusted">排除低可信</option><option value="all">全部质量</option>
            </select></label>
            <label>证据<select value={evidence} onChange={e => updateReader({ evidence: e.target.value })}>
              {EVIDENCE.map(label => <option key={label}>{label}</option>)}
            </select></label>
            <button type="button" onClick={() => { updateReader({ evidence: "", quality: "", region: "", view: "" }); setFiltersOpen(false); }}>重置</button>
          </> : <button type="button" onClick={toggleQualityScope}>
            {qualityScope === "trusted" ? "仅可信" : "全部质量"}
          </button>}
        </div></>}
      </div>

      {venture && (ventureResource
        ? <ventureResource.module.VenturePanel data={ventureResource.data} view={ventureView} dismissed={preferences.dismissedEventIds}
            nowMs={clockMs ?? Date.parse(archiveGeneratedAt)}
            key={ventureView} query={normalizedQuery} shown={feedLimit} news={visibleArticles} watchNews={watchNews} adNews={adNews} signals={ventureSignals}
            facet={ventureFacet} onFacet={facet => updateReader({ facet })}
            onView={next => updateReader({ view: next === "news" ? "" : next, facet: "", region: "",
              ...(["watch", "weekly", "adwatch", "security", "peers", "project", "pool", "pipeline"].includes(next) || ["watch", "weekly", "adwatch", "security", "peers", "project", "pool", "pipeline"].includes(ventureView) ? { q: "" } : {}) })}
            onMore={() => updateReader({ shown: String(feedLimit + FEED_BATCH) })} />
        : <div className={styles.emptyState} role="status">{ventureFailed
          ? <><strong>创投资料暂时无法加载</strong>
            <button type="button" onClick={() => setVentureFailed(false)}>重试</button>
            <Link href="/institutions/">先查看机构库 →</Link></>
          : "正在加载创投资料…"}</div>)}

      {channel === "focus" ? (
        <div className={styles.statusStrip} role="status" aria-live="polite">
          <span>重点专门更新 · 本页可见时每分钟核对</span>
          <span>按发布时间倒序</span>
          <span>{priorityFeed.snapshot
            ? `增量采集快照：${formatPublishedAt(priorityFeed.snapshot.generatedAt, clockMs)}`
            : "增量通道尚未读到有效快照；先使用已有资料"}</span>
          {priorityFeed.batch6Snapshot ? <span>
            科创 RSS 快照：{formatPublishedAt(priorityFeed.batch6Snapshot.generatedAt, clockMs)}
          </span> : null}
          {priorityFeed.snapshot ? <span>数据版本 {priorityFeed.snapshot.contentHash.slice(0, 8)}</span> : null}
          {priorityFeed.snapshot && clockMs !== null && clockMs - Date.parse(priorityFeed.snapshot.generatedAt) > 15 * MINUTE_MS
            ? <span>增量快照已超过15分钟；暂无更近采集证据</span> : null}
          {priorityFeed.checkedAt ? <span>最近核对 {formatPublishedAt(new Date(priorityFeed.checkedAt).toISOString(), clockMs)}</span> : null}
          {priorityFeed.snapshot?.sourceState === "degraded" ? <span>部分来源异常，保留其最近有效资料</span> : null}
          {priorityFeed.error ? <span>{priorityFeed.error}</span> : null}
        </div>
      ) : null}

      {channel === "rss" ? (
        <div className={styles.statusStrip} role="status" aria-live="polite">
          <span>已收录 {rssTotal} 篇</span>
          <span>微信自动筛选 {reviewedRss.snapshot.automaticCount} · 人工确认 {reviewedRss.snapshot.manualCount}</span>
          <span>官网 RSS {websiteRssArticles.length} 篇</span>
          {websiteRssArticles.length > 0 && archiveGeneratedAt ? <span>官网更新 {formatPublishedAt(archiveGeneratedAt, clockMs)}</span> : null}
          {reviewedRss.snapshot.generatedAt ? <span>最近更新 {formatPublishedAt(reviewedRss.snapshot.generatedAt, clockMs)}</span> : null}
          {reviewedRss.loading ? <span>正在读取最新收录列表…</span> : null}
          {reviewedRss.error ? <span>最新列表暂时读取失败，保留当前已加载内容。</span> : null}
          <label>排序 <select aria-label="RSS 排序" value={rssSort} onChange={(event) => { setRssSort(event.target.value as "recommend" | "latest"); setFeedLimit(INITIAL_FEED_LIMIT); }}>
            <option value="recommend">推荐</option><option value="latest">最新</option>
          </select></label>
        </div>
      ) : null}

      {channel === "business" ? (
        <div className={styles.statusStrip} role="status" aria-live="polite">
          <span>商业 RSS · 已加载 {businessRssArticles.length} 篇</span>
          {businessArchive ? <span>正式档案经营分析 · {businessArchiveArticles.length} 篇</span>
            : <span>{businessLoadFailed ? "经营分析加载失败，请刷新重试" : "正在加载经营分析…"}</span>}
          {websiteResearchArticles.length > 0 ? <span>官网研究原文链接 {websiteResearchArticles.length} 篇</span> : null}
          {reviewedRss.snapshot.generatedAt ? <span>最近更新 {formatPublishedAt(reviewedRss.snapshot.generatedAt, clockMs)}</span> : null}
          {reviewedRss.loading ? <span>正在读取最新收录列表…</span> : null}
          {reviewedRss.error ? <span>最新列表暂时读取失败，保留当前已加载内容。</span> : null}
        </div>
      ) : null}

      {innovation && <>
        <nav aria-label="科创分类" className={styles.innovationTabs}>
          {VIEWS.map(label => <button key={label} type="button" aria-pressed={label === view}
            onClick={() => updateReader({ view: label === VIEWS[0] ? "" : label })}>{label}</button>)}
          <Link href="/innovation-capital/#prelisting-collection-summary">42 家档案 →</Link>
        </nav>
        {bootstrap.prelistingCoverage && <PrelistingCoverageStrip coverage={bootstrap.prelistingCoverage} />}
        {normalizedQuery ? <div className={styles.searchHandoff}>
          <span>当前仅筛选科创动态</span>
          <Link href={searchHref(query)} prefetch={false}>全站查找「{query.trim()}」的相关资料 →</Link>
          <button type="button" onClick={() => updateReader({ q: "" })}>清空搜索</button>
        </div> : null}
        {!normalizedQuery && (view === "全部动态" || view === "上市进程") && Boolean(bootstrap.recentNodes?.length) &&
          <section className={styles.milestones} aria-label="最近记录的项目节点">
            <header><strong>最近记录的项目节点</strong><Link href="/innovation-capital/#recorded-changes">全部节点 →</Link></header>
            <div>{bootstrap.recentNodes?.map(node => <div key={node.company + node.date + node.url}>
              <small><time dateTime={node.date}>{node.date}</time> · {node.broker}</small>
              <Link prefetch={false} href={objectHref({ name: node.company, type: node.type })}>{node.company}</Link>
              <SourceArticleLink href={node.url}>{node.stage} · 查看原文 ↗</SourceArticleLink>
            </div>)}</div>
          </section>}
      </>}

      {(!venture || (ventureResource && !ventureArchive)) && <div className={styles.contentGrid}>
        <main className={styles.feedColumn}>
          {channel === "focus" && focusSelection ? <FocusDiagnostics selection={focusSelection}
            filtered={visibleArticles} rendered={displayedArticles} snapshot={priorityFeed.snapshot} now={clockMs ?? 0} /> : null}
          <div className={styles.feedHeading}>
            <div>
              <span>{innovation ? view : currentChannelLabel}</span>
              <strong>{visibleArticles.length} {channel === "rss" || channel === "business" ? "篇已收录文章" : "条候选情报"}</strong>
            </div>
            <p>
              {currentChannelDescription}
              {(preferences.followedSectors.length || favorites.length) ? (
                <span className={preferenceStyles.preferenceSummary}>
                  已关注赛道 {preferences.followedSectors.length} · 稍后读 {favorites.length}
                </span>
              ) : null}
            </p>
          </div>

          <div className={styles.feedList}>
            {displayedArticles.length ? (
              displayedArticles.map((item, index) => {
                const score = personalizedHomepageRecommendationScore(item, preferences, favoriteProfile);
                const hero = index === 0 && !normalizedQuery && (channel === "recommend" || channel === "focus");
                const major = !hero && (item.importance >= 90 || score >= 88);
                const prominenceClass = hero
                  ? styles.heroCard
                  : major
                    ? styles.majorCard
                    : styles.standardCard;
                const eventKey = channel === "focus" ? focusPreferenceIdentity(item) : homepageEventKey(item);
                const presentation = businessArchive?.businessArchivePresentation(item, businessArchiveIds) ?? { item, author: undefined };
                const displayItem = presentation.item;
                const favorite = homepageFeedFavoriteInput(displayItem);
                const saved = favoriteProfile.favoriteIds.has(homepageFavoriteId(item));
                const followed = isHomepageSectorFollowed(item, preferences);
                const reasonOpen = expandedReasonKey === eventKey;
                const isWebsiteResearch = websiteResearchIds.has(item.id);
                const canonicalResearchReady = !isWebsiteResearch && (channel !== "focus" || articles.some((row) => row.id === item.id));
                const trackedCompany = trackedNames.get(item.id);
                const additionalLinks = reader ? homepageSourceEvidence(item).additionalLinks : [];
                const summary = homepageEventSummary(displayItem);
                const sourceLinkUnavailable = isNonDurableWeChatArticleUrl(item.source.url);
                const isWebsiteRss = websiteRssIds.has(item.id);
                const displayTime = isWebsiteRss ? (item.source as { publisherRssPublishedAt?: string }).publisherRssPublishedAt ?? item.publishedAt : item.publishedAt;
                const ventureSignal = ventureSignals.get(item.id);
                const relatedEvent = channel === "innovation"
                  ? homepageInnovationCapitalAnnotation(item, innovationCapital)
                  : null;
                const innovationAnnotation = relatedEvent && linkedEvidence(item, isReviewedRssArticle(item), relatedEvent);

                return (
                  <article
                    className={`${styles.feedCard} ${prominenceClass}`}
                    key={item.id}
                    data-id={item.id}
                  >
                    <div className={styles.cardBody}>
                      <div className={styles.cardTags}>
                        {ventureSignal ? <span>{ventureSignal.kind}</span> : <span>{eventTypeLabel(item)}</span>}
                        <span>{reader && isReviewedRssArticle(item) ? "地域待识别" : item.region}</span>
                        <span>{item.sector}</span>
                        <button
                          type="button"
                          className={`${preferenceStyles.sectorFollow} ${
                            followed ? preferenceStyles.sectorFollowActive : ""
                          }`}
                          onClick={() => toggleHomepageSectorFollow(item.sector)}
                          aria-pressed={followed}
                          title={followed ? `取消关注 ${item.sector}` : `关注赛道 ${item.sector}`}
                        >
                          <Radar size={11} aria-hidden="true" />
                          {followed ? "已关注赛道" : "关注赛道"}
                        </button>
                      </div>

                      <h2>
                        <SourceArticleLink href={item.source.url}>
                          {item.title}
                        </SourceArticleLink>
                      </h2>

                      {!isWebsiteResearch && (!innovation || (summary !== "暂无可用的事件摘要，请查看来源。" && summary !== item.title)) &&
                        <p className={styles.cardSummary}>
                          {compactSummary(summary, hero ? 230 : major ? 170 : 125)}
                        </p>}
                      {trackedCompany && <Link className={styles.companyTrail} prefetch={false}
                        href={searchHref(trackedCompany)}>重点企业 · {trackedCompany}　查看历次报道 →</Link>}
                      {additionalLinks.length > 0 && <details className={styles.moreSources}>
                        <summary>另有 {additionalLinks.length} 条相关原文</summary>
                        {additionalLinks.map(source => <SourceArticleLink key={source.url} href={source.url}>
                          {source.name} · {source.title || "查看原文"} ↗
                        </SourceArticleLink>)}
                      </details>}

                      <EventQualityIndicator item={item} />

                      {ventureSignal && <div className={styles.innovationContext}>
                        <div><span>{evidenceLabel(item, isReviewedRssArticle(item))}</span>
                          <strong className={styles.ventureNames}>{ventureSignal.names.length ? ventureSignal.names.map((name, position) =>
                            <span key={name}>{position > 0 && " · "}<Link prefetch={false} href={"/?channel=venture&q=" + encodeURIComponent(name)}
                              onClick={event => {
                                if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                                event.preventDefault();
                                updateReader({ q: name });
                                scrollHome();
                              }}>{name}</Link></span>) : "基金动向"}</strong>
                          <small>{ventureSignal.basis}</small>
                        </div>
                      </div>}
                      {innovationAnnotation ? (
                        <div className={styles.innovationContext}>
                          <div>
                            <span>科创关联</span>
                            <strong>
                              {innovationAnnotation.matchedObjects.length ?
                                innovationAnnotation.matchedObjects.slice(0, 3).map((object, i) => (
                                  <span key={object.type + object.name + i}>
                                    {i > 0 && " · "}
                                    <Link prefetch={false} href={objectHref(object)}>{object.name}</Link>
                                    {object.broker && <> → <Link prefetch={false}
                                      href={objectHref({ type: "broker", name: object.broker })}>{object.broker}</Link></>}
                                  </span>
                                )) : "科创发现候选"}
                            </strong>
                            <small title="依据当前原文标注。可信来源的报道仍需与原始披露区分，同一事件下的多条链接也可能来自同一机构。">
                              {innovationAnnotation.evidenceTier === "primary"
                                ? "一级证据"
                                : innovationAnnotation.evidenceTier === "trusted"
                                  ? "媒体及其他来源"
                                  : "发现证据 · 待核验"}
                              {innovationAnnotation.reasonCodes.length > 0 && " · "}
                              {homepageInnovationReasonLabels(innovationAnnotation).join(" · ")}
                              {" · "}科创优先度 {innovationAnnotation.innovationPriority}
                            </small>
                          </div>
                          {innovationAnnotation.matchedObjects[0] ?
                            <Link href={objectHref(innovationAnnotation.matchedObjects[0])} prefetch={false}>
                              {["project", "lifecycle-project", "broker", "mature-candidate"].includes(innovationAnnotation.matchedObjects[0].type)
                                ? "查看科创项目" : innovationAnnotation.matchedObjects[0].type === "institution"
                                  ? "查看投资机构研究档案" : "查看相关资料"} →
                            </Link> : investorSourceUrls.has(homepageMaterialUrl(item.source.url))
                              ? <Link href="/innovation-capital/investors/">查看投资机构研究档案 →</Link>
                              : <Link href={searchHref(item.company || item.title)}>查看相关资料 →</Link>}
                        </div>
                      ) : null}

                      <div className={`${styles.cardMeta} ${polishStyles.cardMeta}`}>
                        <span>{item.source.name}</span>
                        {presentation.author ? <span>原文作者 · {presentation.author}</span> : null}
                        {isWebsiteResearch && item.authors?.length ? <span>原文作者 · {item.authors.join("、")}</span> : null}
                        {isReviewedRssArticle(item) ? <span>微信 RSS · {rssSelectionLabel(item)} · 待交叉验证</span> : null}
                        {channel === "business" && isBusinessRssCrossArticle(item) ? <span>跨频道 · 企业经营</span> : null}
                        {channel === "business" && businessArchiveIds.has(item.id) ? <span>跨频道 · {businessArchive?.businessArchiveLabel(item.id)}</span> : null}
                        {isWebsiteRss ? <span>官网 RSS · 自动筛选 · 媒体报道</span> : null}
                        {isWebsiteResearch ? <span>官网研究 · 原文链接 · 待交叉验证</span> : null}
                        <time dateTime={displayTime}>{isWebsiteResearch ? item.publishedAt : formatPublishedAt(displayTime, clockMs)}</time>
                        <strong>重要度 {item.importance}</strong>
                      </div>

                      {innovation && isReviewedRssArticle(item) ? (
                        <details className={styles.moreSources}>
                          <summary>微信原文可访问性待确认</summary>
                          <p>部分地区可能遇到 403。可在微信客户端尝试打开，或查阅公众号官方渠道。</p>
                        </details>
                      ) : isReviewedRssArticle(item) ? (
                        <p className={styles.wechatAccessNotice}>
                          微信原文链接已按 RSS 元数据收录，但尚未验证可访问性；部分地区可能因微信公众号运营者认证或平台访问限制出现 403。可尝试在微信客户端打开，无法访问时请以公众号官方渠道为准。
                        </p>
                      ) : null}

                      <div className={preferenceStyles.preferenceActions} aria-label="推荐反馈">
                        <button
                          type="button"
                          onClick={() => toggleFavorite(favorite)}
                          aria-pressed={saved}
                          title={saved ? "取消稍后读" : "保存到稍后读"}
                        >
                          <Clock3 size={12} aria-hidden="true" />
                          {saved ? "已稍后读" : "稍后读"}
                        </button>
                        <button
                          type="button"
                          className={preferenceStyles.dismissAction}
                          onClick={() => {
                            dismissHomepageEvent(eventKey, item.sector);
                            setDismissedNotice({ eventId: eventKey, sector: item.sector, title: item.title });
                            if (expandedReasonKey === eventKey) setExpandedReasonKey(null);
                          }}
                          title="隐藏这条，并减少类似赛道内容"
                        >
                          <CircleMinus size={12} aria-hidden="true" />
                          不感兴趣
                        </button>
                        <button
                          type="button"
                          onClick={() => setExpandedReasonKey(reasonOpen ? null : eventKey)}
                          aria-pressed={reasonOpen}
                          aria-expanded={reasonOpen}
                        >
                          <Info size={12} aria-hidden="true" />
                          {venture ? "为什么进入创投" : innovation ? "为什么进入科创" : channel === "focus" ? "为什么是重点" : "为什么推荐"}
                        </button>
                      </div>

                      {reasonOpen ? (
                        <div className={preferenceStyles.reasonPanel}>
                          <strong>{venture ? "创投收录依据" : innovation ? "科创收录依据" : channel === "focus" ? "这条内容进入重点，因为：" : "这条内容出现在推荐流，因为："}</strong>
                          <ul>
                            {(ventureSignal ? [ventureSignal.kind, ventureSignal.basis] : innovation ? [
                              ...(trackedCompany ? ["重点企业身份匹配 · " + trackedCompany] : []),
                              ...(innovationAnnotation ? [evidenceLabel(item, isReviewedRssArticle(item)), ...homepageInnovationReasonLabels(innovationAnnotation)] : []),
                              ...(isReviewedRssArticle(item) ? ["科创 RSS 线索，待交叉验证"] : []),
                              ...(isWebsiteRss ? ["官网 RSS 收录"] : []),
                            ] : channel === "focus" ? focusSelection?.decisions.get(item.id)?.reasons ?? [] : homepageRecommendationReasons(item, preferences, favoriteProfile)).map((reason) => (
                              <li key={reason}>{reason}</li>
                            ))}
                          </ul>
                        </div>
                      ) : null}

                      <div className={`${styles.cardActions} ${polishStyles.mobileActions}`}>
                        <SourceArticleLink href={item.source.url} unavailableText="原文链接待更新">
                          查看来源 <ArrowUpRight size={13} aria-hidden="true" />
                        </SourceArticleLink>
                        {isReviewedRssArticle(item) && item.id === "rss-261e248fd9f6238716ecf8ea"
                          && item.source.name === "哈佛商业评论" ? (
                            <a href="https://eu.36kr.com/zh/p/4102822538348040"
                              target="_blank" rel="noopener noreferrer">
                              36氪授权转载
                            </a>
                          ) : null}
                        {isWebsiteResearch ? null : sourceLinkUnavailable
                          ? <span title="原文链接待核验，暂不能作为可用来源提交追踪。">来源待核验</span>
                          : <a href={trackingHref(displayItem)} target="_blank" rel="noreferrer">
                              <BookmarkPlus size={13} aria-hidden="true" />
                              追踪
                            </a>}
                        <button
                          type="button"
                          className={actionStyles.shareButton}
                          onClick={() => shareHomepageItem(displayItem)}
                          aria-label={`分享：${item.title}`}
                          title={sourceLinkUnavailable ? "原文链接待更新，暂不能分享该失效来源" : "分享这条情报"}
                          disabled={sourceLinkUnavailable}
                        >
                          <Share2 size={13} aria-hidden="true" />
                          分享
                        </button>
                        {canonicalResearchReady ? <Link
                          href={buildResearchInvestigationHref(item.id)}
                          title="把当前情报与关联来源带入深度研究上下文"
                        >
                          <Bot size={13} aria-hidden="true" />
                          深研此条
                        </Link> : <span title="这条增量尚未进入常规事件归档；可先查看原文、追踪、分享或收藏。">增量待归档后可深研</span>}
                      </div>
                    </div>

                    {hero ? (
                      <div className={styles.signalVisual} aria-hidden="true">
                        <span>{item.sector}</span>
                        <strong>情报</strong>
                        <small>INTELLIGENCE</small>
                      </div>
                    ) : major ? (
                      <div className={polishStyles.majorSignal}>
                        <span>{item.sector}</span>
                        <strong>{item.importance}</strong>
                        <small>重要度 · {eventTypeLabel(item)}</small>
                      </div>
                    ) : null}
                  </article>
                );
              })
            ) : (
              <div className={styles.emptyState}>
                {venture ? <>
                  <strong>{(isFetching && !isLive) || reviewedRss.loading ? "正在加载机构动态" : "当前筛选下没有匹配的机构动态"}</strong>
                  <p>可切换到机构研究或科创板持股，查询历史披露。</p>
                  <button type="button" onClick={() => updateReader({ q: "", region: "", quality: "" })}>清除动态筛选</button>
                </> : innovation ? <>
                  <strong>{isFetching && !isLive ? "正在加载科创动态" : "当前筛选条件下暂无匹配"}</strong>
                  <p>可查看企业跟踪档案和最近核查记录。尚无新披露时，会保留已有资料。</p>
                  <Link href="/innovation-capital/#prelisting-collection-summary">查看 42 家跟踪情况 →</Link>
                </> : <><strong>{channel === "rss" && rssTotal === 0 ? "尚无已收录的 RSS 文章" : channel === "business" ? "暂无符合筛选条件的商业文章" : channel === "focus" ? "暂未发现符合你重点信号的近期更新" : "当前频道没有匹配情报"}</strong>
                <p>{channel === "rss" && rssTotal === 0 ? "通过筛选或人工确认的文章将在发布后显示。" : channel === "focus" ? "沿用本浏览器的追踪、分享、收藏／稍后读记录。可先关注赛道或保存相关文章；不会用随机高分新闻填充重点。" : "可以切换频道、地区，或清空搜索条件。"}</p></>}
              </div>
            )}
          </div>

          {dismissedNotice ? (
            <div className={preferenceStyles.preferenceNotice} role="status">
              <span>
                已隐藏“{compactSummary(dismissedNotice.title, 44)}”，并降低「{dismissedNotice.sector}」类似内容权重。
              </span>
              <button
                type="button"
                onClick={() => {
                  undoDismissHomepageEvent(dismissedNotice.eventId, dismissedNotice.sector);
                  setDismissedNotice(null);
                }}
              >
                撤销
              </button>
            </div>
          ) : null}

          {displayedArticles.length < visibleArticles.length ? (
            <button
              type="button"
              className={styles.loadMore}
              onClick={() => reader ? updateReader({ shown: String(feedLimit + FEED_BATCH) })
                : setFeedLimit((current) => channel === "focus"
                ? Math.max(current, HOMEPAGE_FOCUS_POLICY.pageSize) + HOMEPAGE_FOCUS_POLICY.pageSize : current + FEED_BATCH)}
            >
              {channel === "focus" ? "加载更多重点（每批 24 个事件）" : "继续加载下一批情报"}
            </button>
          ) : null}
        </main>

        <aside className={styles.rightRail} aria-label="猜你喜欢｜你可能错过的重要信号">
          {innovation && <section className={styles.railPanel}>
            <header><span>INNOVATION</span><strong>项目与机构</strong></header>
            <div className={styles.researchLinks}>
              <Link href="/innovation-capital/#project-reserves">六家券商 · 项目储备</Link>
              <Link href="/innovation-capital/#listing-lifecycle-view">上市进程与监管材料</Link>
              <Link href="/innovation-capital/investors/#directory">投资机构与历史项目</Link>
              <Link href="/innovation-capital/investors/intelligence/">机构投资情报</Link>
            </div>
          </section>}
          <section className={styles.railPanel}>
            <header>
              <span>YOU MAY HAVE MISSED</span>
              <strong>猜你喜欢 · 全站推荐</strong>
            </header>
            <ol className={styles.signalList}>
              {discoverySignals.map((item, index) => (
                <li key={item.id}>
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <div>
                    <SourceArticleLink href={item.source.url}>
                      {item.title}
                    </SourceArticleLink>
                    <small>{item.sector} · 重要度 {item.importance}</small>
                  </div>
                </li>
              ))}
            </ol>
          </section>

          <section className={styles.railPanel}>
            <header>
              <span>SECTOR PULSE</span>
              <strong>热门赛道</strong>
            </header>
            <div className={styles.sectorPulse}>
              {sectorTrends.map(([sector, count]) => (
                <button
                  type="button"
                  key={sector}
                  onClick={() => {
                    setQuery(sector);
                    changeChannel("recommend");
                    scrollHome();
                  }}
                >
                  <span>{sector}</span>
                  <strong>{count}</strong>
                </button>
              ))}
            </div>
          </section>

          <section className={`${styles.railPanel} ${styles.railMetrics}`}>
            <header>
              <span>TODAY</span>
              <strong>今日数据</strong>
            </header>
            <dl>
              <div><dt>事件</dt><dd>{todayArticleCount}</dd></div>
              <div><dt>新收录</dt><dd>{newArticleCount}</dd></div>
              <div><dt>原文链接</dt><dd>{bootstrap.sourceCount}</dd></div>
              <div><dt>平台</dt><dd>{bootstrap.platformCount}</dd></div>
            </dl>
          </section>
        </aside>
      </div>}

      <nav
        className={`${styles.mobileBottomNav} ${polishStyles.mobileBottomNav}`}
        aria-label="移动端快捷导航"
      >
        <button
          type="button"
          className={channel === "recommend" ? styles.mobileNavActive : ""}
          onClick={() => {
            changeChannel("recommend");
            scrollHome();
          }}
        >
          首页
        </button>
        <button
          type="button"
          className={channel === "follow" ? styles.mobileNavActive : ""}
          onClick={() => {
            changeChannel("follow");
            scrollHome();
          }}
        >
          关注流
        </button>
        <button
          type="button"
          className={channel === "latest" ? styles.mobileNavActive : ""}
          onClick={() => {
            changeChannel("latest");
            scrollHome();
          }}
        >
          快讯
        </button>
        <Link href="/research-agent">研究</Link>
        <Link href="/favorites">我的</Link>
      </nav>
    </section>
  );
}
