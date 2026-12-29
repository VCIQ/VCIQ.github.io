import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity, type VentureCard } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import type { VentureDisclosure } from "../lib/venture-disclosures";
import { markVentureRead, ventureWatch, type VentureWatchState } from "../lib/venture-watch";
import { ventureWeekly, weeklyKeys, type WeeklyPeriod } from "../lib/venture-weekly";

const now = Date.parse("2027-01-05T16:00:00Z"); // Wednesday in Beijing
const profiles = ventureActivity(ventureDirectory(), [], new Map(), "").profiles;
const a = profiles.find(f => f.name === "君联资本")!;
const b = profiles.find(f => f.name === "高榕创投")!;
const state: VentureWatchState = { version: 1, firms: [a, b].map(f => ({ name: f.name, seen: [] })) };
const deal = {
  kind: "investment", institutionId: a.name, title: "示例芯片", round: "A1 轮", role: "领投",
  date: "2027-01-04", url: "https://example.org/news", publisher: "项目公告",
} as const;
const first = { kind: "fund", institutionId: a.name, title: "示例二期基金", stage: "首关",
  date: deal.date, url: "https://example.org/fund", publisher: "机构公告" } as const;
const profile = (firm: typeof a, disclosures: VentureDisclosure[], reports: VentureCard[] = []) =>
  ({ ...firm, disclosures, reports });

test("rolling periods and Monday weeks cover each boundary day once across New Year", () => {
  const dates = ["2026-12-23", "2026-12-24", "2026-12-27", "2026-12-28", "2026-12-30", "2026-12-31",
    "2027-01-01", "2027-01-03", "2027-01-04", "2027-01-06", "2027-01-07"];
  const firm = profile(a, dates.map(date => ({ ...first, title: "基金" + date, date })));
  const { rows } = ventureWatch([firm], state, now + 86_400_000);
  const check = (period: WeeklyPeriod, start: string, end: string) => {
    const week = ventureWeekly(rows, now, period);
    assert.deepEqual([week.period, week.start, week.end], [period, start, end]);
    assert.deepEqual(week.events.map(e => e.date), dates.filter(d => d >= start && d <= end).reverse());
  };
  check("recent", "2026-12-31", "2027-01-06");
  check("previous", "2026-12-24", "2026-12-30");
  check("thisWeek", "2027-01-04", "2027-01-06");
  check("lastWeek", "2026-12-28", "2027-01-03");
  assert.deepEqual(ventureWeekly(rows, now), ventureWeekly(rows, now, "recent"));
});

test("Beijing Monday midnight rolls a complete Sunday week into last week", () => {
  const midnight = Date.parse("2027-01-03T16:00:00Z");
  const before = ventureWeekly([], midnight - 1, "thisWeek");
  const after = ventureWeekly([], midnight, "thisWeek");
  const last = ventureWeekly([], midnight, "lastWeek");
  assert.deepEqual([before.start, before.end], ["2026-12-28", "2027-01-03"]);
  assert.deepEqual([after.start, after.end], ["2027-01-04", "2027-01-04"]);
  assert.deepEqual([last.start, last.end], [before.start, before.end]);
  assert.equal(after.firms + after.unread + after.investments + after.funds + after.reports + after.leads, 0);
});

test("only valid calendar days qualify, including leap day and excluding future material", () => {
  const { rows } = ventureWatch([profile(a, [deal])], state, now);
  const dates = ["2028-02-29", "2028-02-30", "2028-02", "2028-03-02", "2028-03-01T00:00:00Z", ""];
  const events = dates.map(date => ({ ...rows[0].events[0], date, key: date }));
  const result = ventureWeekly([{ ...rows[0], events }], Date.parse("2028-03-01T15:59:59Z"));
  assert.deepEqual(result.events.map(e => e.date), ["2028-02-29"]);
});

test("co-investments retain source, role and read state for each firm across multiple rounds", () => {
  const partner = { ...deal, institutionId: b.name, round: "Series A1", role: "跟投",
    url: "https://example.org/partner", sector: "半导体" };
  const firms = [profile(a, [deal, { ...deal, round: "A2 轮", sector: "机器人" }]), profile(b, [partner])];
  const initial = ventureWatch(firms, state, now);
  const snapshot = JSON.stringify(initial);
  const week = ventureWeekly(initial.rows, now);
  assert.deepEqual([initial.unread, week.unread, week.investments, week.firms], [3, 2, 2, 2]);
  assert.deepEqual(ventureWeekly([...initial.rows].reverse(), now), week);
  const joint = week.events.find(e => e.parties.length === 2)!;
  assert.equal(joint.sector, "半导体");
  assert.equal(week.events.find(e => e.parties.length === 1)!.sector, "机器人");
  const pa = joint.parties.find(p => p.name === a.name)!;
  const pb = joint.parties.find(p => p.name === b.name)!;
  assert.deepEqual([pa.label, pa.url, pb.label, pb.url], ["A1 轮 · 领投", deal.url, "Series A1 · 跟投", partner.url]);
  const readA = markVentureRead(state, pa.name, [pa.key]);
  const next = ventureWeekly(ventureWatch(firms, readA, now).rows, now);
  const partyRead = next.events.find(e => e.key === joint.key)!;
  assert.equal(partyRead.unread, true);
  assert.deepEqual(partyRead.parties.filter(p => p.unread).map(p => p.name), [b.name]);
  const readBoth = markVentureRead(readA, pb.name, [pb.key]);
  assert.equal(ventureWeekly(ventureWatch(firms, readBoth, now).rows, now).unread, 1);
  assert.equal(JSON.stringify(initial), snapshot);
});

test("reprints crossing Sunday are counted only with the earliest disclosure", () => {
  const earlier = { ...deal, institutionId: b.name, role: "追加", date: "2027-01-03", url: deal.url + "/first" };
  const { rows } = ventureWatch([profile(a, [deal]), profile(b, [earlier])], state, now);
  assert.equal(ventureWeekly(rows, now, "thisWeek").investments, 0);
  const previous = ventureWeekly(rows, now, "lastWeek");
  assert.deepEqual([previous.investments, previous.events[0].date, previous.events[0].url],
    [1, earlier.date, earlier.url]);
  assert.equal(previous.events[0].parties.length, 2);
});

test("bulk read keys respect the selected subset, earlier reads and out-of-week history", () => {
  const old = { ...deal, round: "种子轮", date: "2026-09-07" };
  const firms = [profile(a, [deal, first, old]), profile(b, [{ ...deal, institutionId: b.name, role: "跟投" }])];
  const before = ventureWatch(firms, state, now);
  const joint = ventureWeekly(before.rows, now).events.find(e => e.parties.length === 2)!;
  const readA = markVentureRead(state, a.name, [joint.parties.find(p => p.name === a.name)!.key]);
  const week = ventureWeekly(ventureWatch(firms, readA, now).rows, now);
  const selection = week.events.filter(e => e.kind === "investment");
  const keys = weeklyKeys([...selection, ...selection]);
  assert.deepEqual([...keys], [[b.name, [joint.parties.find(p => p.name === b.name)!.key]]]);
  const after = [...keys].reduce((s, [name, ids]) => markVentureRead(s, name, ids), readA);
  const remaining = ventureWatch(firms, after, now);
  assert.equal(remaining.unread, 2);
  const summary = ventureWeekly(remaining.rows, now);
  assert.equal(summary.unread, 1);
  assert.deepEqual([...weeklyKeys(summary.events).keys()], [a.name]);
  assert.equal(weeklyKeys(summary.events.filter(e => e.kind === "investment")).size, 0);
});

test("split fund stages and materials without treating reports as transactions", () => {
  const report: VentureCard = { kind: "report", title: "机构访谈", date: deal.date, label: "投资人观点",
    names: [a.name, b.name], publisher: "媒体", url: "https://example.org/interview" };
  const related = { ...report, url: report.url + "?utm_source=partner" };
  const lead = { ...report, kind: "fund" as const, label: "计划", title: "拟设立新基金", url: report.url + "/plan" };
  const firms = [
    profile(a, [first, { ...first, stage: "终关" }], [report, lead]),
    profile(b, [{ ...first, institutionId: b.name, url: first.url + "/other" }], [related, lead]),
  ];
  const week = ventureWeekly(ventureWatch(firms, state, now).rows, now);
  assert.deepEqual([week.events.length, week.investments, week.funds, week.leads, week.reports], [4, 0, 2, 1, 1]);
  assert.equal(week.events.find(e => e.label === "首关")!.parties.length, 2);
  assert.equal(week.events.find(e => e.kind === "report")!.parties.length, 2);
  assert.ok(week.events.every(e => !e.sector));
});

test("automatically extracted and verified parties in the same round remain distinct", () => {
  const report: VentureCard = {
    kind: "investment", date: deal.date, title: deal.title, names: [b.name],
    url: "https://example.org/automatic", publisher: "报道", label: "自动识别",
    automatic: {
      project: deal.title, round: deal.round, date: deal.date, headline: "示例芯片完成 A1 轮融资",
      parties: [[b.name, "参投"]], url: "https://example.org/automatic", publisher: "报道",
      pending: true, key: "example-A1", sector: "AI 芯片",
    },
  };
  const firms = [profile(a, [deal]), profile(b, [], [report])];
  const week = ventureWeekly(ventureWatch(firms, state, now).rows, now);
  assert.deepEqual([week.investments, week.leads, new Set(week.events.map(e => e.key)).size], [1, 1, 2]);
  const verified = week.events.find(e => e.verified)!;
  const lead = week.events.find(e => !e.verified)!;
  assert.deepEqual(verified.parties.map(p => p.name), [a.name]);
  assert.deepEqual(lead.parties.map(p => p.name), [b.name]);
  assert.equal(verified.sector, undefined);
  assert.equal(lead.sector, "AI 芯片");
});
