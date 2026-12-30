import assert from "node:assert/strict";
import test from "node:test";
import type { LiveIntelligenceEvent } from "../lib/use-articles";
import { adWatch } from "../lib/venture-adwatch";
import { ventureDirectory } from "../lib/venture-directory";
import type { VentureDisclosure } from "../lib/venture-disclosures";

const now = Date.parse("2026-12-30T00:00:00+08:00");
const base = ventureDirectory();
const url = (slug: string) => "https://example.org/" + slug;
const deal = (title: string, date: string, round: string, options: Partial<Extract<VentureDisclosure, { kind: "investment" }>> = {}):
  Extract<VentureDisclosure, { kind: "investment" }> => ({
  kind: "investment", role: "领投", institutionId: "CMC资本", date, sector: "AI 广告营销",
  title, round, url: url(title + date), publisher: "示例披露", ...options,
});
const sample = deal("示例项目（Demo.AI）", "2026-12-01", "A轮", { coInvestors: [["凯泰资本", "跟投"]] });
const headline = (title: string, slug: string, publishedAt = "2026-12-30"): LiveIntelligenceEvent => ({
  title, id: slug, publishedAt, summary: "", company: "", region: "全球", sector: "科技",
  source: { name: "示例", level: "官方披露", url: url(slug) }, type: "产品发布", importance: 80,
});

test("ad watch compares adjacent Beijing periods, separates rounds and counts a joint deal once", () => {
  const data = { ...base, disclosures: [
    sample, { ...sample, round: "A+轮" }, { ...sample, date: "2026-12-29", round: "Series A" },
    deal("上期样本", "2026-11-30", "B轮"), deal("上期样本", "2026-12-23", "B轮"),
    deal("联合投资", "2026-12-28", "C轮", { sector: "芯片", coInvestors: [["凯泰资本", "跟投"], ["云时资本", "参投"]] }),
    deal("其他投资", "2026-11-01", "天使轮", { sector: "光学", institutionId: "凯泰资本" }),
    deal("未进样本", "2026-12-12", "天使轮", { sector: "光学", institutionId: "云时资本" }),
    deal("收购", "2026-12-27", "天使轮", { url: base.acquisitions[0].url }),
    deal("未来", "2026-12-31", "D轮"), deal("未核", "2026-12-20", "E轮", { automatic: true }),
  ] };
  const r = adWatch(data, [], now, 30);
  assert.deepEqual([r.current.start, r.previous.start, r.previous.end], ["2026-12-01", "2026-11-01", "2026-11-30"]);
  assert.deepEqual([r.projects, r.firms, r.ads.length, r.previousAds], [2, 2, 2, 1]);
  assert.deepEqual([r.related.length, r.previousOther, r.active], [1, 1, 2]);
  assert.deepEqual(r.related[0].names.sort(), ["CMC资本", "凯泰资本"].sort());
  assert.equal(adWatch(data, [], now, 90).ads.length, 3);
  assert.equal(adWatch(data, [], now, 365).related.length, 2);
});

test("pending or retained leads never affect deal counts and suppress same-round recaps and control links", () => {
  const lead = { date: "2026-12-22", url: url("lead"), headline: "Demo.AI 获 B 轮融资",
    project: "Demo.AI", round: "B 轮", key: "lead", pending: true, parties: [], publisher: "示例", retained: true as const };
  const r = adWatch({ ...base, disclosures: [sample], automatic: [lead,
    { ...lead, round: "Series A", url: url("repost") }, { ...lead, url: url("copy") },
    { ...lead, round: "C轮", url: sample.url + "?utm_source=reprint" },
    { ...lead, round: "D轮", url: base.acquisitions[0].url },
    { ...lead, project: "无关", headline: "芯片企业获B轮融资", url: url("chips") },
  ] }, [], now, 30);
  assert.deepEqual(r.leads.map(x => x.url), [lead.url]);
  assert.deepEqual([r.ads.length, r.related.length], [1, 0]);
});

test("ad product headlines require a concrete action, a safe original and direct name evidence", () => {
  const data = { ...base, disclosures: [sample], sourceArchive: [
    { kind: "official" as const, date: "2026-12-08", title: "Demo.AI 广告工具上线", publisher: "示例", url: url("news") + "?utm_source=archive" },
    { kind: "media" as const, date: "2026-12-29", title: "同行发布 AI 营销工具", publisher: "示例", url: url("peer") },
  ] };
  const r = adWatch(data, [
    headline("Demo.AI 广告工具上线", "news", "2026-11-30T16:00:00Z"),
    headline("SuperDemo.AI 发布广告助手", "other"),
    headline("Demo.AI 完成新一轮融资并发布广告助手", "financing"),
    headline("Demo.AI 发布量子产品", "unrelated"), headline("广告效果周报", "no-action"),
    { ...headline("Demo.AI 发布广告产品", "low"), qualityStatus: "低可信" },
    { ...headline("示例项目推出广告计划", "acq"), source: { ...headline("", "").source, url: base.acquisitions[0].url } },
    { ...headline("示例项目推出广告工具", "bad"), source: { ...headline("", "").source, url: "javascript:alert(1)" } },
    headline("Demo.AI 上线广告助手", "future", "2026-12-30T16:00:00Z"),
  ], now, 30);
  assert.deepEqual(r.updates.map(x => [x.url, x.project]), [
    [url("other"), undefined], [url("peer"), undefined], [url("news"), sample.title],
  ]);
  assert.equal(r.updates[2].date, "2026-12-01");
});
