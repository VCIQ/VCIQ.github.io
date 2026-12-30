import { materialPlan } from "./venture-materials";
import { due, type Entry } from "./venture-pipeline";
import { reservedTimes, suggestSlot } from "./venture-plan";
import type { PoolRow } from "./venture-pool";
import { firmPulse, type Pulse } from "./venture-pulse";

export function pipelineUpdates(entries: Entry[], pool: {
  byFirm: ReadonlyMap<string, PoolRow>; state: { rivals: readonly string[] };
  pending: readonly string[]; available: boolean;
}, now: number) {
  const byName = new Map<string, Pulse>();
  const fresh = new Set<string>();
  const blocked = new Set<string>();
  const occupied = reservedTimes(entries, now);
  for (const entry of entries) {
    if (due(entry, now) === "closed") continue;
    const row = pool.available && pool.byFirm.get(entry.name);
    if (!row) { blocked.add(entry.name); continue; }
    const guide = materialPlan(row, entry, pool.state.rivals, false, pool.pending);
    const hold = guide.version === "暂缓发送";
    const pulse = firmPulse(row.firm, entry, now, pool.state.rivals, hold || !!guide.review);
    if (hold || pulse.risk || pulse.blocked) {
      blocked.add(entry.name);
      if (hold) Object.assign(pulse, { action: "暂缓接洽", reason: guide.reason, blocked: true, next: "" });
    } else if (pulse.fresh) {
      fresh.add(entry.name);
      if (pulse.next) pulse.next = suggestSlot(entry, now, occupied);
    }
    byName.set(entry.name, pulse);
  }
  return { byName, fresh, blocked };
}
export type Updates = ReturnType<typeof pipelineUpdates>;

// Only called from an explicit draft action. Keep the original revision for the
// editor's stale-write check. Never truncate a user's notes to fit an event.
export function withEvidence(entry: Entry, pulse: Pulse): Entry {
  const e = pulse.latest;
  if (!e || !e.verified || pulse.risk || pulse.blocked || (entry.updated && !pulse.fresh) ||
    ["暂缓", "已完成", "不再跟进"].includes(entry.step)) return entry;
  const line = ["【机构动态】" + e.date, e.title, e.label, e.url].join(" · ");
  const notes = entry.notes.includes(line) ? entry.notes : [entry.notes, line].filter(Boolean).join("\n");
  if (notes.length > 3000) return entry;
  return { ...entry, notes, next: entry.next || pulse.next };
}
