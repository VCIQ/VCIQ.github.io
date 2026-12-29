import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity, type VentureCard } from "../lib/venture-activity";
import { sourceEvents } from "../lib/venture-retention";
import { ventureDirectory } from "../lib/venture-directory";
import type { VentureDisclosure } from "../lib/venture-disclosures";
import {
  markVentureRead, parseVentureWatch, removeVentureWatch, toggleVentureWatch, ventureWatch, watchEvents,
} from "../lib/venture-watch";

const now = Date.parse("2026-12-28T16:00:00Z");
const empty = parseVentureWatch(null);
const directory = ventureDirectory();
const firms = ventureActivity(directory, [], new Map(), "").profiles;
const a = firms.find(f => f.name === "君联资本")!;
const b = firms.find(f => f.name === "高榕创投")!;
const investment = {
  kind: "investment", institutionId: a.name, title: "测试光电", date: "2026-12-28",
  publisher: "企业公告", url: "https://example.org/deal", role: "领投", round: "A 轮",
} as const;
const fund = {
  kind: "fund", institutionId: a.name, title: "测试基金", date: "2026-12-29",
  publisher: "管理人", url: "https://example.org/fund", stage: "首关",
} as const;
const sample = (disclosures: VentureDisclosure[], reports: VentureCard[] = []) => ({ ...a, disclosures, reports });

test("subscribe acknowledges the current snapshot, then older backfills and same-day additions alert", () => {
  const initial = toggleVentureWatch(empty, sample([fund]), now);
  const reloaded = parseVentureWatch(JSON.stringify(initial));
  assert.deepEqual(reloaded, initial);
  assert.equal(ventureWatch([sample([fund])], reloaded, now).unread, 0);
  const firm = sample([fund, investment, { ...fund, stage: "终关" }]);
  const before = ventureWatch([firm], reloaded, now);
  assert.equal(before.unread, 2);
  const alerts = before.rows[0].unread;
  assert.deepEqual(alerts.map(e => e.label), ["终关", "A 轮 · 领投"]);
  const next = markVentureRead(initial, a.name, [alerts[0].key]);
  assert.deepEqual(ventureWatch([firm], next, now).rows[0].unread, alerts.slice(1));
  assert.equal(ventureWatch([firm], initial, now).unread, 2);
  // Merely looking at a narrower view or dropping rows from the live feed
  // must not acknowledge the hidden event or erase seen keys.
  assert.equal(ventureWatch([sample([])], next, now).unread, 0);
  assert.equal(ventureWatch([firm], next, now).unread, 1);
  assert.deepEqual(toggleVentureWatch(next, firm, now), empty);
});

test("exclude malformed, future and non-durable evidence by Beijing calendar day", () => {
  const invalid = ["", "2026", "2026-12", "2026-11-31", "2026-12-30"].map(date => ({ ...fund, date }));
  const links = ["javascript:void(0)", "https://mp.weixin.qq.com/s?signature=temporary"].map(url => ({ ...fund, url }));
  assert.deepEqual(watchEvents(sample([...invalid, ...links]), now), []);
  const initial = toggleVentureWatch(empty, sample([fund]), now - 1);
  assert.equal(initial.firms[0].seen.length, 0);
  assert.equal(ventureWatch([sample([fund])], initial, now).unread, 1);
});

test("canonical source, round and role preserve separate named investments and firm-specific reads", () => {
  const same = { ...investment, round: "Series A", url: "https://example.org/reprint" };
  const second = { ...investment, round: "A+轮" };
  const a1 = sample([investment, same, second]);
  const b1 = { ...b, reports: [], disclosures: [{ ...investment, institutionId: b.name, role: "跟投" }] };
  const one = toggleVentureWatch(empty, sample([]), now);
  const both = toggleVentureWatch(one, { ...b1, disclosures: [] }, now);
  const events = watchEvents(a1, now);
  assert.equal(events.length, 2);
  assert.equal(ventureWatch([a1, b1], both, now).unread, 3);
  const readA = markVentureRead(both, a.name, events.map(e => e.key));
  const after = ventureWatch([a1, b1], readA, now);
  assert.equal(after.unread, 1);
  assert.equal(after.rows[0].firm.name, b.name);
  assert.equal(after.rows[0].unread[0].label, "A 轮 · 跟投");
  assert.deepEqual(ventureWatch([a1], readA, now).missing, [b.name]);
  assert.equal(removeVentureWatch(readA, b.name).firms.length, 1);
});

test("watch report mentions only exact names, and never promote optional automatic deals", () => {
  const automatic = {
    key: "project-B", title: "示例芯片", project: "示例芯片", headline: "示例芯片完成 B 轮",
    date: "2026-12-22", round: "B 轮", url: "https://example.org/autodeal", publisher: "示例",
    parties: [[a.name, "追加"], [b.name, "领投"]] as [string, string][], pending: false,
  };
  const auto = { ...automatic, kind: "investment" as const, automatic, names: [a.name, b.name], label: "自动识别" };
  const news: VentureCard = { kind: "fund", title: "投资报道", date: "2026-12-26", label: "计划",
    names: ["Legend Capital"], url: "https://example.org/news", publisher: "报道" };
  const reports = [auto, news, { ...news, url: news.url + "?utm_source=social" },
    { ...news, url: news.url + "/other", names: [a.name + "一号基金"] },
    { ...news, url: fund.url + "#copy" }];
  const events = watchEvents(sample([fund], reports), now);
  assert.equal(events.length, 3);
  assert.deepEqual(events.map(e => e.verified), [true, false, false]);
  assert.match(events[2].label, /B 轮 · 追加/u);
  const mixed = sample([fund, { ...investment, automatic: true }], reports);
  assert.deepEqual(watchEvents(mixed, now), events);
  const state = toggleVentureWatch(empty, mixed, now);
  assert.equal(ventureWatch([sample([fund], reports)], state, now).unread, 0);
});

test("a fund lead syndication produces one alert per stage, with the stage kept unverified", () => {
  const lead = (stage: string, source: string) => ({
    kind: "fund", title: fund.title, date: fund.date, url: "https://example.org/" + source,
    names: [a.name], label: stage, publisher: fund.publisher, fundLead: { stage, key: "fund-" + stage },
  } as VentureCard);
  const events = watchEvents(sample([], [lead("首关", "a"), lead("首关", "b"), lead("终关", "a")]), now);
  assert.equal(events.length, 2);
  assert.ok(events.every(e => !e.verified));
  assert.deepEqual(new Set(events.map(e => e.label)), new Set(["首关", "终关"]));
});

test("the local record is versioned, sanitised and contains no article content or URL", () => {
  for (const value of [null, "", "{}", "[", "null", '{"version":2,"firms":[]}']) {
    assert.deepEqual(parseVentureWatch(value), empty);
  }
  const state = toggleVentureWatch(empty, sample([investment, fund]), now);
  const raw = JSON.stringify(state);
  assert.doesNotMatch(raw, /example\.org|测试光电|测试基金|企业公告/u);
  assert.deepEqual(parseVentureWatch(JSON.stringify({ version: 1, firms: [
    null, { name: "" }, { name: " ", seen: [] }, { name: b.name, seen: false },
    { name: a.name, seen: ["broken", null, 123], url: fund.url }, ...state.firms, ...state.firms,
  ] })), state);
});

test("named portfolio stories and opinions can alert without inflating transaction counts", () => {
  const kinds = ["投资人观点", "投后动态", "项目进展"];
  const items = sourceEvents(kinds.map((kind, i) => ({
    title: a.name + kind, publisher: "研究报道", date: "2026-12-28", kind: "media", url: "https://example.org/story/" + i,
  })));
  const signals = new Map(items.map((item, i) => [item.id, { names: [a.name], kind: kinds[i], basis: "明确提及" }]));
  const data = { ...directory, disclosures: [] };
  const result = ventureActivity(data, items, signals, "");
  assert.equal(result.fundraising.length + result.investments.length, 0);
  const firm = result.profiles.find(p => p.name === a.name)!;
  const events = watchEvents(firm, now);
  assert.equal(events.length, 3);
  assert.ok(events.every(e => e.kind === "report" && !e.verified));
  assert.deepEqual(watchEvents(result.profiles.find(p => p.name === b.name)!, now), []);
});
