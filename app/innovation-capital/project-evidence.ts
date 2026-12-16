import type { InnovationInvestor, InvestorEvidenceRecord } from "@/lib/innovation-investor-research";

export type Project = { id: string; company: string; aliases?: string[] };
type Source = Pick<InvestorEvidenceRecord, "kind" | "project" | "institutionId" | "summary" | "source" | "id">;
export type ProjectLinks = Record<string, {
  id: string; institution: string; project: string; kind: string; summary: string; url: string;
}[]>;

// Only explicit names or listed aliases that identify a single tracked project.
// An institution mention, similar company name or broker is never an investment.
export function reviewedProjectLinks(
  projects: readonly Project[],
  institutions: readonly Pick<InnovationInvestor, "id" | "name">[],
  records: readonly Source[],
): ProjectLinks {
  const links: ProjectLinks = {};
  const names = new Map(institutions.map((item) => [item.id, item.name]));
  for (const item of records) {
    const name = names.get(item.institutionId);
    const project = item.project;
    if (!name || !project || !item.source.url || !["portfolio-relationship", "investment"].includes(item.kind)) continue;
    const matched = projects.filter((row) => row.company === project || row.aliases?.includes(project));
    if (matched.length !== 1) continue;
    (links[matched[0].id] ??= []).push({
      id: item.id, institution: name, project, kind: item.kind, summary: item.summary, url: item.source.url,
    });
  }
  return links;
}
