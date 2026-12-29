import { ventureWindow } from "./venture-network";
import type { ventureWatch, WatchEvent } from "./venture-watch";

type WatchRow = ReturnType<typeof ventureWatch>["rows"][number];
export type WeeklyPeriod = "recent" | "previous" | "thisWeek" | "lastWeek";
export type WeeklyEvent = WatchEvent & {
  unread: boolean;
  parties: { name: string; label: string; url: string; key: string; unread: boolean }[];
};

const day = 86_400_000;
function weeklyWindow(nowMs: number, period: WeeklyPeriod) {
  const weekday = new Date(nowMs + 8 * 3_600_000).getUTCDay();
  const daysThisWeek = weekday || 7; // Monday = 1, Sunday = 7
  switch (period) {
    case "thisWeek": return ventureWindow(nowMs, daysThisWeek);
    case "lastWeek": return ventureWindow(nowMs - daysThisWeek * day, 7);
    case "previous": return ventureWindow(nowMs - 7 * day, 7);
    case "recent": return ventureWindow(nowMs, 7);
  }
}

export function ventureWeekly(rows: readonly WatchRow[], nowMs: number, period: WeeklyPeriod = "recent") {
  const { start, end } = weeklyWindow(nowMs, period);
  const today = ventureWindow(nowMs, 1).end;
  type Mention = { name: string; event: WatchEvent; unread: boolean };
  const groups = new Map<string, Mention[]>();
  for (const row of rows) {
    const unread = new Set(row.unread.map(e => e.key));
    for (const event of row.events) {
      const date = event.date;
      if (date > today || !/^\d{4}-\d\d-\d\d$/u.test(date) || !Number.isFinite(Date.parse(date)) ||
        new Date(date).toISOString().slice(0, 10) !== date) continue;
      // Watch keys already distinguish project rounds, fund stages and
      // canonical source URLs. A lead never inherits a verified party's status.
      const key = (event.verified ? "verified:" : "lead:") + event.key;
      const group = groups.get(key) ?? [];
      group.push({ name: row.firm.name, event, unread: unread.has(event.key) });
      groups.set(key, group);
    }
  }

  const events: WeeklyEvent[] = [];
  const active = new Set<string>();
  for (const [key, group] of groups) {
    // Assign a syndicated event to its first publication, before filtering,
    // so a reprint across a week boundary does not count as another deal.
    group.sort((a, b) => a.event.date.localeCompare(b.event.date) ||
      a.name.localeCompare(b.name, "zh-CN"));
    const first = group[0].event;
    if (first.date < start || first.date > end) continue;
    const parties = group.map(({ name, event, unread }) => {
      active.add(name);
      return { name, label: event.label, url: event.url, key: event.key, unread };
    });
    const sector = group.find(m => m.event.sector)?.event.sector;
    events.push({ ...first, key, sector, parties, unread: parties.some(p => p.unread) });
  }
  events.sort((a, b) => b.date.localeCompare(a.date) || a.key.localeCompare(b.key));
  return {
    period, start, end, events, firms: active.size,
    unread: events.filter(e => e.unread).length,
    investments: events.filter(e => e.verified && e.kind === "investment").length,
    funds: events.filter(e => e.verified && e.kind === "fund").length,
    leads: events.filter(e => !e.verified && e.kind !== "report").length,
    reports: events.filter(e => e.kind === "report").length,
  };
}

// Acknowledge only unread parties in the caller's selection. The grouped
// display key is never a valid per-institution read key.
export function weeklyKeys(events: readonly WeeklyEvent[]) {
  const keys = new Map<string, Set<string>>();
  for (const event of events) {
    for (const party of event.parties) {
      if (!party.unread) continue;
      const seen = keys.get(party.name) ?? new Set<string>();
      seen.add(party.key);
      keys.set(party.name, seen);
    }
  }
  return new Map(Array.from(keys, ([name, seen]) => [name, [...seen]]));
}
