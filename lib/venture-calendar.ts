import type { ListedVentureOpportunity } from "./venture-opportunities";

type CalendarOpportunity = ListedVentureOpportunity & {
  status: "upcoming";
  deadline: string;
  daysLeft: number;
};
type DeadlineBand = "urgent" | "soon" | "later";

function hasDeadline(row: ListedVentureOpportunity): row is CalendarOpportunity {
  return row.status === "upcoming" && !!row.deadline && row.daysLeft !== null && row.daysLeft >= 0;
}

// listVentureOpportunities already applies Beijing civil dates and exact cut-offs.
// Expired calls can also have zero days left, so the status check is essential.
export function deadlineBand(row: ListedVentureOpportunity): DeadlineBand | null {
  if (!hasDeadline(row)) return null;
  if (row.daysLeft <= 3) return "urgent";
  return row.daysLeft <= 7 ? "soon" : "later";
}

export function ventureCalendar(rows: readonly ListedVentureOpportunity[], selectedMonth = "") {
  const upcoming = rows.filter(hasDeadline).sort((a, b) => a.deadline.localeCompare(b.deadline));
  const bands: Record<DeadlineBand, CalendarOpportunity[]> = { urgent: [], soon: [], later: [] };
  const months = new Set<string>();
  const byDay = new Map<string, CalendarOpportunity[]>();
  for (const row of upcoming) {
    const band = deadlineBand(row);
    if (band) bands[band].push(row);
    const date = row.deadline.slice(0, 10);
    const month = date.slice(0, 7);
    months.add(month);
    // Keep reminders visible even while reading a different month.
    if (selectedMonth && selectedMonth !== month) continue;
    const group = byDay.get(date);
    if (group) group.push(row);
    else byDay.set(date, [row]);
  }
  const days = Array.from(byDay, ([date, rows]) => ({ date, rows }));
  return { ...bands, upcoming, months: [...months], days };
}
