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
/** No authorized base release, renewal key or journal checkpoint yet.
 * Never derive activation from downloaded data or browser state. */
export function currentWebsiteResearchDeploymentPin():WebsiteResearchDeploymentPin|null {
 return null;
}
// No requests until a separately approved release is pinned.
export function currentWebsiteResearchAuthority():WebsiteResearchAuthorityConfig|null {
 return currentWebsiteResearchDeploymentPin()?reviewedWebsiteResearchTransport().authority:null;
}
export function currentWebsiteResearchContextEndpoint():string|null {
 return currentWebsiteResearchDeploymentPin()?VERIFIED_CONTEXT_ENDPOINT:null;
}
