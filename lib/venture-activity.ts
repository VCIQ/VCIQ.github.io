import { FUND, type VentureSignal } from "./homepage-venture-channel";
import { homepageMaterialUrl } from "./homepage-event-identity";
import type { LiveIntelligenceEvent } from "./use-articles";
import type { VentureDirectory } from "./venture-directory";
import type { VentureDisclosure } from "./venture-disclosures";

type Entry = VentureDirectory["directory"][number];
type Research = VentureDirectory["research"][number];
export type VentureCard = {
  kind: "fund" | "investment";
  date: string;
  title: string;
  names: string[];
  publisher: string;
  url: string;
  label: string;
  disclosure?: VentureDisclosure;
};

const fold = (value: string) => value.normalize("NFKC").toLowerCase().trim();
const latest = (a: VentureCard, b: VentureCard) => b.date.localeCompare(a.date);

// Headlines can be roundups. Keep only the fund clause when it stands on
// its own. Never infer proceeds, GP, role or an individual check from prose.
function fundHeadline(title: string) {
  return title.split(/[；;|｜。\n]/u).map(s => s.trim()).find(s => FUND.test(s)) || title;
}

function fundLabel(title: string) {
  if (/拟|计划|目标|预计|筹划|拟议|plans? to|seeks? to|targeting/iu.test(title)) return "计划";
  if (/备案/u.test(title)) return "备案";
  if (/首关|首次关闭|first clos/iu.test(title)) return "首关报道";
  if (/终关|最终关闭|final clos/iu.test(title)) return "终关报道";
  if (/出资|认缴/u.test(title)) return "出资报道";
  if (/设立|成立/u.test(title)) return "设立报道";
  return "募资报道";
}

export function ventureActivity(data: VentureDirectory, news: readonly LiveIntelligenceEvent[],
  signals: ReadonlyMap<string, VentureSignal>, query: string) {
  const key = fold(query);
  const matches = (...terms: (string | null | undefined)[]) => !key || fold(terms.join(" ")).includes(key);
  const research = new Map(data.research.map(row => [row.id, row]));
  const researchKey = (row: Entry) => row.researchId ??
    data.research.find(r => r.aliases.includes(row.name))?.id;
  const attached = new Set(data.directory.map(researchKey));
  const profile = (entry: Entry | undefined, record: Research | undefined) => {
    const name = entry?.name ?? record!.name;
    const aliases = [...new Set([name, ...(entry?.aliases ?? []), ...(record?.aliases ?? [])])];
    const sectors = [...new Set([...(entry?.sectors ?? []), ...(record?.sectors ?? [])])];
    const people = record?.team ?? [];
    const region = entry?.region ?? record?.region;
    const terms = [...aliases, ...sectors, entry?.type, region, entry?.stages, ...people.flatMap(p => [p.name, p.role])];
    return {
      name, aliases, sectors, region, people, record, terms, entry,
      officialUrl: entry?.officialUrl || record?.officialUrl,
      disclosures: [] as VentureDisclosure[], reports: [] as VentureCard[],
    };
  };
  const profiles = [
    ...data.directory.map(row => profile(row, research.get(researchKey(row) ?? ""))),
    ...data.research.filter(row => !attached.has(row.id)).map(row => profile(undefined, row)),
  ];
  const byId = new Map(profiles.filter(p => p.record).map(p => [p.record!.id, p]));
  const cards: VentureCard[] = [];
  const sources = new Set<string>();
  for (const d of data.disclosures ?? []) {
    const firm = byId.get(d.institutionId);
    if (!firm) continue;
    firm.disclosures.push(d);
    sources.add(homepageMaterialUrl(d.url));
    const label = d.kind === "fund" ? d.stage : d.role;
    if (!matches(...firm.terms, d.title, d.publisher, label, d.note,
      ...(d.kind === "investment" ? [d.round, d.roundAmount, d.investorAmount] : [d.amount]))) continue;
    cards.push({ kind: d.kind, date: d.date, title: d.title, names: [firm.name],
      publisher: d.publisher, url: d.url, label, disclosure: d });
  }

  // The parent already applies the public feed's quality, query and dismissal
  // rules. Count news separately from reviewed institution/round disclosures.
  for (const item of news) {
    const signal = signals.get(item.id);
    const url = homepageMaterialUrl(item.source.url);
    if (!signal || !url || sources.has(url)) continue;
    const fund = signal.kind === "基金动态";
    if (!fund && !["项目投资", "投资报道"].includes(signal.kind)) continue;
    const title = fund ? fundHeadline(item.title) : item.title;
    const card: VentureCard = {
      kind: fund ? "fund" : "investment", date: item.publishedAt.slice(0, 10), title,
      names: title === item.title ? signal.names : signal.names.filter(name => fold(title).includes(fold(name))),
      publisher: item.source.name, url: item.source.url,
      label: fund ? fundLabel(title) : signal.kind,
    };
    sources.add(url);
    cards.push(card);
    for (const firm of profiles) {
      if (card.names.some(name => firm.aliases.includes(name))) firm.reports.push(card);
    }
  }
  cards.sort(latest);
  const directory = profiles.filter(p => matches(...p.terms,
    ...p.disclosures.flatMap(d => [d.title, d.kind === "investment" ? d.round : d.stage]),
    ...p.reports.map(r => r.title), ...(p.record?.events.flatMap(e => [e.project, ...e.speakers]) ?? []),
  )).sort((a, b) => {
    const newest = (p: typeof a) => [p.disclosures[0]?.date ?? "", p.reports[0]?.date ?? ""].sort()[1];
    return Number(b.aliases.some(alias => fold(alias) === key)) - Number(a.aliases.some(alias => fold(alias) === key))
      || newest(b).localeCompare(newest(a)) || b.people.length - a.people.length;
  });
  return { directory, fundraising: cards.filter(c => c.kind === "fund"), investments: cards.filter(c => c.kind === "investment") };
}
