import { capitalPaths, type CapitalPath } from "./venture-capital-data";
import { matchesPeer, peerNames } from "./venture-peers";

const companies = new Map([
  ["halo", "LeapMind Growth"], ["deepzero", "深演智能"], ["eclicktech", "易点天下"], ["meetsocial", "飞书深诺"],
  ["noumena", "物自体科技（Noumena）"], ["triple-whale", "Triple Whale"], ["adamigo", "AdAmigo.ai"],
  ["madgicx", "Madgicx"], ["skai", "Skai"], ["ryze", "Ryze AI"],
]);
export const corePeers = [...companies.values()];
export const capitalFacet = (name: string) => {
  const id = [...companies].find(([, company]) => company === name)?.[0];
  return id ? "capital:" + id : "capital";
};
export const capitalName = (facet: string) => facet.startsWith("capital:") ? companies.get(facet.slice(8)) : undefined;
export const capitalLink = (view: "peers" | "pool", name = "") =>
  "/?channel=venture&view=" + view + "&facet=" + capitalFacet(name);

export const holding = (p: CapitalPath) => p.kind === "历史投资" || p.kind === "股东快照";
const key = (name: string) => name.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
const aliases = new Map(corePeers.flatMap(name => peerNames(name).map(alias => [key(alias), name] as const)));
export const coreName = (title: string) => aliases.get(key(title));
export const exited = (role: string) => role.endsWith("（已退出）");
export const matchesRival = (name: string, rivals: readonly string[]) => {
  const aliases = peerNames(name);
  return rivals.some(value => matchesPeer(aliases, value));
};
export const asReported = (end: string) => capitalPaths.filter(p =>
  p.asOf <= end && p.refs.length && p.refs.every(ref => ref.startsWith("https://")));
export function pathIndex(end: string) {
  const index = new Map<string, CapitalPath[]>();
  for (const path of asReported(end)) {
    if (!path.firm) continue;
    const list = index.get(path.firm) ?? [];
    list.push(path);
    index.set(path.firm, list);
  }
  return index;
}
