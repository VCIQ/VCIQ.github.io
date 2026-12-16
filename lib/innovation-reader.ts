import type { InnovationCapitalMatchedObject, InnovationCapitalFeedItem } from "./homepage-innovation-capital-channel";
import type { LiveIntelligenceEvent } from "./use-articles";
import { articleCompany, type PrelistingCompany } from "./prelisting-collection-summary";

export const VIEWS = ["全部动态", "重点企业", "上市进程", "融资与并购", "经营与技术", "机构投资", "产业线索"] as const;
export const EVIDENCE = ["全部证据", "原始披露", "媒体及其他", "待核验"] as const;
export type InnovationView = typeof VIEWS[number];
export type Evidence = typeof EVIDENCE[number];

export function searchHref(name: string) {
  return "/search/?q=" + encodeURIComponent(name.trim());
}

export function objectHref(object: Pick<InnovationCapitalMatchedObject, "type" | "name">) {
  const q = encodeURIComponent(object.name.trim());
  const root = "/innovation-capital/";
  switch (object.type) {
    case "project": return root + "?q=" + q + "#projects";
    case "lifecycle-project": return root + "?q=" + q + "#listing-lifecycle";
    case "broker": return root + "?broker=" + q + "#projects";
    case "institution": return root + "investors/?q=" + q + "#directory";
    case "mature-candidate": return root + "?candidate=" + q + "#opportunity-pool";
    default: return searchHref(object.name);
  }
}

// Never infer tracked-company membership or a listing stage from a headline.
export function trackedArticleCompanies(articles: LiveIntelligenceEvent[], companies: PrelistingCompany[]) {
  const matches = new Map<string, string>();
  for (const item of articles) {
    if (!item.id || (!item.company && !item.companySlug) || item.entityResolutionStatus === "ambiguous") continue;
    const company = articleCompany(item, companies);
    if (company) matches.set(item.id, company);
  }
  return matches;
}

// Only the actual linked source qualifies, never an evidence tier inherited
// from another record by a shared cluster ID.
export function evidenceLabel(item: LiveIntelligenceEvent, isRss: boolean): Evidence {
  if (isRss || !item.source.level || /待交叉验证|低可信|未知/u.test(item.source.level) || item.qualityStatus === "低可信") return "待核验";
  return ["原始材料", "官方披露", "监管文件", "公司官方", "交易所公告", "券商官方", "投资机构官方"]
    .includes(item.source.level) ? "原始披露" : "媒体及其他";
}

// A cluster can explain relevance, but a different article must not inherit
// the cluster representative's evidence labels.
export function linkedEvidence(item: LiveIntelligenceEvent, rss: boolean, annotation: InnovationCapitalFeedItem) {
  const label = evidenceLabel(item, rss);
  const tier: InnovationCapitalFeedItem["evidenceTier"] = label === "原始披露" ? "primary" : label === "待核验" ? "discovery" : "trusted";
  return {
    ...annotation, evidenceTier: tier,
    reasonCodes: annotation.reasonCodes.filter(code => code !== "PRIMARY_EVIDENCE" && code !== "TRUSTED_EVIDENCE"
      && (code !== "INVESTOR_SOURCE_RESEARCH" || tier === "primary")),
  };
}

export function matchesInnovationView(view: InnovationView, item: LiveIntelligenceEvent,
  annotation: InnovationCapitalFeedItem | null, tracked: boolean, isRss: boolean) {
  const reasons = annotation?.reasonCodes ?? [];
  switch (view) {
    case "重点企业": return tracked;
    case "上市进程": return item.type === "IPO" || reasons.includes("LISTING_EVENT");
    case "融资与并购": return ["融资", "并购", "产业投资"].includes(item.type) || reasons.includes("FUNDING_EVENT");
    case "经营与技术": return ["技术突破", "产品发布", "商业进展", "财报"].includes(item.type) || reasons.includes("TECHNOLOGY_EVENT");
    case "机构投资": return Boolean(annotation?.matchedObjects.some(object => object.type === "institution"));
    case "产业线索": return isRss || annotation?.evidenceTier === "discovery" || item.source.level === "待交叉验证";
    default: return true;
  }
}

export function selection<T extends string>(options: readonly T[], value: string | null) {
  return options.find(option => option === value) ?? options[0];
}
