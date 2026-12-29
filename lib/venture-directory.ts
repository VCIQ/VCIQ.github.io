import { companies } from "./catalog-data";
import { buildInvestorIntelligence, investorEvidenceDateLabel } from "./innovation-investor-intelligence";
import { investorEvidenceKindLabels, investorResearchReviewedAt } from "./innovation-investor-research";
import { institutionDirectory } from "./institution-ranking-data";
import { institutionEventLayerRecords } from "./institution-data-layer-data";
import entities from "@/public/data/institution_entities.json";
import registry from "@/config/innovation_investor_registry_v2.json";
import equity from "@/public/data/institution_equity_relationships.json";
import watchlist from "@/config/star_vc_watchlist.json";

// Project public fields only. Keep separate populations separate, in particular
// registered research subjects vs ranked institutions vs prospectus shareholders.
export function ventureDirectory() {
  const published = new Set(companies.map(company => company.slug));
  const aliases = new Map(entities.entities.map(row => [row.name, row.aliases]));
  // Only bridge exact, reviewed names. Historical lineage (e.g. HongShan
  // and Sequoia Capital) does not confer shared attribution.
  for (const row of registry.institutions) {
    const matches = row.aliases.filter(alias => aliases.has(alias));
    if (matches.length === 1) {
      const key = matches[0];
      aliases.set(key, [...new Set([...aliases.get(key)!, ...row.aliases])]);
    }
  }
  const research = buildInvestorIntelligence();
  // The watchlist is a subset of the verified ledger. Join by prospectus
  // row, not by display name (short names can differ from legal names).
  const evidenceKey = (slug: string, url: string, page: number, excerpt: string) =>
    JSON.stringify([slug, url, page, excerpt]);
  const tracked = new Map(watchlist.institutions.flatMap(row => row.portfolioCompanies.map(company =>
    [evidenceKey(company.slug, company.prospectusUrl, company.sourcePage, company.evidence), row.name] as const)));
  return {
    version: 1,
    reviewedAt: investorResearchReviewedAt,
    directory: institutionDirectory.map(row => ({
      name: row.name, aliases: aliases.get(row.name) ?? [row.name],
      slug: row.profileSlug, type: row.type, region: row.region,
      stages: row.stages, sectors: row.sectors,
    })),
    research: research.map(row => ({
      id: row.institutionId, name: row.name, sectors: row.focusAreas,
      aliases: registry.institutions.find(item => item.id === row.institutionId)!.aliases,
      events: row.events.map(event => ({
        id: event.evidenceId, date: investorEvidenceDateLabel(event.date, event.datePrecision),
        kind: investorEvidenceKindLabels[event.kind], title: event.headline, project: event.projectName,
        url: event.sourceUrl, speakers: event.viewpoints.map(person => person.name),
      })),
    })),
    holdings: equity.relationships
      .filter(row => row.review.status === "verified" && row.review.source === "manifest")
      .map(({ id, company, investor, holding, evidence }) => ({
        id, name: investor.name, company: company.name, ticker: company.ticker, sector: company.sector,
        trackedName: tracked.get(evidenceKey(company.slug, evidence.prospectusUrl, evidence.sourcePage, evidence.excerpt)),
        slug: published.has(company.slug) ? company.slug : undefined,
        pct: holding.preIpoOwnershipPct, url: evidence.prospectusUrl, page: evidence.sourcePage,
      })),
    attributed: institutionEventLayerRecords
      .filter(row => row.scope === "institution-event" && row.attributionStatus === "attributed")
      .map(row => ({ id: row.articleId, url: row.source.url, names: row.institutionNames })),
  };
}

export type VentureDirectory = ReturnType<typeof ventureDirectory>;
