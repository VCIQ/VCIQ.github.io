import assert from "node:assert/strict";
import test from "node:test";
import { listVentureOpportunities, ventureOpportunities } from "../lib/venture-opportunities";

const asOf = new Date("2026-12-29T08:00:00+08:00");

test("each call has one source, a publication date, and one stated deadline policy", () => {
  assert.equal(new Set(ventureOpportunities.map(row => row.id)).size, ventureOpportunities.length);
  assert.equal(new Set(ventureOpportunities.map(row => row.url)).size, ventureOpportunities.length);
  for (const row of ventureOpportunities) {
    assert.equal(new URL(row.url).protocol, "https:");
    assert.match(row.date, /^\d{4}-\d{2}-\d{2}$/u);
    assert.notEqual(Boolean(row.deadline), Boolean(row.rolling));
    if (row.deadline) {
      assert.match(row.deadline, /^\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?$/u);
      assert.ok(row.deadline >= row.date);
    }
    assert.ok(row.sectors.length && row.institution && row.reinvestment && row.application);
    if (/pedaily|sina/u.test(row.url)) assert.match(row.publisher, /转载/u);
  }
});

test("pending deadlines precede rolling notices, with the most recent expired notices last", () => {
  const all = listVentureOpportunities(asOf);
  const pending = listVentureOpportunities(asOf, "", "upcoming");
  const rolling = listVentureOpportunities(asOf, "", "rolling");
  const expired = listVentureOpportunities(asOf, "", "expired");
  assert.deepEqual(all, [...pending, ...rolling, ...expired]);
  assert.deepEqual(pending.map(row => row.deadline), ["2026-12-31", "2027-01-31", "2027-03-31"]);
  assert.equal(pending[0].daysLeft, 2);
  assert.equal(pending[1].daysLeft, 33);
  assert.equal(rolling.length, 5);
  assert.ok(rolling.every(row => row.daysLeft === null && row.rolling && row.statusLabel === "公告常年受理"));
  assert.deepEqual(rolling.map(row => row.date), rolling.map(row => row.date).sort().reverse());
  assert.deepEqual(expired.map(row => row.deadline), ["2026-12-15 18:00", "2026-10-21 17:00"]);
  assert.ok(all.every(row => !/开放中|可申报/u.test(row.statusLabel)));
});

test("date-only calls appear on publication day and expire at Beijing midnight after the last day", () => {
  const at = (instant: string) => listVentureOpportunities(new Date(instant), "九江")[0];
  assert.equal(at("2026-12-23T15:59:59Z"), undefined);
  assert.equal(at("2026-12-23T16:00:00Z").daysLeft, 7);
  assert.equal(at("2026-12-30T15:59:59Z").statusLabel, "距截止 1 天");
  assert.equal(at("2026-12-30T16:00:00Z").statusLabel, "今日截止");
  assert.equal(at("2026-12-31T15:59:59Z").status, "upcoming");
  assert.equal(at("2026-12-31T16:00:00Z").status, "expired");
});

test("an exact cut-off takes effect at the stated Beijing time, even outside China", () => {
  const at = (instant: string) => listVentureOpportunities(new Date(instant), "天山")[0];
  assert.equal(at("2026-12-15T09:59:59Z").statusLabel, "今日截止");
  assert.equal(at("2026-12-15T10:00:00Z").status, "expired");
  assert.equal(at("2026-12-15T02:00:00-08:00").kind, "直投基金管理人");
  assert.equal(listVentureOpportunities(new Date("2026-10-21T09:00:00Z"), "盘锦")[0].status, "expired");
});

test("multiple search terms narrow results across sectors, institution, geography and filing details", () => {
  assert.deepEqual(listVentureOpportunities(asOf, "  江西  固态电池   国控 ", "upcoming").map(row => row.name),
    ["江西省创智未来科技创新产业引导基金"]);
  assert.equal(listVentureOpportunities(asOf, "AI 荣昌 1.5", "rolling")[0].region, "重庆荣昌");
  assert.equal(listVentureOpportunities(asOf, "JJdHHy@163.com")[0].region, "江西九江");
  assert.equal(listVentureOpportunities(asOf, "新疆", "upcoming").length, 0);
  assert.equal(listVentureOpportunities(asOf, "淮安 国有资本")[0].status, "rolling");
  assert.equal(listVentureOpportunities(asOf, "直投基金管理人", "expired")[0].region, "新疆乌鲁木齐");
});
