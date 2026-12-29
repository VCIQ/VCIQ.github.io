import type { ventureActivity } from "./venture-activity";
import type { VentureDisclosure } from "./venture-disclosures";
import { ventureWindow } from "./venture-network";

type Profiles = ReturnType<typeof ventureActivity>["profiles"];
type Deal = Extract<VentureDisclosure, { kind: "investment" }>;
const fold = (s: string) => s.normalize("NFKC").trim().toLowerCase();

// Keep the full round, including modifiers. A1, A2 and A+ are three rounds
// even when they share a company, announcement date and source URL.
export function roundKey(round: string | null) {
  return fold(round ?? "").replace(/\s+/gu, "").replace(/[‐‑–—]/gu, "-")
    .replace(/^pre-/u, "pre").replace(/^(pre)?series/u, "$1")
    .replace(/(?:轮|round)$/u, "").replace(/种子/u, "seed").replace(/天使/u, "angel");
}

export function ventureStage(round: string | null) {
  const key = roundKey(round).replace(/(?:首次交割|系列\(本次增资\))$/u, "");
  if (/^(?:pre)?(?:seed|angel|a)\d*\+*$/u.test(key)) return "早期";
  if (/^(?:pre)?[bc]\d*\+*$/u.test(key)) return "成长";
  if (/^(?:(?:pre)?[d-z]\d*\+*|preipo)$/u.test(key)) return "后期";
  return "未分类";
}

const stageNames = { 早期: "early", 成长: "growth", 后期: "late", 未分类: "unknown" };

export function venturePreferences(profiles: Profiles, query: string, nowMs: number) {
  const window = ventureWindow(nowMs, 90);
  const tokens = fold(query).replace(/\bseries\s+([a-z]\d*\+*)/gu, "$1轮")
    .replace(/\s+轮/gu, "轮").replace(/\b(early|growth|late)[ -]stage\b/gu, "$1")
    .split(/[\s、,]+/u).filter(Boolean);
  const rows = profiles.flatMap(firm => {
    const unique = new Map<string, Deal>();
    const identified = new Set<string>();
    const deals = firm.disclosures.filter((d): d is Deal =>
      d.kind === "investment" && window.includes(d.date));
    // Prefer identified deals over a second legacy row for the same round.
    // Unknown stages require a matching source to avoid pooling unrelated deals.
    deals.sort((a, b) => Number(!!b.dealId) - Number(!!a.dealId) || b.date.localeCompare(a.date));
    for (const d of deals) {
      const round = roundKey(d.round);
      const fallback = JSON.stringify([fold(d.title), round, d.date,
        ventureStage(d.round) === "未分类" ? d.url : null]);
      if (d.dealId) identified.add(fallback);
      else if (identified.has(fallback)) continue;
      const key = d.dealId ? JSON.stringify([d.dealId, round]) : fallback;
      if (!unique.has(key)) unique.set(key, d);
    }
    const events = [...unique.values()].sort((a, b) => b.date.localeCompare(a.date));
    if (!events.length) return [];
    // Match all project-level terms on one disclosure. Keep the full sample
    // for matching firms so searching does not change the stage denominators.
    const identity = fold([firm.name, ...firm.aliases].join(" "));
    const terms = tokens.filter(t => !identity.includes(t));
    if (terms.length && !events.some(d => {
      const stage = ventureStage(d.round);
      const content = fold([d.title, d.sector?.trim() || "未分类", d.role, d.round, stage, stageNames[stage]].join(" "));
      return terms.every(t => ventureStage(t) !== "未分类" && (t.endsWith("轮") || t.length > 1)
        ? roundKey(t) === roundKey(d.round) : content.includes(t));
    })) return [];

    const stages = { 早期: 0, 成长: 0, 后期: 0, 未分类: 0 };
    const frequencies = new Map<string, { name: string; count: number }>();
    for (const deal of events) {
      stages[ventureStage(deal.round)]++;
      const name = deal.sector?.trim() || "未分类";
      const key = fold(name);
      const item = frequencies.get(key) ?? { name, count: 0 };
      item.count++;
      frequencies.set(key, item);
    }
    const sectors = [...frequencies.values()].sort((a, b) => b.count - a.count ||
      a.name.localeCompare(b.name, "zh-CN"));
    return [{ firm, events, sectors, stages }];
  }).sort((a, b) => b.events.length - a.events.length || b.events[0].date.localeCompare(a.events[0].date)
    || a.firm.name.localeCompare(b.firm.name, "zh-CN"));
  return { window, rows };
}
