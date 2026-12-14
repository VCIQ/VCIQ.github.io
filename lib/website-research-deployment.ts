import type {WebsiteResearchDeploymentPin} from "./website-research-release";
import type {WebsiteResearchAuthorityConfig} from "./website-research-authority";
/** Disabled in this Draft. A future independently reviewed deployment must
 * pin the exact release hash AND current trusted journal checkpoint here.
 * Never derive this from the downloaded release or a query/localStorage flag. */
export function currentWebsiteResearchDeploymentPin():WebsiteResearchDeploymentPin|null {
 return null;
}

/** Must be independently reviewed with the deployment pin. No live endpoint
 * or public key is provisioned. A base release alone cannot enable the UI. */
export function currentWebsiteResearchAuthority():WebsiteResearchAuthorityConfig|null { return null; }

/** Independently reviewed fixed HTTPS context endpoint. Disabled until dedicated runtime, TLS, reader permissions and source approval are proven. */
export function currentWebsiteResearchContextEndpoint():string|null { return null; }
