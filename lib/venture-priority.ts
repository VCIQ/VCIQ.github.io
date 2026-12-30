import type { Entry } from "./venture-pipeline";
import type { PoolRow } from "./venture-pool";
import type { VentureDisclosure } from "./venture-disclosures";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { ventureWindow } from "./venture-network";
import { ventureStage } from "./venture-preferences";
import { handled, type VentureContact } from "./venture-contacts";
import { outreachFor } from "./venture-outreach";
import { exited, holding } from "./venture-capital";
import { matchesPeer, peerNames } from "./venture-peers";

type Close = Extract<VentureDisclosure, { kind: "fund" }>;
type Deal = PoolRow["relevant"][number];
type Progress = Pick<Entry, "name" | "step">;
export type PriorityOptions = {
  region?: "cn" | "all";
  filter?: "bp" | "clear" | "new" | "funds" | "handled" | "";
  rivals?: readonly string[];
};

const early = (d: Deal) => ventureStage(d.round) === "早期";
const led = (d: Deal) => ["领投", "联合领投", "独家投资", "独投"].includes(d.role);
const related = /广告|营销|AI\s*(应用|智能体|大模型及应用)|人工智能应用|企业服务|企业软件|应用软件|企业级\s*AI|SaaS/iu;

// Show the best supported contact, never assign a named person to an
// unrelated deal merely because the person works at the same institution.
export function contactEvidence(p: VentureContact, row: PoolRow) {
  const linked = !!p.project && row.relevant.some(d => d.title === p.project?.name);
  const teamCase = p.experience?.evidence === "portfolio" &&
    (row.exposure.includes(p.experience.name) || row.relevant.some(d => d.title === p.experience?.name));
  const mandate = p.sectors.some(s => related.test(s));
  if (linked && p.project?.evidence === "lead") return 5;
  if (handled(p) && mandate) return 4;
  if (teamCase || (linked && p.project?.evidence === "portfolio")) return 3;
  if (mandate) return 2;
  if (handled(p)) return 1;
  return 0;
}

export function priorityPeople(row: PoolRow) {
  return row.team.map(person => ({ person, value: contactEvidence(person, row) }))
    .filter(c => c.value > 0).sort((a, b) => b.value - a.value ||
      Number(!!b.person.workEmail) - Number(!!a.person.workEmail) ||
      a.person.name.localeCompare(b.person.name, "zh-CN"));
}

export function priorityReview(row: PoolRow, rivals: readonly string[] = []) {
  const overlap = row.similar.length > 0 || row.coreDeals.some(d => !exited(d.role)) || row.paths.some(holding);
  // A career reference need not be a deal by this firm. Flag for review
  // without changing a stored tier or manufacturing an investment.
  const resumeHit = row.team.find(p => p.experience && rivals.some(r =>
    matchesPeer(peerNames(p.experience!.name), r)));
  const review = overlap || !!resumeHit || !!row.exposure.length;
  return { overlap, resumeHit, review };
}

export function priorityList(rows: readonly PoolRow[], entries: readonly Progress[], now: number, options: PriorityOptions = {}) {
  const half = ventureWindow(now, 180);
  const recent = ventureWindow(now, 90);
  const year = ventureWindow(now, 365);
  const status = new Map(entries.map(p => [p.name, p.step]));
  const excluded = { conflict: 0, stopped: 0, grade: 0, mismatch: 0 };
  const eligible = rows.flatMap(row => {
    if (options.region !== "all" && !row.domestic) return [];
    const name = row.firm.name;
    const step = status.get(name);
    if (row.paused) { excluded.conflict++; return []; }
    if (step && ["已完成", "暂缓", "不再跟进"].includes(step)) { excluded.stopped++; return []; }
    if (row.level === "C") { excluded.grade++; return []; }
    if (!row.fit || (row.best && exited(row.best.role))) { excluded.mismatch++; return []; }
    const people = priorityPeople(row);
    const person = people[0]?.person;
    const route = outreachFor(name);
    const close = row.firm.disclosures.filter((d): d is Close => d.kind === "fund" &&
      ["终关", "募集完成", "最终关闭"].includes(d.stage) && half.includes(d.date) &&
      !!d.title.trim() && !!homepageMaterialUrl(d.url)).sort((a, b) => b.date.localeCompare(a.date))[0];
    // Only investee-level disclosures can supply stage or deal leadership.
    const best = row.best;
    const match = best ? [0, 15, 25, 30, 35][row.fit] : 10;
    const preference = best ? (early(best) ? 10 : 0) + (led(best) ? 5 : 0) : 0;
    const activeCase = row.relevant.find(d => recent.includes(d.date) && !exited(d.role));
    const activity = activeCase ? 10 : row.active ? 4 : 0;
    const funds = close ? (recent.includes(close.date) ? 15 : 10) : 0;
    const access = row.pitch ? (route?.kind === "BP 指引" ? 16 : 20) :
      row.team.some(p => p.workEmail) ? 12 : route ? 8 : 0;
    const personal = people[0]?.value ?? 0;
    const { overlap, resumeHit, review } = priorityReview(row, options.rivals);
    const risk = overlap ? 20 : resumeHit ? 12 : review ? 5 : 0;
    const age = best && !year.includes(best.date) ? 6 : 0;
    const points = { match, preference, activity, funds, access, personal, risk, age };
    const total = Math.max(0, match + preference + activity + funds + access + personal - risk - age);
    if (total === 0) { excluded.mismatch++; return []; }
    const action = review ? "先核实业务重叠" : step && step !== "待联系" ? "继续跟进" :
      row.pitch ? "按官网指引投递" : access ? "先确认接收方式" : "先找引荐";
    return [{ row, name, step, people, person, close, route, points, total, review, resumeHit, activeCase, action }];
  });
  const filter = options.filter;
  const matches = eligible.filter(p => filter === "bp" ? p.row.pitch : filter === "clear" ? !p.review :
    filter === "new" ? !p.step || p.step === "待联系" : filter === "funds" ? !!p.close :
      filter === "handled" ? p.people.some(c => handled(c.person)) : true);
  matches.sort((a, b) => b.total - a.total || Number(a.review) - Number(b.review) ||
    b.points.match - a.points.match || b.points.access - a.points.access ||
    (b.row.best?.date ?? "").localeCompare(a.row.best?.date ?? "") || a.name.localeCompare(b.name, "zh-CN"));
  return { items: matches.slice(0, 30), excluded, eligible: eligible.length, matching: matches.length, end: recent.end };
}
export type PriorityItem = ReturnType<typeof priorityList>["items"][number];
