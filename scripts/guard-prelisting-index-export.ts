/** Check only the fresh Pages export; never modify tracked public data. */
import { existsSync, readFileSync, unlinkSync } from "node:fs";
import { join } from "node:path";
import { articleCompany, configuredPrelistingCompanies } from "../lib/prelisting-collection-summary";
import { rawIndependentIndexIsCurrent } from "../lib/prelisting-independent-index";
import { governanceSha256 } from "../lib/prelisting-index-governance";
import { homepageMaterialUrl } from "../lib/homepage-event-identity";

const root = process.cwd();
const path = join(root, "out/data/prelisting_independent_index.json");
const read = (name: string) => readFileSync(join(root, name));
if (existsSync(path)) {
  let valid = false;
  try {
    const raw = readFileSync(path);
    const snapshot = read("out/data/articles.json");
    const companies = configuredPrelistingCompanies(
      JSON.parse(read("config/user_tracking.json").toString("utf8")),
      JSON.parse(read("config/company_registry.json").toString("utf8")));
    valid = raw.equals(read("public/data/prelisting_independent_index.json"))
      && snapshot.equals(read("public/data/articles.json"))
      && rawIndependentIndexIsCurrent(snapshot, raw, companies, articleCompany,
        homepageMaterialUrl, new Date().toISOString().slice(0, 10), governanceSha256(read));
  } catch { /* Missing inputs must not leave raw independent rows public. */ }
  if (!valid) {
    unlinkSync(path);
    console.log("Omitted stale or invalid independent company index from Pages export.");
  }
}
