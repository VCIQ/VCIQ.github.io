import assert from "node:assert/strict";
import test from "node:test";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureActivity } from "../lib/venture-activity";
import { ventureNetwork } from "../lib/venture-network";
import { venturePreferences } from "../lib/venture-preferences";
import { extractVentureInvestments } from "../lib/venture-extraction";
import type { LiveIntelligenceEvent } from "../lib/use-articles";

const base = ventureDirectory();
const now = Date.parse("2026-12-29T08:00:00+08:00");
const row = (id: string, title: string, summary = ""): LiveIntelligenceEvent => ({
  id, title, summary, region: "中国", type: "融资", company: "出版公司", sector: "风险投资",
  publishedAt: "2026-12-21T16:01:00Z", importance: 80,
  source: { name: "新闻", level: "媒体报道", url: "https://example.org/story/" + id },
});
const parse = (...items: LiveIntelligenceEvent[]) => extractVentureInvestments(items, base);

test("extract explicit project, financing, aliases and roles independently of issuer tags", () => {
  const [a, b, c, d] = parse(
    row("a", "星火科技完成 3 亿元 B 轮融资，深创投、启明创投联合领投，松禾资本跟投"),
    row("b", "Alpha Corp raises $21M Series B led by Kleiner Perkins with participation from General Catalyst"),
    row("c", "启明创投领投光稜医疗Pre-A轮融资"),
    row("d", "星火科技获得君联资本领投的A轮融资"));
  assert.deepEqual([a.project, a.round, a.date, a.amount], ["星火科技", "B轮", "2026-12-22", "3亿元"]);
  assert.deepEqual(a.parties, [["深创投集团", "联合领投"], ["启明创投", "联合领投"], ["松禾资本", "跟投"]]);
  assert.deepEqual([b.project, b.round, b.amount], ["Alpha Corp", "Series B", "$21M"]);
  assert.deepEqual(b.parties, [["Kleiner Perkins", "领投"], ["General Catalyst", "参投"]]);
  assert.deepEqual([c.project, c.round, c.parties], ["光稜医疗", "Pre-A轮", [["启明创投", "领投"]]]);
  assert.equal(d.parties[0][0], "君联资本");
});

test("URL aliases, reviewed releases, syndicated coverage and distinct rounds", () => {
  const copy = row("a", "星火科技完成A轮融资");
  copy.source.url += "?utm_campaign=feed";
  const published = row("c", "无关科技完成B轮融资");
  published.source.url = "https://www.qimingvc.com/en/node/7704?utm_source=feed";
  const items = parse(copy, row("a", "星火科技完成A轮融资"), row("b", "星火科技完成A轮融资，君联资本领投"),
    row("d", "星火科技完成A+轮融资"), published, row("e", "凌川科技完成B轮融资"));
  assert.equal(items.length, 2);
  assert.equal(items[0].parties[0][0], "君联资本");
  assert.equal(items[1].round, "A+轮");
});

test("reject rumours, fund and debt transactions, low quality, rejected and invalid sources", () => {
  const bad = row("x", "天际科技完成C轮融资");
  bad.source.url = "javascript:void(0)";
  const headlines = ["星火科技拟完成A轮融资", "星火科技否认完成融资", "某基金完成首关", "飞扬科技被曝完成A轮融资",
    "飞扬科技完成A轮融资；君联资本参投其他项目", "飞扬科技完成融资租赁", "飞扬科技完成数亿元债券融资",
    "市场融资净买入3亿元", "Alpha raises $10M debt facility", "Alpha plans to raise $5M", "机器人完成融资"];
  assert.equal(parse(...headlines.map((title, i) => row(String(i), title)), bad,
    { ...row("l", "天际科技完成C轮融资"), qualityStatus: "低可信" },
    Object.assign(row("y", "天际科技完成C轮融资"), { reviewStatus: "rejected" }),
    row("z", "天际科技完成C轮融资", "公司否认本轮融资。")).length, 0);
});

test("two rounds in one publication only connect partners in the same round and never share a cumulative amount", () => {
  const items = parse(row("a", "智能硬件团队完成天使及天使+轮",
    "智能硬件公司 EXAMPLE 已先后完成天使轮及天使+轮融资，分别由启明创投和松禾资本投资。"),
    row("b", "星火科技完成近4亿人民币天使系列融资",
      "星火科技完成天使轮及天使+轮融资，累计融资近4亿人民币。天使轮由君联资本领投；天使+轮由深创投及上海未来产业基金联合领投。"));
  assert.deepEqual(items.map(x => x.round), ["天使轮", "天使+轮", "天使轮", "天使+轮"]);
  assert.deepEqual(items.map(x => x.parties.map(p => p[0])), [["启明创投"], ["松禾资本"], ["君联资本"], ["深创投集团", "上海未来产业基金"]]);
  assert.ok(items.every(item => !item.amount));
  assert.equal(parse(row("x", "星火科技累计完成A轮及B轮融资，君联资本、启明创投参投")).length, 0);
  const data = { ...base, disclosures: [], automatic: items };
  const activity = ventureActivity(data, [], new Map(), "", true);
  const pairs = ventureNetwork(activity.profiles, "", now).pairs;
  assert.equal(pairs.length, 1);
  assert.deepEqual(new Set([pairs[0].left, pairs[0].right]), new Set(["深创投集团", "上海未来产业基金"]));
  assert.deepEqual(pairs[0].deals.map(({ deal }) => [deal.title, deal.round]), [["星火科技", "天使+轮"]]);
  const withoutPartner = activity.profiles.filter(f => f.name !== "上海未来产业基金");
  assert.equal(ventureNetwork(withoutPartner, "", now).pairs.length, 0);
});

test("aggregate explicit automatic roles only on opt-in, keep raw mentions and unconfirmed RSS separate", () => {
  const rss = row("r", "北极星科技完成天使轮融资，君联资本领投，深创投跟投");
  rss.source.level = "待交叉验证";
  const automatic = parse(rss, row("a", "远景智能完成新一轮融资，估值达12亿美元"),
    row("b", "视界光电完成A轮融资", "本轮融资由启明创投领投，君联资本跟投。"),
    row("c", "极照科技完成B轮融资", "君联资本曾投资其他企业。"));
  const data = { ...base, disclosures: [], automatic };
  const regular = ventureActivity(data, [], new Map(), "");
  assert.equal(regular.investments.length, 4);
  assert.equal(regular.investments[1].automatic?.amount, undefined);
  assert.equal(regular.investments[3].automatic?.parties.length, 0);
  assert.equal(ventureNetwork(regular.profiles, "", now).active.length, 0);
  assert.equal(venturePreferences(regular.profiles, "", now).rows.length, 0);
  const included = ventureActivity(data, [], new Map(), "君联资本", true);
  assert.equal(included.investments.length, 2);
  assert.equal(ventureNetwork(included.profiles, "", now).active.length, 2);
  assert.equal(ventureNetwork(included.profiles, "", now).pairs.length, 1);
  assert.equal(venturePreferences(included.profiles, "", now).rows.length, 2);
  assert.ok(included.profiles.every(firm => firm.disclosures.every(d => d.kind === "investment" && d.automatic && !d.investorAmount)));
});
