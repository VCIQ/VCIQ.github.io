import test from "node:test";
import assert from "node:assert/strict";
import { commercialRows, commercialSelection, models } from "../lib/venture-commercial";
import { dossiers } from "../lib/venture-intel";

test("commercial cards keep the pricing evidence of each underlying dossier", () => {
  assert.deepEqual(commercialRows.map(r => r.name), dossiers.map(d => d.name));
  for (const d of dossiers) {
    const row = commercialRows.find(r => r.name === d.name)!;
    const [price, ...refs] = d.facts.pricing;
    assert.equal(row.pricing, price);
    assert.ok(row.check && row.unit && row.scale && models.includes(row.model));
    const urls = new Set(row.sources.map(s => s.url));
    assert.equal(row.sources.length, urls.size);
    assert.ok(refs.every(i => urls.has(d.sources[i - 1].url)));
    assert.ok(row.sources.every(s => s.label && new URL(s.url).protocol === "https:"));
  }
});

test("filters distinguish paying brands, usage, revenue and profit at their disclosed scope", () => {
  assert.equal(commercialSelection("国内", "", "全部证据").length, 5);
  assert.deepEqual(commercialSelection("", "", "有付费规模").map(r => r.name), ["Triple Whale"]);
  assert.deepEqual(commercialSelection("", "", "有利润或毛利率").map(r => r.name), ["深演智能", "易点天下"]);
  assert.deepEqual(commercialSelection("海外", "投放规模分档", "有收入数据").map(r => r.name), ["Skai"]);
  assert.equal(commercialSelection("国内", "项目与托管", "有付费规模").length, 0);
  const missing = commercialSelection("", "", "缺收入数据");
  assert.ok(missing.some(r => r.name === "飞书深诺" && r.scale.includes("预算")));
  assert.equal(missing.length + commercialSelection("", "", "有收入数据").length, commercialRows.length);
});

test("segment margins cannot be conflated with group profit or individual product sales", () => {
  const deep = commercialRows.find(r => r.name === "深演智能")!;
  assert.match(deep.revenue!, /92.9%.*7.1%/);
  assert.match(deep.profit!, /24.5%.*819.5 万元/);
  const eclick = commercialRows.find(r => r.name === "易点天下")!;
  assert.match(eclick.profit!, /整合营销服务毛利率 9.73%.*广告平台业务毛利率 19.38%.*AdsGo.ai/);
  assert.ok(eclick.sources.some(s => s.url.includes("cninfo.com.cn")));
  assert.ok(deep.sources.some(s => s.url.includes("hkexnews.hk")));
});
