import type {WebsiteResearchDeploymentPin} from "./website-research-release";
/** Disabled in this Draft. A future independently reviewed deployment must
 * pin the exact release hash AND current trusted journal checkpoint here.
 * Never derive this from the downloaded release or a query/localStorage flag. */
export function currentWebsiteResearchDeploymentPin():WebsiteResearchDeploymentPin|null {
 return null;
}
