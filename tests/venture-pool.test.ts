import assert from "node:assert/strict";
import test from "node:test";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureActivity } from "../lib/venture-activity";
import { findContacts, investorContacts } from "../lib/venture-contacts";
import { domesticInvestors } from "../lib/venture-domestic-investors";
import { acceptsPitch } from "../lib/venture-outreach";
import { emptyPool, parsePool, poolKey, setLevel, splitRivals, venturePool } from "../lib/venture-pool";
import { verifiedDeals } from "../lib/venture-fit";
import { PIPELINE_KEY } from "../lib/venture-pipeline";

const now = Date.parse("2026-12-30T00:20:00+08:00");
const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "毫无关系的筛选");
const people = investorContacts(profiles, data.contactSources);
const run = (rivals: string[]) => venturePool(profiles, people, now, { ...emptyPool(), rivals }, new Set());

test("a similar product alone prompts review and a named rival pauses even a manual A", () => {
  const pool = run([]);
  const cms = pool.byFirm.get("CMC资本")!;
  assert.equal(cms.similar[0].title, "LeapMind Growth");
  assert.equal(cms.direct.length, 0);
  assert.equal(cms.level, "B");
  const state = setLevel(emptyPool(), "CMC资本", "A");
  const next = venturePool(profiles, people, now, { ...state, rivals: ["ＧrowthGPT", "Growth", "AI"] }, new Set());
  assert.deepEqual(next.pending, ["Growth", "AI"]);
  const flagged = next.byFirm.get("CMC资本")!;
  assert.equal(flagged.level, "C");
  assert.equal(flagged.manual, "A");
  assert.equal(flagged.direct[0].role, "领投");
  assert.equal(flagged.similar.length, 0);
  assert.equal(venturePool(profiles, people, now, state, new Set()).byFirm.get("CMC资本")!.level, "A");
  assert.deepEqual(setLevel(state, "CMC资本", ""), emptyPool());
});

test("joint investments use only the named investor's role and preserve distinct rounds", () => {
  const result = run(["K2 lab", "Moras", "Creati.ai", "AhaCreator", "Profound"]);
  assert.deepEqual(result.pending, []);
  const deals = (name: string) => result.byFirm.get(name)!.direct.map(d => [d.round, d.role]);
  assert.deepEqual(deals("云时资本"), [["天使轮", "跟投"], ["种子轮", "独家投资"]]);
  assert.deepEqual(deals("凯泰资本"), [["天使+轮", "领投"]]);
  assert.equal(deals("红点创投").length, 1);
  assert.equal(deals("蓝色光标").length, 1);
  assert.equal(deals("蓝色光标")[0][0], "Pre-A+ 轮");
  assert.equal(deals("联想创投")[0][0], "Pre-A 轮");
  assert.equal(deals("Lightspeed Venture Partners").length, 2);
});

test("old unclassified investments still trigger alerts, future and unverified records do not", () => {
  const base = { kind: "investment", institutionId: "示例", url: "https://example.org/old", title: "历史项目",
    publisher: "公告", role: "参投", round: "B 轮", date: "2023-05-01" } as const;
  const firm = { ...profiles[0], name: "示例", disclosures: [base, { ...base, title: "未来", date: "2026-12-31" },
    { ...base, title: "无效", date: "2026-11-31" }, { ...base, title: "自动", automatic: true as const },
    { ...base, title: "假链接", url: "javascript:alert(1)" }, { ...base, title: "转载", date: "2026-12-10", automatic: true as const }] };
  const settings = { ...emptyPool(), rivals: ["历史项目", "未来", "无效", "自动", "假链接", "转载"] };
  const result = venturePool([firm], [], now, settings, new Set());
  assert.equal(verifiedDeals(firm, "2026-12-30").length, 0);
  assert.deepEqual(result.rows[0].direct, [base]);
  assert.deepEqual(result.pending, settings.rivals.slice(1));
  assert.equal(result.rows[0].active, 0);
});

test("pool rules distinguish access, early evidence and verified activity; saved firms remain manageable", () => {
  const f = profiles.find(p => p.name === "凯泰资本")!;
  const invest = { kind: "investment", title: "广告服务", institutionId: f.name, url: "https://example.org/one",
    publisher: "官网", sector: "AI 电商营销", role: "跟投", round: "天使轮", date: "2026-01-05" } as const;
  const second = { ...invest, sector: "其他", title: "另一项目", date: "2026-12-29" };
  const a = { ...f, disclosures: [invest, second, { ...second, round: "A轮" }] };
  const b = { ...a, name: "无投递入口" };
  const c = { ...a, name: "仅对接清单", disclosures: [], sectors: [] };
  const results = venturePool([a, b, c], [], now, emptyPool(), new Set([c.name]));
  assert.deepEqual(results.rows.map(r => [r.level, r.score, r.active]), [["A", 7, 1], ["B", 5, 1], ["C", 0, 0]]);
  assert.ok(run([]).rows.every(row => Number.isFinite(row.score)));
});

test("local list is versioned separately and invalid data is never treated as empty", () => {
  assert.notEqual(String(poolKey), String(PIPELINE_KEY));
  const rivals = splitRivals("K2 Lab，K２lab\n Alpha; Alpha 、Beta");
  assert.deepEqual(rivals, ["K2 Lab", "Alpha", "Beta"]);
  const state = setLevel({ ...emptyPool(), rivals }, "示例", "B");
  assert.deepEqual(parsePool(JSON.stringify(state)), state);
  assert.deepEqual(parsePool(null), emptyPool());
  assert.equal(parsePool(""), null);
  for (const patch of [{ version: 2 }, { levels: [["甲", "D"]] }, { levels: [["甲", "A"], ["甲", "B"]] },
    { rivals: [null] }, { rivals: ["AI", "ai"] }, { name: 42 }])
    assert.equal(parsePool(JSON.stringify({ ...state, ...patch })), null);
});

test("domestic routes and contact records are mapped to the exact institution", () => {
  for (const p of domesticInvestors) {
    const rows = people.filter(person => person.firm === p.firm && person.name === p.name);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].profile.region, "中国");
    assert.equal(new URL(p.url).protocol, "https:");
  }
  assert.ok(findContacts(people, "源码资本", "email").filter(p => p.workEmail?.endsWith("@sourcecodecap.com")).length >= 6);
  assert.ok(findContacts(people, "AhaCreator", "case").some(p => p.name === "朱啸虎"));
  assert.ok(findContacts(people, "广告", "cn-tech").some(p => p.name === "梁宇"));
  assert.ok(acceptsPitch("红点创投") && acceptsPitch("蓝驰创投") && !acceptsPitch("奇绩创坛"));
});
