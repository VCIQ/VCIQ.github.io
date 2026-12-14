import type {WebsiteResearchDeploymentPin} from "./website-research-release";
import type {WebsiteResearchAuthorityConfig} from "./website-research-authority";
// Public identity from the independent Worker deployment receipt and live
// acceptance VCIQ/tracking-admin#476. Not a publication authorization.
const VERIFIED_AUTHORITY:Readonly<WebsiteResearchAuthorityConfig>=Object.freeze({
 endpoint:"https://vciq-website-authority.jack-linjie.workers.dev/v1/website-research-authority/proof",
 keyId:"website-edge-20261214",
 rawPublicKeyHex:"e0498cb826a0877e87b6e57c7724bcfa32e9b8181697da01ba3b7c0c21bb325f"
});
const VERIFIED_CONTEXT_ENDPOINT="https://vciq-website-authority.jack-linjie.workers.dev/v1/website-research-authority/context";
export function reviewedWebsiteResearchTransport(){
 return {authority:{...VERIFIED_AUTHORITY},contextEndpoint:VERIFIED_CONTEXT_ENDPOINT};
}
/** First independently signed and owner-approved BCG link-only batch.
 * The exact release is pinned, not trusted from remote data. A current signed
 * renewal AND a fresh live nonce proof are still mandatory for display.
 * The authority remains inert until the separate production transaction. */
const FIRST_BATCH=Object.freeze({
 releaseHash:"579b5bd69806603412e37eb3c79456156cd14c4d350fa5652bcb65875304630d",
 ledgerHead:"4aad00063bd071c204daeff10d39e7b49771e5387822863dae66681aa8a72909",
 renewalKey:Object.freeze({id:"bcg-first-batch-renewal-20261214",rawPublicKeyHex:"ff787de7330c774517a1caa02653af24e9aa3336d6a639eb201736b7f50dd194"})
});
const FIRST_BATCH_FROM=Date.parse("2026-12-14T11:44:27.768Z");
const FIRST_BATCH_UNTIL=Date.parse("2026-12-15T10:35:52.153Z");
export function currentWebsiteResearchDeploymentPin(now=Date.now()):WebsiteResearchDeploymentPin|null {
 if(!Number.isFinite(now)||now<FIRST_BATCH_FROM||now>=FIRST_BATCH_UNTIL)return null;
 return {...FIRST_BATCH,renewalKey:{...FIRST_BATCH.renewalKey}};
}
export function currentWebsiteResearchAuthority(now=Date.now()):WebsiteResearchAuthorityConfig|null {
 return currentWebsiteResearchDeploymentPin(now)?reviewedWebsiteResearchTransport().authority:null;
}
export function currentWebsiteResearchContextEndpoint(now=Date.now()):string|null {
 return currentWebsiteResearchDeploymentPin(now)?VERIFIED_CONTEXT_ENDPOINT:null;
}
