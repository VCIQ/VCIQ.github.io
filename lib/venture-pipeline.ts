export const PIPELINE_KEY = "vciq.venture.pipeline.v1";
export const steps = ["待联系", "已联系", "已约谈", "跟进中", "尽调中", "已完成", "暂缓", "不再跟进"] as const;
export type Step = typeof steps[number];
export type Entry = {
  name: string; step: Step; contact: string; next: string; notes: string; updated: number;
};
export type Pipeline = { version: 1; entries: Entry[] };
export type Due = "overdue" | "today" | "soon" | "later" | "none" | "closed";
const local = (ms: number) => new Date(ms + 8 * 3600_000).toISOString();
const minute = (value: string) => Date.parse(value + ":00+08:00");

export function validMeeting(value: string) {
  return value === "" || (/^\d{4}-\d\d-\d\dT\d\d:\d\d$/u.test(value) &&
    Number.isFinite(minute(value)) && local(minute(value)).slice(0, 16) === value);
}

// Empty and unreadable storage must remain distinct. Never overwrite an
// unrecognised version, corrupt payload or a newer edit in a different tab.
export function parsePipeline(raw: string | null): Pipeline | null {
  if (raw === null) return { version: 1, entries: [] };
  try {
    const parsed = JSON.parse(raw);
    if (parsed?.version !== 1 || !Array.isArray(parsed.entries)) return null;
    const firms = new Set<string>();
    const entries: Entry[] = [];
    for (const row of parsed.entries) {
      const { name, step, contact, next, notes, updated } = row;
      if (typeof name !== "string" || !name.trim() || name.length > 250 || firms.has(name) ||
        !steps.includes(step) || typeof contact !== "string" || contact.length > 120 ||
        typeof next !== "string" || !validMeeting(next) || typeof notes !== "string" ||
        notes.length > 3000 || !Number.isSafeInteger(updated) || updated <= 0 || updated > 8e15) return null;
      firms.add(name);
      entries.push({ name, step, contact, next, notes, updated });
    }
    return { version: 1, entries };
  } catch { return null; }
}

export function saveEntry(state: Pipeline, name: string, expected: number | null,
  values: Pick<Entry, "step" | "contact" | "next" | "notes"> | null, now: number): Pipeline | null {
  const current = state.entries.find(e => e.name === name);
  if ((current?.updated ?? null) !== expected || (!values && !current)) return null;
  const entries = state.entries.filter(e => e.name !== name);
  if (values) entries.push({ name, step: values.step, contact: values.contact.trim(), next: values.next,
    notes: values.notes.trim(), updated: Math.max(now, (current?.updated ?? 0) + 1) });
  return parsePipeline(JSON.stringify({ version: 1, entries }));
}

export function due(entry: Entry, now: number): Due {
  if (["已完成", "不再跟进"].includes(entry.step)) return "closed";
  if (!entry.next) return "none";
  if (minute(entry.next) < Math.floor(now / 60000) * 60000) return "overdue";
  const day = entry.next.slice(0, 10);
  if (day === local(now).slice(0, 10)) return "today";
  if (day <= local(now + 3 * 86400_000).slice(0, 10)) return "soon";
  return "later";
}

export function pipelineRows(entries: Entry[], now: number, search = "", status = "", filter = "") {
  const fold = (s: string) => s.normalize("NFKC").toLowerCase();
  const words = fold(search.trim()).split(/\s+/u).filter(Boolean);
  const order: Due[] = ["overdue", "today", "soon", "later", "none", "closed"];
  const rows = entries.map(entry => ({ entry, when: due(entry, now) }));
  const attention = (when: Due) => ["overdue", "today", "soon"].includes(when);
  const matched = rows.filter(({ entry, when }) => {
    if (status && entry.step !== status) return false;
    if (filter === "attention" ? !attention(when) : filter && filter !== when) return false;
    const text = fold([entry.name, entry.contact, entry.notes, entry.step].join(" "));
    return words.every(word => text.includes(word));
  }).sort((a, b) => order.indexOf(a.when) - order.indexOf(b.when) ||
    (a.when === "closed" ? 0 : a.entry.next.localeCompare(b.entry.next)) || b.entry.updated - a.entry.updated);
  return { matched, attention: rows.filter(r => attention(r.when)).length,
    overdue: rows.filter(r => r.when === "overdue").length,
    today: rows.filter(r => r.when === "today").length, soon: rows.filter(r => r.when === "soon").length };
}
