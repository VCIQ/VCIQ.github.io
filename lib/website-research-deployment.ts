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
/** Second independently signed, owner-approved OECD and BCG link-only batch.
 * The exact release is pinned, not trusted from remote data. A current signed
 * renewal AND a fresh live nonce proof are still mandatory for display.
 * The authority remains inert until the separate production transaction. */
const SECOND_BATCH=Object.freeze({
 releaseHash:"d039ede8346f37b30c3ac39ea93a38f41b6b8385c0e095722748e828b5e3d4c8",
 ledgerHead:"2e84262807d0b5f98a64cd8afac2eed65b70ca60fd51d9419969de7ff2fd8b3f",
 renewalKey:Object.freeze({id:"website-second-renewal-6fc5b9828a1fb61d",rawPublicKeyHex:"e98deab62f36735d561cf0505bc73c5fe82ebecda796920bcc9021e18e426073"})
});
const SECOND_BATCH_FROM=Date.parse("2026-12-15T13:37:34.970Z");
const SECOND_BATCH_UNTIL=Date.parse("2026-12-16T12:37:34.970Z");
export function currentWebsiteResearchDeploymentPin(now=Date.now()):WebsiteResearchDeploymentPin|null {
 if(!Number.isFinite(now)||now<SECOND_BATCH_FROM||now>=SECOND_BATCH_UNTIL)return null;
 return {...SECOND_BATCH,renewalKey:{...SECOND_BATCH.renewalKey}};
}
export function currentWebsiteResearchAuthority(now=Date.now()):WebsiteResearchAuthorityConfig|null {
 return currentWebsiteResearchDeploymentPin(now)?reviewedWebsiteResearchTransport().authority:null;
}
export function currentWebsiteResearchContextEndpoint(now=Date.now()):string|null {
 return currentWebsiteResearchDeploymentPin(now)?VERIFIED_CONTEXT_ENDPOINT:null;
}
