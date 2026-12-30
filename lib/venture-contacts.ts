import type { FitRow } from "./venture-fit";
import { homepageMaterialUrl } from "./homepage-event-identity";

type Firm = FitRow["firm"];
export const projectRoles = {
  lead: "明确经办或出手", portfolio: "项目列名或代表案例", board: "董事会角色", comment: "公开发言或复盘",
};
export const managementRole = (p: ContactSource) =>
  /(?:主管|管理|创始)合伙人|首席投资官|投资负责人|\b(?:managing partner|general partner|chief investment officer)\b/iu.test(p.role);
export type ContactSource = {
  firm: string; name: string; role: string; sectors: string[]; url: string; asOf?: string;
  workEmail?: string;
  focusSource?: string;
  project?: { name: string; relation: string; url: string; evidence: keyof typeof projectRoles };
  // A biography can establish individual experience without establishing a
  // dated transaction by the current employer.
  experience?: ContactSource["project"];
};
export type VentureContact = ContactSource & {
  topics: string[]; mentions: NonNullable<Firm["record"]>["events"];
  profile: Firm; kind: "partner" | "director" | "member" | "author";
};

const fold = (s: string) => s.normalize("NFKC").toLowerCase().trim();
export const handled = (p: ContactSource) => p.project?.evidence === "lead" || p.experience?.evidence === "lead";
export const investmentManager = (p: ContactSource) => /投资经理|投资总监|投资副总裁|投资董事|投资团队(?:资深)?总监|\b(?:investment manager|investment director|principal)\b/iu.test(p.role);
export const decisionContact = (p: ContactSource) =>
  handled(p) || [p.project, p.experience].some(d => d?.evidence === "portfolio") ||
    investmentManager(p) || /投资负责人|首席投资官/u.test(p.role);

export function withExperience(existing: ContactSource[], additions: ContactSource[]) {
  const id = (p: ContactSource) => JSON.stringify([p.firm, fold(p.name)]);
  const records = new Map(existing.map(p => [id(p), p]));
  for (const entry of additions) {
    const { project: experience, ...person } = entry;
    const prev = records.get(id(person));
    records.set(id(person), { ...prev, ...person, experience });
  }
  return [...records.values()];
}
function roleKind(role: string): VentureContact["kind"] {
  if (/合伙人|\bpartner\b/iu.test(role)) return "partner";
  if (/投资总监|投资团队(?:资深)?总监|执行董事|投资董事|投资负责人|董事总经理|\bdirector\b|\bprincipal\b/iu.test(role)) return "director";
  if (/署名|作者|撰稿|引述/u.test(role)) return "author";
  return "member";
}

export function investorContacts(profiles: readonly Firm[], sources: readonly ContactSource[] = []) {
  const byName = new Map(profiles.map(p => [p.name, p]));
  const result = new Map<string, VentureContact>();
  const add = (person: ContactSource, topics: string[]) => {
    const profile = byName.get(person.firm);
    if (!profile || !person.name.trim() || !person.role.trim() || !homepageMaterialUrl(person.url)) return;
    const id = JSON.stringify([profile.name, fold(person.name)]);
    const prior = result.get(id);
    // An author, a project mention or an institution's sector list is not
    // evidence of an individual's mandate, deal ownership or current role.
    const mentions = (profile.record?.events ?? []).filter(e =>
      e.speakers.some(s => fold(s) === fold(person.name)) && homepageMaterialUrl(e.url));
    result.set(id, { ...person, profile, kind: roleKind(person.role), mentions,
      topics: [...new Set([...(prior?.topics ?? []), ...topics])] });
  };
  for (const profile of profiles) for (const person of profile.people) {
    add({ firm: profile.name, name: person.name, role: person.role, sectors: [],
      asOf: person.asOf, url: person.url }, person.topics ?? []);
  }
  for (const source of sources) add(source, []);
  return [...result.values()].sort((a, b) => Number(!!b.sectors.length) - Number(!!a.sectors.length) ||
    Number(b.kind === "partner") - Number(a.kind === "partner") ||
    b.mentions.length - a.mentions.length || a.firm.localeCompare(b.firm, "zh-CN") ||
    a.name.localeCompare(b.name, "zh-CN"));
}

export function findContacts(contacts: readonly VentureContact[], query: string, facet = "") {
  const words = fold(query).split(/\s+/u).filter(Boolean);
  const matches = contacts.filter(p => {
    if (facet === "decision" && !decisionContact(p)) return false;
    if (facet === "manager" && !investmentManager(p)) return false;
    if (facet === "case" && !p.project) return false;
    if (facet === "management" && !managementRole(p)) return false;
    if (Object.hasOwn(projectRoles, facet) && facet !== p.project?.evidence && facet !== p.experience?.evidence) return false;
    if (facet === "cn-tech" && (p.profile.region !== "中国" || p.kind === "author" ||
      !p.sectors.some(s => /AI\s*(?:应用|智能体)|企业级\s*AI|企业服务|企业软件|广告|营销|人工智能应用|SaaS/iu.test(s)))) return false;
    if (facet === "email" && !p.workEmail) return false;
    if (facet === "focus" && !p.sectors.length) return false;
    if (facet === "evidence" && !p.mentions.length) return false;
    if (["partner", "director", "author"].includes(facet) && facet !== p.kind) return false;
    const terms = fold([p.name, p.firm, ...p.profile.aliases, p.role, ...p.sectors, ...p.topics, p.project?.name, p.experience?.name,
      ...p.mentions.map(m => m.project)].join(" "));
    return words.every(w => terms.includes(w));
  });
  if (facet === "case" || facet === "decision" || facet === "manager" || facet === "lead") matches.sort((a, b) =>
    Number(handled(b)) - Number(handled(a)) || Number(b.profile.region === "中国") - Number(a.profile.region === "中国") ||
    Number(!!(b.project || b.experience)) - Number(!!(a.project || a.experience)));
  return matches;
}
