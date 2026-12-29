import type { ventureActivity } from "./venture-activity";
import type { VentureDisclosure } from "./venture-disclosures";

type Profiles = ReturnType<typeof ventureActivity>["profiles"];
type Deal = Extract<VentureDisclosure, { kind: "investment" }>;
type Pair = {
  left: string; right: string;
  deals: { deal: Deal; leftRole: string; rightRole: string }[];
};
const fold = (s: string) => s.normalize("NFKC").trim().toLowerCase();
const day = 86_400_000;

// Inclusive, rolling Beijing calendar days. Never turn a month, a future
// announcement, a watchlist entry or a news mention into a confirmed event.
export function ventureWindow(nowMs: number, days = 30) {
  const beijing = nowMs + 8 * 3_600_000;
  const date = (ms: number) => new Date(ms).toISOString().slice(0, 10);
  const start = date(beijing - (days - 1) * day);
  const end = date(beijing);
  const includes = (s: string) => /^\d{4}-\d{2}-\d{2}$/u.test(s) && s >= start && s <= end &&
    Number.isFinite(Date.parse(s)) && date(Date.parse(s)) === s;
  return { start, end, includes };
}

export function ventureNetwork(profiles: Profiles, query: string, nowMs: number) {
  const window = ventureWindow(nowMs);
  const tokens = fold(query).split(/[\s、,+，]+/u).filter(Boolean);
  const matches = (terms: (string | undefined | null)[]) => {
    const content = fold(terms.join(" "));
    return tokens.every(term => content.includes(term));
  };
  const byName = new Map(profiles.map(firm => [firm.name, firm]));
  const edges = new Map<string, Pair>();
  const seen = new Set<string>();
  const partners = new Map<string, Set<string>>();
  const connect = (from: string, to: string) => {
    const names = partners.get(from) ?? new Set<string>();
    names.add(to);
    partners.set(from, names);
  };
  for (const firm of profiles) {
    for (const deal of firm.disclosures) {
      // Only an identified round with explicit parties can generate a pair.
      if (deal.kind !== "investment" || !deal.dealId || !deal.round || !deal.coInvestors?.length) continue;
      if (seen.has(deal.dealId)) continue;
      seen.add(deal.dealId);
      const members = new Map(deal.coInvestors.filter(([name]) => byName.has(name)));
      members.set(firm.name, deal.role);
      const names = [...members.keys()].sort();
      names.forEach((left, i) => {
        for (const right of names.slice(i + 1)) {
          const id = JSON.stringify([left, right]);
          const pair: Pair = edges.get(id) ?? { left, right, deals: [] };
          pair.deals.push({ deal, leftRole: members.get(left)!, rightRole: members.get(right)! });
          edges.set(id, pair);
          connect(left, right);
          connect(right, left);
        }
      });
    }
  }
  const pairs = [...edges.values()].filter(pair => matches([
    ...byName.get(pair.left)!.aliases, ...byName.get(pair.right)!.aliases,
    ...pair.deals.flatMap(({ deal }) => [deal.title, deal.round, deal.sector]),
  ]));
  for (const pair of pairs) pair.deals.sort((a, b) => b.deal.date.localeCompare(a.deal.date));
  pairs.sort((a, b) => b.deals.length - a.deals.length || b.deals[0].deal.date.localeCompare(a.deals[0].deal.date));
  const active = profiles.flatMap(firm => {
    const unique = new Map<string, VentureDisclosure>();
    for (const d of firm.disclosures) {
      if (!window.includes(d.date)) continue;
      if (d.kind === "fund" && !/^(终关|首关|募集完成|已募)(?:$|\s)/u.test(d.stage)) continue;
      const id = d.kind === "investment" && d.dealId ? d.dealId :
        JSON.stringify([d.kind, d.title, d.kind === "investment" ? d.round : d.stage, d.date]);
      if (!unique.has(id)) unique.set(id, d);
    }
    const events = [...unique.values()].sort((a, b) => b.date.localeCompare(a.date));
    if (!events.length || !matches([...firm.terms, ...events.flatMap(d =>
      [d.title, ...(d.kind === "investment" ? [d.sector, d.role, d.round] : [d.stage])])])) return [];
    const investments = events.filter(d => d.kind === "investment");
    return [{ firm, events, investments, funds: events.length - investments.length,
      leads: investments.filter(d => ["领投", "联合领投", "独家投资"].includes(d.role)).length }];
  }).sort((a, b) => b.events.length - a.events.length || b.events[0].date.localeCompare(a.events[0].date)
    || b.leads - a.leads || a.firm.name.localeCompare(b.firm.name, "zh-CN"));
  return { window, active, pairs, partners };
}
