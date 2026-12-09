import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { CENA_RSS_SOURCE_ID, projectOfficialWebsiteRss, websiteRssPublishedAt } from "../lib/official-website-rss";
import type { LiveIntelligenceEvent } from "../lib/use-articles";
import { isBusinessRssArticle } from "../lib/automatic-rss";
import { homepageEventKey, homepageFavoriteId, isHomepageEventDismissed } from "../lib/homepage-recommendation";

const now=Date.parse("2026-12-09T12:00:00Z");
const tracks=["AI / AGI","机器人","半导体"];
function article(overrides: Partial<LiveIntelligenceEvent> = {}): LiveIntelligenceEvent {
  const source = {
    name: "电子信息产业网", level: "媒体报道" as const, platform: "专业媒体",
    url: "https://www.cena.com.cn/ia/20261208/12345.html",
    publisherRssPublishedAt: "2026-12-08T06:27:34+00:00",
    publisherDateEvidence: "rss-timezone-and-original-local-minute",
  };
  return {id:"article-cena-example",sourceId:CENA_RSS_SOURCE_ID,title:"某企业发布人工智能技术产品",
    summary:"完整内容见原文。",type:"产品发布",region:"中国",sector:"AI / AGI",
    company:"某企业",publishedAt:"2026-12-08",importance:50,source,...overrides};
}
const project=(rows: LiveIntelligenceEvent[], wechat: LiveIntelligenceEvent[] = [], enabled=tracks) =>
  projectOfficialWebsiteRss(rows,wechat,enabled,now);

test("verified website RSS retains the canonical identity, evidence and media grade",()=>{
  const item=article();
  assert.equal(websiteRssPublishedAt(item),"2026-12-08T06:27:34+00:00");
  assert.equal(project([item])[0],item);
  assert.equal(homepageEventKey(project([item])[0]),homepageEventKey(item));
  assert.equal(homepageFavoriteId(project([item])[0]),homepageFavoriteId(item));
  assert.equal(isBusinessRssArticle(project([item])[0]),false);
  assert.equal(isHomepageEventDismissed(project([item])[0],{schemaVersion:1,followedSectors:[],dismissedEventIds:[homepageEventKey(item)],sectorDislikes:{}}),true);
});

test("only the explicit published source and complete original-time evidence qualify",()=>{
  const item=article();
  for (const changed of [
    article({sourceId:"generic-media"}),
    article({qualityStatus:"低可信"}),
    article({sector:"商业"}),
    article({source:{...item.source,url:"https://other.example/ia/20261208/12345.html"}}),
    article({source:{...item.source,url:item.source.url+"?x=1"}}),
    article({source:{name:item.source.name,url:item.source.url,level:"媒体报道",platform:"专业媒体"}}),
    article({source:{...item.source,level:"官方披露"}}),
  ]) assert.deepEqual(project([changed]),[]);
  const noZone={...item,source:{...item.source,publisherRssPublishedAt:"2026-12-08T14:27:34"}};
  assert.deepEqual(project([noZone]),[]);
});

test("freshness and enabled track are independent of the public archive retention window",()=>{
  const item=article();
  assert.deepEqual(project([item],[],["半导体"]),[]);
  assert.deepEqual(projectOfficialWebsiteRss([item],[],tracks,now+8*86400000),[]);
  assert.deepEqual(projectOfficialWebsiteRss([item],[],tracks,now-2*86400000),[]);
  assert.deepEqual(projectOfficialWebsiteRss([item],[],tracks,NaN),[]);
});

test("duplicate material and exact title are held without mutating WeChat records",()=>{
  const item=article();
  const wechat=article({id:"wechat-other",sourceId:"wechat-rss-automatic",source:{name:"公众号",level:"待交叉验证",url:"https://mp.weixin.qq.com/s/sample"},publishedAt:"2026-12-08T08:00:00Z"});
  const before=JSON.stringify([item,wechat]);
  assert.deepEqual(project([item],[wechat]),[]);
  assert.equal(JSON.stringify([item,wechat]),before);
  const second=article({id:"new-duplicate",source:{...item.source,url:"https://www.cena.com.cn/ia/20261208/12346.html"}});
  assert.equal(project([item,second]).length,1);
  assert.equal(project([item],[{...wechat,title:"不相同的产业活动报道"}]).length,1);
});

test("homepage routes website RSS to both intended channels and retains separate provenance",()=>{
  const component=readFileSync(new URL("../components/homepage-news-feed.tsx",import.meta.url),"utf8");
  const page=readFileSync(new URL("../app/page.tsx",import.meta.url),"utf8");
  assert.match(component,/channelId === "rss"\) return isReviewedRssArticle\(item\) \|\| websiteRssIds.has\(item.id\)/u);
  assert.match(component,/isInnovationReviewedRssArticle\(item\) \|\| websiteRssIds.has\(item.id\)/u);
  assert.match(component,/channelId === "business"\) return isBusinessRssArticle\(item\)/u);
  assert.match(component,/官网 RSS · 自动筛选 · 媒体报道/u);
  assert.match(component,/isHomepageEventDismissed\(item, preferences\)/u);
  assert.match(component,/官网 RSS \{websiteRssArticles.length\} 篇/u);
  assert.match(page,/websiteRssFirstPaint = projectOfficialWebsiteRss/u);
});
