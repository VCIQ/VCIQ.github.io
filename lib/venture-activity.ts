import { FUND, type VentureSignal } from "./homepage-venture-channel";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { acquisitionSourceUrls } from "./venture-acquisitions";
import type { LiveIntelligenceEvent } from "./use-articles";
import type { VentureDirectory } from "./venture-directory";
import type { FundLead } from "./venture-fundraising";
import type { VentureDisclosure } from "./venture-disclosures";
import { marketingSearch } from "./venture-marketing";

type Entry = VentureDirectory["directory"][number];
type Research = VentureDirectory["research"][number];
export type VentureCard = {
  kind: "fund" | "investment" | "report";
  date: string;
  title: string;
  names: string[];
  publisher: string;
  url: string;
  label: string;
  fundLead?: FundLead;
  disclosure?: VentureDisclosure;
  automatic?: VentureDirectory["automatic"][number];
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
  signals: ReadonlyMap<string, VentureSignal>, query: string, includeAuto = false) {
  const key = fold(query);
  const topic = marketingSearch(key);
  const matchingNames = new Set<string>();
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
    const terms = [entry?.guide?.detail, entry?.guide?.status, ...(entry?.lists ?? []).map(list => list.label), ...aliases, ...sectors, entry?.type, region, entry?.stages, ...people.flatMap(p => [p.name, p.role])];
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
  const byName = new Map(profiles.map(p => [p.name, p]));
  const cards: VentureCard[] = [];
  const sources = new Set(acquisitionSourceUrls(data.acquisitions));
  const acquisitions = (data.acquisitions ?? []).filter(d =>
    matches(d.target, d.buyer, d.kind, d.sector, d.note, d.publisher, d.amount, d.stake));
  for (const d of data.disclosures ?? []) {
    const firm = byId.get(d.institutionId) ?? byName.get(d.institutionId);
    if (!firm) continue;
    firm.disclosures.push(d);
    const members = [firm];
    if (d.kind === "investment") {
      for (const [name, role] of d.coInvestors ?? []) {
        const partner = byName.get(name);
        if (!partner || members.includes(partner)) continue;
        // Per-investor detail must never inherit the first party's check.
        partner.disclosures.push({ ...d, institutionId: name, role, investorAmount: undefined, coInvestors: undefined });
        members.push(partner);
      }
    }
    sources.add(homepageMaterialUrl(d.url));
    if (d.kind === "investment" && d.confirmation) sources.add(homepageMaterialUrl(d.confirmation));
    const party = key ? members.find(member => member.aliases.some(alias => fold(alias).includes(key))) : undefined;
    const label = d.kind === "fund" ? d.stage :
      d.coInvestors?.find(([name]) => name === party?.name)?.[1] ?? d.role;
    if (topic) {
      if (!topic(d, members.flatMap(p => p.aliases))) continue;
      for (const member of members) matchingNames.add(member.name);
    } else if (!matches(...members.flatMap(p => p.terms), d.title, d.publisher, label, d.note,
      ...(d.kind === "investment" ? [d.round, d.roundAmount, d.investorAmount, d.sector] : [d.amount]))) continue;
    cards.push({ kind: d.kind, date: d.date, title: d.title, names: members.map(p => p.name),
      publisher: d.publisher, url: d.url, label, disclosure: d });
  }

  // A close inferred from a headline remains a lead. Never feed it into
  // verified fundraising, linkage or the optional investment statistics.
  for (const row of data.fundLeads ?? []) {
    const url = homepageMaterialUrl(row.url);
    if (!url || sources.has(url)) continue;
    sources.add(url);
    const firm = row.name ? byName.get(row.name) : undefined;
    const card: VentureCard = {
      kind: "fund", date: row.date, title: row.headline, names: firm ? [firm.name] : [],
      publisher: row.publisher, url: row.url, label: row.stage, fundLead: row,
    };
    if (matches(row.headline, row.stage, row.amount, row.publisher, ...(firm?.aliases ?? []))) cards.push(card);
    firm?.reports.push(card);
  }

  // Automatic rows remain reports, even when explicitly included in the
  // optional statistics. No profile or graph edge is created for a bare name.
  for (const row of data.automatic ?? []) {
    sources.add(homepageMaterialUrl(row.url));
    const parties = row.parties.filter(([name]) => byName.has(name));
    const card: VentureCard = {
      kind: "investment", date: row.date, title: row.project, automatic: row,
      names: parties.map(([name]) => name), publisher: row.publisher, url: row.url, label: "自动识别",
    };
    if (matches(row.project, row.round, row.amount, row.headline, row.sector, row.publisher,
      ...row.parties.flat(), ...parties.flatMap(([name]) => byName.get(name)!.aliases))) cards.push(card);
    for (const [index, [name, role]] of parties.entries()) {
      const firm = byName.get(name)!;
      firm.reports.push(card);
      if (includeAuto && row.round && !row.pending) {
        firm.disclosures.push({
          kind: "investment", automatic: true, dealId: "auto:" + row.key, title: row.project,
          date: row.date, institutionId: name, role, publisher: row.publisher, url: row.url,
          sector: row.sector, round: row.round, roundAmount: row.amount,
          coInvestors: index === 0 ? parties.slice(1) : undefined,
        });
      }
    }
  }

  // The parent already applies the public feed's quality, query and dismissal
  // rules. Count news separately from reviewed institution/round disclosures.
  for (const item of news) {
    const signal = signals.get(item.id);
    const url = homepageMaterialUrl(item.source.url);
    if (!signal || !url || sources.has(url)) continue;
    const fund = signal.kind === "基金动态";
    const investment = ["项目投资", "投资报道"].includes(signal.kind);
    if (!fund && !investment && !["投资人观点", "投后动态", "项目进展"].includes(signal.kind)) continue;
    const title = fund ? fundHeadline(item.title) : item.title;
    const card: VentureCard = {
      kind: fund ? "fund" : investment ? "investment" : "report", date: item.publishedAt.slice(0, 10), title,
      names: title === item.title ? signal.names : signal.names.filter(name => fold(title).includes(fold(name))),
      publisher: item.source.name, url: item.source.url,
      label: fund ? fundLabel(title) : signal.kind,
    };
    sources.add(url);
    // Named commentary and portfolio news belong to the institution watch,
    // but must not become new transactions in the activity tabs.
    if (card.kind !== "report") cards.push(card);
    for (const firm of profiles) {
      if (card.names.some(name => firm.aliases.includes(name))) firm.reports.push(card);
    }
  }
  cards.sort(latest);
  for (const firm of profiles) firm.reports.sort(latest);
  const directory = profiles.filter(p => topic ? matchingNames.has(p.name) : matches(...p.terms,
    ...p.disclosures.flatMap(d => [d.title, ...(d.kind === "investment" ? [d.round, d.sector] : [d.stage])]),
    ...p.reports.map(r => r.title), ...(p.record?.events.flatMap(e => [e.project, ...e.speakers]) ?? []),
  )).sort((a, b) => {
    const newest = (p: typeof a) => [p.disclosures[0]?.date ?? "", p.reports[0]?.date ?? ""].sort()[1];
    return Number(b.aliases.some(alias => fold(alias) === key)) - Number(a.aliases.some(alias => fold(alias) === key))
      || newest(b).localeCompare(newest(a)) || b.people.length - a.people.length;
  });
  return { directory, profiles, acquisitions, fundraising: cards.filter(c => c.kind === "fund"), investments: cards.filter(c => c.kind === "investment") };
}
