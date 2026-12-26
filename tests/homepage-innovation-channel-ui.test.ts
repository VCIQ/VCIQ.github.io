import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { matchesBusinessArchiveText } from "../lib/business-archive-projection";

const component = fs.readFileSync(
  new URL("../components/homepage-news-feed.tsx", import.meta.url),
  "utf8",
);
const page = fs.readFileSync(
  new URL("../app/page.tsx", import.meta.url),
  "utf8",
);
const packageJson = fs.readFileSync(
  new URL("../package.json", import.meta.url),
  "utf8",
);

test("homepage places innovation between latest and AI / AGI", () => {
  const latest = component.indexOf('{ id: "latest", label: "快讯" }');
  const innovation = component.indexOf('{ id: "innovation", label: "科创" }');
  const ai = component.indexOf('{ id: "ai", label: "AI / AGI"');
  assert.ok(latest >= 0);
  assert.ok(innovation > latest);
  assert.ok(ai > innovation);
});

test("innovation homepage channel uses projection membership instead of keyword-only admission", () => {
  assert.match(component, /matchesHomepageInnovationCapitalChannel/);
  assert.match(component, /buildHomepageInnovationCapitalIndex/);
  assert.match(component, /homepageInnovationCapitalAnnotation/);
  assert.match(component, /\{ id: "innovation", label: "科创" \}/u);
  assert.doesNotMatch(
    component,
    /\{ id: "innovation", label: "科创", keywords:/u,
  );
  assert.match(component, /重点券商项目、上市生命周期、硬科技投资机构和成熟期候选/u);
  assert.match(component, /未核验证据不会自动推断辅导券商或上市板块/u);
});

test("innovation cards expose auditable context and research navigation", () => {
  assert.match(component, /科创关联/u);
  assert.match(component, /科创优先度/u);
  assert.match(component, /一级证据/u);
  assert.match(component, /可信来源/u);
  assert.match(component, /发现证据/u);
  assert.match(component, /object\.broker/u);
  assert.match(component, /查看科创项目/u);
  assert.match(component, /href="\/innovation-capital\//u);
});

test("homepage server bootstrap includes innovation events outside ordinary tracked-sector aliases", () => {
  assert.match(page, /buildHomepageInnovationCapitalIndex/);
  assert.match(page, /matchesHomepageInnovationCapitalChannel/);
  assert.match(page, /rawInnovationCapitalFeed/);
  assert.match(page, /innovationCapitalFeed:/);
});

test("site builds regenerate the lightweight innovation projection", () => {
  assert.match(packageJson, /build:innovation-capital-feed/u);
  assert.match(packageJson, /build-innovation-capital-feed\.ts/u);
  assert.match(
    packageJson,
    /build:innovation-capital-feed && npm run build:search-index/u,
  );
});

test("homepage removes the legacy WeChat lead section while retaining RSS channels", () => {
  assert.doesNotMatch(component, /ReviewedWechatSection|reviewedWechatMedia|微信公众号线索/u);
  assert.doesNotMatch(page, /rawWechatMedia|reviewedWechatMedia|parseInnovationWechatMedia/u);
  assert.match(component, /useRssChannel\(initialRssChannel, rssTracks,/u);
  assert.match(component, /innovationRssChannelArticles\(standardBase, reviewedRss\.snapshot\.items\)/u);
  assert.match(component, /channel === "rss" \? rssArticles/u);
  assert.match(component, /channel === "rss" \? rssArticles : channel === "business" \? businessArticles/u);
  assert.match(component, /\[\s*\.\.\.businessRssArticles,\s*\.\.\.businessArchiveArticles,\s*\.\.\.websiteResearchArticles\s*\]/u);
  assert.match(component, /sourceArticles\.filter\(item => item\.qualityStatus === "低可信"\)/u);
  assert.match(component, /useWebsiteResearchLinks\(channel === "business", rssTracks, clockMs\)/u);
  assert.match(component, /item.sourceId === WEBSITE_RESEARCH_SOURCE && websiteResearchIds.has\(item.id\)/u);
  assert.match(component, /projectBusinessArchiveWithRetention\(trustedArticles, rssTracks, clockMs \?\? Date\.parse\(archiveGeneratedAt\), sourceArticles\)/u);
  assert.match(component, /channelId === "business"\) return isBusinessRssArticle\(item\) \|\| businessArchiveIds\.has\(item\.id\)/u);
  assert.match(page, /projectBusinessArchiveWithRetention\(activeArticles, rssTracks, Date\.parse\(snapshot\.generatedAt\), snapshot\.articles\)/u);
  assert.match(page, /initialRssChannel=\{rssChannelBootstrap\(reviewedRssFeed, automaticRssFeed\)\}/u);
});


test("business archive editorial notes feed card, tracking, favorite and share without changing scoring input",()=>{
  assert.match(component,/businessArchivePresentation\(item, businessArchiveIds\)/u);
  assert.match(component,/homepageEventSummary\(displayItem\)/u);
  assert.match(component,/homepageFeedFavoriteInput\(displayItem\)/u);
  assert.match(component,/trackingHref\(displayItem\)/u);
  assert.match(component,/shareHomepageItem\(displayItem\)/u);
  assert.match(component,/personalizedHomepageRecommendationScore\(item, preferences, favoriteProfile\)/u);
  assert.match(component,/presentation\.author/u);
});

test("Business defers the review module without dropping the server archive or rendering an empty count during load", () => {
  assert.ok(!component.includes('from "@/lib/business-archive-projection"'));
  assert.ok(component.includes('if (channel !== "business" || businessArchive) return;'));
  assert.ok(component.includes('void import("@/lib/business-archive-projection")'));
  assert.ok(component.includes('if (active) setBusinessArchive(module)'));
  assert.ok(component.includes('[channel, businessArchive, trustedArticles, rssTracks, clockMs, archiveGeneratedAt, sourceArticles, businessRssArticles]'));
  assert.ok(component.includes('正在加载经营分析'));
  assert.ok(component.includes('经营分析加载失败'));
  assert.ok(page.includes("businessArchiveFirstPaint,"));
});

test("Business searches visible labels, credits and Chinese notes only on projected cards", () => {
  const scott = "professional-media-cmswire-6780dcf34fb42412";
  const wps = "leiphone-7aee1044440c7dc8";
  const billing = "professional-media-computerworld-6a1f5c3a804c7a85";
  const ids = new Set([scott, wps, billing]);
  for (const query of ["跨部门决策权", "scott clark", "一次解决率"]) {
    assert.equal(matchesBusinessArchiveText(scott, ids, query), true);
    assert.equal(matchesBusinessArchiveText(wps, ids, query), false);
    assert.equal(matchesBusinessArchiveText(scott, new Set(), query), false);
  }
  assert.equal(matchesBusinessArchiveText(wps, ids, "张嘉敏"), true);
  assert.equal(matchesBusinessArchiveText(billing, ids, "计费模式"), true);
  assert.equal(matchesBusinessArchiveText("other", new Set(["other"]), "跨部门"), false);
  assert.equal(matchesBusinessArchiveText(scott, ids, ""), false);
  const start = component.indexOf("const ranked = base");
  const end = component.indexOf(".sort((left, right)", start);
  assert.ok(start > 0 && end > start);
  const filters = component.slice(start, end);
  assert.ok(filters.indexOf("matchesChannel(") >= 0);
  assert.ok(filters.indexOf("itemSearchText(item).includes(normalizedQuery)") > filters.indexOf("matchesChannel("));
  assert.ok(filters.includes('channel === "business" && businessArchive?.matchesBusinessArchiveText(item.id, businessArchiveIds, normalizedQuery)'));
});
