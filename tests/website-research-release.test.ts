import test from "node:test";
import assert from "node:assert/strict";
import {generateKeyPairSync,sign} from "node:crypto";
import {readFileSync} from "node:fs";
import {appendWebsiteResearchCommand,emptyWebsiteResearchJournal,commandSigningBytes,GENESIS,type OperatorConfig,type ResearchCommand,type ApproveCommand} from "../lib/website-research-writer";
import {websiteResearchId,websiteResearchHash,websiteResearchTitleHash,WEBSITE_RESEARCH_SOURCE} from "../lib/website-research-links";
import {prepareWebsiteResearchDeployment} from "../lib/website-research-deployment-stage";
import {verifyWebsiteResearchDeployment,verifyWebsiteResearchContext,websiteResearchVisibleNow} from "../lib/website-research-release";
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
 return {archive:enc({schemaVersion:1,articleCount:articles.length,articles,qualityGate:{passed}}),automatic:enc({...rss,source:"wechat-rss-automatic"}),reviewed:enc({...rss,source:"wechat-rss-editorial"})};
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
 assert.equal(currentWebsiteResearchDeploymentPin(),null);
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
