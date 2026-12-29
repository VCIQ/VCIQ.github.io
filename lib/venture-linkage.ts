import type { ventureActivity } from "./venture-activity";
import type { VentureDisclosure } from "./venture-disclosures";
import { ventureWindow } from "./venture-network";
import { roundKey } from "./venture-preferences";

type Profiles = ReturnType<typeof ventureActivity>["profiles"];
type Close = Extract<VentureDisclosure, { kind: "fund" }>;
type Deal = Extract<VentureDisclosure, { kind: "investment" }>;
const fold = (s: string) => s.normalize("NFKC").toLowerCase().trim();
const key = (s: string) => fold(s).replace(/\s+/gu, "");
const newest = (a: VentureDisclosure, b: VentureDisclosure) => b.date.localeCompare(a.date);
const projects = (deals: Deal[]) => new Set(deals.map(d => key(d.title))).size;

// Compare two independent sets of disclosures for the same reviewed profile.
// Neither timing nor a common GP establishes which vehicle wrote a check.
export function ventureLinkage(profiles: Profiles, query: string, nowMs: number) {
  const funding = ventureWindow(nowMs, 180);
  const activity = ventureWindow(nowMs, 90);
  const recent = ventureWindow(nowMs);
  const terms = fold(query).split(/[\s、,]+/u).filter(Boolean);
  const rows = profiles.flatMap(firm => {
    const closes = new Map<string, Close>();
    const disclosures = [...firm.disclosures].sort(newest);
    for (const row of disclosures) {
      if (row.kind !== "fund" || !funding.includes(row.date) ||
        !["终关", "募集完成", "最终关闭"].includes(row.stage)) continue;
      const name = key(row.title);
      if (name && !closes.has(name)) closes.set(name, row);
    }
    if (!closes.size) return [];
    const funds = [...closes.values()];
    const rounds = new Map<string, Deal>();
    for (const row of disclosures) {
      if (row.kind !== "investment" || row.automatic || !activity.includes(row.date)) continue;
      const round = roundKey(row.round);
      // Collapse a second report of the same named round even on a later day.
      // Generic round descriptions can refer to more than one separate deal.
      const generic = !round || /未注明|未披露|新一轮|战略|unspecified/u.test(round);
      const id = JSON.stringify([key(row.title), round, generic ? row.dealId || row.url : null]);
      const previous = rounds.get(id);
      if (!previous || row.date < previous.date) rounds.set(id, row);
    }
    const deals = [...rounds.values()].sort(newest);
    const common = fold([...firm.aliases, ...funds.flatMap(f => [f.title, f.stage, f.amount, f.publisher])].join(" "));
    const remaining = terms.filter(t => !common.includes(t));
    if (remaining.length && !deals.some(d => {
      const text = fold([d.title, d.round, d.role, d.sector, d.publisher].join(" "));
      return remaining.every(t => text.includes(t));
    })) return [];
    const last30 = deals.filter(d => recent.includes(d.date));
    const count30 = projects(last30);
    const leads = last30.filter(d => ["领投", "联合领投", "独家投资"].includes(d.role)).length;
    const after = deals.filter(d => d.date > funds[0].date).length;
    return [{ firm, funds, deals, count30, rounds30: last30.length, leads, after,
      count90: projects(deals), busy: count30 >= 2 }];
  }).sort((a, b) => b.count30 - a.count30 || b.count90 - a.count90 ||
    b.leads - a.leads || b.funds[0].date.localeCompare(a.funds[0].date) ||
    a.firm.name.localeCompare(b.firm.name, "zh-CN"));
  const linked = rows.filter(r => r.deals.length > 0);
  return { rows, linked, busy: linked.filter(r => r.busy), funding, activity, recent };
}

export type LinkageRow = ReturnType<typeof ventureLinkage>["rows"][number];
