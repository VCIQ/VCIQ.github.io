import test from "node:test";
import assert from "node:assert/strict";
import {createHash,generateKeyPairSync,sign} from "node:crypto";
import {readFileSync} from "node:fs";
import {newWebsiteResearchAuthorityChallenge,websiteResearchAuthorityBinding,verifyWebsiteResearchAuthorityProof,validateWebsiteResearchContextEndpoint,type WebsiteResearchAuthorityProof} from "../lib/website-research-authority";
import {currentWebsiteResearchAuthority,currentWebsiteResearchDeploymentPin,currentWebsiteResearchContextEndpoint,reviewedWebsiteResearchTransport} from "../lib/website-research-deployment";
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
test("actual page reader needs both independent pins and keeps proof polling separate; outside the release window is disabled",()=>{
 assert.equal(currentWebsiteResearchAuthority(now),null);assert.equal(currentWebsiteResearchDeploymentPin(now),null);assert.equal(currentWebsiteResearchContextEndpoint(now),null);
 const hook=readFileSync(new URL("../components/use-website-research-links.ts",import.meta.url),"utf8");
 assert.ok(hook.includes("if(!keyId||!rawPublicKeyHex||!authorityEndpoint||!authorityKeyId||!authorityKey||!contextEndpoint)return"));
 assert.ok(hook.includes("window.setInterval(()=>void run(true),60_000)"));
 assert.ok(hook.includes("window.setInterval(()=>void run(false),20_000)"));
 assert.ok(hook.includes("newWebsiteResearchAuthorityChallenge(binding)"));assert.ok(hook.includes("websiteResearchAuthorityBinding("));
 assert.ok(hook.includes('credentials:"omit"'));assert.ok(!hook.includes("localStorage"));
});

test("inline context has independent exact HTTPS pin; no cross-origin or legacy fallback",()=>{
 const proof={...cfg,endpoint:"https://authority.example.org/v1/website-research-authority/proof"};
 const endpoint="https://authority.example.org/v1/website-research-authority/context";
 assert.doesNotThrow(()=>validateWebsiteResearchContextEndpoint(endpoint,proof));
 for(const candidate of [endpoint+"?x=1",endpoint+"#",endpoint+"/",endpoint.replace("https:","http:"),endpoint.replace("authority.example.org","other.example.org"),endpoint.replace("authority.example.org","user@authority.example.org"),endpoint.replace("authority.example.org","authority.example.org:8443"),endpoint.replace("/context","/proof"),"/data/website-research-context.json",endpoint.replace("/context","/../website-research-authority/context")])assert.throws(()=>validateWebsiteResearchContextEndpoint(candidate,proof));
 assert.throws(()=>validateWebsiteResearchContextEndpoint(endpoint,cfg));
 const hook=readFileSync(new URL("../components/use-website-research-links.ts",import.meta.url),"utf8");
 assert.ok(hook.indexOf("validateWebsiteResearchContextEndpoint(contextEndpoint,config)")<hook.indexOf("bounded(contextEndpoint,64*1024,request.signal)"));
 assert.ok(!hook.includes("/data/website-research-context.json"));
 for(const required of ['cache:"no-store"','redirect:"error"','credentials:"omit"','referrerPolicy:"no-referrer"','verifyWebsiteResearchDeployment(release,currentPin,{archive,automatic,reviewed}', 'verifyWebsiteResearchRenewal(receipt,currentPin','websiteResearchAuthorityBinding(currentPin','await prove(binding'])assert.ok(hook.includes(required),required);
});


test("reviewed public transport pins exact accepted endpoint and key, with finite release window",()=>{
 const reviewed=reviewedWebsiteResearchTransport();
 assert.deepEqual(reviewed.authority,{endpoint:"https://vciq-website-authority.jack-linjie.workers.dev/v1/website-research-authority/proof",keyId:"website-edge-20261214",rawPublicKeyHex:"e0498cb826a0877e87b6e57c7724bcfa32e9b8181697da01ba3b7c0c21bb325f"});
 assert.equal(reviewed.contextEndpoint,"https://vciq-website-authority.jack-linjie.workers.dev/v1/website-research-authority/context");
 assert.doesNotThrow(()=>validateWebsiteResearchContextEndpoint(reviewed.contextEndpoint,reviewed.authority));
 const from=Date.parse("2026-12-15T13:37:34.970Z"),until=Date.parse("2026-12-16T12:37:34.970Z");
 assert.equal(currentWebsiteResearchDeploymentPin(Date.parse("2026-12-14T11:44:27.768Z")),null);
 assert.equal(currentWebsiteResearchDeploymentPin(from-1),null);
 assert.equal(currentWebsiteResearchDeploymentPin(until),null);
 assert.equal(currentWebsiteResearchAuthority(until),null);
 assert.equal(currentWebsiteResearchContextEndpoint(until),null);
 assert.equal(currentWebsiteResearchDeploymentPin(Number.NaN),null);
 assert.deepEqual(currentWebsiteResearchDeploymentPin(from),{"releaseHash":"d039ede8346f37b30c3ac39ea93a38f41b6b8385c0e095722748e828b5e3d4c8","ledgerHead":"2e84262807d0b5f98a64cd8afac2eed65b70ca60fd51d9419969de7ff2fd8b3f","renewalKey":{"id":"website-second-renewal-6fc5b9828a1fb61d","rawPublicKeyHex":"e98deab62f36735d561cf0505bc73c5fe82ebecda796920bcc9021e18e426073"}});
 assert.deepEqual(currentWebsiteResearchAuthority(from),reviewed.authority);
 assert.equal(currentWebsiteResearchContextEndpoint(from),reviewed.contextEndpoint);
 const copy=currentWebsiteResearchDeploymentPin(from)!;copy.renewalKey!.rawPublicKeyHex="f".repeat(64);
 assert.deepEqual(currentWebsiteResearchDeploymentPin(from),{"releaseHash":"d039ede8346f37b30c3ac39ea93a38f41b6b8385c0e095722748e828b5e3d4c8","ledgerHead":"2e84262807d0b5f98a64cd8afac2eed65b70ca60fd51d9419969de7ff2fd8b3f","renewalKey":{"id":"website-second-renewal-6fc5b9828a1fb61d","rawPublicKeyHex":"e98deab62f36735d561cf0505bc73c5fe82ebecda796920bcc9021e18e426073"}});
 reviewed.authority.endpoint="https://other.example.org/proof";
 assert.equal(reviewedWebsiteResearchTransport().authority.endpoint,"https://vciq-website-authority.jack-linjie.workers.dev/v1/website-research-authority/proof");
 const hook=readFileSync(new URL("../components/use-website-research-links.ts",import.meta.url),"utf8");
 assert.ok(hook.indexOf("if(!active||!releaseHash||!ledgerHead)return")<hook.indexOf("void run(true)"));
});
