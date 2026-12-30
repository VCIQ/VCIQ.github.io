import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import { dossiers } from "../lib/venture-intel";
import { peerEvents, type Signal } from "../lib/venture-peer-events";
import { peerDirectory } from "../lib/venture-peers";
import { timelineRows, timelineView } from "../lib/venture-timeline";

const now = Date.parse("2026-12-29T16:00:00Z");
const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const peers = peerDirectory(profiles, [], data.acquisitions, now);
const events = peerEvents(peers, data, [], now);
const all = timelineRows(peers, events, now);

test("each dossier has sourced product and commercial milestones, preserving older rounds without counting feed copies", () => {
  for (const d of dossiers) {
    const items = all.filter(p => p.name === d.name && p.origin === "已核对披露");
    assert.equal(items.filter(p => p.kind === "融资").length, peers.find(p => p.name === d.name)!.rounds.length);
    for (const kind of ["产品", "商业化"]) assert.ok(items.some(p => p.kind === kind), d.name);
    assert.ok(items.every(p => p.date <= "2026-12-30" && !!p.publisher && new URL(p.url).protocol === "https:"));
  }
  assert.deepEqual(timelineRows(peers, [...events, ...events], now), all);
  assert.equal(all.filter(p => p.name === "Ryze AI" && p.kind === "产品" && p.date.startsWith("2026-12")).length, 2);
  assert.ok(timelineRows([], [], Date.parse("2028-01-01")).some(p => p.date === "2026-07-30"));
});

test("same-day announcements retain distinct rounds without adding a false zero-day interval", () => {
  const rows = all.filter(p => p.name === "Triple Whale" && p.date <= "2023-02-02");
  const { summary, quarters } = timelineView(rows, ["Triple Whale"], now);
  assert.equal(summary[0].rounds, 3);
  assert.equal(summary[0].gap, 315);
  assert.deepEqual(summary[0].dates, ["2023-02-02", "2022-03-24"]);
  assert.deepEqual(quarters.map(([period]) => period), ["2023 Q1", "2022 Q1"]);
  assert.equal(quarters[1][1].get("Triple Whale")!.length, 2);
  assert.equal(summary[0].business, 1);
  assert.equal(timelineView(rows.slice(-2), ["Triple Whale"], now).summary[0].gap, null);
});

test("filtering details leaves verified period totals intact and keeps undated investments out of dated results", () => {
  const names = ["物自体科技（Noumena）", "Madgicx", "易点天下"];
  const funding = timelineView(all, names, now, 365, "融资", true);
  assert.equal(funding.summary[0].gap, 231);
  assert.equal(funding.summary[1].rounds, 0);
  assert.ok(funding.summary[2].business >= 1);
  assert.equal(funding.count, 2);
  assert.equal(timelineView(all, names, now, 90, "融资", true).count, 0);
  assert.ok(all.some(p => p.name === "深演智能" && p.basis === "对价结清日"));
  assert.ok(all.some(p => p.name === "易点天下" && p.basis === "验资截至日"));
});

test("pending funding never changes the cadence and unsafe or future signals are ignored", () => {
  const lead: Signal = { name: "AdAmigo.ai", kind: "融资", date: "2026-12-30", title: "融资线索",
    publisher: "示例", url: "https://example.org/release", origin: "报道线索" };
  const rows = timelineRows([], [
    lead, { ...lead, title: "转载", url: lead.url + "?utm_source=feed" }, { ...lead, date: "2026-12-31" },
    { ...lead, date: "2026-02-30" }, { ...lead, name: "其他" }, { ...lead, title: "错误链接", url: "javascript:alert(1)" },
  ], now);
  const view = timelineView(rows, [lead.name], now, 90, "融资");
  assert.equal(view.pending, 1);
  assert.equal(view.summary[0].rounds, 0);
  assert.equal(timelineView(rows, [lead.name], now, 90, "融资", true).count, 0);
});
