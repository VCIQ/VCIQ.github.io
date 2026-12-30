import test from "node:test";
import assert from "node:assert/strict";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import type { VentureDisclosure } from "../lib/venture-disclosures";
import type { Entry } from "../lib/venture-pipeline";
import { firmPulse } from "../lib/venture-pulse";
import { suggestSlot } from "../lib/venture-plan";

const { profiles } = ventureActivity(ventureDirectory(), [], new Map(), "");
const firm = (name: string) => profiles.find(f => f.name === name)!;
const kai = firm("凯泰资本");
const now = Date.parse("2026-12-30T08:45:00+08:00");
const entry: Entry = {
  name: kai.name, contact: "私密联系人", notes: "内部记录", next: "", step: "已联系",
  updated: Date.parse("2026-12-14T15:59:59Z"),
};

test("the newest event and the strongest marketing example remain visible, without calling an unsaved firm fresh", () => {
  const pulse = firmPulse(kai, undefined, now, [], false);
  assert.equal(pulse.fresh, false);
  assert.equal(pulse.latest, pulse.events[0]);
  assert.equal(pulse.latest?.title, "百曜科技");
  assert.ok(pulse.events.some(e => e.title.includes("攀峰智能")));
  assert.match(pulse.reason, /电商营销/u);
  assert.equal(pulse.next, suggestSlot(undefined, now));
  const legend = firmPulse(firm("联想之星"), undefined, now, [], false);
  assert.equal(legend.latest?.kind, "fund");
  assert.match(legend.reason, /投资范围/u);
  const jl = firmPulse(firm("君联资本"), undefined, now, [], false);
  assert.equal(jl.events.length, 3);
  assert.ok(jl.events.some(e => e.kind === "fund"));
});

test("freshness compares Beijing days strictly and only new disclosures can drive the talking point", () => {
  const pulse = firmPulse(kai, entry, now, [], false);
  assert.equal(pulse.fresh, true);
  assert.equal(pulse.next, suggestSlot(entry, now));
  assert.ok(pulse.next);
  assert.match(pulse.action, /反馈/u);
  assert.match(pulse.reason, /百曜科技/u);
  assert.doesNotMatch(JSON.stringify(pulse), /私密联系人|内部记录|上次交流/u);
  const sameDay = firmPulse(kai, { ...entry, updated: entry.updated + 1000 }, now, [], false);
  assert.equal(sameDay.fresh, false);
  assert.equal(sameDay.next, "");
  const dueDiligence = firmPulse(kai, { ...entry, step: "尽调中" }, now, [], false);
  assert.match(dueDiligence.action, /尽调/u);
});

test("a disclosure cannot reschedule an existing or overdue appointment, revive closed outreach or change the entry", () => {
  for (const next of ["2026-12-29T10:00", "2026-12-31T14:00"]) {
    const saved = Object.freeze({ ...entry, next });
    const pulse = firmPulse(kai, saved, now, [], false);
    assert.equal(pulse.fresh, true);
    assert.equal(pulse.next, "");
    assert.match(pulse.action, next.includes("29T") ? /逾期/u : /保留/u);
    assert.equal(saved.next, next);
  }
  for (const step of ["暂缓", "已完成", "不再跟进"] as const) {
    const pulse = firmPulse(kai, { ...entry, step }, now, [], false);
    assert.equal(pulse.blocked, true);
    assert.equal(pulse.next, "");
  }
  const mismatch = firmPulse(kai, { ...entry, name: "其他机构" }, now, [], false);
  assert.ok(mismatch.blocked && !mismatch.fresh && !mismatch.next);
});

test("review flags, old competing investments, aliases and shareholder paths suppress proposals without creating events", () => {
  const review = firmPulse(kai, entry, now, [], true);
  assert.ok(review.risk && !review.next);
  const later = Date.parse("2027-02-01T12:00:00+08:00");
  const rival = firmPulse(kai, entry, later, ["K2 Lab", "未披露竞品"], false);
  assert.ok(rival.fresh && rival.risk && rival.blocked && !rival.next);
  assert.equal(rival.events.length, 1);
  assert.doesNotMatch(JSON.stringify(rival), /K2 Lab|未披露竞品/u);
  const holder = firmPulse({ ...firm("中移基金"), disclosures: [] }, undefined, now, ["深演智能"], false);
  assert.ok(holder.risk && holder.blocked && !holder.next);
  assert.deepEqual(holder.events, []);
});

const deal: Extract<VentureDisclosure, { kind: "investment" }> = {
  kind: "investment", institutionId: kai.name, date: "2026-10-02", role: "领投", round: "天使轮",
  title: "样例项目", publisher: "发布方", url: "https://example.org/deal",
};
const fund: Extract<VentureDisclosure, { kind: "fund" }> = {
  kind: "fund", institutionId: kai.name, date: "2026-12-30", stage: "终关",
  title: "样例基金", publisher: "发布方", url: "https://example.org/fund",
};

test("only identified, sourced, dated, confirmed investments or fund closes can trigger a proposal", () => {
  const disclosures: VentureDisclosure[] = [
    { ...deal, automatic: true }, { ...deal, role: "疑似参投" }, { ...deal, role: "参投（已退出）" },
    { ...deal, title: "已撤回" }, { ...deal, note: "投资方待核" }, { ...deal, institutionId: "其他机构" },
    { ...deal, date: "2026-12-31" }, { ...deal, date: "2026-11-31" }, { ...deal, date: "2026-10-01" },
    { ...deal, url: "javascript:alert(1)" }, { ...deal, publisher: " " }, { ...deal, title: "" },
    { ...fund, stage: "已募 · 未区分首关或终关" }, { ...fund, stage: "首关" }, { ...fund, title: "拟募集" },
  ];
  const reports = [{ kind: "investment" as const, title: "报道", date: "2026-12-29", publisher: "媒体",
    names: [kai.name], url: "https://example.org/news", label: "参投" }];
  const pulse = firmPulse({ ...kai, disclosures, reports }, entry, now, [], false);
  assert.deepEqual(pulse.events, []);
  assert.ok(!pulse.latest && !pulse.next && !pulse.fresh);
});

test("the 90-day window includes both endpoints and syndication never moves an old deal into view", () => {
  const disclosures: VentureDisclosure[] = [
    deal, { ...deal, date: "2026-12-28", url: deal.url + "?utm_source=reprint" }, fund, { ...fund },
    { ...deal, title: "旧项目（Old Deal）", date: "2026-10-01" },
    { ...deal, title: "旧项目", date: "2026-12-29", url: "https://example.org/old" },
  ];
  const pulse = firmPulse({ ...kai, disclosures }, undefined, now, [], false);
  assert.deepEqual(pulse.events.map(e => e.date), ["2026-12-30", "2026-10-02"]);
  assert.ok(pulse.events.every(e => e.verified && e.url));
});
