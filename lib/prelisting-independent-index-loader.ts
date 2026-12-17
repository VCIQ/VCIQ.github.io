import { readFileSync } from "node:fs";
import { join } from "node:path";
import { articleCompany, configuredPrelistingCompanies, isPrelistingCollectionTrack } from "./prelisting-collection-summary";
import { readIndependentRows } from "./prelisting-independent-index";
import { governanceSha256 } from "./prelisting-index-governance";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { applyArticleMetadataReview } from "./article-metadata-reviews";
import type { IntelligenceEvent } from "./intelligence-data";

function read(path: string) { return readFileSync(join(process.cwd(), path)); }

/** Server-only, scoped page loader; never changes the shared article feed. */
export function loadPrelistingPageEvents(scope: { trackSlug: string } | { companySlug: string }, baseline: IntelligenceEvent[]): IntelligenceEvent[] | null {
  try {
    if ("trackSlug" in scope && !isPrelistingCollectionTrack(scope.trackSlug)) return null;
    const companies = configuredPrelistingCompanies(JSON.parse(read("config/user_tracking.json").toString("utf8")),
      JSON.parse(read("config/company_registry.json").toString("utf8")));
    const targets = companies.filter(company => "trackSlug" in scope ? company.trackSlug === scope.trackSlug : company.companySlug === scope.companySlug);
    if (!targets.length) return null;
    const rows = readIndependentRows(read("public/data/articles.json"), read("public/data/prelisting_independent_index.json"),
      companies, articleCompany, homepageMaterialUrl, new Date().toISOString().slice(0, 10), governanceSha256(read));
    if (!rows) return null;
    const names = new Set(targets.map(company => company.company));
    const ids = new Set(baseline.map(article => article.id));
    const urls = new Set(baseline.map(article => homepageMaterialUrl(article.source.url)));
    const extra: IntelligenceEvent[] = [];
    for (const row of rows) {
      if (!names.has(row.company)) continue;
      const article = applyArticleMetadataReview(row.article);
      if (articleCompany(article, companies) !== row.company) return null;
      const url = homepageMaterialUrl(article.source.url);
      if (ids.has(article.id) || urls.has(url)) continue;
      ids.add(article.id); urls.add(url); extra.push(article);
    }
    return [...baseline, ...extra].sort((a, b) => b.publishedAt.localeCompare(a.publishedAt));
  } catch { return null; }
}
