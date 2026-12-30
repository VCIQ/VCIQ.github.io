export const PIPELINE_KEY = "vciq.venture.pipeline.v1";
export const steps = ["待联系", "已联系", "已约谈", "跟进中", "尽调中", "已完成", "暂缓", "不再跟进"] as const;
export type Step = typeof steps[number];
export type Entry = {
  name: string; step: Step; contact: string; next: string; notes: string; updated: number;
  // First observed stages, in order. Older entries only establish their current step.
  reached?: Step[];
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
      const { name, step, contact, next, notes, updated, reached } = row;
      if (typeof name !== "string" || !name.trim() || name.length > 250 || firms.has(name) ||
        !steps.includes(step) || typeof contact !== "string" || contact.length > 120 ||
        typeof next !== "string" || !validMeeting(next) || typeof notes !== "string" ||
        notes.length > 3000 || !Number.isSafeInteger(updated) || updated <= 0 || updated > 8e15) return null;
      if (reached !== undefined && (!Array.isArray(reached) || reached.length > steps.length ||
        !reached.includes(step) || !reached.every(s => steps.includes(s)) || new Set(reached).size !== reached.length)) return null;
      firms.add(name);
      entries.push({ name, step, contact, next, notes, updated, ...(reached ? { reached } : {}) });
    }
    return { version: 1, entries };
  } catch { return null; }
}

export function saveEntry(state: Pipeline, name: string, expected: number | null,
  values: Pick<Entry, "step" | "contact" | "next" | "notes"> | null, now: number): Pipeline | null {
  const current = state.entries.find(e => e.name === name);
  if ((current?.updated ?? null) !== expected || (!values && !current)) return null;
  const entries = state.entries.filter(e => e.name !== name);
  if (values) {
    const reached = current ? [...new Set([...(current.reached ?? [current.step]), values.step])] : [];
    entries.push({ name, step: values.step, contact: values.contact.trim(), next: values.next,
      notes: values.notes.trim(), updated: Math.max(now, (current?.updated ?? 0) + 1),
      ...(reached.length > 1 ? { reached } : {}) });
  }
  return parsePipeline(JSON.stringify({ version: 1, entries }));
}

export function due(entry: Entry, now: number): Due {
  if (["暂缓", "已完成", "不再跟进"].includes(entry.step)) return "closed";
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

export function pipelineMetrics(entries: Entry[], now: number) {
  function conversion(from: Step, to: Step) {
    let base = 0, converted = 0;
    for (const entry of entries) {
      const path = entry.reached ?? [entry.step];
      const start = path.indexOf(from);
      if (start < 0) continue;
      base++;
      if (path.indexOf(to) > start) converted++;
    }
    return { from, to, base, converted, percent: base ? Math.round(converted / base * 1000) / 10 : null };
  }
  return {
    stages: steps.map(step => ({ step, count: entries.filter(e => e.step === step).length })),
    attention: pipelineRows(entries, now).attention,
    conversions: [conversion("已联系", "已约谈"), conversion("已约谈", "尽调中"), conversion("尽调中", "已完成")],
  };
}

export type ScheduleSlot = Pick<Entry, "name" | "contact" | "next">;

// Create new reminders as a single validated write. Existing entries may only
// be changed through the regular revision-checked editor.
export function addSchedule(state: Pipeline, slots: readonly ScheduleSlot[], now: number): Pipeline | null {
  if (!slots.length || slots.length > 3) return null;
  const entries = [...state.entries];
  for (const slot of slots) {
    if (!slot.next || !validMeeting(slot.next) || minute(slot.next) <= now ||
      entries.some(e => e.name === slot.name || (e.next && due(e, now) !== "closed" &&
        Math.abs(minute(e.next) - minute(slot.next)) < 30 * 60_000))) return null;
    entries.push({ name: slot.name, contact: slot.contact, next: slot.next, step: "待联系", notes: "", updated: now });
  }
  return parsePipeline(JSON.stringify({ version: 1, entries }));
}
