import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import test from "node:test";
import { AUTOMATIC_RSS_SOURCE, businessRssItems, combinedRssItems, innovationRssChannelArticles, isBusinessRssArticle, isBusinessRssCrossArticle, mergeRssChannelArticles,
  parseAutomaticRssFeed, rssChannelBootstrap, rssChannelItemToArticle, rssSelectionLabel,
  verifyAutomaticRssFeed, type AutomaticRssFeed } from "../lib/automatic-rss";
import { type ReviewedRssFeed, type ReviewedRssItem } from "../lib/reviewed-rss";
import { baseHomepageRecommendationScore, personalizedHomepageRecommendationScore,
  buildHomepageFavoriteAffinityProfile } from "../lib/homepage-recommendation";
import { admitHomepageEvents } from "../lib/homepage-publication-quality";

const tracks = ["AI / AGI", "新材料"];
function item(key = "one", extra: Partial<ReviewedRssItem> = {}): ReviewedRssItem {
  const href = `https://mp.weixin.qq.com/s/${key}`;
  return { id: `rss-${createHash("sha256").update(href).digest("hex").slice(0, 24)}`, revision: 1,
    title: "合成材料技术进展", summary: "", href, source: "合成公众号", publishedAt: "2026-12-07T01:00:00.000Z",
    track: "新材料", eventType: "Technology", innovation: true, ...extra };
}
const stable = (value: unknown): string => Array.isArray(value) ? `[${value.map(stable).join(",")}]`
  : value && typeof value === "object" ? `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${stable((value as Record<string, unknown>)[key])}`).join(",")}}` : JSON.stringify(value);
function automatic(items = [item()]): AutomaticRssFeed {
  return { schemaVersion: 1, source: AUTOMATIC_RSS_SOURCE, generatedAt: "2026-12-07T02:00:00.000Z",
    contentHash: createHash("sha256").update(stable({ items, tombstones: [] })).digest("hex"), items, tombstones: [] };
}
function manual(items: ReviewedRssItem[] = []): ReviewedRssFeed {
  return { ...automatic(items), source: "wechat-rss-editorial" };
}

test("Business keeps independently reviewed history through RSS rotation and honors a withdrawal before the next automatic response", () => {
  const retained = item("retained", { track: "商业", innovation: false, publishedAt: "2026-11-01T01:00:00.000Z" });
  const revision = { ...retained, revision: 2, title: "新修订的企业经营案例" };
  const rolling = item("rolling", { track: "商业", innovation: false });
  const fresh = Array.from({ length: 36 }, (_, index) => item("replacement-" + index));
  const rotated = automatic(fresh);
  const approved = manual([retained]);
  const firstPaint = rssChannelBootstrap(approved, rotated).items;
  assert.ok(firstPaint.every(row => row.id !== retained.id));
  assert.deepEqual(businessRssItems(approved, firstPaint).map(row => row.id), [retained.id]);

  const before = combinedRssItems(approved, automatic([rolling, retained]));
  assert.deepEqual(businessRssItems(approved, before).map(row => row.id), [rolling.id, retained.id]);
  const revised = businessRssItems(manual([revision]), before).find(row => row.id === retained.id);
  assert.equal(revised?.revision, 2);
  assert.equal(revised?.href, retained.href);
  assert.equal(revised?.publishedAt, retained.publishedAt);
  assert.equal(revised?.selection, "manual");

  const withdrawn = manual();
  withdrawn.tombstones = [{ id: retained.id, revision: 3, withdrawn: true }];
  const staleAutomatic = combinedRssItems(manual(), automatic([rolling, retained]));
  assert.deepEqual(businessRssItems(withdrawn, staleAutomatic).map(row => row.id), [rolling.id]);
  assert.deepEqual(businessRssItems(withdrawn, combinedRssItems(withdrawn, rotated)), []);
  assert.equal(rssChannelBootstrap(approved, rotated).automaticCount, 36);
});

test("automatic source accepts enabled tracks with the same exact public fields and hash", async () => {
  assert.deepEqual(await verifyAutomaticRssFeed(automatic(), tracks), automatic());
  for (const invalid of [{ ...automatic(), source: "wechat-rss-editorial" }, { ...automatic(), private: true },
    automatic([item("one", { track: "token=private" })]), { ...automatic(), tombstones: [{ id: item().id, revision: 2, withdrawn: true }] }]) {
    assert.throws(() => parseAutomaticRssFeed(invalid, tracks));
  }
  await assert.rejects(verifyAutomaticRssFeed({ ...automatic(), contentHash: "0".repeat(64) }, tracks), /hash/);
  const withWrongId = automatic([item("one", { id: "rss-" + "a".repeat(24) })]);
  await assert.rejects(verifyAutomaticRssFeed(withWrongId, tracks), /ID/);
});

test("historical public track names remain readable after a track is removed", async () => {
  const historical = automatic([item("one", { track: "曾启用赛道" })]);
  assert.deepEqual(await verifyAutomaticRssFeed(historical, []), historical);
});

test("manual URL/ID overrides and withdrawals suppress the same automatic article", () => {
  const reviewed = manual([item("one", { summary: "人工摘要", innovation: false })]);
  reviewed.tombstones = [{ id: item("withdrawn").id, revision: 3, withdrawn: true }];
  const generated = automatic([item(), item("withdrawn"), item("new")]);
  const before = JSON.stringify([reviewed, generated]);
  const combined = combinedRssItems(reviewed, generated);
  assert.equal(combined.length, 2);
  assert.equal(combined.find((row) => row.id === item().id)?.selection, "manual");
  assert.equal(combined.find((row) => row.id === item().id)?.summary, "人工摘要");
  assert.equal(combined.find((row) => row.id === item().id)?.innovation, false);
  assert.equal(combined.some((row) => row.id === item("withdrawn").id), false);
  assert.equal(JSON.stringify([reviewed, generated]), before);
});

test("automatic cards never acquire manual curation, tracking or fact-verification bonuses", () => {
  const article = rssChannelItemToArticle({ ...item(), selection: "automatic" });
  const reviewed = rssChannelItemToArticle({ ...item(), selection: "manual" });
  assert.equal(article.curated, false);
  assert.deepEqual(article.matchedTrackingTerms, []);
  assert.equal(article.company, "");
  assert.deepEqual(article.mentionedCompanies, []);
  assert.equal(article.source.level, "待交叉验证");
  assert.equal(rssSelectionLabel(article), "自动筛选");
  assert.equal(rssSelectionLabel(reviewed), "人工确认");
  assert.ok(baseHomepageRecommendationScore(article) < baseHomepageRecommendationScore(reviewed));
});

test("refresh removes expired automatic-only rows but preserves canonical source records", () => {
  const autoItem = { ...item(), selection: "automatic" as const };
  const initial = mergeRssChannelArticles([], [autoItem]);
  assert.equal(mergeRssChannelArticles(initial, []).length, 0);
  const canonical = { ...initial[0], id: "official", sourceId: "official", title: "原始标题", curated: false };
  const merged = mergeRssChannelArticles([canonical], [autoItem]);
  assert.equal(merged[0].title, "原始标题");
  assert.equal(merged[0].curated, false);
  const cleared = mergeRssChannelArticles(merged, []);
  assert.equal(cleared.length, 1);
  assert.equal(cleared[0].reviewedRss, undefined);
  assert.equal(cleared[0].rssSelection, undefined);
});

test("innovation projection uses the same selected metadata and keeps unrelated original events", () => {
  const approved = { ...item(), selection: "automatic" as const };
  const excluded = { ...item("excluded", { innovation: false }), selection: "automatic" as const };
  const projected = innovationRssChannelArticles([], [approved, excluded]);
  assert.deepEqual(projected, [rssChannelItemToArticle(approved)]);
  assert.equal(projected[0].curated, false);
});

test("combined bootstrap is bounded after manual decisions and counts ownership accurately", () => {
  const auto = automatic(Array.from({ length: 40 }, (_, index) => item(`story-${index}`)));
  const reviewed = manual([item("story-0")]);
  reviewed.tombstones = [{ id: item("story-1").id, revision: 2, withdrawn: true }];
  const value = rssChannelBootstrap(reviewed, auto);
  assert.equal(value.items.length, 24);
  assert.equal(value.totalCount, 39);
  assert.equal(value.manualCount, 1);
  assert.equal(value.automaticCount, 38);
  assert.equal(JSON.stringify(value).includes("tombstones"), false);
});

test("automatic RSS reuses preference weights and public quality rejection", () => {
  const article = rssChannelItemToArticle({ ...item(), selection: "automatic" });
  const profile = buildHomepageFavoriteAffinityProfile([]);
  const base = { schemaVersion: 1 as const, followedSectors: [], dismissedEventIds: [], sectorDislikes: {} };
  assert.ok(personalizedHomepageRecommendationScore(article, { ...base, followedSectors: ["新材料"] }, profile)
    > personalizedHomepageRecommendationScore(article, base, profile));
  assert.deepEqual(admitHomepageEvents([{ ...article, title: "A股收评：市场全天缩量" }]), []);
});

test("committed automatic feed validates at any real count using current public track registry", async () => {
  const config = JSON.parse(readFileSync(new URL("../config/user_tracking.json", import.meta.url), "utf8"));
  const allowed = config.tracks.filter((row: { enabled: boolean }) => row.enabled).map((row: { name: string }) => row.name);
  const committed = JSON.parse(readFileSync(new URL("../public/data/automatic-rss.json", import.meta.url), "utf8"));
  assert.deepEqual(await verifyAutomaticRssFeed(committed, allowed), committed);
});

test("homepage exposes recommendation/latest and refreshes both ownership feeds atomically", () => {
  const component = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
  const hook = readFileSync(new URL("../components/use-rss-channel.ts", import.meta.url), "utf8");
  assert.match(component, /useState<"recommend" \| "latest">\("recommend"\)/);
  assert.match(component, /aria-label="RSS 排序"/);
  assert.match(component, /channel === "rss" && rssSort === "recommend"/);
  assert.match(component, /rssSelectionLabel\(item\)/);
  assert.match(hook, /const \[manual, automatic\] = await Promise\.allSettled/);
  assert.match(hook, /manual.status === "fulfilled" && automatic.status === "fulfilled"/);
  assert.match(hook, /businessRssItems\(reviewed, snapshot.items\)/);
  assert.match(hook, /rssChannelBootstrap\(manual.value, automatic.value/);
});


test("business channel uses only selected RSS metadata, shares original identity and excludes unrelated technology", async () => {
  const raw = automatic([item("business", { track: "商业", innovation: false }), item("consumer", { track: "新消费", innovation: false }), item("tech")]);
  const selected = combinedRssItems(manual(), await verifyAutomaticRssFeed(raw, tracks));
  const articles = selected.map(rssChannelItemToArticle);
  assert.deepEqual(articles.filter(isBusinessRssArticle).map(row => row.id).sort(), raw.items.filter(row => row.track !== "新材料").map(row => row.id).sort());
  assert.equal(innovationRssChannelArticles([], selected).length, 1);
  const unselected = { ...articles.find(row => row.sector === "商业")!, reviewedRss: undefined };
  assert.equal(isBusinessRssArticle(unselected), false);
  assert.throws(() => parseAutomaticRssFeed(automatic([item("bad", {track: "商业", innovation: true})]), tracks));
  const component = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
  assert.match(component, /\{ id: "rss", label: "RSS" \},\s*\{ id: "business", label: "商业" \}/u);
  assert.match(component, /channelId === "business"\) return isBusinessRssArticle\(item\) \|\| businessArchiveIds\.has\(item\.id\)/u);
  assert.match(component, /useRssChannel\(initialRssChannel, rssTracks, channel === "rss" \|\| channel === "innovation" \|\| channel === "business" \|\| venture\)/u);
});


test("commercial cross-channel pilot is derived from verified automatic corporate-capital evidence only", async () => {
  const strong = item("capital", { source: "华尔街见闻", title: "算力企业的资本开支与债务危机如何影响经营", track: "AI / AGI" });
  const feed = automatic([strong,
    item("one-signal", { source: "华尔街见闻", title: "算力企业资本开支计划最新进展", track: "AI / AGI" }),
    item("other-source", { ...strong, id: item("other-source").id, href: item("other-source").href, source: "其他公众号" }),
    item("noise", { source: "华尔街见闻", title: "网传资本开支收缩与债务危机最新消息", track: "AI / AGI" }),
    item("not-innovation", { source: "华尔街见闻", title: "企业资本开支与债务危机的经营分析", track: "AI / AGI", innovation: false }),
  ]);
  const before = JSON.stringify(feed);
  const verified = await verifyAutomaticRssFeed(feed, tracks);
  const combined = combinedRssItems(manual(), verified);
  const events = combined.map(rssChannelItemToArticle);
  const business = events.filter(isBusinessRssArticle);
  assert.equal(business.length, 1);
  assert.equal(business[0].id, strong.id);
  assert.equal(business[0].source.url, strong.href);
  assert.equal(business[0].sector, strong.track);
  assert.equal(isBusinessRssCrossArticle(business[0]), true);
  assert.equal(business[0].source.level, "待交叉验证");
  assert.equal(business[0].curated, false);
  const unchangedScore = {...business[0], reviewedRss: { innovation: true }};
  assert.equal(baseHomepageRecommendationScore(business[0]), baseHomepageRecommendationScore(unchangedScore));
  assert.ok(innovationRssChannelArticles([], combined).some(row => row.id === strong.id && row.sector === strong.track));
  assert.equal(JSON.stringify(feed), before);
  const notSelected = {...business[0], reviewedRss: undefined};
  assert.equal(isBusinessRssArticle(notSelected), false);
  const manuallySelected = combinedRssItems(manual([strong]), verified);
  assert.equal(isBusinessRssCrossArticle(rssChannelItemToArticle(manuallySelected.find(row=>row.id===strong.id)!)), false);
  const withdrawn = manual();
  withdrawn.tombstones = [{id:strong.id,revision:2,withdrawn:true}];
  assert.equal(combinedRssItems(withdrawn, verified).some(row=>row.id===strong.id), false);
  const base = {...business[0], id:"official",sourceId:"official",title:"原始网站标题"};
  assert.equal(isBusinessRssCrossArticle(mergeRssChannelArticles([base], combined)[0]), true);
  assert.equal(isBusinessRssCrossArticle(mergeRssChannelArticles([base], [])[0]), false);
});
