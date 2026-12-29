import assert from "node:assert/strict";
import test from "node:test";
import { ventureDirectory } from "../lib/venture-directory";
import { retainedFunds, type FundLead } from "../lib/venture-fundraising";
import { sourceEvents, withdrawals } from "../lib/venture-retention";
import { ventureActivity } from "../lib/venture-activity";
import { ventureLinkage } from "../lib/venture-linkage";
import { watchEvents } from "../lib/venture-watch";

const now = Date.parse("2026-12-29T09:00:00+08:00");
const data = ventureDirectory();
const allow = withdrawals(new Set(), new Set());
const item = (title: string, path = "one") => sourceEvents([{
  kind: "media", title, publisher: "投资界", date: "2026-12-28", url: "https://example.org/" + path,
}])[0];
const scan = (titles: string[], previous: FundLead[] = []) =>
  retainedFunds(data, previous, titles.map((title, i) => item(title, String(i))), allow, now);

test("stages are separate, amounts must be tied to the close and no publisher attribution", () => {
  const rows = scan(["星连资本完成美元一期首关，双币基金架构形成", "静水湖创投人民币盲池基金完成二关",
    "朝希资本二期人民币主基金完成16亿元终关", "创想基金完成首关，目标规模20亿元",
    "高盛最新一期私募股权基金完成募集", "Atlas announces the final close of its venture fund"]);
  assert.deepEqual(rows.map(r => r.stage), ["首关", "二关", "终关", "首关", "募集完成", "终关"]);
  assert.equal(rows[2].name, "朝希资本");
  assert.equal(rows[2].amount, "16亿元");
  assert.equal(rows[3].amount, undefined);
  const [unmapped] = retainedFunds(data, [], [{ ...item("远航三期基金完成募集"),
    source: { ...item("示例").source, name: "君联资本" } }], allow, now);
  assert.equal(unmapped.name, undefined);
});

test("no closes from targets, denials, portfolio companies, securities, or joint totals", () => {
  assert.deepEqual(scan(["启明创投计划完成三期基金终关", "启明创投未完成三期基金首关", "芯片企业获基金投资完成A轮融资",
    "公募指数基金完成募集", "二期基金征集管理人", "二期基金拟于月底完成募集", "早期基金完成备案",
    "远航基金完成募集资金置换", "两支基金完成募集", "科创基金完成首关和终关", "XX基金参投，企业完成募资",
    "Alpha plans to announce first close of new fund", "上实基金完成募集目标调整"]), []);
});

test("named vehicles deduplicate by stage and reviewed evidence takes priority", () => {
  const leads = scan(["启明创投三期基金完成首关", "首发｜启明创投三期基金宣布完成首关", "启明创投三期基金完成终关",
    "启明创投四期基金完成首关", "联想之星六期基金完成16亿元募资"]);
  assert.equal(leads.length, 3);
  const report = item("华控基金完成60亿基金终关");
  report.source.url = "https://news.pedaily.cn/202611/572556.shtml?utm_source=feed";
  assert.deepEqual(retainedFunds(data, [], [report], allow, now), []);
});

test("rolling retention honors corrections, withdrawal by URL or ID, quality gates and Beijing dates", () => {
  const story = { ...item("星连资本完成二期基金首关"), publishedAt: "2026-12-28T16:30:00Z" };
  const rows = retainedFunds(data, [], [story], allow, now);
  assert.equal(rows[0].date, "2026-12-29");
  assert.deepEqual(retainedFunds(data, rows, [], allow, now), rows);
  for (const deny of [withdrawals(new Set([story.id]), new Set()), withdrawals(new Set(), new Set([story.source.url]))]) {
    assert.deepEqual(retainedFunds(data, rows, [], deny, now), []);
  }
  for (const patch of [{ title: "更正，仍在募集" }, { summary: "公司否认完成首关" }, { qualityStatus: "低可信" as const },
    { publishedAt: "2026-12-29T16:00:00Z" }, { publishedAt: "2026-02-30" }, { reviewStatus: "rejected" },
    { source: { ...story.source, url: "javascript:void(0)" } }]) {
    assert.deepEqual(retainedFunds(data, rows, [{ ...story, ...patch }], allow, now), []);
  }
});

test("a named automatic lead reaches the watch list without changing the reviewed linkage", () => {
  const old = ventureActivity(data, [], new Map(), "");
  const fundLeads = scan(["朝希资本三期人民币主基金完成首关"]);
  const next = ventureActivity({ ...data, fundLeads }, [], new Map(), "朝希资本", true);
  assert.equal(next.fundraising.filter(c => c.fundLead).length, 1);
  const firm = next.directory.find(p => p.name === "朝希资本")!;
  assert.ok(watchEvents(firm, now).some(e => e.title === fundLeads[0].headline && !e.verified));
  assert.equal(ventureLinkage(next.profiles, "", now).linked.length, ventureLinkage(old.profiles, "", now).linked.length);
});
