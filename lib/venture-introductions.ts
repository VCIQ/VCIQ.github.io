import { homepageMaterialUrl } from "./homepage-event-identity";
import { coreName, exited, holding, matchesRival } from "./venture-capital";
import { investmentManager, managementRole, type VentureContact } from "./venture-contacts";
import { projectKey, verifiedDeals } from "./venture-fit";
import { isMarketing, marketingFocus } from "./venture-marketing";
import { ventureWindow, type ventureNetwork } from "./venture-network";
import { peerNames } from "./venture-peers";
import type { Entry } from "./venture-pipeline";
import type { PoolRow } from "./venture-pool";
import { priorityReview, type PriorityItem } from "./venture-priority";

export type Intro = {
  kind: "共同投资" | "已投企业" | "团队关系";
  via: string; reason: string; url: string; date?: string; known: boolean; review: boolean;
};
type Pairs = ReturnType<typeof ventureNetwork>["pairs"];
const fold = (s: string) => s.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
const invested = (role: string) => /^(?:领投|联合领投|跟投|参投|追加|联合投资|独家投资|独投|认购|战略投资|战略参投|已披露投资方)$/u.test(role);

// Public links support an introduction inquiry only. Pipeline progress can
// prioritize an organization but never establishes a personal relationship.
export function introductions(item: PriorityItem, pairs: Pairs, contacts: VentureContact[],
  entries: Entry[], rows: PoolRow[], rivals: readonly string[], now: number, known: readonly string[]): Intro[] {
  const { name, row } = item;
  const recent = ventureWindow(now, 365);
  const period = ventureWindow(now, 730);
  const familiar = new Set(known.map(fold).filter(Boolean));
  const progress = new Map(entries.map(e => [fold(e.name), e.step]));
  const byName = new Map(rows.map(r => [r.firm.name, r]));
  const stopped = (via: string) => {
    const bridge = byName.get(via);
    return bridge?.paused || bridge?.manual === "C" ||
      ["已完成", "暂缓", "不再跟进"].includes(progress.get(fold(via)) ?? "");
  };
  const rival = (title: string) => matchesRival(title, rivals);
  const deals = verifiedDeals(row.firm, period.end, true);
  if (row.paused || stopped(name) || row.paths.some(p => holding(p) && rival(p.peer)) ||
    deals.some(d => !exited(d.role) && rival(d.title))) return [];
  const avoid = (title: string) => !!coreName(title) || rival(title);
  const usable = deals.filter(d => period.includes(d.date) && homepageMaterialUrl(d.url) && invested(d.role) &&
    !avoid(d.title) && marketingFocus(d.sector ?? "")?.[0] !== "optimize");
  const options: { path: Intro; score: number; id: string }[] = [];
  function add(path: Omit<Intro, "known">, score: number, aliases: string[] = [], key = fold(path.via)) {
    if (!path.via.trim() || path.via === name || stopped(path.via) || avoid(path.via) || !homepageMaterialUrl(path.url)) return;
    const known = [path.via, ...aliases].some(n => familiar.has(fold(n)));
    const review = item.review || path.review || (!!path.date && !recent.includes(path.date));
    options.push({ path: { ...path, review, known }, score, id: path.kind + "/" + key });
  }
  for (const d of usable) {
    const adjacent = isMarketing(d);
    const round = d.round ? " · " + d.round : "";
    const request = adjacent ? "同属广告营销，先核实业务边界，只询问对接方式。" : "若认识创始团队，可请其转询投资负责人。";
    add({ kind: "已投企业", via: d.title, date: d.date, url: d.url, review: adjacent,
      reason: name + "曾投资该企业" + round + " · " + d.role + "。" + request },
    row.relevant.includes(d) ? 5 : 2, peerNames(d.title), projectKey(d));
  }

  const team = contacts.filter(p => p.kind !== "author" && p.name.trim() && p.role.trim() &&
    !/^(?:原|前|曾任|former\b)|已离职|已离任/iu.test(p.role) &&
    (!p.asOf || period.includes(p.asOf)) && homepageMaterialUrl(p.url) && !stopped(p.firm) &&
    ![p.project, p.experience].some(d => d && rival(d.name)));
  for (const pair of pairs) {
    const left = pair.left === name;
    if (!left && pair.right !== name) continue;
    const via = left ? pair.right : pair.left;
    if (stopped(via) || avoid(via)) continue;
    const bridge = byName.get(via);
    const caution = bridge && (priorityReview(bridge, rivals).review ||
      bridge.team.some(p => [p.experience, p.project].some(d => d && avoid(d.name))));
    const stage = progress.get(fold(via));
    for (const edge of pair.deals) {
      const d = edge.deal;
      const own = left ? edge.leftRole : edge.rightRole;
      const other = left ? edge.rightRole : edge.leftRole;
      // The graph can include automatically extracted cases. Require the
      // target's own reviewed copy of this exact round, including its role.
      const named = (firm: string, role: string, recordId?: string) =>
        d.institutionId === firm || d.institutionId === recordId ? d.role === role :
          d.coInvestors?.some(([member, disclosed]) => member === firm && disclosed === role);
      if (d.automatic || !d.dealId?.trim() || !d.round?.trim() || !invested(other) ||
        !named(name, own, row.firm.record?.id) || !named(via, other, bridge?.firm.record?.id) ||
        !d.coInvestors?.length || !usable.some(t => t.dealId === d.dealId && t.date === d.date &&
          t.url === d.url && t.title === d.title && t.round === d.round && t.role === own)) continue;
      const review = !!caution || /待核|未注明/u.test(d.round);
      const score = (stage && stage !== "待联系" ? 20 : 0) + (row.best?.dealId === d.dealId ? 8 : 4);
      add({ kind: "共同投资", via, date: d.date, url: d.url, review,
        reason: d.title + " · " + d.round + "，" + via + other + "，" + name + own + "。可先询问双方经办团队是否方便转介。" },
      score, bridge?.firm.aliases);
      // A person involved in the same project may have handled another
      // round. A career entry or a public quote cannot create this link.
      for (const p of team) {
        const project = p.project;
        if (p.firm !== via || project?.evidence !== "lead" || project.name !== d.title) continue;
        add({ kind: "团队关系", via: p.name, date: p.asOf, url: project.url, review: true,
          reason: via + "的" + p.name + "有参与" + d.title + "的记录。个人经办轮次待核，可先询问是否了解" + name + "的对接人。" }, 7);
      }
    }
  }
  for (const p of team) {
    if (p.firm !== name || !(p.kind === "partner" || p.kind === "director" || investmentManager(p) || managementRole(p))) continue;
    const lead = p.project?.evidence === "lead" && usable.some(d => d.title === p.project?.name) ? p.project : undefined;
    const request = "先核实当前分工，再询问负责 AI 广告的同事。";
    add({ kind: "团队关系", via: p.name, date: p.asOf, url: lead?.url ?? p.url, review: false,
      reason: lead ? "公开资料记载其参与" + lead.name + "投资。" + request : name + "公开资料列为" + p.role + "。" + request },
    lead ? 9 : item.people.find(c => c.person.name === p.name)?.value ?? 0);
  }

  options.sort((a, b) => Number(b.path.known) - Number(a.path.known) || Number(a.path.review) - Number(b.path.review) ||
    b.score - a.score || (b.path.date ?? "").localeCompare(a.path.date ?? "") || a.id.localeCompare(b.id, "zh-CN"));
  const seen = new Set<string>();
  const kinds = new Set<Intro["kind"]>();
  const first: Intro[] = [], others: Intro[] = [];
  for (const { id, path } of options) {
    if (seen.has(id)) continue;
    seen.add(id);
    (path.known || !kinds.has(path.kind) ? first : others).push(path);
    kinds.add(path.kind);
  }
  return [...first, ...others].slice(0, 6);
}
