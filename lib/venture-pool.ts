import { coreName, exited, holding, matchesRival, pathIndex } from "./venture-capital";
import type { VentureContact } from "./venture-contacts";
import { projectKey, verifiedDeals, type FitRow } from "./venture-fit";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { isMarketing, marketingFocus } from "./venture-marketing";
import { ventureWindow } from "./venture-network";
import { acceptsPitch, outreachFor } from "./venture-outreach";
import { ventureStage } from "./venture-preferences";
import { matchesPeer, peerNames, peerSources } from "./venture-peers";

type Firm = FitRow["firm"];
type Deal = FitRow["events"][number];
export const poolKey = "vciq.venture.ad-pool.v1";
export const tiers = { A: "优先接触", B: "补充了解", C: "暂缓观察" };
export type Tier = keyof typeof tiers;
export type Settings = { version: 1; name: string; rivals: string[]; levels: [string, Tier][] };
const fold = (s: string) => s.normalize("NFKC").trim().toLowerCase().replace(/\s+/gu, "");
export const emptyPool = (): Settings => ({ version: 1, name: "", rivals: [], levels: [] });
const unique = (names: string[]) => new Set(names.map(fold)).size === names.length;
const valid = (name: unknown, size: number) => typeof name === "string" && !!name.trim() && name.length <= size;
export function parsePool(raw: string | null): Settings | null {
  if (raw === null) return emptyPool();
  try {
    const s = JSON.parse(raw);
    if (s?.version !== 1 || typeof s.name !== "string" || s.name.length > 60 ||
      !Array.isArray(s.rivals) || s.rivals.length > 100 || !s.rivals.every((x: unknown) => valid(x, 160)) ||
      !unique(s.rivals) || !Array.isArray(s.levels) || s.levels.length > 1500 ||
      !s.levels.every((x: unknown) => Array.isArray(x) && x.length === 2 && valid(x[0], 250) &&
        ["A", "B", "C"].includes(x[1])) || !unique(s.levels.map(([name]: [string, Tier]) => name))) return null;
    return { version: 1, name: s.name, rivals: s.rivals, levels: s.levels };
  } catch { return null; }
}

export function splitRivals(text: string) {
  const names = text.split(/[\n,，、;；]/u).map(n => n.trim()).filter(Boolean);
  const seen = new Set<string>();
  return names.filter(n => {
    const key = fold(n);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function setLevel(settings: Settings, name: string, level: Tier | ""): Settings {
  const levels = settings.levels.filter(([firm]) => name !== firm);
  if (level) levels.push([name, level]);
  return { ...settings, levels };
}

const applications = /AI\s*(?:应用|企业自动化|智能体)|企业级\s*AI|企业服务|企业软件|企业数字化|广告|营销|人工智能应用|SaaS|应用软件|AI\s*大模型及应用/iu;
const related = new Set(["buying", "b2b", "creative", "measurement", "commerce", "global"]);
function relevance(d: Deal) {
  const sector = d.sector ?? "";
  const segment = marketingFocus(sector)?.[0] ?? "";
  if (isMarketing(d)) return segment === "optimize" ? 4 : related.has(segment) ? 3 : 2;
  return applications.test(sector) ? 1 : 0;
}
const early = (d: Deal) => ventureStage(d.round) === "早期";
const closeness = (d: Deal) => relevance(d) * 2 + Number(early(d));

export function venturePool(profiles: readonly Firm[], contacts: readonly VentureContact[], now: number,
  settings: Settings, saved: ReadonlySet<string>) {
  const recent = ventureWindow(now, 90);
  const affiliations = pathIndex(recent.end);
  const overrides = new Map(settings.levels);
  const pending = new Set(settings.rivals);
  const suggested = new Map<string, string>(peerSources.map(p => [fold(p.name), p.name]));
  const people = new Map<string, VentureContact[]>();
  for (const p of contacts) {
    if (p.kind === "author" || !(p.project || p.experience || p.sectors.some(s => applications.test(s)))) continue;
    const group = people.get(p.firm) ?? [];
    group.push(p);
    people.set(p.firm, group);
  }
  const rows = profiles.flatMap(firm => {
    // A competing holding can predate the ranking window, have no sector
    // or be a follow-on in an entirely different financing stage.
    const deals = verifiedDeals(firm, recent.end, true).filter(d => homepageMaterialUrl(d.url));
    const direct: Deal[] = [], similar: Deal[] = [];
    for (const d of deals) {
      if (isMarketing(d)) suggested.set(projectKey(d), d.title);
      const names = peerNames(d.title);
      const matches = settings.rivals.filter(r => matchesPeer(names, r));
      if (matches.length) {
        matches.forEach(n => pending.delete(n));
        if (!exited(d.role)) direct.push(d);
      } else if (relevance(d) === 4) similar.push(d);
    }
    const { name } = firm;
    // Match an explicitly named firm, never the parent, LP, adviser or a
    // person mentioned in a path. No snapshot adds a round or activity.
    const paths = affiliations.get(name) ?? [];
    const positions = paths.filter(p => holding(p) && matchesRival(p.peer, settings.rivals));
    for (const p of positions) for (const r of settings.rivals)
      if (matchesPeer(peerNames(p.peer), r)) pending.delete(r);
    const paused = direct.length > 0 || positions.length > 0;
    const coreDeals = deals.filter(d => coreName(d.title));
    const exposure = [...new Set([...paths.map(p => p.peer), ...coreDeals.map(d => coreName(d.title)!)])];
    const caution = similar.length > 0 || coreDeals.some(d => !exited(d.role)) || paths.some(holding);
    const team = people.get(name) ?? [];
    const channel = outreachFor(name);
    const pitch = acceptsPitch(name);
    const reach = pitch ? 2 : channel || team.some(p => p.workEmail) ? 1 : 0;
    const relevant = deals.filter(d => relevance(d) > 0).sort((a, b) =>
      closeness(b) - closeness(a) || b.date.localeCompare(a.date));
    const best = relevant.at(0);
    const domestic = firm.region === "中国";
    const mandate = team.flatMap(p => p.sectors).find(s => applications.test(s)) ??
      firm.sectors.find(s => applications.test(s));
    const fit = best ? relevance(best) : mandate ? 1 : 0;
    if (!paused && !exposure.length && !saved.has(name) && !overrides.has(name) &&
      fit < 2 && !(fit === 1 && domestic && reach)) return [];
    const activity = deals.filter(d => recent.includes(d.date));
    const active = new Set(activity.map(projectKey)).size;
    const score = fit + reach + Number(active > 0) + Number(!!best && early(best));
    const automatic: Tier = paused ? "C" :
      !caution && pitch && best && early(best) && score >= 6 ? "A" :
      fit > 0 && score >= 4 ? "B" : "C";
    const manual = overrides.get(name);
    // A newly disclosed investment must supersede even an old manual A.
    // Keep the previous override so a corrected rival list is reversible.
    const level: Tier = paused ? "C" : manual ?? automatic;
    return [{ firm, team, domestic, direct, similar, paused, paths, exposure, coreDeals, active, latest: activity.at(0), best, relevant,
      reach, mandate, fit, pitch, level, automatic, manual, score, saved: saved.has(name) }];
  }).sort((a, b) => a.level.localeCompare(b.level) || b.score - a.score ||
    b.fit - a.fit || b.active - a.active || a.firm.name.localeCompare(b.firm.name, "zh-CN"));
  return { rows, byFirm: new Map(rows.map(row => [row.firm.name, row])), pending: [...pending],
    suggestions: [...suggested.values()].sort((a, b) => a.localeCompare(b, "zh-CN")) };
}
export type PoolRow = ReturnType<typeof venturePool>["rows"][number];
