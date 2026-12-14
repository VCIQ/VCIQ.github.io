/**
 * Offline website-research admission and business-channel preview.
 * This is NOT a reader or writer for the public site. The approval ledger must
 * come from a separately authenticated operator workflow; an untrusted feed
 * cannot approve itself. No source is enabled here.
 */
import type { LiveIntelligenceEvent } from "./use-articles";
import type { HomepagePreferenceState } from "./homepage-preferences";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { isBusinessRssArticle } from "./automatic-rss";
import { isHomepageEventDismissed, personalizedHomepageRecommendationScore, type HomepageFavoriteAffinityProfile } from "./homepage-recommendation";

export const WEBSITE_RESEARCH_SOURCE = "website-research-link-reviewed" as const;
const DAY=86400000, HOUR=3600000;
const TRACKS=new Set(["商业模式创新","新消费"]);
const ID=/^website-research-[a-f0-9]{24}$/u;
const HASH=/^[a-f0-9]{64}$/u;
const MAX_ITEMS=96;
export type ResearchItem={id:string; revision:number; href:string; label:string; publisher:string; publicationDate:string; track:string};
type Tombstone={id:string; revision:number; withdrawn:true};
export type ResearchFeed={schemaVersion:1; source:typeof WEBSITE_RESEARCH_SOURCE; generatedAt:string; contentHash:string; items:ResearchItem[]; tombstones:Tombstone[]};
export type WebsiteResearchApproval={
 id:string; revision:number; itemHash:string;
 decision:"approved-link-only"|"held"|"revoked";
 qualityDecision:"passed"|"held"; qualityPolicyVersion:string;
 /** Hash of normalized original title; kept in the trusted ledger, not the public card. */
 sourceTitleHash:string;
 checkedAt:string; expiresAt:string;
 importance:number; qualityScore:number;
};
export type WebsiteResearchTrust={
 enabled:boolean; expectedContentHash:string; qualityPolicyVersion:string;
 allowedOrigins:readonly string[]; approvals:readonly WebsiteResearchApproval[];
 withdrawnIds:readonly string[]; withdrawnUrls:readonly string[];
};
type BusinessInputs={
 archive:readonly LiveIntelligenceEvent[]; automatic:readonly LiveIntelligenceEvent[];
 reviewed:readonly LiveIntelligenceEvent[]; enabledTracks:readonly string[]; nowMs:number;
 preferences:HomepagePreferenceState; favoriteProfile:HomepageFavoriteAffinityProfile;
};

function exact(value:unknown,keys:readonly string[]):Record<string,unknown>{
 if(!value||typeof value!=="object"||Array.isArray(value)||Object.keys(value).sort().join("|")!==[...keys].sort().join("|"))throw Error("website_research_fields");
 return value as Record<string,unknown>;
}
function text(value:unknown,max:number):string{
 if(typeof value!=="string"||!value||[...value].length>max||value.trim().replace(/\s+/gu," ")!==value||/[<>\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(value)||/(?:\/(?:Users|home|workspace|tmp|private)\/|file:\/\/|(?:cookie|token|password|authorization)\s*[:=])/iu.test(value))throw Error("website_research_text");
 return value;
}
function timestamp(value:unknown):string{
 const s=text(value,40),n=Date.parse(s);
 if(!Number.isFinite(n)||new Date(n).toISOString()!==s)throw Error("website_research_timestamp");
 return s;
}
function date(value:unknown):string{
 const s=text(value,10),n=Date.parse(s+"T00:00:00Z");
 if(!/^\d{4}-\d{2}-\d{2}$/u.test(s)||!Number.isFinite(n)||new Date(n).toISOString().slice(0,10)!==s)throw Error("website_research_date");
 return s;
}
function revision(value:unknown):number{
 if(typeof value!=="number"||!Number.isInteger(value)||value<1||value>2147483647)throw Error("website_research_revision");
 return value;
}
function identifier(value:unknown):string{
 if(typeof value!=="string"||!ID.test(value))throw Error("website_research_id");
 return value;
}
function safeHref(value:unknown):string{
 const s=text(value,1600);
 if(!/^https:\/\/[a-z0-9.-]+\/[A-Za-z0-9_/-]+(?:\.[A-Za-z0-9_-]+)?$/u.test(s)||/[\\?#]/u.test(s))throw Error("website_research_url");
 const u=new URL(s);
 // Require canonical HTTPS article paths, no explicit ports, IP literals,
 // query-based routes, redirects, WeChat, or root/navigation-only paths.
 if(u.href!==s||u.protocol!=="https:"||u.username||u.password||u.port||u.search||u.hash||!u.hostname.includes(".")||/^[0-9.]+$/.test(u.hostname)||u.hostname==="mp.weixin.qq.com"||u.hostname.endsWith(".weixin.qq.com")||u.pathname.split("/").filter(Boolean).length<2||/\/(?:login|account|search|index|about|contact|subscribe)(?:\/|\.|$)/iu.test(u.pathname))throw Error("website_research_url");
 return s;
}
function stable(value:unknown):string{
 if(Array.isArray(value))return "["+value.map(stable).join(",")+"]";
 if(value&&typeof value==="object"){const r=value as Record<string,unknown>;return "{"+Object.keys(r).sort().map(k=>JSON.stringify(k)+":"+stable(r[k])).join(",")+"}";}
 const s=JSON.stringify(value);if(typeof s!=="string")throw Error("website_research_json");return s;
}
async function digest(value:string):Promise<string>{
 const b=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
 return Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,"0")).join("");
}
export const websiteResearchId=async(href:string)=>"website-research-"+(await digest(safeHref(href))).slice(0,24);
export const websiteResearchHash=(value:unknown)=>digest(stable(value));
export const websiteResearchTitleHash=(value:string)=>digest(value.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu,""));
function freshDay(day:string,now:number):boolean{
 const midnight=Date.parse(day+"T00:00:00Z");
 // Day-precision dates have unknown timezones. Every possible timestamp
 // must fall in the seven-day window; never synthesize a publication minute.
 return midnight-14*HOUR>=now-7*DAY&&midnight+36*HOUR<=now;
}
export async function verifyWebsiteResearchFeed(value:unknown,trust:WebsiteResearchTrust,now:number):Promise<ResearchFeed>{
 const r=exact(value,["schemaVersion","source","generatedAt","contentHash","items","tombstones"]);
 if(r.schemaVersion!==1||r.source!==WEBSITE_RESEARCH_SOURCE||typeof r.contentHash!=="string"||!HASH.test(r.contentHash)||r.contentHash!==trust.expectedContentHash||!Array.isArray(r.items)||r.items.length>MAX_ITEMS||!Array.isArray(r.tombstones)||r.tombstones.length>5000)throw Error("website_research_contract");
 const generatedAt=timestamp(r.generatedAt);if(Date.parse(generatedAt)>now)throw Error("website_research_future_snapshot");
 const items=r.items.map(value=>{
   const x=exact(value,["id","revision","href","label","publisher","publicationDate","track"]);
   const track=text(x.track,40);if(!TRACKS.has(track))throw Error("website_research_track");
   return {id:identifier(x.id),revision:revision(x.revision),href:safeHref(x.href),label:text(x.label,80),publisher:text(x.publisher,80),publicationDate:date(x.publicationDate),track};
 });
 const tombstones=r.tombstones.map(value=>{
   const x=exact(value,["id","revision","withdrawn"]);if(x.withdrawn!==true)throw Error("website_research_withdrawal");
   return {id:identifier(x.id),revision:revision(x.revision),withdrawn:true as const};
 });
 const ids=[...items,...tombstones].map(x=>x.id);
 if(new Set(ids).size!==ids.length||new Set(items.map(x=>homepageMaterialUrl(x.href))).size!==items.length)throw Error("website_research_duplicate");
 if(await websiteResearchHash({items,tombstones})!==r.contentHash)throw Error("website_research_hash");
 const valid=await Promise.all(items.map(async x=>x.id===await websiteResearchId(x.href)));
 if(valid.some(x=>!x))throw Error("website_research_identity");
 return {schemaVersion:1,source:WEBSITE_RESEARCH_SOURCE,generatedAt,contentHash:r.contentHash,items,tombstones};
}

export async function projectWebsiteResearchLinks(value:unknown,trust:WebsiteResearchTrust,input:BusinessInputs):Promise<LiveIntelligenceEvent[]>{
 // Missing or disabled independent policy fails closed. No default approval.
 if(!trust.enabled||!Number.isFinite(input.nowMs)||!trust.qualityPolicyVersion)return [];
 if(!Array.isArray(input.archive)||!Array.isArray(input.automatic)||!Array.isArray(input.reviewed)||!Array.isArray(trust.approvals)||!Array.isArray(trust.allowedOrigins)||!Array.isArray(trust.withdrawnIds)||!Array.isArray(trust.withdrawnUrls))throw Error("website_research_incomplete_context");
 const feed=await verifyWebsiteResearchFeed(value,trust,input.nowMs);
 const approvals=new Map<string,WebsiteResearchApproval>();
 for(const approval of trust.approvals){if(approvals.has(approval.id))throw Error("website_research_ambiguous_approval");approvals.set(approval.id,approval);}
 const existing=[...input.archive,...input.automatic,...input.reviewed];
 const seenIds=new Set([...existing.map(x=>x.id),...trust.withdrawnIds,...feed.tombstones.map(x=>x.id)]);
 const seenUrls=new Set([...existing.map(x=>homepageMaterialUrl(x.source.url)),...trust.withdrawnUrls.map(homepageMaterialUrl)]);
 const titleHashes=new Set(await Promise.all(existing.map(x=>websiteResearchTitleHash(x.title))));
 const results:LiveIntelligenceEvent[]=[];
 for(const item of feed.items){
   const a=approvals.get(item.id),origin=new URL(item.href).origin,url=homepageMaterialUrl(item.href);
   if(!a||a.decision!=="approved-link-only"||a.qualityDecision!=="passed"||a.qualityPolicyVersion!==trust.qualityPolicyVersion||a.revision!==item.revision||!HASH.test(a.sourceTitleHash)||a.itemHash!==await websiteResearchHash(item)||!trust.allowedOrigins.includes(origin)||!input.enabledTracks.includes(item.track)||!freshDay(item.publicationDate,input.nowMs)||seenIds.has(item.id)||seenUrls.has(url)||titleHashes.has(a.sourceTitleHash))continue;
   const checked=Date.parse(a.checkedAt),expires=Date.parse(a.expiresAt);
   if(!Number.isFinite(checked)||!Number.isFinite(expires)||checked>input.nowMs||expires<=input.nowMs||checked>=expires||!Number.isFinite(a.importance)||a.importance<0||a.importance>100||!Number.isFinite(a.qualityScore)||a.qualityScore<0||a.qualityScore>100)continue;
   const row:LiveIntelligenceEvent={id:item.id,sourceId:WEBSITE_RESEARCH_SOURCE,title:item.label,summary:"",type:"商业进展",region:"全球",sector:item.track,company:"",publishedAt:item.publicationDate,publicationTimePrecision:"day",importance:a.importance,qualityScore:a.qualityScore,source:{name:item.publisher,url:item.href,level:"待交叉验证",platform:"官网研究原文链接"},curated:false,matchedTrackingTerms:[]};
   if(isHomepageEventDismissed(row,input.preferences))continue;
   seenIds.add(item.id);seenUrls.add(url);titleHashes.add(a.sourceTitleHash);results.push(row);
 }
 return results;
}

/** Offline adapter: mirrors existing business-channel ordering, never mutates
 * the WeChat rows or ranking weights. Not wired to the live page yet. */
export async function previewWebsiteResearchBusiness(value:unknown,trust:WebsiteResearchTrust,input:BusinessInputs){
 const original=[...input.reviewed,...input.automatic].filter(isBusinessRssArticle).filter(x=>!isHomepageEventDismissed(x,input.preferences));
 const research=await projectWebsiteResearchLinks(value,trust,input);
 return [...original,...research].sort((left,right)=>right.publishedAt.localeCompare(left.publishedAt)||personalizedHomepageRecommendationScore(right,input.preferences,input.favoriteProfile)-personalizedHomepageRecommendationScore(left,input.preferences,input.favoriteProfile)||right.importance-left.importance);
}
