/** Node-only staging adapter. It replays the signed private journal against
 * a separately trusted current head, verifies complete public snapshots,
 * and produces a public-safe envelope plus a SEPARATE proposed deployment pin.
 * Neither the proposed pin nor the envelope enables the feature or publishes. */
import {stageWebsiteResearchRelease,type OperatorConfig} from "./website-research-writer";
import {projectWebsiteResearchLinks,websiteResearchHash} from "./website-research-links";
import {verifyWebsiteResearchContext,verifyWebsiteResearchDeployment,WEBSITE_RESEARCH_RELEASE_SOURCE,type WebsiteResearchPublicRelease,type WebsiteResearchSnapshotBytes} from "./website-research-release";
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
