import { homepageMaterialUrl } from "./homepage-event-identity";
import { acquisitionSourceUrls, type VentureAcquisition } from "./venture-acquisitions";
import type { VentureContact } from "./venture-contacts";
import { verifiedDeals, type FitRow } from "./venture-fit";
import { isMarketing } from "./venture-marketing";
import { ventureWindow } from "./venture-network";
import { roundKey, ventureStage } from "./venture-preferences";
import { cnPeers } from "./venture-peers-cn";
import { globalPeers } from "./venture-peers-global";

export const peerAreas = {
  buying: "广告投放", agent: "营销智能体", creative: "创意生成", measurement: "归因与衡量",
  search: "AI 搜索与 GEO", related: "其他营销",
};
type Area = keyof typeof peerAreas;
type Deal = FitRow["events"][number];
export type PeerSource = {
  name: string; product: string; region: "国内" | "海外"; areas: Area[];
  kind: "工具商" | "平台" | "服务商"; detail: string; url: string; publisher: string; aliases?: string[];
};
type Round = { deal: Deal; firms: Map<string, string> };
export type Peer = {
  name: string; product: string; region: PeerSource["region"] | "待核"; areas: Area[];
  kind: PeerSource["kind"] | "融资项目" | "控股与收购"; detail: string; url: string; publisher: string;
  aliases: string[]; rounds: Round[]; acquisitions: VentureAcquisition[]; firms: string[]; people: VentureContact[];
};

const fold = (s: string) => s.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
const titleNames = (s: string) => [s, ...s.normalize("NFKC").split(/[()]/u).map(n => n.trim()).filter(Boolean)];
// These reviewed attributes describe the product, never the investor's domicile.
// The deal links shown with the card supply the evidence for these tags.
const attributes = new Map<string, { region: Peer["region"]; areas: Area[]; product: string; aliases: string[] }>();
function classify(title: string, region: Peer["region"], areas: Area[], product = "", aliases: string[] = []) {
  attributes.set(fold(title), { region, areas, product, aliases });
}
classify("LeapMind Growth", "国内", ["buying", "agent", "creative"], "Halo（原 GrowthGPT）", ["GrowthGPT", "LEAPMIND GROWTH PTE. LTD."]);
classify("攀峰智能（K2 Lab）", "国内", ["creative"], "Moras", ["Moras"]);
classify("极致上下文（Pexo）", "国内", ["creative"], "Pexo");
classify("深度云海", "国内", ["search"]);
classify("物自体科技（Noumena）", "国内", ["agent", "buying", "creative"], "GrowX / GrowClaw · BOOT 交付方法", ["物自体（上海）科技有限公司", "GrowX 营销工作台"]);
classify("清蓝（PureblueAI）", "国内", ["search", "agent"], "Mark");
classify("钛动科技", "国内", ["agent"], "Navos", ["Navos"]);
classify("意联科技", "国内", ["creative"]);
classify("媒仓", "国内", ["buying"]);
classify("智推时代（GenOptima）", "国内", ["search"], "GenOptima");
classify("AhaCreator", "国内", ["agent"]);
classify("兔展智能", "国内", ["creative"]);
classify("感知阶跃（Creati.ai）", "国内", ["creative"], "Creati.ai");
classify("光年触达（iSales）", "国内", ["related"], "iSales");
classify("钛镁时代（钛镁AI）", "国内", ["search"], "钛镁AI");
classify("Bigged", "海外", ["creative"]);
classify("Cuttable", "海外", ["creative"]);
classify("pubX", "海外", ["related"]);
classify("Profound", "海外", ["search", "agent"], "AI Marketer");
classify("Gravity", "海外", ["buying", "measurement"]);
classify("JustAI", "海外", ["agent"]);
classify("Concord", "海外", ["buying", "agent"]);
classify("Uncover", "海外", ["measurement"]);
classify("Olyzon", "海外", ["buying", "agent", "measurement"]);
classify("Vector", "海外", ["buying", "measurement"]);
classify("Koah", "海外", ["related"]);
classify("GIGR（Playad）", "海外", ["creative"], "Playad");
classify("Bluefish", "海外", ["search", "agent", "measurement"]);
for (const name of ["Promptwatch", "geoSurge", "Searchable", "Brandlight", "Scrunch"])
  classify(name, "海外", ["search"]);

export const peerSources = [...cnPeers, ...globalPeers];
const reviewedNames = new Map<string, string[]>();
function register(title: string, aliases: string[] = []) {
  const names = [...new Set([...titleNames(title), ...aliases])];
  for (const name of names) reviewedNames.set(fold(name), names);
}
for (const [name, meta] of attributes) register(name, meta.aliases);
for (const s of peerSources) register(s.name, s.aliases);
export function peerNames(title: string, extra: string[] = []) {
  return [...new Set([...titleNames(title), ...(reviewedNames.get(fold(title)) ?? []), ...extra])];
}
export function matchesPeer(names: readonly string[], query: string) {
  const key = fold(query);
  return key !== "" && names.some(n => fold(n) === key);
}

export function peerDirectory(profiles: readonly FitRow["firm"][], contacts: VentureContact[],
  acquisitions: VentureAcquisition[], now: number, sources: readonly PeerSource[] = peerSources) {
  const rows: Peer[] = [];
  const index = new Map<string, Peer>();
  const blocked = new Set(acquisitionSourceUrls(acquisitions));
  const period = ventureWindow(now);
  function add(name: string, detail: string, url: string, publisher: string, kind: Peer["kind"], source?: PeerSource) {
    const names = peerNames(name, source?.aliases);
    const prior = names.map(s => index.get(fold(s))).find(Boolean);
    if (prior) return prior;
    const meta = attributes.get(fold(name));
    const row: Peer = { name, detail, url, publisher, kind, aliases: names,
      product: source?.product || meta?.product || "", region: source?.region ?? meta?.region ?? "待核",
      areas: source?.areas ?? meta?.areas ?? ["related"], rounds: [], firms: [], people: [], acquisitions: [] };
    rows.push(row);
    for (const n of names) index.set(fold(n), row);
    return row;
  }
  for (const s of sources) if (homepageMaterialUrl(s.url)) add(s.name, s.detail, s.url, s.publisher, s.kind, s);
  const byRound = new Map<string, Round>();
  for (const firm of profiles) {
    for (const deal of verifiedDeals(firm, period.end)) {
      const url = homepageMaterialUrl(deal.url);
      if (!isMarketing(deal) || !url || blocked.has(url)) continue;
      const row = add(deal.title, "", deal.url, deal.publisher, "融资项目");
      const key = JSON.stringify([row.name, roundKey(deal.round),
        ventureStage(deal.round) === "未分类" ? deal.dealId ?? url : null]);
      let round = byRound.get(key);
      if (!round) {
        round = { deal, firms: new Map() };
        row.rounds.push(round);
        byRound.set(key, round);
      }
      if (deal.date < round.deal.date) round.deal = deal;
      round.firms.set(firm.name, deal.role);
    }
  }
  for (const d of acquisitions) {
    if (!homepageMaterialUrl(d.url) || !/^\d{4}-\d\d-\d\d$/u.test(d.date) ||
      !Number.isFinite(Date.parse(d.date)) || new Date(d.date).toISOString().slice(0, 10) !== d.date || d.date > period.end) continue;
    const row = add(d.target, d.note, d.url, d.publisher, "控股与收购");
    if (!row.acquisitions.some(x => x.id === d.id)) row.acquisitions.push(d);
  }
  for (const row of rows) {
    row.rounds.sort((a, b) => b.deal.date.localeCompare(a.deal.date));
    row.firms = [...new Set(row.rounds.flatMap(r => [...r.firms.keys()]))];
    row.people = contacts.filter(p => p.project && row.firms.includes(p.firm) && matchesPeer(row.aliases, p.project.name));
    if (!row.detail) {
      // The two AhaCreator rounds share a source. Only the Pre-A record describes the business.
      const d = (row.rounds.find(r => r.deal.dealId === "marketing-ahacreator-pre-a") ?? row.rounds[0]).deal;
      row.detail = d.note || d.sector || d.title;
      row.url = d.url;
      row.publisher = d.publisher;
    }
  }
  const weight = (p: Peer) => (p.areas.includes("buying") ? 8 : 0) + (p.areas.includes("agent") ? 4 : 0) +
    (p.areas.includes("creative") ? 2 : 0) + (p.areas.includes("measurement") ? 1 : 0);
  return rows.sort((a, b) => weight(b) - weight(a) || b.rounds.length - a.rounds.length ||
    a.name.localeCompare(b.name, "zh-CN"));
}
export function peerSearch(p: Peer, query: string) {
  const fields = fold([p.name, p.product, p.detail, ...p.aliases, ...p.firms, ...p.people.map(x => x.name),
    ...p.areas.map(k => peerAreas[k]), ...p.acquisitions.map(x => x.buyer)].join(" "));
  return query.normalize("NFKC").trim().split(/\s+/u).every(token => fields.includes(fold(token)));
}
