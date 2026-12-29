import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import test from "node:test";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureArchive, venturePublicFeed } from "../lib/venture-public-feed";
import { mergeSources, retainedInvestments, sourceEvents, withdrawals, type VentureSource } from "../lib/venture-retention";
import { listVentureOpportunities } from "../lib/venture-opportunities";
import { extractVentureInvestments } from "../lib/venture-extraction";
import { rssArticleIdentityHref } from "../lib/reviewed-rss";

const data = ventureDirectory();
const clear = withdrawals(new Set(), new Set());
const url = "https://mp.weixin.qq.com/s?__biz=YQ%3D%3D&mid=123&idx=1&sn=" + "a".repeat(32);
const story: VentureSource = { title: "真格天使项目「样例智造」完成数亿元 Pre-A+ 轮融资", kind: "wechat",
  publisher: "真格基金", date: "2026-12-20", url };
const article = sourceEvents([story])[0];
const scanDay = "2026-12-29";

test("replay survives feed rotation, prefers correction, and never manufactures a current investor", () => {
  const initial = retainedInvestments(data, [], [article], clear);
  assert.equal(initial.length, 1);
  assert.deepEqual(initial[0].parties, []);
  assert.equal(initial[0].project, "样例智造");
  assert.equal(initial[0].round, "Pre-A+轮");
  const next = retainedInvestments(data, initial, [], clear);
  assert.equal(next[0].retained, true);
  assert.equal(next[0].date, "2026-12-20");
  assert.deepEqual(retainedInvestments(data, next, [article], clear), initial);
  const corrected = { ...article, title: "样例智造完成天使轮融资" };
  assert.deepEqual(retainedInvestments(data, next, [corrected], clear).map(r => r.round), ["天使轮"]);
  assert.equal(retainedInvestments(data, next, [{ ...article, qualityStatus: "低可信" }], clear).length, 0);
  assert.equal(retainedInvestments(data, next, [{ ...article, title: "已撤回" }], clear).length, 0);
});

test("an explicit rejection, a tombstone or a newer reviewed release wins over retention", () => {
  const previous = extractVentureInvestments([article], data);
  const id = "rss-" + createHash("sha256").update(rssArticleIdentityHref(url)).digest("hex").slice(0, 24);
  for (const removed of [withdrawals(new Set([id]), new Set()), withdrawals(new Set([article.id]), new Set())]) {
    assert.equal(retainedInvestments(data, previous, [], removed).length, 0);
    assert.equal(retainedInvestments(data, previous, [article], removed).length, 0);
  }
  const replacement = { ...data, disclosures: [{ title: "样例智造", round: "Pre-A+ 轮", role: "领投", institutionId: "启明创投",
    date: "2026-12-21", publisher: "机构官网", kind: "investment" as const, url: "https://example.org/release" }] };
  assert.deepEqual(retainedInvestments(replacement, previous, [], clear), []);
  assert.deepEqual(mergeSources([story], [], scanDay, withdrawals(new Set([id]), new Set())), []);
});

test("source failures preserve prior rows, dates and safe links; later detail may add a cutoff", () => {
  const call: VentureSource = { title: "示例基金管理机构征集公告", publisher: "投资界", kind: "call",
    date: "2026-12-21", url: "https://news.pedaily.cn/202612/100001.shtml" };
  const initial = mergeSources([story], [call, story, { ...story, url: "https://example.org/" },
    { ...call, date: "2027-01-01", url: "https://example.org/future" }], scanDay, clear);
  assert.equal(initial.length, 2);
  assert.deepEqual(mergeSources(initial, [], scanDay, clear), initial);
  const more = mergeSources(initial, [{ ...call, deadline: "2026-12-26 17:00" }], scanDay, clear);
  assert.deepEqual(mergeSources(more, [call], scanDay, clear), more);
  const now = new Date("2026-12-29T01:00:00Z");
  assert.equal(listVentureOpportunities(now, "示例", "unknown", initial).length, 1);
  assert.equal(listVentureOpportunities(now, "示例", "rolling", initial).length, 0);
  assert.equal(listVentureOpportunities(now, "示例", "expired", more).length, 1);
  assert.equal(listVentureOpportunities(now, "示例", "upcoming", more).length, 0);
  assert.equal(listVentureOpportunities(now, "", "all", [
    { ...call, url: "https://news.pedaily.cn/202612/573620.shtml" },
  ]).filter(r => r.discovered).length, 0);
});

test("headline prefixes, explicit actions and cross-posts have separate semantics", () => {
  const events = sourceEvents([
    { ...story, title: "9笔融资约7亿元，机器人赛道年末静水深流" },
    { ...story, url: "https://mp.weixin.qq.com/s/yy", title: "下一代产品瞄准AI视频生成 凌川科技完成10亿元B轮融资" },
    { ...story, url: "https://mp.weixin.qq.com/s/aa", title: "中科创星种子轮投资「赛弥烯科技」" },
    { ...story, url: "https://mp.weixin.qq.com/s/bb", title: "澜昆微完成最新一轮数亿元Pre-A轮融资" },
    { ...story, url: "https://mp.weixin.qq.com/s/cc", title: "SEF Portfolio｜「澜昆微电子」完成新一轮数亿元Pre-A轮融资" },
    { ...story, url: "https://mp.weixin.qq.com/s/dd", date: "2026-11-30", title: "高瓴种子｜奇算光启完成新一轮融资" },
  ]);
  const rows = extractVentureInvestments(events, data);
  assert.equal(rows.length, 2);
  assert.deepEqual(rows[0].parties, [["中科创星", "投资"]]);
  assert.ok(rows.every(row => row.pending));
});

test("static projection remains idempotent with both a saved archive and live feeds", () => {
  const first = venturePublicFeed();
  const next = venturePublicFeed({ ...ventureArchive, investments: first.automatic });
  assert.deepEqual(next.automatic, first.automatic);
  assert.equal(new Set(first.automatic.map(row => row.key)).size, first.automatic.length);
  assert.equal(first.disclosures.length, data.disclosures.length);
  assert.ok(first.sourceArchive.every(row => row.url.startsWith("https://") && row.date <= first.lastScan));
});

test("duration phrases and multi-round totals cannot become retained projects", () => {
  const report = { ...article, title: "成立不足半年融资超亿美元，MirroS押注用代码重构Physical AI",
    summary: "MirroS（无限镜元）已连续完成三轮融资，累计融资超亿美元。" };
  for (const title of [report.title, "MirroS融资超亿美元", "今年以来融资1亿元", "三个月完成B轮融资"]) {
    assert.deepEqual(extractVentureInvestments([{ ...report, title }], data), []);
  }
  const old = extractVentureInvestments([article], data)[0];
  assert.deepEqual(retainedInvestments(data, [{ ...old, project: "成立不足半年" }], [], clear), []);
  const single = { ...report, title: "星火科技完成3亿元B轮融资", summary: "该公司累计融资超10亿元。" };
  assert.equal(extractVentureInvestments([single], data)[0].amount, "3亿元");
});
