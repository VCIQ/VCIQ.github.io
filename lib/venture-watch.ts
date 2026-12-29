import { homepageMaterialUrl } from "./homepage-event-identity";
import type { ventureActivity } from "./venture-activity";
import { roundKey, ventureStage } from "./venture-preferences";
import { isNonDurableWeChatArticleUrl } from "./wechat-link-policy";

type Firm = ReturnType<typeof ventureActivity>["profiles"][number];
export const VENTURE_WATCH_KEY = "vciq.venture.watch.v1";
export type VentureWatchState = { version: 1; firms: { name: string; seen: string[] }[] };
export type WatchEvent = {
  key: string;
  kind: "fund" | "investment" | "report";
  title: string;
  date: string;
  publisher: string;
  url: string;
  label: string;
  verified: boolean;
  sector?: string;
};

// Store local deduplication keys, never article URLs, headlines or full profiles.
// These short FNV-1a identifiers have no authentication or security purpose.
function fingerprint(identity: string[]) {
  const value = JSON.stringify(identity);
  let hash = BigInt("14695981039346656037");
  const prime = BigInt("1099511628211");
  for (let i = 0; i < value.length; i++) {
    hash = BigInt.asUintN(64, (hash ^ BigInt(value.charCodeAt(i))) * prime);
  }
  return hash.toString(16).padStart(16, "0");
}
const validKey = (key: unknown): key is string => typeof key === "string" && /^[0-9a-f]{16}$/u.test(key);

export function parseVentureWatch(raw: string | null): VentureWatchState {
  const empty: VentureWatchState = { version: 1, firms: [] };
  if (!raw) return empty;
  try {
    const data = JSON.parse(raw);
    if (data?.version !== 1 || !Array.isArray(data.firms)) return empty;
    const names = new Map<string, Set<string>>();
    for (const item of data.firms) {
      if (typeof item?.name !== "string" || !item.name.trim() || item.name.length > 200 ||
        !Array.isArray(item.seen)) continue;
      const seen = names.get(item.name) ?? new Set<string>();
      for (const key of item.seen) if (validKey(key)) seen.add(key);
      names.set(item.name, seen);
    }
    return { version: 1, firms: Array.from(names, ([name, keys]) => ({ name, seen: [...keys] })) };
  } catch {
    return empty;
  }
}

export function watchEvents(firm: Firm, nowMs: number): WatchEvent[] {
  const today = new Date(nowMs + 8 * 3_600_000).toISOString().slice(0, 10);
  const events = new Map<string, WatchEvent>();
  const sources = new Set<string>();
  const verifiedSources = new Set<string>();
  const add = (item: Omit<WatchEvent, "key">, round?: string | null, fundKey?: string) => {
    if (!/^\d{4}-\d\d-\d\d$/u.test(item.date) || item.date > today ||
      !Number.isFinite(Date.parse(item.date)) || new Date(item.date).toISOString().slice(0, 10) !== item.date) return;
    const url = homepageMaterialUrl(item.url);
    if (!url || isNonDurableWeChatArticleUrl(item.url)) return;
    const source = item.kind + ":" + url;
    if (item.verified) verifiedSources.add(source);
    else if (verifiedSources.has(source)) return;
    const title = item.title.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
    // Same-round syndication should not alert twice. A single announcement can
    // still contain several numbered rounds or both a first and a final close.
    let identity: string[];
    if (item.kind === "investment" && round !== undefined) {
      identity = [item.kind, title, roundKey(round)];
      if (ventureStage(round) === "未分类") identity.push(url);
    } else if (item.kind === "fund" && item.verified) {
      identity = [item.kind, title, item.label];
    } else if (item.kind === "fund" && fundKey) {
      identity = [item.kind, fundKey];
    } else {
      if (sources.has(source)) return;
      identity = [source];
    }
    sources.add(source);
    const key = fingerprint(identity);
    const prior = events.get(key);
    if (!prior || (prior.verified === item.verified && prior.date > item.date)) events.set(key, { ...item, key });
  };
  for (const d of firm.disclosures) {
    // Optional inclusive analytics copy automated deals into disclosures.
    // Always read their original reports instead, irrespective of tab state.
    if (d.kind === "investment" && d.automatic) continue;
    const { title, date, publisher, url, kind } = d;
    const label = d.kind === "fund" ? d.stage : [d.round, d.role].filter(Boolean).join(" · ");
    const sector = d.kind === "investment" ? d.sector?.trim() : undefined;
    add({ title, date, publisher, url, kind, label, sector, verified: true }, d.kind === "investment" ? d.round : undefined);
  }
  const named = (name: string) => firm.name === name || firm.aliases.includes(name);
  const structured = (c: Firm["reports"][number]) => Number(Boolean(c.automatic || c.fundLead));
  for (const card of [...firm.reports].sort((a, b) => structured(b) - structured(a))) {
    if (!card.names.some(named)) continue;
    const { title, date, publisher, url, kind, automatic } = card;
    const party = automatic?.parties.find(([name]) => named(name));
    if (automatic && !party) continue;
    const label = automatic ? [automatic.pending ? "待交叉验证" : "自动识别", automatic.round, party?.[1]]
      .filter(Boolean).join(" · ") : card.label;
    add({ title, date, publisher, url, kind, label, verified: false, sector: automatic?.sector?.trim() },
      automatic?.round, card.fundLead?.key);
  }
  return [...events.values()].sort((a, b) => b.date.localeCompare(a.date) || a.key.localeCompare(b.key));
}

export function removeVentureWatch(state: VentureWatchState, name: string): VentureWatchState {
  return { version: 1, firms: state.firms.filter(f => f.name !== name) };
}

export function toggleVentureWatch(state: VentureWatchState, firm: Firm, nowMs: number): VentureWatchState {
  if (state.firms.some(f => f.name === firm.name)) return removeVentureWatch(state, firm.name);
  const seen = watchEvents(firm, nowMs).map(e => e.key);
  return { version: 1, firms: [...state.firms, { name: firm.name, seen }] };
}

// Only an explicit click acknowledges events. Retain earlier keys when a
// rolling feed temporarily omits a story or the reader applies a filter.
export function markVentureRead(state: VentureWatchState, name: string, keys: readonly string[]): VentureWatchState {
  return { version: 1, firms: state.firms.map(f => f.name === name
    ? { name, seen: [...new Set([...f.seen, ...keys.filter(validKey)])] } : f) };
}

export function ventureWatch(profiles: readonly Firm[], state: VentureWatchState, nowMs: number) {
  const byName = new Map(profiles.map(f => [f.name, f]));
  const missing: string[] = [];
  const rows = state.firms.flatMap(({ name, seen }) => {
    const firm = byName.get(name);
    if (!firm) {
      missing.push(name);
      return [];
    }
    const events = watchEvents(firm, nowMs);
    const read = new Set(seen);
    return [{ firm, events, unread: events.filter(e => !read.has(e.key)) }];
  });
  rows.sort((a, b) => (b.unread[0]?.date ?? "").localeCompare(a.unread[0]?.date ?? "") ||
    (b.events[0]?.date ?? "").localeCompare(a.events[0]?.date ?? ""));
  return { rows, missing, unread: rows.reduce((n, row) => n + row.unread.length, 0) };
}
