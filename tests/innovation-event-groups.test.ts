import assert from "node:assert/strict";
import test from "node:test";

import { groupInnovationEvents } from "../lib/innovation-event-groups";
import type { LiveIntelligenceEvent } from "../lib/use-articles";

function event(title: string, url: string, changes: Partial<LiveIntelligenceEvent> = {}): LiveIntelligenceEvent {
  return {
    id: url, title, summary: "", type: "公司动态", sector: "半导体", company: "科技产业",
    publishedAt: "2026-12-04", region: "中国", importance: 76,
    source: { name: "公司官网", url, level: "官方披露" }, ...changes,
  };
}

test("broker landing pages leave innovation without erasing issuer disclosures or changing the input", () => {
  const entries = [
    event("中信证券 CITIC Securities", "https://www.cs.ecitic.com/newsite"),
    event("华泰证券官方网站 | Huatai Securities", "https://www.htsc.com.cn/"),
    event("华泰证券官方网站 | Huatai Securities - HTSC", "https://www.htsc.com/site-services/"),
    event("广发证券公司概况", "https://www.gf.com.cn/about", { sourceId: "innovation-listing-primary-broker-06" }),
  ];
  const news = [
    event("中信证券发布辅导验收报告", "https://www.cs.ecitic.com/newsite", { summary: "中信证券业务范围涵盖证券、基金" }),
    event("华泰证券为某公司完成融资", "https://www.htsc.com/site-services?id=1"),
    event("华泰证券官方网站 | Huatai Securities", "https://www.htsc.com.cn/disclosures/12.pdf"),
  ];
  const all = Object.freeze([...entries, ...news]);
  assert.deepEqual(groupInnovationEvents(all), news);
  assert.equal(all.length, 7);
});

test("staff merchandise filtering preserves capital and technology news", () => {
  const shop = event("TSMC's employee-only shop lists five chip fab and HQ Lego sets until Christmas Eve", "https://example.com/shop");
  const deal = event("员工商城周边商品平台完成融资", "https://example.com/funding");
  const tech = event("芯片封装有了积木式新工艺", "https://example.com/chip");
  assert.deepEqual(groupInnovationEvents([shop, deal, tech]), [deal, tech]);
});

const acquisition = "AMD Completes Acquisition of World Labs";
const partnership = "AMD and HPE Accelerate AI Deployment and Enterprise Modernization for Customers";
function amd(title: string, source: "ir" | "newsroom"): LiveIntelligenceEvent {
  const url = "https://" + source + ".amd.com/news/" + (title === acquisition ? "world-labs" : "hpe");
  return event(title, url, {
    company: "AMD", companySlug: "amd", type: title === acquisition ? "并购" : "商业进展",
    publishedAt: title === acquisition ? "2026-11-16" : "2026-12-02",
    source: { name: source, url, level: source === "ir" ? "官方披露" : "媒体报道" },
  });
}

test("two AMD announcements keep four source URLs without changing representative trust or chronology", () => {
  const input = [amd(partnership, "ir"), amd(partnership, "newsroom"), amd(acquisition, "newsroom"), amd(acquisition, "ir")];
  const grouped = groupInnovationEvents(input);
  assert.deepEqual(grouped.map(row => row.id), [input[0].id, input[2].id]);
  assert.equal(grouped[1].source.level, "媒体报道");
  assert.deepEqual(grouped.flatMap(row => [row.source.url, ...(row.relatedSources ?? []).map(x => x.url)]),
    input.map(row => row.source.url));
  assert.ok(input.every(row => row.relatedSources === undefined));
});

test("existing links survive grouping, URL aliases and non-durable URLs do not become extra evidence", () => {
  const first = amd(acquisition, "ir");
  const second = amd(acquisition, "newsroom");
  const link = { ...second.source, platform: "", title: second.title, publishedAt: second.publishedAt };
  first.relatedSources = [{ ...link, url: "https://example.org/news" }];
  second.relatedSources = [
    { ...link, url: first.source.url + "?utm_source=repost" },
    { ...link, url: "https://mp.weixin.qq.com/s?timestamp=123" },
    { ...link, url: "javascript:alert(1)" },
  ];
  const [merged] = groupInnovationEvents([first, second]);
  assert.deepEqual(merged.relatedSources?.map(x => x.url), ["https://example.org/news", second.source.url]);
  assert.equal(merged.duplicateCount, 3);
  assert.equal(first.relatedSources.length, 1);
});

test("a cluster cannot merge different milestones, dates, issuers or event types", () => {
  const initial = { ...amd(acquisition, "ir"), eventClusterId: "same-project" };
  const other = { ...amd(acquisition, "newsroom"), eventClusterId: "same-project" };
  for (const change of [
    { title: "AMD Proposes Acquisition of World Labs" }, { publishedAt: "2026-11-17" },
    { companySlug: "another" }, { type: "融资" as const }, { eventClusterId: "other" },
  ]) {
    assert.equal(groupInnovationEvents([initial, { ...other, ...change }]).length, 2);
  }
  const ambiguous = { company: "科技产业", companySlug: "", eventClusterId: "" };
  assert.equal(groupInnovationEvents([{ ...initial, ...ambiguous }, { ...other, ...ambiguous }]).length, 2);
});
