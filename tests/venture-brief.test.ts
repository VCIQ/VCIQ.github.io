import test from "node:test";
import assert from "node:assert/strict";
import { ventureActivity } from "../lib/venture-activity";
import { briefContacts, investorBrief, suggestedScenario, scenarios, type BriefContext } from "../lib/venture-brief";
import { investorContacts } from "../lib/venture-contacts";
import { ventureDirectory } from "../lib/venture-directory";
import { materialPlan } from "../lib/venture-materials";
import { conversation } from "../lib/venture-plan";
import { emptyPool, venturePool } from "../lib/venture-pool";
import { priorityList } from "../lib/venture-priority";
import { watchEvents } from "../lib/venture-watch";
import type { Entry } from "../lib/venture-pipeline";

const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const now = Date.parse("2026-12-30T10:00:00+08:00");
const { rows } = venturePool(profiles, contacts, now, emptyPool(), new Set());
const { items } = priorityList(rows, [], now);
function build(name: string): BriefContext {
  const item = items.find(p => p.name === name)!;
  return { item, contacts, talk: conversation(item, []), paths: [], guide: materialPlan(item.row, undefined, [], false) };
}
const kai = build("凯泰资本");
const entry: Entry = { name: "凯泰资本", contact: "私有联系人", notes: "不公开的客户数据", next: "", updated: now, step: "已联系" };

test("public role and mandate change the brief, while a corporate deal never becomes a personal claim", () => {
  const team = briefContacts(kai);
  assert.ok(team.every(p => p.firm === "凯泰资本" && p.kind !== "author"));
  const partner = investorBrief(kai, "段钧锴", "首次接洽")!;
  const manager = investorBrief(kai, "沈好雨", "首次接洽")!;
  assert.match(partner.script, /段钧锴您好.*AI 大模型及应用.*持续付费/u);
  assert.match(manager.script, /沈好雨您好.*AI 智能体.*初筛/u);
  assert.notEqual(partner.prepare, manager.prepare);
  assert.ok(!investorBrief(kai, "朱啸虎", "首次接洽")!.person);
  assert.match(investorBrief(kai, "", "首次接洽")!.script, /贵机构对攀峰智能/u);
  const quoted = investorBrief(build("联想创投"), "宋春雨", "首次接洽")!;
  assert.equal(quoted.person?.project?.evidence, "comment");
  assert.doesNotMatch(quoted.script, /经办|您投|主导|领投/u);
});

test("cold drafts do not assume meetings or expose private contacts or local intermediaries", () => {
  const ctx: BriefContext = { ...kai, entry, paths: [{ via: "本机引荐人", kind: "团队关系", reason: "不外传",
    review: false, known: true, url: "https://example.org/" }] };
  assert.equal(suggestedScenario(ctx), "跟进问题");
  assert.equal(suggestedScenario({ ...ctx, entry: undefined }), "请求引荐");
  assert.equal(suggestedScenario({ ...ctx, entry: { ...entry, step: "已约谈" } }), "约谈准备");
  const drafts = scenarios.map(mode => investorBrief(ctx, entry.contact, mode)!);
  assert.ok(drafts.every(d => !d.person && !/不外传|本机引荐人|私有联系人|不公开的客户数据|上次|感谢您此前/u.test(d.script)));
  assert.equal(new Set(drafts.map(d => d.script)).size, 4);
  const intro = investorBrief(ctx, "沈好雨", "请求引荐")!;
  assert.match(intro.script, /联系凯泰资本的沈好雨/u);
  assert.doesNotMatch(intro.script, /沈好雨您好/u);
  assert.match(investorBrief({ ...ctx, entry: { ...entry, step: "尽调中" } }, "", "跟进问题")!.script, /指定收件人/u);
});

test("only exact verified disclosures can inform a brief, never an unverified feed or adjacent institution", () => {
  const star = build("联想之星");
  const news = watchEvents(star.item.row.firm, now).find(d => d.kind === "fund" && d.verified)!;
  const latest = investorBrief({ ...star, news }, "", "首次接洽")!;
  assert.ok(latest.script.includes(news.title));
  assert.match(latest.question, /融资阶段/u);
  for (const invalid of [{ ...news, verified: false }, { ...news, date: "2099-12-31" },
    { ...news, title: "传闻" }, { ...news, label: "筹备" }, { ...news, url: "javascript:void(0)" }]) {
    assert.equal(investorBrief({ ...star, news: invalid }, "", "首次接洽")!.news, undefined);
  }
  assert.equal(investorBrief({ ...kai, news }, "", "首次接洽")!.news, undefined);
});

test("review overrides every scenario, stopped contacts have no copyable draft", () => {
  const flagged = build("CMC资本");
  for (const mode of scenarios) {
    const draft = investorBrief(flagged, "王鹤宇", mode)!;
    assert.match(draft.script, /隔离/u);
    assert.doesNotMatch(draft.script, /LeapMind|回报|预算|客户|尽调|发送/u);
    assert.equal(investorBrief({ ...kai, guide: { ...kai.guide, version: "暂缓发送" } }, "", mode), null);
    assert.equal(investorBrief({ ...kai, entry: { ...entry, step: "暂缓" } }, "", mode), null);
    assert.equal(investorBrief({ ...kai, item: { ...kai.item, row: { ...kai.item.row, paused: true } } }, "", mode), null);
    assert.equal(investorBrief({ ...kai, entry: { ...entry, name: "其他机构" } }, "", mode), null);
  }
});
