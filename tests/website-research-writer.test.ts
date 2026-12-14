import test from "node:test";
import assert from "node:assert/strict";
import {generateKeyPairSync,sign} from "node:crypto";
import {mkdtempSync,readFileSync,writeFileSync,statSync,rmSync,existsSync} from "node:fs";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {spawnSync} from "node:child_process";
import {appendWebsiteResearchCommand,stageWebsiteResearchRelease,emptyWebsiteResearchJournal,commandSigningBytes,GENESIS,type OperatorConfig,type ResearchCommand,type ApproveCommand} from "../lib/website-research-writer";
import {websiteResearchId,websiteResearchTitleHash,projectWebsiteResearchLinks} from "../lib/website-research-links";
import {buildHomepageFavoriteAffinityProfile} from "../lib/homepage-recommendation";
import {EMPTY_HOMEPAGE_PREFERENCES} from "../lib/homepage-preferences";

const now=Date.parse("2026-12-14T02:30:00.000Z");
const {privateKey,publicKey}=generateKeyPairSync("ed25519");
const origin="https://research.example.org",href=origin+"/reports/operating-costs";
const cfg:OperatorConfig={schemaVersion:1,enabled:true,ledgerId:"test-ledger",qualityPolicyVersion:"fixture-policy",keys:{operator:publicKey.export({type:"spki",format:"pem"}).toString()},allowedOrigins:[origin]};
const signed=async(command:ResearchCommand)=>({command,signature:sign(null,await commandSigningBytes(command),privateKey).toString("base64url")});
async function approve(overrides:Partial<ApproveCommand>={}):Promise<ApproveCommand>{
 return {schemaVersion:1,ledgerId:cfg.ledgerId,keyId:"operator",sequence:1,previousHash:GENESIS,issuedAt:"2026-12-14T02:00:00.000Z",expectedRevision:0,id:await websiteResearchId(href),action:"approve",item:{href,label:"企业成本研究",publisher:"Example Research",publicationDate:"2026-12-10",track:"商业模式创新"},evidence:{permissionEvidenceHash:"a".repeat(64),qualityEvidenceHash:"b".repeat(64),dedupEvidenceHash:"c".repeat(64),sourceTitleHash:await websiteResearchTitleHash("Synthetic operating-costs report"),checkedAt:"2026-12-13T12:00:00.000Z",expiresAt:"2026-12-15T00:00:00.000Z",qualityPolicyVersion:cfg.qualityPolicyVersion,importance:70,qualityScore:80,useScope:"public-link-only",automaticCollectionAuthorized:false},...overrides};
}
const apply=async()=>appendWebsiteResearchCommand(emptyWebsiteResearchJournal(cfg),await signed(await approve()),cfg,GENESIS,now);
test("signed approval creates a staging release bound to the original projector",async()=>{
 const r=await apply();assert.equal(r.release.feed.items.length,1);assert.equal(r.release.publicationAllowed,false);assert.equal(r.release.automaticCollectionAuthorized,false);
 assert.equal(r.release.feed.items[0].revision,1);assert.equal(r.release.trust.expectedContentHash,r.release.feed.contentHash);assert.ok(!JSON.stringify(r.release.feed).includes("permissionEvidenceHash"));
 const rows=await projectWebsiteResearchLinks(r.release.feed,r.release.trust,{archive:[],automatic:[],reviewed:[],enabledTracks:["商业模式创新"],nowMs:now,preferences:EMPTY_HOMEPAGE_PREFERENCES,favoriteProfile:buildHomepageFavoriteAffinityProfile([])});
 assert.equal(rows.length,1);assert.equal(rows[0].source.url,href);
});
test("tampered commands, unknown signer, wrong ledger and disabled configuration fail closed",async()=>{
 const s=await signed(await approve());
 const bad=structuredClone(s);bad.command.action==="approve"&&(bad.command.item.label="篡改");
 await assert.rejects(appendWebsiteResearchCommand(emptyWebsiteResearchJournal(cfg),bad,cfg,GENESIS,now),/signature/);
 for(const c of [await approve({keyId:"unknown"}),await approve({ledgerId:"another"})])await assert.rejects(appendWebsiteResearchCommand(emptyWebsiteResearchJournal(cfg),await signed(c),cfg,GENESIS,now),/conflict/);
 await assert.rejects(appendWebsiteResearchCommand({schemaVersion:1,ledgerId:cfg.ledgerId,entries:[]},s,{...cfg,enabled:false},GENESIS,now),/disabled/);
});
test("reject replay, stale checkpoint, wrong revision and future command",async()=>{
 const r=await apply(),s=await signed(await approve());
 await assert.rejects(appendWebsiteResearchCommand(r.journal,s,cfg,r.head,now),/conflict/);
 await assert.rejects(stageWebsiteResearchRelease(r.journal,cfg,GENESIS,now),/checkpoint/);
 await assert.rejects(stageWebsiteResearchRelease(emptyWebsiteResearchJournal(cfg),cfg,r.head,now),/checkpoint/);
 const next=await approve({sequence:2,previousHash:r.head,expectedRevision:0,issuedAt:"2026-12-14T02:05:00.000Z"});
 await assert.rejects(appendWebsiteResearchCommand(r.journal,await signed(next),cfg,r.head,now),/revision_conflict/);
 await assert.rejects(appendWebsiteResearchCommand(emptyWebsiteResearchJournal(cfg),await signed(await approve({issuedAt:"2026-12-15T02:00:00.000Z"})),cfg,GENESIS,now),/order/);
});
test("withdrawal is persistent and cannot be revived by an old or freshly signed approval",async()=>{
 const r=await apply(),id=await websiteResearchId(href);
 const command:ResearchCommand={schemaVersion:1,ledgerId:cfg.ledgerId,keyId:"operator",sequence:2,previousHash:r.head,expectedRevision:1,id,action:"withdraw",issuedAt:"2026-12-14T02:10:00.000Z",reasonHash:"d".repeat(64)};
 const w=await appendWebsiteResearchCommand(r.journal,await signed(command),cfg,r.head,now);
 assert.equal(w.release.feed.items.length,0);assert.equal(w.release.feed.tombstones[0].revision,2);assert.deepEqual(w.release.trust.withdrawnUrls,[href]);
 const fresh=await approve({sequence:3,previousHash:w.head,expectedRevision:2,issuedAt:"2026-12-14T02:20:00.000Z"});
 await assert.rejects(appendWebsiteResearchCommand(w.journal,await signed(fresh),cfg,w.head,now),/withdrawn_identity/);
 const reread=await stageWebsiteResearchRelease(w.journal,cfg,w.head,now);assert.deepEqual(reread.feed.tombstones,w.release.feed.tombstones);
});
test("new policy, expiry and source permission changes suppress release without inventing approvals",async()=>{
 const r=await apply();
 assert.equal((await stageWebsiteResearchRelease(r.journal,{...cfg,allowedOrigins:[]},r.head,now)).feed.items.length,0);
 assert.equal((await stageWebsiteResearchRelease(r.journal,{...cfg,qualityPolicyVersion:"new-policy"},r.head,now)).feed.items.length,0);
 assert.equal((await stageWebsiteResearchRelease(r.journal,cfg,r.head,Date.parse("2026-12-16T00:00:00.000Z"))).feed.items.length,0);
});
test("freshness and explicit permission/quality evidence are mandatory for new approval",async()=>{
 const c=await approve();
 const mutations:ApproveCommand[]=[{...c,evidence:{...c.evidence,permissionEvidenceHash:""}},{...c,evidence:{...c.evidence,qualityEvidenceHash:""}},{...c,evidence:{...c.evidence,dedupEvidenceHash:""}},{...c,evidence:{...c.evidence,qualityPolicyVersion:"other"}},{...c,item:{...c.item,publicationDate:"2026-12-07"}}];
 for(const command of mutations)await assert.rejects(appendWebsiteResearchCommand(emptyWebsiteResearchJournal(cfg),await signed(command),cfg,GENESIS,now));
});
test("approved metadata update requires new signature and increments revision",async()=>{
 const r=await apply(),c=await approve({sequence:2,previousHash:r.head,expectedRevision:1,issuedAt:"2026-12-14T02:10:00.000Z"});
 c.item.label="企业经营效率研究";
 const next=await appendWebsiteResearchCommand(r.journal,await signed(c),cfg,r.head,now);
 assert.equal(next.release.feed.items[0].revision,2);assert.equal(next.release.trust.approvals[0].revision,2);assert.equal(next.release.feed.items[0].label,c.item.label);assert.notEqual(next.release.feed.contentHash,r.release.feed.contentHash);
});

test("staging drops a stale publication even when the permission receipt is still valid",async()=>{
 const command=await approve();command.evidence.expiresAt="2026-12-24T00:00:00.000Z";
 const r=await appendWebsiteResearchCommand(emptyWebsiteResearchJournal(cfg),await signed(command),cfg,GENESIS,now);
 const later=Date.parse("2026-12-19T00:00:00.000Z");
 const staged=await stageWebsiteResearchRelease(r.journal,cfg,r.head,later);
 assert.equal(staged.feed.items.length,0);assert.equal(staged.feed.generatedAt,new Date(later).toISOString());
 assert.equal(staged.ledgerHead,r.head);
});
test("actual CLI journal and private stage files are atomic, restricted and non-overwriting",async()=>{
 const dir=mkdtempSync(join(tmpdir(),"vciq-research-writer-"));
 try{
  const config=join(dir,"config.json"),journal=join(dir,"journal.json"),commandPath=join(dir,"signed.json"),stage=join(dir,"stage.json");
  const wall=Date.now(),iso=(ms:number)=>new Date(ms).toISOString();
  const cmd=await approve({issuedAt:iso(wall-60000)});
  cmd.item.publicationDate=iso(wall-3*86400000).slice(0,10);
  cmd.evidence.checkedAt=iso(wall-120000);cmd.evidence.expiresAt=iso(wall+86400000);
  writeFileSync(config,JSON.stringify(cfg),{mode:0o600});writeFileSync(commandPath,JSON.stringify(await signed(cmd)),{mode:0o600});
  const invoke=(...args:string[])=>spawnSync(process.execPath,["--import","tsx",resolve("scripts/website-research-writer.ts"),...args],{encoding:"utf8",timeout:20000});
  const first=invoke("apply",config,journal,GENESIS,commandPath);
  assert.equal(first.status,0,first.stderr);const receipt=JSON.parse(first.stdout);
  assert.equal(receipt.publicationAllowed,false);assert.equal(receipt.items,1);
  const original=readFileSync(journal,"utf8");
  assert.equal(statSync(journal).mode&0o777,0o600);
  assert.notEqual(invoke("apply",config,journal,GENESIS,commandPath).status,0);
  assert.equal(readFileSync(journal,"utf8"),original);
  const second=invoke("stage",config,journal,receipt.head,stage);
  assert.equal(second.status,0,second.stderr);assert.equal(statSync(stage).mode&0o777,0o600);
  const staged=readFileSync(stage,"utf8");assert.equal(JSON.parse(staged).publicationAllowed,false);
  assert.notEqual(invoke("stage",config,journal,receipt.head,stage).status,0);
  assert.equal(readFileSync(stage,"utf8"),staged);
  assert.equal(existsSync(journal+".lock"),false);
 }finally{rmSync(dir,{recursive:true,force:true});}
});
