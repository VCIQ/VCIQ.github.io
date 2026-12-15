import test from "node:test";
import assert from "node:assert/strict";
import {generateKeyPairSync,sign} from "node:crypto";
import {readFileSync} from "node:fs";
import {appendWebsiteResearchCommand,emptyWebsiteResearchJournal,commandSigningBytes,GENESIS,type OperatorConfig,type ResearchCommand,type ApproveCommand} from "../lib/website-research-writer";
import {websiteResearchId,websiteResearchHash,websiteResearchTitleHash,WEBSITE_RESEARCH_SOURCE} from "../lib/website-research-links";
import {prepareWebsiteResearchDeployment,prepareWebsiteResearchContextRenewal} from "../lib/website-research-deployment-stage";
import {verifyWebsiteResearchDeployment,verifyWebsiteResearchContext,websiteResearchVisibleNow,websiteResearchContextSigningBytes,verifyWebsiteResearchRenewal} from "../lib/website-research-release";
import {currentWebsiteResearchDeploymentPin} from "../lib/website-research-deployment";
import {parseReviewedRssFeed} from "../lib/reviewed-rss";

const now=Date.parse("2026-12-14T02:30:00.000Z"),until="2026-12-14T12:00:00.000Z";
const tracks=["商业模式创新"];
const origin="https://research.example.org",href=origin+"/reports/operating-costs";
const {privateKey,publicKey}=generateKeyPairSync("ed25519");
const cfg:OperatorConfig={schemaVersion:1,enabled:true,ledgerId:"release-fixture",qualityPolicyVersion:"fixture-gate",keys:{operator:publicKey.export({type:"spki",format:"pem"}).toString()},allowedOrigins:[origin]};
const signed=async(command:ResearchCommand)=>({command,signature:sign(null,await commandSigningBytes(command),privateKey).toString("base64url")});
const enc=(x:unknown)=>new TextEncoder().encode(JSON.stringify(x));
async function snapshots(articles:unknown[]=[],passed=true){
 const contentHash=await websiteResearchHash({items:[],tombstones:[]}),rss={schemaVersion:1,generatedAt:"",contentHash,items:[],tombstones:[]};
 return {archive:enc({schemaVersion:3,articleCount:articles.length,articles,qualityGate:{passed}}),automatic:enc({...rss,source:"wechat-rss-automatic"}),reviewed:enc({...rss,source:"wechat-rss-editorial"})};
}
async function journal(){
 const command:ApproveCommand={schemaVersion:1,ledgerId:cfg.ledgerId,keyId:"operator",sequence:1,previousHash:GENESIS,issuedAt:"2026-12-14T02:00:00.000Z",expectedRevision:0,id:await websiteResearchId(href),action:"approve",item:{href,label:"企业成本研究",publisher:"Example Research",publicationDate:"2026-12-10",track:tracks[0]},evidence:{permissionEvidenceHash:"a".repeat(64),qualityEvidenceHash:"b".repeat(64),dedupEvidenceHash:"c".repeat(64),sourceTitleHash:await websiteResearchTitleHash("Synthetic original title"),checkedAt:"2026-12-13T12:00:00.000Z",expiresAt:"2026-12-15T00:00:00.000Z",qualityPolicyVersion:cfg.qualityPolicyVersion,importance:70,qualityScore:80,useScope:"public-link-only",automaticCollectionAuthorized:false}};
 return appendWebsiteResearchCommand(emptyWebsiteResearchJournal(cfg),await signed(command),cfg,GENESIS,now);
}
async function fixture(){const j=await journal(),bytes=await snapshots(),s=await prepareWebsiteResearchDeployment(j.journal,cfg,j.head,bytes,tracks,now,until);return {j,bytes,...s};}
test("trusted current journal prepares safe envelope and independent proposed pin only",async()=>{
 const f=await fixture();assert.equal(f.release.items.length,1);assert.equal(f.activationAllowed,false);assert.equal(f.publish,false);
 assert.equal(f.release.ledgerHead,f.j.head);assert.equal(f.proposedPin.releaseHash,await websiteResearchHash(f.release));
 for(const key of ["permissionEvidenceHash","qualityEvidenceHash","dedupEvidenceHash","sourceTitleHash","signature","privateKey","approvals"])assert.ok(!JSON.stringify(f.release).includes(key));
 assert.equal(currentWebsiteResearchDeploymentPin(now),null);
 assert.throws(()=>parseReviewedRssFeed(f.release),/RSS/);
});
test("disabled or correctly pinned reader, day precision, expiry and track gate",async()=>{
 const f=await fixture();
 assert.deepEqual(await verifyWebsiteResearchDeployment(f.release,null,f.bytes,tracks,now),[]);
 const rows=await verifyWebsiteResearchDeployment(f.release,f.proposedPin,f.bytes,tracks,now);
 assert.equal(rows.length,1);assert.equal(rows[0].event.sourceId,WEBSITE_RESEARCH_SOURCE);assert.equal(rows[0].event.publishedAt,"2026-12-10");assert.equal(rows[0].event.summary,"");
 assert.equal(websiteResearchVisibleNow(rows[0],Date.parse(until),tracks),false);
 assert.deepEqual(await verifyWebsiteResearchDeployment(f.release,f.proposedPin,f.bytes,[],now),[]);
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,f.proposedPin,f.bytes,tracks,Date.parse(until)),/expired/);
});
test("tampered release, wrong checkpoint, expired and changed source snapshot fail closed",async()=>{
 const f=await fixture(),changed=structuredClone(f.release);changed.items[0].label="修改";
 await assert.rejects(verifyWebsiteResearchDeployment(changed,f.proposedPin,f.bytes,tracks,now),/pin_mismatch/);
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,{...f.proposedPin,ledgerHead:GENESIS},f.bytes,tracks,now),/pin_mismatch/);
 const bytes=await snapshots([{id:"other",title:"Other",source:{url:"https://else.example.org/article/x"}}]);
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,f.proposedPin,bytes,tracks,now),/context_changed/);
 await assert.rejects(verifyWebsiteResearchContext(await snapshots([],false),tracks),/archive/);
 const legacy=await snapshots();legacy.archive=enc({schemaVersion:1,articleCount:0,articles:[],qualityGate:{passed:true}});
 await assert.rejects(verifyWebsiteResearchContext(legacy,tracks),/archive/);
});
test("publisher original-title overlap is screened privately before sealing",async()=>{
 const j=await journal(),bytes=await snapshots([{id:"dup",title:"Synthetic original title",source:{url:"https://else.example.org/article/y"}}]);
 const result=await prepareWebsiteResearchDeployment(j.journal,cfg,j.head,bytes,tracks,now,until);
 assert.equal(result.release.items.length,0);
});
test("a withdrawn journal cannot be staged from an old checkpoint; current release has tombstone only",async()=>{
 const f=await fixture(),command:ResearchCommand={schemaVersion:1,ledgerId:cfg.ledgerId,keyId:"operator",sequence:2,previousHash:f.j.head,expectedRevision:1,id:f.release.items[0].id,action:"withdraw",issuedAt:"2026-12-14T02:10:00.000Z",reasonHash:"d".repeat(64)};
 const w=await appendWebsiteResearchCommand(f.j.journal,await signed(command),cfg,f.j.head,now);
 await assert.rejects(prepareWebsiteResearchDeployment(f.j.journal,cfg,w.head,f.bytes,tracks,now,until),/checkpoint/);
 const s=await prepareWebsiteResearchDeployment(w.journal,cfg,w.head,f.bytes,tracks,now,until);
 assert.equal(s.release.items.length,0);assert.equal(s.release.tombstones.length,1);
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,s.proposedPin,f.bytes,tracks,now),/pin_mismatch/);
});
test("homepage routes only verified website rows to business and uses existing feedback, no runtime enable flag",()=>{
 const page=readFileSync(new URL("../components/homepage-news-feed.tsx",import.meta.url),"utf8"),hook=readFileSync(new URL("../components/use-website-research-links.ts",import.meta.url),"utf8");
 assert.ok(page.includes('useWebsiteResearchLinks(channel === "business", rssTracks, clockMs)'));
 assert.ok(page.includes('item.sourceId === WEBSITE_RESEARCH_SOURCE && websiteResearchIds.has(item.id)'));
 assert.ok(page.includes('channel === "business" ? businessArticles'));
 assert.ok(page.includes("personalizedHomepageRecommendationScore(right, preferences, favoriteProfile)"));
 assert.ok(page.includes("dismissHomepageEvent(eventKey, item.sector)"));
 assert.ok(hook.includes("if(!active||!releaseHash||!ledgerHead)"));
 assert.ok(!hook.includes("localStorage"));
});

const renewalKeys=generateKeyPairSync("ed25519");
const renewalKey={id:"refresh-fixture",rawPublicKeyHex:Buffer.from(renewalKeys.publicKey.export({format:"jwk"}).x!,"base64url").toString("hex")};
const refreshedAt=now+60000,refreshUntil=new Date(refreshedAt+10*60000).toISOString();
async function renewalFixture(){
 const f=await fixture(),pin={...f.proposedPin,renewalKey},bytes=await snapshots([{id:"new",title:"Unrelated report",source:{url:"https://else.example.org/article/new"}}]);
 const result=await prepareWebsiteResearchContextRenewal(f.release,pin,f.j.journal,cfg,f.j.head,bytes,tracks,refreshedAt,refreshUntil,1,renewalKeys.privateKey);
 return {...f,pin,updatedBytes:bytes,result};
}
test("signed short renewal handles a changed complete snapshot without changing authorization",async()=>{
 const f=await renewalFixture();
 assert.equal(f.result.publish,false);assert.equal(f.result.activationAllowed,false);
 assert.equal(f.result.signed.receipt.allowedIds.length,1);
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,f.pin,f.updatedBytes,tracks,refreshedAt),/fields/);
 const rows=await verifyWebsiteResearchDeployment(f.release,f.pin,f.updatedBytes,tracks,refreshedAt,f.result.signed);
 assert.equal(rows.length,1);assert.equal(rows[0].event.id,f.release.items[0].id);assert.equal(rows[0].expiresAt,Date.parse(refreshUntil));
});
test("refresh re-runs private original-title dedup and suppresses new duplicate",async()=>{
 const f=await renewalFixture(),dup=await snapshots([{id:"duplicate",title:"Synthetic original title",source:{url:"https://else.example.org/article/dup"}}]);
 const result=await prepareWebsiteResearchContextRenewal(f.release,f.pin,f.j.journal,cfg,f.j.head,dup,tracks,refreshedAt,refreshUntil,2,renewalKeys.privateKey);
 assert.deepEqual(result.signed.receipt.allowedIds,[]);
 assert.deepEqual(await verifyWebsiteResearchDeployment(f.release,f.pin,dup,tracks,refreshedAt,result.signed),[]);
});
test("tampered, unbound, expired and rolled-back renewal cannot authorize display",async()=>{
 const f=await renewalFixture(),bad=structuredClone(f.result.signed);
 bad.receipt.allowedIds=[];
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,f.pin,f.updatedBytes,tracks,refreshedAt,bad),/signature/);
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,f.pin,f.updatedBytes,tracks,Date.parse(refreshUntil),f.result.signed),/expired/);
 const receipt={...f.result.signed.receipt,allowedIds:["website-research-"+"f".repeat(24)]};
 const signed={receipt,signatureHex:sign(null,await websiteResearchContextSigningBytes(receipt),renewalKeys.privateKey).toString("hex")};
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,f.pin,f.updatedBytes,tracks,refreshedAt,signed),/scope/);
 await assert.rejects(verifyWebsiteResearchDeployment(f.release,f.pin,f.updatedBytes,tracks,refreshedAt,f.result.signed,{sequence:2,receiptHash:"f".repeat(64)}),/rollback/);
 const checked=await verifyWebsiteResearchRenewal(f.result.signed,f.pin,f.release,refreshedAt);
 assert.equal((await verifyWebsiteResearchDeployment(f.release,f.pin,f.updatedBytes,tracks,refreshedAt,f.result.signed,{sequence:checked.receipt.sequence,receiptHash:checked.receiptHash})).length,1);
});
test("new checkpoint, wrong key, excessive expiry or different base blocks renewal preparation",async()=>{
 const f=await renewalFixture();
 await assert.rejects(prepareWebsiteResearchContextRenewal(f.release,f.pin,f.j.journal,cfg,GENESIS,f.updatedBytes,tracks,refreshedAt,refreshUntil,2,renewalKeys.privateKey),/scope/);
 await assert.rejects(prepareWebsiteResearchContextRenewal(f.release,f.pin,f.j.journal,cfg,f.j.head,f.updatedBytes,tracks,refreshedAt,refreshUntil,2,privateKey),/key/);
 await assert.rejects(prepareWebsiteResearchContextRenewal(f.release,f.pin,f.j.journal,cfg,f.j.head,f.updatedBytes,tracks,refreshedAt,new Date(refreshedAt+16*60000).toISOString(),2,renewalKeys.privateKey),/scope/);
 await assert.rejects(prepareWebsiteResearchContextRenewal({...f.release,validUntil:"2026-12-15T00:00:00.000Z"},f.pin,f.j.journal,cfg,f.j.head,f.updatedBytes,tracks,refreshedAt,refreshUntil,2,renewalKeys.privateKey),/scope/);
});

test("committed real public archive and both RSS feeds satisfy the independent context contract",async()=>{
 // No network or live source permission. Read the exact checked-out data,
 // not synthetic substitutes; a data schema/quality mismatch must block CI.
 const bytes={
  archive:readFileSync(new URL("../public/data/articles.json",import.meta.url)),
  automatic:readFileSync(new URL("../public/data/automatic-rss.json",import.meta.url)),
  reviewed:readFileSync(new URL("../public/data/reviewed-rss.json",import.meta.url)),
 };
 const archive=JSON.parse(bytes.archive.toString("utf8")),automatic=JSON.parse(bytes.automatic.toString("utf8")),reviewed=JSON.parse(bytes.reviewed.toString("utf8"));
 const result=await verifyWebsiteResearchContext(bytes,tracks);
 assert.equal(archive.schemaVersion,3);
 assert.equal(archive.qualityGate.passed,true);
 assert.ok(result.archive.length>0);
 assert.equal(result.archive.length,archive.articleCount);
 assert.equal(result.automatic.length,automatic.items.length);
 assert.equal(result.reviewed.length,reviewed.items.length);
 for(const [name,digest] of Object.entries(result.hashes)){
  const expected=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",Uint8Array.from(bytes[name as keyof typeof bytes]))),x=>x.toString(16).padStart(2,"0")).join("");
  assert.equal(digest,expected);
 }
 console.log("website-research real archive context verified",JSON.stringify({archive:result.archive.length,automatic:result.automatic.length,reviewed:result.reviewed.length,hashes:result.hashes}));
});

test("second approved base retires all first-batch links and pins only the OECD and BCG originals",async()=>{
 const r=JSON.parse(readFileSync(new URL("../public/data/website-research-links.json",import.meta.url),"utf8"));
 const issued=Date.parse(r.generatedAt),expires=Date.parse(r.validUntil),pin=currentWebsiteResearchDeploymentPin(issued);
 assert.ok(pin?.renewalKey);
 assert.equal(pin.releaseHash,await websiteResearchHash(r));
 assert.equal(pin.ledgerHead,r.ledgerHead);
 assert.equal(pin.renewalKey.id,"website-second-renewal-6fc5b9828a1fb61d");
 assert.equal(r.source,"website-research-public-links");
 assert.equal(r.items.length,3);assert.deepEqual(r.tombstones,[
  {
    "id": "website-research-0b85190a7ff58744a5bcea4b",
    "revision": 2,
    "withdrawn": true
  },
  {
    "id": "website-research-6f76cef954a9e379648015bb",
    "revision": 2,
    "withdrawn": true
  },
  {
    "id": "website-research-f07f4541f5e6c7067236b714",
    "revision": 2,
    "withdrawn": true
  }
]);
 assert.deepEqual(r.items.map((x:{id:string;importance:number;qualityScore:number;href:string;label:string;publisher:string;publicationDate:string;track:string;revision:number;expiresAt:string})=>[x.id,x.importance,x.qualityScore]),[["website-research-ab2a21062e3defee005bdd99",84,89],["website-research-ab8947a204a63129932b0539",84,85],["website-research-e37f15fdf775926143801d63",84,84]]);
 for(const item of r.items){
  assert.deepEqual(Object.keys(item).sort(),["expiresAt","href","id","importance","label","publicationDate","publisher","qualityScore","revision","track"]);
  const oecd=item.id==="website-research-ab2a21062e3defee005bdd99";
  assert.equal(item.publisher,oecd?"OECD":"BCG");
  assert.equal(new URL(item.href).origin,oecd?"https://www.oecd.org":"https://www.bcg.com");
  assert.equal(item.publicationDate,oecd?"2026-12-11":"2026-12-14");
  assert.equal(item.id,await websiteResearchId(item.href));assert.equal(item.revision,1);
  assert.equal(item.expiresAt,oecd?"2026-12-17T10:00:00.000Z":"2026-12-20T10:00:00.000Z");
  assert.ok(expires<=Date.parse(item.expiresAt));
 }
 assert.ok(expires>issued&&expires-issued<=86400000&&expires<=Date.parse("2026-12-17T10:00:00.000Z"));
 assert.equal(currentWebsiteResearchDeploymentPin(expires),null);
 await assert.rejects(verifyWebsiteResearchDeployment(r,pin,await snapshots(),["商业模式创新","新消费"],issued),/receipt|fields|key|context/);
 assert.deepEqual(await verifyWebsiteResearchDeployment(r,currentWebsiteResearchDeploymentPin(expires),await snapshots(),["商业模式创新","新消费"],expires),[]);
});
