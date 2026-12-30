import { capitalPaths, peerContacts } from "./venture-capital-data";
import { withExperience } from "./venture-contacts";
import { decisionCN } from "./venture-decision-cn";
import { decisionGrowth } from "./venture-decision-growth";
import { expandedContacts } from "./venture-contact-expansion";
import { adInvestors } from "./venture-ad-investors";
import { domesticInvestors } from "./venture-domestic-investors";
import { dealPeople } from "./venture-deal-people";
import { acquisitions } from "./venture-acquisitions";
import { contactSources } from "./venture-contact-sources";
import type { VentureSource } from "./venture-retention";
import type { FundLead } from "./venture-fundraising";
import type { ExtractedInvestment } from "./venture-extraction";
import { companies } from "./catalog-data";
import { buildInvestorIntelligence, investorEvidenceDateLabel } from "./innovation-investor-intelligence";
import { formatDisclosedMoney, investorEvidenceKindLabels, investorResearchReviewedAt } from "./innovation-investor-research";
import { chinaInstitutions, chinaInvestments, chinaLists, guidanceFunds, type GuidanceFund } from "./venture-china";
import { institutionDirectory } from "./institution-ranking-data";
import { institutionEventLayerRecords } from "./institution-data-layer-data";
import entities from "@/public/data/institution_entities.json";
import registry from "@/config/innovation_investor_registry_v2.json";
import equity from "@/public/data/institution_equity_relationships.json";
import people from "@/config/innovation_people_network.json";
import { additionalDisclosures, type VentureDisclosure } from "./venture-disclosures";
import watchlist from "@/config/star_vc_watchlist.json";

// Project public fields only. Keep separate populations separate, in particular
// registered research subjects vs ranked institutions vs prospectus shareholders.
export function ventureDirectory() {
  const published = new Set(companies.map(company => company.slug));
  const researchIds = new Map<string, string>();
  const aliases = new Map(entities.entities.map(row => [row.name, row.aliases]));
  // Only bridge exact, reviewed names. Historical lineage (e.g. HongShan
  // and Sequoia Capital) does not confer shared attribution.
  for (const row of registry.institutions) {
    const matches = row.aliases.filter(alias => aliases.has(alias));
    if (matches.length === 1) {
      const key = matches[0];
      researchIds.set(key, row.id);
      aliases.set(key, [...new Set([...aliases.get(key)!, ...row.aliases])]);
    }
  }
  const research = buildInvestorIntelligence();
  const roles: Record<string, string> = {
    lead: "领投", "co-lead": "联合领投", participant: "参投",
    "sole-investor": "独家投资", "disclosed-investor": "已披露投资方",
  };
  const disclosures: VentureDisclosure[] = [...additionalDisclosures, ...chinaInvestments];
  for (const row of research) {
    for (const event of row.events) {
      const shared = {
        institutionId: row.institutionId, date: event.datePrecision === "unknown" ? "" : event.date,
        publisher: event.sourcePublisher, url: event.sourceUrl,
      };
      if (event.kind === "investment" && event.projectName) {
        disclosures.push({
          ...shared, kind: "investment", title: event.projectName, round: event.round,
          role: roles[event.participation ?? ""] ?? "已披露投资方",
          roundAmount: event.roundAmount ? formatDisclosedMoney(event.roundAmount) : undefined,
          investorAmount: event.investorAmount ? formatDisclosedMoney(event.investorAmount) : undefined,
        });
      } else if (event.kind === "fund-announcement" && !disclosures.some(d =>
        d.kind === "fund" && d.institutionId === row.institutionId && d.url === event.sourceUrl)) {
        disclosures.push({ ...shared, kind: "fund", title: event.headline, stage: "基金公告" });
      }
    }
  }
  const directory = institutionDirectory.map(row => ({
    name: row.name, aliases: aliases.get(row.name) ?? [row.name],
    researchId: researchIds.get(row.name), officialUrl: row.officialUrl,
    slug: row.profileSlug, type: row.type, region: row.region as string,
    stages: row.stages, sectors: row.sectors,
    lists: chinaLists.filter(list => list.names.includes(row.name)).map(({ label, url }) => ({ label, url })),
    guide: undefined as GuidanceFund | undefined,
    source: undefined as string | undefined,
  }));
  const known = new Set([...directory.map(row => row.name), ...research.map(row => row.name)]);
  const extra = (name: string, source: string, guide?: GuidanceFund, region = "中国", kind = "项目披露投资方") => {
    if (known.has(name)) return;
    known.add(name);
    directory.push({
      name, aliases: [name, ...(guide?.aliases ?? [])], region: guide?.region ?? region,
      sectors: guide?.sectors ?? [], type: guide ? "政府引导基金 / 产业母基金" : kind,
      stages: "", slug: undefined, researchId: undefined, officialUrl: undefined, lists: [], guide, source,
    });
  };
  for (const item of chinaInstitutions) {
    if (known.has(item.name)) continue;
    known.add(item.name);
    directory.push({
      ...item, aliases: [...new Set([item.name, ...item.aliases])],
      type: item.type === "产业资本" ? "产业资本/CVC" : item.type,
      slug: undefined, researchId: undefined, officialUrl: item.officialUrl,
      lists: [], guide: undefined,
    });
  }
  for (const guide of guidanceFunds) extra(guide.name, guide.url, guide);
  // Give named participants an evidence link even if the ranking directory
  // does not cover them. Never transfer a manager's portfolio to its funds.
  for (const d of disclosures) {
    if (d.kind !== "investment" || !d.dealId) continue;
    if (!research.some(row => row.institutionId === d.institutionId)) extra(d.institutionId, d.url, undefined, d.defaultInvestorRegion);
    for (const [name] of d.coInvestors ?? []) extra(name, d.url, undefined, d.defaultInvestorRegion);
  }
  for (const edge of capitalPaths) {
    if (!edge.firm || edge.kind === "待核线索") continue;
    const abroad = ["Skai", "Triple Whale", "Madgicx"].includes(edge.peer);
    extra(edge.firm, edge.refs[0], undefined, abroad ? "海外" : "中国",
      edge.kind === "管理关联" ? "基金管理关联" : "项目披露投资方或历史股东");
  }
  // Explicitly named investors outside the ranked list. Keep the original
  // names, with no inferred parent or affiliation.
  for (const name of ["国投聚力", "勤智资本"]) extra(name,
    "https://www.neuroxess.com/news/naohukejiwancheng7yiyuanblunrongziguotoujulishenchuangtouyuqinzhizibenlingtou");
  extra("浙创投", "https://infiforce.cn/news-detail?id=2119626622465462273");
  // The watchlist is a subset of the verified ledger. Join by prospectus
  // row, not by display name (short names can differ from legal names).
  const evidenceKey = (slug: string, url: string, page: number, excerpt: string) =>
    JSON.stringify([slug, url, page, excerpt]);
  const tracked = new Map(watchlist.institutions.flatMap(row => row.portfolioCompanies.map(company =>
    [evidenceKey(company.slug, company.prospectusUrl, company.sourcePage, company.evidence), row.name] as const)));
  return {
    version: 1,
    contactSources: withExperience([...contactSources, ...expandedContacts, ...adInvestors, ...domesticInvestors, ...dealPeople, ...peerContacts],
      [...decisionCN, ...decisionGrowth]),
    fundLeads: [] as FundLead[],
    automatic: [] as ExtractedInvestment[],
    sourceArchive: [] as VentureSource[],
    peerItems: [] as VentureSource[],
    peerScans: [] as { publisher: string; count: number; ok: boolean }[],
    lastScan: "",
    scanTotal: 0, scanOK: 0,
    reviewedAt: investorResearchReviewedAt,
    acquisitions,
    disclosures: disclosures.sort((a, b) => b.date.localeCompare(a.date)),
    directory,
    research: research.map(row => {
      const identity = registry.institutions.find(item => item.id === row.institutionId)!;
      return {
        id: row.institutionId, name: row.name, sectors: row.focusAreas,
        aliases: identity.aliases, region: identity.regionGroup, officialUrl: identity.officialSources.homepage,
        team: people.people.filter(p => p.kind === "investor" && p.institutionId === row.institutionId)
          .map(p => ({ name: p.name, role: p.profileRole, url: p.officialSource.url,
            topics: p.topics, asOf: p.officialSource.checkedAt })),
        events: row.events.map(event => ({
          id: event.evidenceId, date: investorEvidenceDateLabel(event.date, event.datePrecision),
          kind: investorEvidenceKindLabels[event.kind], title: event.headline, project: event.projectName,
          url: event.sourceUrl, speakers: event.viewpoints.map(person => person.name),
        })),
      };
    }),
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
