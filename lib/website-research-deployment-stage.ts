/** Node-only staging adapter. It replays the signed private journal against
 * a separately trusted current head, verifies complete public snapshots,
 * and produces a public-safe envelope plus a SEPARATE proposed deployment pin.
 * Neither the proposed pin nor the envelope enables the feature or publishes. */
import {createPublicKey,sign,type KeyObject} from "node:crypto";
import {stageWebsiteResearchRelease,type OperatorConfig} from "./website-research-writer";
import {projectWebsiteResearchLinks,websiteResearchHash} from "./website-research-links";
import {verifyWebsiteResearchContext,verifyWebsiteResearchDeployment,WEBSITE_RESEARCH_RELEASE_SOURCE,type WebsiteResearchPublicRelease,type WebsiteResearchSnapshotBytes,type WebsiteResearchDeploymentPin,type WebsiteResearchContextReceipt,websiteResearchContextSigningBytes} from "./website-research-release";
import {buildHomepageFavoriteAffinityProfile} from "./homepage-recommendation";
import {EMPTY_HOMEPAGE_PREFERENCES} from "./homepage-preferences";
import {assessHomepagePublication} from "./homepage-publication-quality";

export async function prepareWebsiteResearchDeployment(journal:unknown,config:OperatorConfig,expectedHead:string,bytes:WebsiteResearchSnapshotBytes,tracks:readonly string[],now:number,validUntil:string){
 const expires=Date.parse(validUntil);
 if(!Number.isFinite(now)||!Number.isFinite(expires)||new Date(expires).toISOString()!==validUntil||expires<=now||expires-now>86400000)throw Error("website_release_expiry");
 const privateStage=await stageWebsiteResearchRelease(journal,config,expectedHead,now);
 const context=await verifyWebsiteResearchContext(bytes,tracks);
 const rows=await projectWebsiteResearchLinks(privateStage.feed,privateStage.trust,{archive:context.archive,automatic:context.automatic,reviewed:context.reviewed,enabledTracks:tracks,nowMs:now,preferences:EMPTY_HOMEPAGE_PREFERENCES,favoriteProfile:buildHomepageFavoriteAffinityProfile([])});
 const allowed=new Set(rows.filter(x=>assessHomepagePublication(x).admitted).map(x=>x.id));
 const approvals=new Map(privateStage.trust.approvals.map(x=>[x.id,x]));
 const release:WebsiteResearchPublicRelease={schemaVersion:1,source:WEBSITE_RESEARCH_RELEASE_SOURCE,ledgerHead:privateStage.ledgerHead,generatedAt:new Date(now).toISOString(),validUntil,context:context.hashes,
   items:privateStage.feed.items.filter(x=>allowed.has(x.id)).map(x=>{const a=approvals.get(x.id)!;return {...x,importance:a.importance,qualityScore:a.qualityScore,expiresAt:a.expiresAt};}),tombstones:privateStage.feed.tombstones};
 const proposedPin={releaseHash:await websiteResearchHash(release),ledgerHead:privateStage.ledgerHead};
 const verified=await verifyWebsiteResearchDeployment(release,proposedPin,bytes,tracks,now);
 // Enforce agreement between private review/quality gate and public reader.
 if(verified.length!==release.items.length)throw Error("website_release_projection_mismatch");
 return {mode:"deployment-review-only" as const,release,proposedPin,activationAllowed:false,publish:false};
}

/** Renewal cannot change or extend the pinned authorization. The caller must
 * maintain the current trusted journal checkpoint and renewal sequence in an
 * independent transactional store; this function does not publish or persist. */
export async function prepareWebsiteResearchContextRenewal(base:WebsiteResearchPublicRelease,pin:WebsiteResearchDeploymentPin,journal:unknown,config:OperatorConfig,currentHead:string,bytes:WebsiteResearchSnapshotBytes,tracks:readonly string[],now:number,validUntil:string,sequence:number,signer:KeyObject){
 const key=pin.renewalKey,until=Date.parse(validUntil),baseUntil=Date.parse(base.validUntil),issued=Date.parse(base.generatedAt);
 if(!key||currentHead!==pin.ledgerHead||base.ledgerHead!==pin.ledgerHead||await websiteResearchHash(base)!==pin.releaseHash||!Number.isFinite(now)||!Number.isFinite(issued)||!Number.isFinite(baseUntil)||issued>now||baseUntil<=now||!Number.isFinite(until)||new Date(until).toISOString()!==validUntil||until<=now||until-now>15*60_000||until>baseUntil||!Number.isSafeInteger(sequence)||sequence<1)throw Error("website_context_stage_scope");
 if(signer.type!=="private"||signer.asymmetricKeyType!=="ed25519")throw Error("website_context_stage_key");
 const jwk=createPublicKey(signer).export({format:"jwk"});
 if(typeof jwk.x!=="string"||Buffer.from(jwk.x,"base64url").toString("hex")!==key.rawPublicKeyHex)throw Error("website_context_stage_key");
 // Re-run the same private permission, quality and original-title dedup gate.
 const refreshed=await prepareWebsiteResearchDeployment(journal,config,currentHead,bytes,tracks,now,validUntil);
 const baseRows=new Map(base.items.map(x=>[x.id,x])),allowedIds:string[]=[];
 for(const row of refreshed.release.items){
   const original=baseRows.get(row.id);
   // A refresh cannot add a new authorization, update metadata or extend expiry.
   if(original&&await websiteResearchHash(row)===await websiteResearchHash(original))allowedIds.push(row.id);
 }
 const receipt:WebsiteResearchContextReceipt={schemaVersion:1,source:"website-research-context-renewal",releaseHash:pin.releaseHash,ledgerHead:pin.ledgerHead,keyId:key.id,sequence,generatedAt:new Date(now).toISOString(),validUntil,context:refreshed.release.context,allowedIds:allowedIds.sort()};
 const signed={receipt,signatureHex:sign(null,await websiteResearchContextSigningBytes(receipt),signer).toString("hex")};
 const projected=await verifyWebsiteResearchDeployment(base,pin,bytes,tracks,now,signed);
 if(projected.length!==allowedIds.length)throw Error("website_context_stage_projection");
 return {mode:"context-renewal-review-only" as const,signed,activationAllowed:false,publish:false};
}
