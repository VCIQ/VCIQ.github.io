import test from "node:test";
import assert from "node:assert/strict";
import { WEBSITE_RESEARCH_SOURCE, websiteResearchId, websiteResearchHash, websiteResearchTitleHash, projectWebsiteResearchLinks, previewWebsiteResearchBusiness, type WebsiteResearchTrust } from "../lib/website-research-links";
import { parseReviewedRssFeed } from "../lib/reviewed-rss";
import { isBusinessRssArticle } from "../lib/automatic-rss";
import { personalizedHomepageRecommendationScore, buildHomepageFavoriteAffinityProfile } from "../lib/homepage-recommendation";
import { EMPTY_HOMEPAGE_PREFERENCES } from "../lib/homepage-preferences";
import type { LiveIntelligenceEvent } from "../lib/use-articles";

const now=Date.parse("2026-12-14T02:30:00.000Z");
const origin="https://research.example.org";
const originalTitle="Independent synthetic report about operating costs";
function event(id:string,url:string,title:string):LiveIntelligenceEvent{
 return {id,title,summary:"",type:"商业进展",region:"全球",sector:"商业模式创新",company:"",publishedAt:"2026-12-10",importance:70,source:{name:"Fixture",url,level:"待交叉验证"}};
}
async function fixture(){
 const href=origin+"/reports/operating-costs";
 const item={id:await websiteResearchId(href),revision:1,href,label:"企业经营成本研究",publisher:"Example Research",publicationDate:"2026-12-10",track:"商业模式创新"};
 const items=[item],tombstones:unknown[]=[];
 const contentHash=await websiteResearchHash({items,tombstones});
 const feed={schemaVersion:1,source:WEBSITE_RESEARCH_SOURCE,generatedAt:"2026-12-13T12:00:00.000Z",contentHash,items,tombstones};
 const approval={id:item.id,revision:1,itemHash:await websiteResearchHash(item),decision:"approved-link-only" as const,qualityDecision:"passed" as const,qualityPolicyVersion:"fixture-gate",sourceTitleHash:await websiteResearchTitleHash(originalTitle),checkedAt:"2026-12-13T10:00:00.000Z",expiresAt:"2026-12-16T00:00:00.000Z",importance:75,qualityScore:80};
 const trust:WebsiteResearchTrust={enabled:true,expectedContentHash:contentHash,qualityPolicyVersion:"fixture-gate",allowedOrigins:[origin],approvals:[approval],withdrawnIds:[],withdrawnUrls:[]};
 const input={archive:[] as LiveIntelligenceEvent[],automatic:[] as LiveIntelligenceEvent[],reviewed:[] as LiveIntelligenceEvent[],enabledTracks:["商业模式创新","新消费"],nowMs:now,preferences:EMPTY_HOMEPAGE_PREFERENCES,favoriteProfile:buildHomepageFavoriteAffinityProfile([])};
 return {item,feed,trust,input,approval};
}
test("default disabled and missing independent authorization admit nothing",async()=>{
 const f=await fixture();
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,{...f.trust,enabled:false},f.input),[]);
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,{...f.trust,approvals:[]},f.input),[]);
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,{...f.trust,allowedOrigins:[]},f.input),[]);
});
test("independent approval projects one day-precision external link, not WeChat",async()=>{
 const f=await fixture(),rows=await projectWebsiteResearchLinks(f.feed,f.trust,f.input);
 assert.equal(rows.length,1);assert.equal(rows[0].id,f.item.id);assert.equal(rows[0].source.url,f.item.href);
 assert.equal(rows[0].publishedAt,"2026-12-10");assert.equal(rows[0].publicationTimePrecision,"day");assert.equal(rows[0].summary,"");assert.equal(rows[0].source.level,"待交叉验证");assert.equal(isBusinessRssArticle(rows[0]),false);
 assert.throws(()=>parseReviewedRssFeed(f.feed),/RSS/);
 assert.throws(()=>parseReviewedRssFeed({schemaVersion:1,source:"wechat-rss-editorial",generatedAt:f.feed.generatedAt,contentHash:"0".repeat(64),tombstones:[],items:[{id:"rss-"+"0".repeat(24),revision:1,title:f.item.label,summary:"",href:f.item.href,source:f.item.publisher,publishedAt:f.feed.generatedAt,track:"商业模式创新",eventType:"",innovation:false}]},new Set(["商业模式创新"])),/URL/);
});
test("snapshot, identity and exact public-field contract reject tampering",async()=>{
 const f=await fixture();
 for(const mutate of [(x:typeof f.feed)=>{x.items[0].label="另一个主题";},(x:typeof f.feed)=>{x.items[0].href=origin+"/reports/other";},(x:typeof f.feed)=>{x.items[0].href="https://mp.weixin.qq.com/s/abc";},(x:typeof f.feed)=>{Object.assign(x.items[0],{summary:"unauthorized"});},(x:typeof f.feed)=>{x.contentHash="0".repeat(64);}]){const x=structuredClone(f.feed);mutate(x);await assert.rejects(projectWebsiteResearchLinks(x,f.trust,f.input));}
 const wrong={...f.item,id:"website-research-"+"0".repeat(24)};
 const items=[wrong],contentHash=await websiteResearchHash({items,tombstones:[]});
 await assert.rejects(projectWebsiteResearchLinks({...f.feed,items,contentHash},{...f.trust,expectedContentHash:contentHash},f.input),/identity/);
});
test("expired, held, revoked, changed revision and invalid quality receipts cannot be rescued",async()=>{
 const f=await fixture();
 for(const a of [{...f.approval,expiresAt:"2026-12-13T00:00:00.000Z"},{...f.approval,decision:"revoked" as const},{...f.approval,qualityDecision:"held" as const},{...f.approval,revision:2},{...f.approval,qualityPolicyVersion:"other"},{...f.approval,itemHash:"f".repeat(64)},{...f.approval,qualityScore:101}]){
 const input={...f.input,preferences:{...f.input.preferences,followedSectors:["商业模式创新"]}};
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,{...f.trust,approvals:[a]},input),[]);
 }
});
test("archive, automatic and manual overlap, URL withdrawal and explicit dismissal hold the link",async()=>{
 const f=await fixture();
 for(const layer of ["archive","automatic","reviewed"] as const){const input={...f.input,[layer]:[event("existing",f.item.href+"?utm_source=fixture","Other title")]};assert.deepEqual(await projectWebsiteResearchLinks(f.feed,f.trust,input),[]);}
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,f.trust,{...f.input,archive:[event("title","https://other.example.org/report/a",originalTitle)]}),[]);
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,{...f.trust,withdrawnIds:[f.item.id]},f.input),[]);
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,{...f.trust,withdrawnUrls:[f.item.href]},f.input),[]);
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,f.trust,{...f.input,preferences:{...f.input.preferences,dismissedEventIds:[f.item.id]}}),[]);
 const tombstones=[{id:f.item.id,revision:2,withdrawn:true}];
 const contentHash=await websiteResearchHash({items:f.feed.items,tombstones});
 await assert.rejects(projectWebsiteResearchLinks({...f.feed,tombstones,contentHash},{...f.trust,expectedContentHash:contentHash},f.input),/duplicate/);
});
test("business interest and conservative seven-day window control admission",async()=>{
 const f=await fixture();
 assert.deepEqual(await projectWebsiteResearchLinks(f.feed,f.trust,{...f.input,enabledTracks:[]}),[]);
 for(const day of ["2026-12-07","2026-12-05","2026-12-14","2026-12-20"]){
   const item={...f.item,publicationDate:day},items=[item],contentHash=await websiteResearchHash({items,tombstones:[]});
   assert.deepEqual(await projectWebsiteResearchLinks({...f.feed,items,contentHash},{...f.trust,expectedContentHash:contentHash,approvals:[{...f.approval,itemHash:await websiteResearchHash(item)}]},f.input),[]);
 }
});
test("business preview preserves WeChat identity and reuses actual preference scoring",async()=>{
 const f=await fixture();
 const wechat={...event("rss-fixture","https://mp.weixin.qq.com/s/fixture","Existing commercial fixture"),reviewedRss:{innovation:false},rssSelection:"automatic" as const};
 const input={...f.input,automatic:[wechat],preferences:{...f.input.preferences,followedSectors:["商业模式创新"]}};
 const before=JSON.stringify(wechat),rows=await previewWebsiteResearchBusiness(f.feed,f.trust,input);
 assert.equal(rows.length,2);assert.equal(JSON.stringify(wechat),before);assert.equal(rows[1],wechat);
 assert.ok(personalizedHomepageRecommendationScore(rows[0],input.preferences,input.favoriteProfile)>personalizedHomepageRecommendationScore(rows[0],f.input.preferences,f.input.favoriteProfile));
 assert.ok(personalizedHomepageRecommendationScore(rows[0],input.preferences,input.favoriteProfile)>personalizedHomepageRecommendationScore(wechat,input.preferences,input.favoriteProfile));
 assert.deepEqual(await previewWebsiteResearchBusiness(f.feed,{...f.trust,enabled:false},input),[wechat]);
});
