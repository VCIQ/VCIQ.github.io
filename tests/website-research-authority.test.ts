import test from "node:test";
import assert from "node:assert/strict";
import {createHash,generateKeyPairSync,sign} from "node:crypto";
import {readFileSync} from "node:fs";
import {newWebsiteResearchAuthorityChallenge,websiteResearchAuthorityBinding,verifyWebsiteResearchAuthorityProof,type WebsiteResearchAuthorityProof} from "../lib/website-research-authority";
import {currentWebsiteResearchAuthority,currentWebsiteResearchDeploymentPin} from "../lib/website-research-deployment";
const now=Date.parse("2026-12-14T02:30:00.000Z"),start=now-500;
const {privateKey,publicKey}=generateKeyPairSync("ed25519");
const cfg={endpoint:"https://authority.example.org/api/proof",keyId:"fixture",rawPublicKeyHex:Buffer.from(publicKey.export({format:"jwk"}).x!,"base64url").toString("hex")};
// Independent Node implementation of the private service signing contract.
// Avoid using the verifier's signing helper to construct the test signature.
function canonical(v:unknown):string{
 if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
 if(v&&typeof v==="object"){const r=v as Record<string,unknown>;return "{"+Object.keys(r).sort().map(k=>JSON.stringify(k)+":"+canonical(r[k])).join(",")+"}";}
 return JSON.stringify(v)!;
}
const seal=(proof:WebsiteResearchAuthorityProof)=>({proof,signatureHex:sign(null,Buffer.from("vciq-website-authority-proof-v1:"+createHash("sha256").update(canonical(proof)).digest("hex")),privateKey).toString("hex")});
async function fixture(){
 const pin={releaseHash:"a".repeat(64),ledgerHead:"b".repeat(64)},floor={sequence:3,receiptHash:"c".repeat(64)},bytes=new TextEncoder().encode('{"fixture":true}\n');
 const binding=await websiteResearchAuthorityBinding(pin,floor,bytes),challenge=newWebsiteResearchAuthorityChallenge(binding);
 const proof:WebsiteResearchAuthorityProof={...challenge,schemaVersion:1,source:"website-research-authority-proof",keyId:cfg.keyId,generation:2,generatedAt:new Date(now-100).toISOString(),validUntil:new Date(now+25000).toISOString()};
 return {binding,challenge,proof,signed:seal(proof),bytes,pin,floor};
}
test("proof binds exact serialized renewal bytes and fresh browser nonce",async()=>{
 const f=await fixture();
 assert.equal(f.binding.envelopeHash,createHash("sha256").update(f.bytes).digest("hex"));
 assert.equal((await verifyWebsiteResearchAuthorityProof(f.signed,f.challenge,cfg,start,now,now+60000)).generation,2);
 const fresh=newWebsiteResearchAuthorityChallenge(f.binding);assert.notEqual(fresh.nonce,f.challenge.nonce);
 await assert.rejects(verifyWebsiteResearchAuthorityProof(f.signed,fresh,cfg,start,now,now+60000),/challenge/);
 const changed=await websiteResearchAuthorityBinding(f.pin,f.floor,new TextEncoder().encode('{"fixture":true}'));
 await assert.rejects(verifyWebsiteResearchAuthorityProof(f.signed,{...changed,nonce:f.challenge.nonce},cfg,start,now,now+60000),/challenge/);
});
test("expired, pre-challenge and overlong authority proofs are held",async()=>{
 const f=await fixture();
 await assert.rejects(verifyWebsiteResearchAuthorityProof(f.signed,f.challenge,cfg,start,now+26000,now+60000),/expired/);
 await assert.rejects(verifyWebsiteResearchAuthorityProof(seal({...f.proof,generatedAt:new Date(start-1).toISOString()}),f.challenge,cfg,start,now,now+60000),/expired/);
 await assert.rejects(verifyWebsiteResearchAuthorityProof(seal({...f.proof,validUntil:new Date(now+31000).toISOString()}),f.challenge,cfg,start,now,now+60000),/expired/);
 await assert.rejects(verifyWebsiteResearchAuthorityProof(f.signed,f.challenge,cfg,start,now,now+1000),/expired/);
});
test("signature, key, generation and exact current receipt cannot be changed",async()=>{
 const f=await fixture();
 await assert.rejects(verifyWebsiteResearchAuthorityProof({...f.signed,proof:{...f.proof,generation:3}},f.challenge,cfg,start,now,now+60000),/signature/);
 await assert.rejects(verifyWebsiteResearchAuthorityProof(f.signed,{...f.challenge,sequence:4},cfg,start,now,now+60000),/challenge/);
 await assert.rejects(verifyWebsiteResearchAuthorityProof(f.signed,f.challenge,{...cfg,rawPublicKeyHex:"f".repeat(64)},start,now,now+60000));
});
test("actual page reader needs both independent pins, keeps proof polling separate, and is disabled",()=>{
 assert.equal(currentWebsiteResearchAuthority(),null);assert.equal(currentWebsiteResearchDeploymentPin(),null);
 const hook=readFileSync(new URL("../components/use-website-research-links.ts",import.meta.url),"utf8");
 assert.ok(hook.includes("if(!keyId||!rawPublicKeyHex||!authorityEndpoint||!authorityKeyId||!authorityKey)return"));
 assert.ok(hook.includes("window.setInterval(()=>void run(true),60_000)"));
 assert.ok(hook.includes("window.setInterval(()=>void run(false),20_000)"));
 assert.ok(hook.includes("newWebsiteResearchAuthorityChallenge(binding)"));assert.ok(hook.includes("websiteResearchAuthorityBinding("));
 assert.ok(hook.includes('credentials:"omit"'));assert.ok(!hook.includes("localStorage"));
});
