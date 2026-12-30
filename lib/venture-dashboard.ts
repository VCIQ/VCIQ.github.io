import { due, type Entry } from "./venture-pipeline";

const day = 86_400_000;
const beijing = 8 * 3_600_000;

export function dashboardData(entries: readonly Entry[], now: number,
  fresh: ReadonlySet<string>, blocked: ReadonlySet<string>) {
  const dates = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(now + beijing + index * day);
    return { id: date.toISOString().slice(0, 10), weekday: "日一二三四五六"[date.getUTCDay()] };
  });
  const groups = new Map<string, Set<string>>();
  for (const id of ["", "active", "blocked", "overdue", "unscheduled", "stalled", "fresh", "week", ...dates.map(d => d.id)]) {
    groups.set(id, new Set());
  }
  for (const entry of entries) {
    const { name, next, step, updated } = entry;
    groups.get("")!.add(name);
    const when = due(entry, now);
    if (step === "暂缓" || when === "closed") continue;
    if (blocked.has(name)) {
      groups.get("blocked")!.add(name);
      continue;
    }
    groups.get("active")!.add(name);
    if (fresh.has(name)) groups.get("fresh")!.add(name);
    if (when === "overdue") groups.get("overdue")!.add(name);
    else if (!next) {
      groups.get("unscheduled")!.add(name);
      if (now - updated >= 7 * day) groups.get("stalled")!.add(name);
    } else {
      // Past slots today already belong to overdue, never to today's remaining work.
      const date = groups.get(next.slice(0, 10));
      if (date) {
        date.add(name);
        groups.get("week")!.add(name);
      }
    }
  }
  return { dates, groups };
}

export function dashboardNames(entries: readonly Entry[], now: number,
  fresh: ReadonlySet<string>, blocked: ReadonlySet<string>, id: string): Set<string> {
  return dashboardData(entries, now, fresh, blocked).groups.get(id) ?? new Set<string>();
}
