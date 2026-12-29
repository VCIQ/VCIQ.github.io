import assert from "node:assert/strict";
import test from "node:test";
import { deadlineBand, ventureCalendar } from "../lib/venture-calendar";
import { listVentureOpportunities } from "../lib/venture-opportunities";
import type { VentureSource } from "../lib/venture-retention";

function notice(id: string, deadline?: string): VentureSource {
  return {
    kind: "call", publisher: "测试机构", title: "日历测试征集 " + id,
    date: "2026-12-20", url: "https://example.org/calls/" + id, deadline,
  };
}

const calls = [
  notice("today", "2026-12-29"), notice("three", "2027-01-01 09:00"),
  notice("four", "2027-01-02"), notice("seven", "2027-01-05"),
  notice("eight", "2027-01-06"), notice("unknown"), notice("old", "2026-12-28"),
];
const asOf = new Date("2026-12-28T16:00:00Z");

test("reminder windows use Beijing dates and count each upcoming call exactly once", () => {
  const all = listVentureOpportunities(asOf, "日历测试", "all", calls);
  const cal = ventureCalendar(all);
  assert.deepEqual(cal.urgent.map(x => x.daysLeft), [0, 3]);
  assert.deepEqual(cal.soon.map(x => x.daysLeft), [4, 7]);
  assert.deepEqual(cal.later.map(x => x.daysLeft), [8]);
  assert.deepEqual(cal.upcoming, [...cal.urgent, ...cal.soon, ...cal.later]);
  assert.equal(cal.upcoming.length, 5);
  assert.ok(cal.upcoming.every(x => x.discovered));
});

test("a new Beijing date moves seven-day and three-day reminders across the year boundary", () => {
  const at = (instant: string) => ventureCalendar(listVentureOpportunities(new Date(instant), "日历测试", "all", calls));
  assert.deepEqual(at("2026-12-28T15:59:59Z").soon.map(x => x.daysLeft), [4, 5]);
  assert.equal(at("2026-12-28T16:00:00Z").urgent.at(-1)?.deadline, "2027-01-01 09:00");
  assert.equal(at("2026-12-29T16:00:00Z").soon.at(-1)?.deadline, "2027-01-06");
});

test("timed deadlines leave the calendar at the stated minute, date-only calls stay through that day", () => {
  const items = [notice("morning", "2026-12-29 10:00"), notice("evening", "2026-12-29 18:30"), calls[0]];
  const at = (instant: string) => ventureCalendar(listVentureOpportunities(new Date(instant), "日历测试", "all", items));
  assert.equal(at("2026-12-29T01:59:59Z").urgent.length, 3);
  assert.equal(at("2026-12-29T02:00:00Z").urgent.length, 2);
  assert.equal(at("2026-12-29T10:30:00Z").urgent[0].deadline, "2026-12-29");
  assert.equal(at("2026-12-29T15:59:59Z").days.length, 1);
  assert.deepEqual(at("2026-12-29T16:00:00Z").months, []);
});

test("month selection groups same-day calls and preserves the full reminder list without mutating the input", () => {
  const items = [...calls, notice("extra", "2027-01-01 17:30")];
  const rows = Object.freeze(listVentureOpportunities(asOf, "日历测试", "all", items).reverse());
  const jan = ventureCalendar(rows, "2027-01");
  assert.deepEqual(jan.months, ["2026-12", "2027-01"]);
  assert.deepEqual(jan.days.map(x => x.date), ["2027-01-01", "2027-01-02", "2027-01-05", "2027-01-06"]);
  assert.deepEqual(jan.days[0].rows.map(x => x.deadline), ["2027-01-01 09:00", "2027-01-01 17:30"]);
  assert.equal(jan.urgent[0].deadline, "2026-12-29");
  assert.deepEqual(ventureCalendar(rows, "2028-01").days, []);
});

test("rolling, unconfirmed and expired notices never trigger a reminder", () => {
  const rows = listVentureOpportunities(asOf, "", "all", calls).filter(row => row.status !== "upcoming");
  assert.deepEqual(new Set(rows.map(x => x.status)), new Set(["rolling", "unknown", "expired"]));
  assert.ok(rows.every(x => deadlineBand(x) === null));
  assert.deepEqual(ventureCalendar(rows), { urgent: [], soon: [], later: [], upcoming: [], months: [], days: [] });
});
