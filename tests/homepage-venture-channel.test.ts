import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { chinaInvestments, chinaLists, guidanceFunds } from "../lib/venture-china";
import { ventureNetwork, ventureWindow } from "../lib/venture-network";
import { ventureActivity } from "../lib/venture-activity";
import { additionalDisclosures } from "../lib/venture-disclosures";
import { ventureDirectory } from "../lib/venture-directory";
import { buildVentureSignals, groupVentureEvents } from "../lib/homepage-venture-channel";
import { buildHomepageInnovationCapitalIndex } from "../lib/homepage-innovation-capital-channel";
import type { LiveIntelligenceEvent } from "../lib/use-articles";
import equity from "../public/data/institution_equity_relationships.json";
import watchlist from "../config/star_vc_watchlist.json";
import registry from "../config/innovation_investor_registry_v2.json";
import evidence from "../config/innovation_investor_evidence.json";

const data = ventureDirectory();
const index = buildHomepageInnovationCapitalIndex(null);
const row = (id: string, title: string, summary = ""): LiveIntelligenceEvent => ({
  id, title, summary, region: "中国", type: "公司动态", company: "科技产业", sector: "风险投资",
  publishedAt: "2026-12-22", importance: 88,
  source: { name: "新闻", level: "媒体报道", url: "https://example.org/" + id },
});

test("venture directory uses only verified prospectus rows, separate from tracked names and research", () => {
  assert.equal(data.holdings.length, equity.verifiedRelationshipCount);
  assert.equal(new Set(data.holdings.map(h => h.id)).size, data.holdings.length);
  assert.equal(new Set(data.holdings.map(h => h.trackedName).filter(Boolean)).size, watchlist.stats.trackedInstitutionCount);
  assert.ok(data.holdings.every(h => h.page > 0 && h.url.startsWith("https://") && Number.isFinite(h.pct)));
  assert.equal(data.research.length, registry.institutions.length);
  assert.equal(data.research.flatMap(r => r.events).length, evidence.records.length);
  assert.ok(data.directory.some(row => row.name === "君联资本"));
  assert.doesNotMatch(JSON.stringify(data), /reviewedBy|contactPublication|prospectusSha256/u);
});

test("venture signals link institution aliases to the relevant investment context", () => {
  const signals = buildVentureSignals([
    row("a", "早期融资", "The seed round was led by Legend Capital."),
    row("b", "智能骨盆带完成天使轮", "分别由清水湾基金和松禾资本投资"),
    row("c", "红杉资本前掌门人警告", "在 Sequoia Capital 任职的资深投资家撰文"),
    row("d", "芯片企业拟向半导体投资基金出资"),
    row("e", "京东集团宣布向追觅注资"),
    row("f", "Benchmark leads Series A funding round"),
  ], data, index);
  assert.deepEqual(signals.get("a")?.names, ["君联资本"]);
  assert.deepEqual(signals.get("b")?.names, ["松禾资本"]);
  assert.equal(signals.get("c")?.kind, "投资人观点");
  assert.deepEqual(signals.get("d")?.names, []);
  assert.equal(signals.get("e")?.kind, "投资报道");
  assert.deepEqual(signals.get("f")?.names, ["Benchmark"]);
});

test("neither broad track tags, generic financing, corporate news nor an unrelated cluster prove attribution", () => {
  const articles = [
    row("a", "机器人完成融资"),
    row("b", "芯片融资净买入", "君联资本参与投资"),
    row("c", "机器人 Benchmark 评测", "公司完成数亿元融资"),
    row("d", "蚂蚁集团获科技奖"), row("e", "央行公开市场操作"),
    row("f", "公司完成A轮融资", "参展地址在 in LVCC, South Hall"),
    row("g", "国家财政补助项目获得资助"),
    row("h", "松禾资本否认参与投资该项目"),
    row("i", "设立慈善救助基金"),
  ];
  const unrelated = buildHomepageInnovationCapitalIndex(null);
  unrelated.byCluster.set("cluster", {
    eventId: "other", sourceUrl: "https://example.org/other", eventClusterId: "cluster",
    reasonCodes: ["INVESTOR_SOURCE_RESEARCH"], matchedObjects: [{ type: "institution", name: "君联资本" }],
    publishedAt: "2026-12-21", evidenceTier: "primary", innovationPriority: 90,
  });
  articles[0].eventClusterId = "cluster";
  assert.equal(buildVentureSignals(articles, data, unrelated).size, 0);
  const official = { ...articles[0], source: { ...articles[0].source, url: "https://example.org/other" } };
  assert.deepEqual(buildVentureSignals([official], data, unrelated).get("a")?.names, ["君联资本"]);
});

test("tracked legal names and reviewed aliases are searchable without merging rounds", () => {
  const investor = data.holdings.find(item => item.trackedName && item.name.includes("Intel Capital"));
  assert.ok(investor?.trackedName);
  const one = row("1", "Series A round led by " + investor.name);
  const two = row("2", "Series B round led by " + investor.name);
  one.eventClusterId = two.eventClusterId = "same-company";
  const duplicate = { ...one, id: "3", source: { ...one.source, url: one.source.url + "?utm_source=feed" } };
  assert.deepEqual(groupVentureEvents([one, two, duplicate]).map(item => item.id), ["1", "2"]);
  assert.deepEqual(buildVentureSignals([one], data, index).get("1")?.names, [investor.trackedName]);
  assert.ok(data.directory.find(item => item.name === "Andreessen Horowitz")?.aliases.includes("a16z"));
});

test("venture loads on demand and links back from each research surface", () => {
  const feed = readFileSync("components/homepage-news-feed.tsx", "utf8");
  assert.ok(feed.includes('fetch("/venture-index.json"'));
  assert.ok(feed.includes('if (channelId === "venture") return ventureSignals.has(item.id)'));
  for (const page of ["app/innovation-capital", "app/companies", "app/technology/[slug]", "app/institutions"]) {
    assert.ok(readFileSync(page + "/page.tsx", "utf8").includes("/?channel=venture"));
  }
});

test("venture profiles join reviewed identities without pooling separate franchises", () => {
  const find = (query: string) => ventureActivity(data, [], new Map(), query).directory;
  const all = find("");
  assert.equal(all.length, data.directory.length + data.research.length -
    data.directory.filter(r => r.researchId).length);
  assert.equal(new Set(all.map(f => f.name)).size, all.length);
  assert.equal(all.filter(f => f.record).length, data.research.length);
  assert.equal(find("a16z")[0].name, "Andreessen Horowitz");
  assert.equal(find("周志峰")[0].name, "启明创投");
  assert.equal(find("Sofinnova Partners")[0].record?.id, "sofinnova-partners");
  assert.equal(find("Graphcore")[0].record?.id, "sequoia");
  assert.equal(find("HSG")[0].record?.id, "hongshan");
  assert.ok(!find("HSG")[0].disclosures.some(d => d.title === "Graphcore"));
  assert.ok(!JSON.stringify(data).includes("linkedin"));
});

test("funds, round totals and individual checks keep distinct evidence and units", () => {
  const { fundraising, investments } = ventureActivity(data, [], new Map(), "");
  const all = [...fundraising, ...investments];
  for (const d of additionalDisclosures) {
    assert.match(d.url, /^https:\/\//u);
    assert.equal(all.filter(item => item.url === d.url && item.kind === d.kind && item.disclosure === d).length, 1);
  }
  assert.equal(investments.length, evidence.records.filter(r => r.kind === "investment").length +
    additionalDisclosures.filter(r => r.kind === "investment").length + chinaInvestments.length);
  assert.equal(fundraising.filter(item => item.title === "Machine Age Fund").length, 1);
  const deal = investments.find(item => item.title === "凌川科技")?.disclosure;
  assert.ok(deal?.kind === "investment" && deal.roundAmount && !deal.investorAmount);
  const partial = investments.find(item => item.title === "荷声科技")?.disclosure;
  assert.ok(partial?.kind === "investment" && partial.round === "A1 轮" && !partial.roundAmount);
  const graphcore = investments.find(item => item.title === "Graphcore")?.disclosure;
  assert.ok(graphcore?.kind === "investment" && graphcore.investorAmount === "USD 50,000,000");
  assert.equal(investments.filter(item => item.title === "Foxglove").length, 2);
  assert.ok(investments.every((r, i) => !i || investments[i - 1].date >= r.date));
});

test("latest fund and deal reports avoid duplicate releases, unrelated amounts and commentary", () => {
  const duplicate = row("d", "启明创投联合领投凌川科技 B 轮");
  duplicate.source.url = "https://www.qimingvc.com/en/node/7704?utm_source=feed";
  const stories = [
    row("a", "芯片企业拟向半导体投资基金出资100亿美元"),
    row("b", "早报 | 公司认购7000万元股份；某地产业基金备案"),
    row("c", "君联资本领投智算企业A轮"),
    row("e", "启明创投合伙人分享投资逻辑"),
    row("f", "红杉中国新基金完成首关"),
    row("g", "公募基金完成募集"),
    row("h", "红杉中国否认新基金完成募集"), duplicate,
  ];
  const signals = buildVentureSignals(stories, data, index);
  const activity = ventureActivity(data, stories, signals, "");
  const funds = activity.fundraising.filter(c => !c.disclosure);
  assert.deepEqual(funds.map(c => c.label), ["计划", "备案", "首关报道"]);
  assert.equal(funds[1].title, "某地产业基金备案");
  assert.deepEqual(activity.investments.filter(c => !c.disclosure).map(c => c.names), [["君联资本"]]);
  assert.equal(activity.directory.find(p => p.name === "君联资本")?.reports.length, 1);
});

const day = Date.parse("2026-12-29T03:30:00Z");
const archive = ventureActivity(data, [], new Map(), "");
const net = ventureNetwork(archive.profiles, "", day);

test("recent activity uses 30 Beijing dates and excludes future and partial dates", () => {
  const range = ventureWindow(day);
  assert.deepEqual([range.start, range.end], ["2026-11-30", "2026-12-29"]);
  for (const date of ["2026-11-30", "2026-12-29"]) assert.ok(range.includes(date));
  for (const date of ["", "2026", "2026-12", "2026-11-31", "2026-11-29", "2026-12-30"]) {
    assert.equal(range.includes(date), false);
  }
  assert.equal(ventureWindow(Date.parse("2026-12-29T16:00:00Z")).start, "2026-12-01");
  const sample = archive.profiles.find(p => p.name === "君联资本")!;
  const base = { institutionId: "legend-capital", date: "2026-12-15", publisher: "公告", url: "https://example.org/" };
  const { active } = ventureNetwork([{ ...sample, disclosures: [
    { ...base, kind: "fund", title: "拟出资", stage: "拟终关" },
    { ...base, kind: "fund", title: "首关基金", stage: "首关" },
    { ...base, kind: "fund", title: "过期", date: "2026-11-29", stage: "募集完成" },
  ] }], "", day);
  assert.equal(active[0].funds, 1);
  assert.equal(active[0].events[0].title, "首关基金");
});

test("domestic coverage links to evidence without treating policy, rankings or GP mandates as deals", () => {
  const names = new Set(archive.profiles.map(firm => firm.name));
  for (const group of chinaLists) for (const name of group.names) assert.ok(names.has(name), name);
  for (const guide of guidanceFunds) {
    assert.match(guide.url, /^https:\/\//u);
    const profile = archive.profiles.find(firm => firm.name === guide.name);
    assert.equal(profile?.entry?.guide?.status, guide.status);
    for (const d of profile?.disclosures ?? []) {
      assert.ok(d.kind === "investment" && d.dealId && d.url !== guide.url);
      assert.ok(data.disclosures.some(source => source.kind === "investment" && source.dealId === d.dealId &&
        (source.institutionId === guide.name || source.coInvestors?.some(([name]) => name === guide.name))));
    }
    if (!profile?.disclosures.length) assert.ok(!net.active.some(r => r.firm.name === guide.name));
  }
  const deals = data.disclosures.filter(d => d.kind === "investment").filter(d => d.dealId);
  assert.equal(new Set(deals.map(d => d.dealId)).size, deals.length);
  for (const d of deals) {
    const card = archive.investments.find(c => c.disclosure === d);
    assert.ok(card && d.round && d.role);
    assert.equal(card.names.length, 1 + (d.coInvestors?.length ?? 0));
    assert.ok(card.names.every(name => names.has(name)));
    assert.match(d.url, /^https:\/\//u);
  }
});

test("co-investment requires explicit same-round evidence, groups repeat partners and supports alias searches", () => {
  assert.equal(net.pairs.length, new Set(net.pairs.map(p => JSON.stringify([p.left, p.right].sort()))).size);
  assert.ok(net.pairs.every(pair => pair.left !== pair.right));
  const found = ventureNetwork(archive.profiles, "SCGC 君联资本", day);
  assert.equal(found.pairs.length, 1);
  assert.deepEqual(found.pairs[0].deals.map(row => row.deal.title), ["华翊量子", "OceanBase"]);
  const seedOnly = ventureNetwork(archive.profiles, "银杏谷资本 蚂蚁集团", day);
  assert.ok(!seedOnly.pairs.some(p => p.deals.some(d => d.deal.title.includes("燃元科技"))));
  assert.equal(ventureNetwork(archive.profiles, "TypeSafe AI", day).pairs.length, 0);
  const firm = net.active.find(row => row.firm.name === "顺为资本")!;
  const rounds = firm.investments.filter(d => d.title === "星曜同谐");
  assert.deepEqual(rounds.map(d => d.role).sort(), ["参投", "追加"].sort());
  assert.ok(rounds.every(d => !d.roundAmount && !d.investorAmount));
  assert.ok(ventureActivity(data, [], new Map(), "顺为资本").investments
    .some(card => card.title === "星曜同谐" && card.label === "追加"));
});

test("duplicate sources and repeated mentions do not create extra deals or assign a partner's check", () => {
  const d = chinaInvestments.find(i => i.title === "华翊量子")!;
  assert.ok(d.kind === "investment");
  const copy = { ...d, investorAmount: "CNY 1,000,000" };
  const sample = ventureActivity({ ...data, disclosures: [copy, { ...copy, url: copy.url + "?ref=other" }] }, [], new Map(), "");
  const result = ventureNetwork(sample.profiles, "", day);
  assert.ok(result.active.every(row => row.events.length === 1));
  assert.ok(result.pairs.every(pair => pair.deals.length === 1));
  const partner = result.active.find(row => row.firm.name === "君联资本")!;
  assert.equal(partner.investments[0].investorAmount, undefined);
});
