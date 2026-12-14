/** Browser-safe, independently pinned deployment envelope. No private journal,
 * signer key, source title, evidence receipt or private preferences is exposed. */
import {websiteResearchHash,verifyWebsiteResearchFeed,WEBSITE_RESEARCH_SOURCE,type ResearchItem,type ResearchFeed} from "./website-research-links";
import {verifyAutomaticRssFeed,rssChannelItemToArticle} from "./automatic-rss";
import {verifyReviewedRssFeed,reviewedRssItemToArticle} from "./reviewed-rss";
import {homepageMaterialUrl} from "./homepage-event-identity";
import {assessHomepagePublication} from "./homepage-publication-quality";
import type {LiveIntelligenceEvent} from "./use-articles";

const HASH=/^[a-f0-9]{64}$/u;
const DAY=86400000;
export const WEBSITE_RESEARCH_RELEASE_SOURCE="website-research-public-links" as const;
export type WebsiteResearchRenewalKey={id:string;rawPublicKeyHex:string};
export type WebsiteResearchDeploymentPin={releaseHash:string;ledgerHead:string;renewalKey?:WebsiteResearchRenewalKey};
export type WebsiteResearchContextReceipt={schemaVersion:1;source:"website-research-context-renewal";releaseHash:string;ledgerHead:string;keyId:string;sequence:number;generatedAt:string;validUntil:string;context:WebsiteResearchPublicRelease["context"];allowedIds:string[]};
export type WebsiteResearchSignedContext={receipt:WebsiteResearchContextReceipt;signatureHex:string};
export type WebsiteResearchRenewalFloor={sequence:number;receiptHash:string};
export type WebsiteResearchPublicRow=ResearchItem&{importance:number;qualityScore:number;expiresAt:string};
export type WebsiteResearchPublicRelease={schemaVersion:1;source:typeof WEBSITE_RESEARCH_RELEASE_SOURCE;ledgerHead:string;generatedAt:string;validUntil:string;context:{archive:string;automatic:string;reviewed:string};items:WebsiteResearchPublicRow[];tombstones:ResearchFeed["tombstones"]};
export type WebsiteResearchSnapshotBytes={archive:Uint8Array;automatic:Uint8Array;reviewed:Uint8Array};
export type WebsiteResearchVisibleRow={event:LiveIntelligenceEvent;expiresAt:number};

function exact(v:unknown,keys:string[]):Record<string,unknown>{
 if(!v||typeof v!=="object"||Array.isArray(v)||Object.keys(v).sort().join("|")!==keys.sort().join("|"))throw Error("website_release_fields");
 return v as Record<string,unknown>;
}
function timestamp(s:unknown):number{
 if(typeof s!=="string")throw Error("website_release_time");
 const n=Date.parse(s);if(!Number.isFinite(n)||new Date(n).toISOString()!==s)throw Error("website_release_time");return n;
}
function score(v:unknown):number{if(typeof v!=="number"||!Number.isFinite(v)||v<0||v>100)throw Error("website_release_score");return v;}
async function sha(bytes:Uint8Array):Promise<string>{
 const b=await crypto.subtle.digest("SHA-256",Uint8Array.from(bytes));return Array.from(new Uint8Array(b),v=>v.toString(16).padStart(2,"0")).join("");
}
function decode(bytes:Uint8Array,limit:number):unknown{
 if(bytes.byteLength===0||bytes.byteLength>limit)throw Error("website_release_bytes");
 return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}
function archiveRows(v:unknown):LiveIntelligenceEvent[]{
 if(!v||typeof v!=="object"||Array.isArray(v))throw Error("website_release_archive");
 const a=v as {schemaVersion?:unknown;articleCount?:unknown;articles?:unknown;qualityGate?:{passed?:unknown}};
 if(a.schemaVersion!==1||a.qualityGate?.passed!==true||!Array.isArray(a.articles)||a.articleCount!==a.articles.length||a.articles.length>20000)throw Error("website_release_archive");
 for(const row of a.articles){if(!row||typeof row.id!=="string"||typeof row.title!=="string"||typeof row.source?.url!=="string"||!homepageMaterialUrl(row.source.url))throw Error("website_release_archive_row");}
 return a.articles as LiveIntelligenceEvent[];
}
export async function verifyWebsiteResearchContext(bytes:WebsiteResearchSnapshotBytes,tracks:readonly string[]){
 const archive=archiveRows(decode(bytes.archive,8*1024*1024));
 const [automatic,reviewed,archiveHash,automaticHash,reviewedHash]=await Promise.all([
   verifyAutomaticRssFeed(decode(bytes.automatic,2*1024*1024),tracks),
   verifyReviewedRssFeed(decode(bytes.reviewed,2*1024*1024)),
   sha(bytes.archive),sha(bytes.automatic),sha(bytes.reviewed)
 ]);
 return {hashes:{archive:archiveHash,automatic:automaticHash,reviewed:reviewedHash},archive,
   automatic:automatic.items.map(x=>rssChannelItemToArticle({...x,selection:"automatic"})),
   reviewed:reviewed.items.map(reviewedRssItemToArticle)};
}
const RECEIPT_MAX_AGE=15*60_000;
const ID=/^website-research-[a-f0-9]{24}$/u;
export async function websiteResearchContextSigningBytes(receipt:WebsiteResearchContextReceipt){
 return new TextEncoder().encode("vciq-website-research-context-v1:"+await websiteResearchHash(receipt));
}
function fromHex(value:string,length:number):Uint8Array<ArrayBuffer>{
 if(value.length!==length*2||!(/^[0-9a-f]+$/u.test(value)))throw Error("website_context_hex");
 return Uint8Array.from(value.match(/../gu)!,x=>Number.parseInt(x,16));
}
export async function verifyWebsiteResearchRenewal(value:unknown,pin:WebsiteResearchDeploymentPin,release:WebsiteResearchPublicRelease,now:number,floor?:WebsiteResearchRenewalFloor){
 const key=pin.renewalKey;
 if(!key||!key.id||!Number.isFinite(now))throw Error("website_context_key");
 const envelope=exact(value,["receipt","signatureHex"]);
 const r=exact(envelope.receipt,["schemaVersion","source","releaseHash","ledgerHead","keyId","sequence","generatedAt","validUntil","context","allowedIds"]);
 if(r.schemaVersion!==1||r.source!=="website-research-context-renewal"||r.releaseHash!==pin.releaseHash||r.ledgerHead!==pin.ledgerHead||r.keyId!==key.id||typeof r.sequence!=="number"||!Number.isSafeInteger(r.sequence)||r.sequence<1||!Array.isArray(r.allowedIds)||r.allowedIds.length>96||typeof envelope.signatureHex!=="string")throw Error("website_context_receipt");
 const issued=timestamp(r.generatedAt),until=timestamp(r.validUntil);
 if(issued<timestamp(release.generatedAt)||issued>now||until<=now||until<=issued||until-issued>RECEIPT_MAX_AGE||until>timestamp(release.validUntil))throw Error("website_context_expired");
 const context=exact(r.context,["archive","automatic","reviewed"]);
 if(!Object.values(context).every(x=>typeof x==="string"&&HASH.test(x)))throw Error("website_context_hash");
 const baseIds=new Set(release.items.map(x=>x.id));
 if(r.allowedIds.some(x=>typeof x!=="string"||!ID.test(x)||!baseIds.has(x))||new Set(r.allowedIds).size!==r.allowedIds.length)throw Error("website_context_scope");
 const receipt=r as unknown as WebsiteResearchContextReceipt;
 const receiptHash=await websiteResearchHash(receipt);
 if(floor&&(receipt.sequence<floor.sequence||(receipt.sequence===floor.sequence&&receiptHash!==floor.receiptHash)))throw Error("website_context_rollback");
 const cryptoKey=await crypto.subtle.importKey("raw",fromHex(key.rawPublicKeyHex,32),{name:"Ed25519"},false,["verify"]);
 if(!await crypto.subtle.verify({name:"Ed25519"},cryptoKey,fromHex(envelope.signatureHex,64),await websiteResearchContextSigningBytes(receipt)))throw Error("website_context_signature");
 return {receipt,receiptHash,expiresAt:until};
}
function material(href:string){return homepageMaterialUrl(href).replace(/^http:\/\//u,"https://").replace(/^https:\/\/www\./u,"https://");}
function freshUntil(day:string){return Date.parse(day+"T00:00:00Z")-14*3600000+7*DAY;}
export function websiteResearchVisibleNow(row:WebsiteResearchVisibleRow,now:number,tracks:readonly string[]){
 return Number.isFinite(now)&&now<row.expiresAt&&now<freshUntil(row.event.publishedAt)&&tracks.includes(row.event.sector);
}
export async function verifyWebsiteResearchDeployment(value:unknown,pin:WebsiteResearchDeploymentPin|null,bytes:WebsiteResearchSnapshotBytes,tracks:readonly string[],now:number,renewal?:unknown,floor?:WebsiteResearchRenewalFloor):Promise<WebsiteResearchVisibleRow[]>{
 if(!pin)return [];
 if(!Number.isFinite(now)||!HASH.test(pin.releaseHash)||!HASH.test(pin.ledgerHead))throw Error("website_release_pin");
 const r=exact(value,["schemaVersion","source","ledgerHead","generatedAt","validUntil","context","items","tombstones"]);
 if(r.schemaVersion!==1||r.source!==WEBSITE_RESEARCH_RELEASE_SOURCE||r.ledgerHead!==pin.ledgerHead||!Array.isArray(r.items)||r.items.length>96||!Array.isArray(r.tombstones)||r.tombstones.length>5000||await websiteResearchHash(r)!==pin.releaseHash)throw Error("website_release_pin_mismatch");
 const issued=timestamp(r.generatedAt),until=timestamp(r.validUntil);
 if(issued>now||until<=now||until-issued>DAY||issued>=until)throw Error("website_release_expired");
 const context=exact(r.context,["archive","automatic","reviewed"]);
 if(!Object.values(context).every(x=>typeof x==="string"&&HASH.test(x)))throw Error("website_release_context");
 const verifiedRenewal=pin.renewalKey?await verifyWebsiteResearchRenewal(renewal,pin,r as unknown as WebsiteResearchPublicRelease,now,floor):null;
 if(!pin.renewalKey&&renewal!==undefined)throw Error("website_context_key");
 const effectiveContext:Record<string,unknown>=verifiedRenewal?.receipt.context??context;
 const allowedIds=verifiedRenewal?new Set(verifiedRenewal.receipt.allowedIds):null;
 const snapshot=await verifyWebsiteResearchContext(bytes,tracks);
 for(const [k,v] of Object.entries(snapshot.hashes)){if(effectiveContext[k]!==v)throw Error("website_release_context_changed");}
 const rawRows=r.items.map(v=>{
   const x=exact(v,["id","revision","href","label","publisher","publicationDate","track","importance","qualityScore","expiresAt"]);
   const {importance,qualityScore,expiresAt,...item}=x;
   score(importance);score(qualityScore);timestamp(expiresAt);
   return {item:item as ResearchItem,importance:importance as number,qualityScore:qualityScore as number,expiresAt:expiresAt as string};
 });
 const items=rawRows.map(x=>x.item),tombstones=r.tombstones as ResearchFeed["tombstones"];
 const contentHash=await websiteResearchHash({items,tombstones});
 const feed=await verifyWebsiteResearchFeed({schemaVersion:1,source:WEBSITE_RESEARCH_SOURCE,generatedAt:r.generatedAt,contentHash,items,tombstones},{enabled:true,expectedContentHash:contentHash,qualityPolicyVersion:"deployment-pin",allowedOrigins:[],approvals:[],withdrawnIds:[],withdrawnUrls:[]},now);
 const existing=[...snapshot.archive,...snapshot.automatic,...snapshot.reviewed];
 const urls=new Set(existing.map(x=>material(x.source.url))),ids=new Set(existing.map(x=>x.id));
 const result:WebsiteResearchVisibleRow[]=[];
 for(let i=0;i<feed.items.length;i++){
   const item=feed.items[i],raw=rawRows[i],url=material(item.href);
   if((allowedIds&&!allowedIds.has(item.id))||!url||urls.has(url)||ids.has(item.id)||!tracks.includes(item.track)||timestamp(raw.expiresAt)<=now||freshUntil(item.publicationDate)<=now||Date.parse(item.publicationDate+"T00:00:00Z")+36*3600000>now)continue;
   const event:LiveIntelligenceEvent={id:item.id,sourceId:WEBSITE_RESEARCH_SOURCE,title:item.label,summary:"",type:"商业进展",region:"全球",sector:item.track,company:"",publishedAt:item.publicationDate,publicationTimePrecision:"day",importance:raw.importance,qualityScore:raw.qualityScore,source:{name:item.publisher,url:item.href,level:"待交叉验证",platform:"官网研究原文链接"},curated:false,matchedTrackingTerms:[]};
   if(!assessHomepagePublication(event).admitted)continue;
   ids.add(item.id);urls.add(url);result.push({event,expiresAt:Math.min(until,verifiedRenewal?.expiresAt??until,timestamp(raw.expiresAt),freshUntil(item.publicationDate))});
 }
 return result;
}
