import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import {
  businessArchiveLabel,
  businessArchivePresentation,
  projectBusinessArchive,
  projectBusinessArchiveWithRetention,
} from "../lib/business-archive-projection";
import { REVIEWED_BUSINESS_ARCHIVE } from "../lib/business-reviewed-index";
import type { LiveIntelligenceEvent } from "../lib/use-articles";
const now = Date.parse("2026-12-14T02:46:44Z");
const fixture: LiveIntelligenceEvent = {
  id: "professional-media-computerworld-6a1f5c3a804c7a85", sourceId: "professional-media-computerworld",
  title: "AI agents are breaking the software pricing model; Microsoft is adjusting its meter", summary: "Microsoft is tying Copilot Credit consumption to task complexity.",
  type: "公司动态", region: "全球", sector: "商业航天", company: "Microsoft", publishedAt: "2026-12-10", importance: 76,
  source: { name: "Computerworld", level: "媒体报道", url: "https://www.computerworld.com/article/4259212/ai-agents-are-breaking-the-software-pricing-model-microsoft-is-adjusting-its-meter-2.html" },
};
test("pilot returns the same existing object and never alters score, primary sector, date or source", () => {
  const out = projectBusinessArchive([fixture], ["商业模式创新"], now);
  assert.equal(out.length, 1); assert.equal(out[0], fixture);
  assert.equal(fixture.importance, 76); assert.equal(fixture.sector, "商业航天"); assert.equal("reviewedRss" in out[0], false);
});
test("unverified or changed identity, missing evidence, low credibility, duplicate rows and disabled interest stay held", () => {
  const changed = [{...fixture,id:"other"},{...fixture,sourceId:"other"},{...fixture,source:{...fixture.source,url:"https://example.org/"}},
    {...fixture,title:"AI software pricing change"},{...fixture,summary:"generic AI technology"},{...fixture,qualityStatus:"低可信" as const},
    {...fixture,publishedAt:"2026-12-11"},{...fixture,source:{...fixture.source,level:"官方披露" as const}},
    {...fixture,reviewedRss:{innovation:true}}];
  for(const item of changed)assert.deepEqual(projectBusinessArchive([item],["商业模式创新"],now),[]);
  assert.deepEqual(projectBusinessArchive([fixture,fixture],["商业模式创新"],now),[]);
  assert.deepEqual(projectBusinessArchive([fixture],["新消费"],now),[]);
});
test("unknown clock and future hold; historical articles remain",()=>{
 for(const time of [NaN,Date.parse("2026-12-10T02:00:00Z")])
   assert.deepEqual(projectBusinessArchive([fixture],["商业模式创新"],time),[]);
});

test("reviewed #884 rows survive capacity eviction without overriding live identity", () => {
  const inside = Date.parse("2026-12-20T02:30:00Z");
  const retained = projectBusinessArchiveWithRetention([], ["商业模式创新"], inside);
  assert.deepEqual(
    retained.map(item => item.id),
    [
      "professional-media-cmswire-97c67b33b1f6eb12",
      "tmtpost-a64ce7ce62731bbd",
    ],
  );
  assert.deepEqual(retained, REVIEWED_BUSINESS_ARCHIVE.map(record => record.article));
  assert.equal(retained[1].importance, 76);
  assert.equal(retained[1].publishedAt, "2026-12-14");
  assert.equal(retained[1].source.url, "https://www.tmtpost.com/8239379.html");

  const current = retained[0];
  assert.equal(
    projectBusinessArchiveWithRetention([current], ["商业模式创新"], inside)[0],
    current,
  );

  const changedLive = { ...retained[1], title: "changed live identity" };
  const withCollision = projectBusinessArchiveWithRetention(
    [changedLive],
    ["商业模式创新"],
    inside,
  );
  assert.equal(withCollision.some(item => item.id === retained[1].id), false);

  const rejectedRows = [
    { ...retained[1], qualityStatus: "低可信" as const },
    {
      ...retained[1],
      id: "replacement",
      source: { ...retained[1].source, url: retained[1].source.url + "?utm_source=feed" },
    },
  ];
  for (const rejected of rejectedRows) {
    const visible = projectBusinessArchiveWithRetention([], ["商业模式创新"], inside, [rejected]);
    assert.deepEqual(visible, [retained[0]]);
  }

  assert.deepEqual(
    projectBusinessArchiveWithRetention(
      [],
      ["商业模式创新"],
      Date.parse("2026-12-21T06:04:20.001Z"),
    ).filter(item => item.id === retained[1].id),
    [retained[1]],
  );
  assert.deepEqual(projectBusinessArchiveWithRetention([], [], inside), []);
});
const nvidia: LiveIntelligenceEvent = {
  id: "professional-media-wired-4466085ff41904d3", sourceId: "professional-media-wired",
  title: "The Nvidia Scandal Is Reshaping the Chipmaker’s Business Model",
  summary: "Nvidia would stop selling advanced AI systems outright to certain customers.",
  type: "公司动态", region: "全球", sector: "半导体", company: "NVIDIA", publishedAt: "2026-12-10", importance: 76,
  source: { name: "WIRED", level: "媒体报道", url: "https://www.wired.com/story/the-nvidia-scandal-is-reshaping-the-chipmakers-business-model" },
};
test("second reviewed article retains identity, sector and score, with its own planned-model label", () => {
  const out = projectBusinessArchive([fixture, nvidia], ["商业模式创新"], now);
  assert.equal(out.length, 2);
  assert.equal(out[0], fixture); assert.equal(out[1], nvidia);
  assert.equal(nvidia.sector, "半导体"); assert.equal(nvidia.importance, 76);
  assert.equal(businessArchiveLabel(nvidia.id), "资产运营模式分析（计划）");
  assert.equal(businessArchiveLabel(fixture.id), "计费模式分析（计划）");
  assert.equal(businessArchiveLabel("unreviewed"), undefined);
});
test("second article cannot admit broader claims, missing evidence or duplicate identities", () => {
  const invalid = [{...nvidia, summary:"Nvidia would stop selling advanced AI systems outright to all customers."},
    {...nvidia, summary:"A plan to retain ownership to certain customers."},
    {...nvidia, source:{...nvidia.source,url:"https://example.org/nvidia"}},
    {...nvidia, qualityStatus:"低可信" as const}, {...nvidia, reviewedRss:{innovation:true}},
    {...nvidia, publishedAt:"2026-12-11"}];
  for (const item of invalid) assert.deepEqual(projectBusinessArchive([fixture,item],["商业模式创新"],now),[fixture]);
  assert.deepEqual(projectBusinessArchive([fixture,nvidia,nvidia],["商业模式创新"],now),[fixture]);
  assert.deepEqual(projectBusinessArchive([fixture,nvidia],["商业模式创新"],Date.parse("2026-12-17T00:00:00Z")),[fixture,nvidia]);
});

test("actual prior pinned public archive snapshot preserves two originally reviewed candidates",()=>{
 const raw=JSON.parse(readFileSync(new URL("../public/data/articles.json",import.meta.url),"utf8"));
 if(raw.generatedAt!=="2026-12-14T01:50:16+00:00")return;
 assert.equal(raw.articles.length,862);assert.equal(raw.qualityGate.passed,true);
 const output=projectBusinessArchive(raw.articles,["商业模式创新"],now).filter(item => item.id===fixture.id||item.id===nvidia.id);
 assert.equal(output.length,2);assert.deepEqual(output.map(item=>item.id),[fixture.id,nvidia.id]);
 assert.equal(raw.articles.filter((x:LiveIntelligenceEvent)=>x.id===fixture.id).length,1);
 assert.equal(raw.articles.filter((x:LiveIntelligenceEvent)=>x.id===nvidia.id).length,1);
});

const wps: LiveIntelligenceEvent = {
  "id": "leiphone-7aee1044440c7dc8",
  "sourceId": "leiphone",
  "title": "AI办公进企业，WPS Comate的To B生意怎么做？",
  "summary": "面向组织级场景的AI办公智能体WPS Comate。采购方式、付费逻辑和服务模式也在发生变化。",
  "type": "公司动态",
  "region": "中国",
  "sector": "半导体",
  "company": "科技产业",
  "publishedAt": "2026-12-12",
  "importance": 76,
  "source": {
    "name": "雷峰网",
    "level": "媒体报道",
    "url": "https://www.leiphone.com/category/industrynews/J5rGIiYgmY53kRig.html"
  }
};
test("reviewed WPS operating-model report keeps original metadata and conservative publication boundary",()=>{
  const later = Date.parse("2026-12-15T02:04:30Z");
  const out = projectBusinessArchive([fixture,nvidia,wps],["商业模式创新"],later);
  assert.deepEqual(out,[fixture,nvidia,wps]);
  assert.equal(out[2],wps);
  assert.equal(wps.sector,"半导体");assert.equal(wps.importance,76);
  assert.equal(businessArchiveLabel(wps.id),"企业AI采购与运营研究");
  assert.deepEqual(projectBusinessArchive([wps],["商业模式创新"],Date.parse("2026-12-13T11:59:59Z")),[]);
  assert.deepEqual(projectBusinessArchive([wps],["商业模式创新"],Date.parse("2026-12-18T10:00:00.001Z")),[wps]);
  assert.deepEqual(projectBusinessArchive([wps],["新消费"],later),[]);
});
test("WPS case fails closed on changes to either evidence fragment, identity, credibility or RSS origin",()=>{
  const later=Date.parse("2026-12-15T02:04:30Z");
  for(const item of [{...wps,summary:"采购方式、付费逻辑和服务模式也在发生变化"},{...wps,summary:"面向组织级场景的AI办公智能体WPS Comate"},
    {...wps,title:"其他标题"},{...wps,sourceId:"other"},{...wps,source:{...wps.source,url:"https://example.org"}},{...wps,publishedAt:"2026-12-13"},
    {...wps,qualityStatus:"低可信" as const},{...wps,reviewedRss:{innovation:true}}])
    assert.deepEqual(projectBusinessArchive([item],["商业模式创新"],later),[]);
  assert.deepEqual(projectBusinessArchive([wps,wps],["商业模式创新"],later),[]);
});

const hospital: LiveIntelligenceEvent = {
  id: "tmtpost-1283d2a061daeef6", sourceId: "tmtpost",
  title: "从卖系统到按需付费，AI大厂能跑通医院生意吗？",
  summary: "医疗场景用户可直接调用云知声模型，按需付费。",
  type: "公司动态", region: "中国", sector: "AI / AGI", company: "科技产业",
  publishedAt: "2026-12-12", importance: 76,
  source: { name: "钛媒体", level: "媒体报道", url: "https://www.tmtpost.com/8237743.html" },
};
test("hospital AI business-model candidate keeps original admitted row and rejects wrong source, time, evidence, credibility or duplicate",()=>{
  const later=Date.parse("2026-12-15T02:04:30Z");
  assert.equal(projectBusinessArchive([hospital],["商业模式创新"],later)[0],hospital);
  assert.equal(businessArchiveLabel(hospital.id),"医疗AI商业化研究");
  for(const item of [{...hospital,summary:"医疗AI技术介绍"},{...hospital,sourceId:"other"},
    {...hospital,title:"其他标题"},{...hospital,source:{...hospital.source,name:"其他来源"}},
    {...hospital,source:{...hospital.source,url:"https://example.org"}},{...hospital,publishedAt:"2026-12-13"},
    {...hospital,qualityStatus:"低可信" as const},{...hospital,reviewedRss:{innovation:true}}])
    assert.deepEqual(projectBusinessArchive([item],["商业模式创新"],later),[]);
  assert.deepEqual(projectBusinessArchive([hospital,hospital],["商业模式创新"],later),[]);
  assert.deepEqual(projectBusinessArchive([hospital],["商业模式创新"],Date.parse("2026-12-13T11:59:59Z")),[]);
  assert.deepEqual(projectBusinessArchive([hospital],["商业模式创新"],Date.parse("2026-12-18T10:00:00.001Z")),[hospital]);
  assert.deepEqual(projectBusinessArchive([hospital],["新消费"],later),[]);
});
test("new business-only research descriptions are independently written with bylines; canonical rows stay intact",()=>{
  const later=Date.parse("2026-12-15T02:04:30Z");
  const admitted=projectBusinessArchive([fixture,nvidia,wps,hospital],["商业模式创新"],later);
  const ids=new Set(admitted.map(item=>item.id));
  for(const [item,author] of [[wps,"张嘉敏"],[hospital,"第四波 · 白岩"]] as const) {
    const before={...item};
    const display=businessArchivePresentation(item,ids);
    assert.equal(display.author,author);
    assert.notEqual(display.item,item);
    assert.notEqual(display.item.summary,item.summary);
    assert.match(display.item.summary,/研究切入点/);
    assert.deepEqual({...display.item,summary:item.summary},item);
    assert.deepEqual(item,before);
    assert.equal(businessArchivePresentation(item,new Set()).item,item);
  }
  assert.equal(businessArchivePresentation(fixture,ids).item,fixture);
  assert.equal(businessArchivePresentation(nvidia,ids).item,nvidia);
});
test("pinned archive snapshots retain the exact business identities available at collection",()=>{
 const raw=JSON.parse(readFileSync(new URL("../public/data/articles.json",import.meta.url),"utf8"));
 const prior = raw.generatedAt === "2026-12-15T02:04:30+00:00";
 if(!prior && raw.generatedAt !== "2026-12-15T04:19:27+00:00")return;
 assert.equal(raw.articles.length,prior ? 1050 : 1073);assert.equal(raw.qualityGate.passed,true);
 // The office-software story was published at 02:27 UTC, after the first snapshot.
 const available = procurementCases.filter(c => !prior || c.id !== "tmtpost-8f1c4bb152b01d50");
 const out=projectBusinessArchive(raw.articles,["商业模式创新"],Date.parse(raw.generatedAt));
 assert.deepEqual(out.map(item=>item.id),[fixture.id,nvidia.id,wps.id,hospital.id,...cmsCases.map(c => c.id),...available.map(c => c.id)]);
 for(const item of out) {
  assert.equal(raw.articles.filter((x:LiveIntelligenceEvent)=>x.id===item.id).length,1);
  assert.equal(raw.articles.find((x:LiveIntelligenceEvent)=>x.id===item.id),item);
 }
});

const cmsCases = [
  {
    id: "professional-media-cmswire-6780dcf34fb42412", title: "Can CX Leaders Stop Departmental Bots From Breaking Customer Journeys?",
    url: "https://www.cmswire.com/customer-experience/can-cx-leaders-stop-departmental-bots-from-breaking-customer-journeys",
    date: "2026-12-14", time: "2026-12-14T15:46:52Z", author: "Scott Clark",
    summary: "Marketing, service and retention agents … frustrate customers together",
  },
  {
    id: "professional-media-cmswire-20dba5bc7c8d4da6", title: "How ChatGPT Turned Marketing Teams From Producers Into Reviewers",
    url: "https://www.cmswire.com/digital-marketing/how-chatgpt-turned-marketing-teams-from-producers-into-reviewers",
    date: "2026-12-14", time: "2026-12-14T16:43:18Z", author: "Pierre DeBois",
    summary: "Marketing budgets are flat … processes aren",
  },
  {
    id: "professional-media-cmswire-54c9c6968502a59b", title: "Why Your Contact Center Taxonomy Is Lying to You",
    url: "https://www.cmswire.com/customer-experience/why-your-contact-center-taxonomy-is-lying-to-you",
    date: "2026-12-14", time: "2026-12-14T23:31:49Z", author: "Behnam Behzadyfar",
    summary: "Agents under handle-time pressure … field audit",
  },
  {
    id: "professional-media-cmswire-7741220bd9dfae5a", title: "Why Does Customer Context Disappear in the Last Mile of CX?",
    url: "https://www.cmswire.com/customer-experience/why-does-customer-context-disappear-in-the-last-mile-of-cx",
    date: "2026-12-10", time: "2026-12-10T21:27:55Z", author: "Marcy Riordan",
    summary: "Your chatbot collected … Your agent asked",
  },
];

test("CMSWire management articles use the publisher's precise publication time and direct credit", () => {
  for (const entry of cmsCases) {
    const row: LiveIntelligenceEvent = {
      ...fixture, id: entry.id, sourceId: "professional-media-cmswire",
      source: {name: "CMSWire", level: "媒体报道", url: entry.url},
      title: entry.title, summary: entry.summary, publishedAt: entry.date,
    };
    const start = Date.parse(entry.time);
    const end = start + 7 * 86400000;
    const project = (time: number, rows = [row]) => projectBusinessArchive(rows, ["商业模式创新"], time);
    assert.deepEqual(project(start - 1), []);
    assert.equal(project(start)[0], row);
    assert.equal(project(end)[0], row);
    assert.deepEqual(project(end + 1), [row]);
    assert.deepEqual(project(start, [row, row]), []);
    assert.deepEqual(projectBusinessArchive([row], [], start), []);
    for (const changed of [
      {...row, id: "professional-media-cmswire-b1761aea0df35c5c"},
      {...row, title: "Different article"}, {...row, summary: "Generic AI news"},
      {...row, sourceId: "other"}, {...row, publishedAt: "2026-12-13"},
      {...row, source: {...row.source, url: "https://example.org/"}},
      {...row, qualityStatus: "低可信" as const}, {...row, reviewedRss: {innovation:true}},
    ]) assert.deepEqual(project(start, [changed]), []);
    const shown = businessArchivePresentation(row, new Set([row.id]));
    assert.equal(shown.author, entry.author);
    assert.equal(shown.item.source.url, entry.url);
    assert.equal(shown.item.title, row.title);
    assert.match(shown.item.summary, /^研究切入点：/);
    assert.ok(!shown.item.summary.includes(entry.summary));
    assert.equal(businessArchivePresentation(row, new Set()).item, row);
    assert.equal(row.summary, entry.summary);
  }
});

const procurementCases = [
  {
    sourceId: "tmtpost", name: "钛媒体",
    id: "tmtpost-11d861f611eb4e5f", title: "造车12年，贾跃亭错过了中国汽车工业的黄金十年",
    url: "https://www.tmtpost.com/8239646.html", epoch: 1797238733, author: "汽车财报",
    summary: "中国汽车供应链 … 量产方案打包出口", incomplete: "中国汽车供应链",
    label: "汽车供应链与采购成本", caveat: /降本测算是当时的预期/,
  },
  {
    sourceId: "tmtpost", name: "钛媒体",
    id: "tmtpost-5b03f36bcf4ac626", title: "2026年，打工人给AI烧了多少钱？",
    url: "https://www.tmtpost.com/8238085.html", epoch: 1797069309,
    author: "定焦One · 金玙璠、王汉星、雷晶、王璐、陈丹",
    summary: "AI付费正在从个人消费变成生产成本。", incomplete: "AI付费",
    label: "AI 工具采购与成本", caveat: /五位受访者的账单不能代表行业平均水平/,
  },
  {
    sourceId: "professional-media-technode", name: "TechNode",
    id: "professional-media-technode-2fbf7c462b207f8d", title: "OpenAI establishes first China subsidiary in Shanghai for supply chain and hardware business",
    url: "https://technode.com/2026/12/11/openai-establishes-first-china-subsidiary-in-shanghai-for-supply-chain-and-hardware-business",
    epoch: 1796979524, author: "TechNode Feed",
    summary: "supply chain management … was incorporated on October 12", incomplete: "supply chain management",
    label: "供应链本地分工", caveat: /10 月登记，12 月媒体披露/,
  },
  {
    sourceId: "professional-media-tom-s-hardware", name: "Tom's Hardware",
    id: "professional-media-tom-s-hardware-e22ab36691e1f55c", title: "Wikipedia owner says hardware costs have tripled in one year, pushing $13 million",
    url: "https://www.tomshardware.com/pc-components/wikipedia-owner-says-hardware-costs-have-tripled-in-one-year-pushing-usd13-million-ai-bots-and-scrapers-are-putting-a-big-strain-on-its-servers",
    epoch: 1797259651, author: "Mark Tyson",
    summary: "Wikimedia … estimates it will need to spend $13M on hardware this fiscal year", incomplete: "Wikimedia",
    label: "硬件采购与断供风险", caveat: /基金会预计本财年硬件支出/,
  },
  {
    sourceId: "tmtpost", name: "钛媒体",
    id: "tmtpost-8f1c4bb152b01d50", title: "AI办公的全面竞争已经开启",
    url: "https://www.tmtpost.com/8240290.html",
    epoch: 1797301627, author: "巨潮WAVE · 谢泽锋",
    summary: "企业转向B端付费 … 争夺真实工作流", incomplete: "企业转向B端付费",
    label: "办公软件收入与续费", caveat: /年化估算不能代表全年实收/,
  },
];

test("procurement selections require the original article and remain after seven days", () => {
  for (const entry of procurementCases) {
    const start = entry.epoch * 1000;
    const end = start + 7 * 86400000;
    const row: LiveIntelligenceEvent = {
      ...fixture, id: entry.id, sourceId: entry.sourceId, title: entry.title, summary: entry.summary,
      source: { name: entry.name, level: "媒体报道", url: entry.url },
      publishedAt: new Date(start).toISOString().slice(0, 10),
    };
    const project = (time: number, rows = [row]) => projectBusinessArchive(rows, ["商业模式创新"], time);
    assert.deepEqual(project(start - 1), []);
    assert.equal(project(start)[0], row);
    assert.equal(project(end)[0], row);
    assert.deepEqual(project(end + 1), [row]);
    assert.deepEqual(project(start, [row, row]), []);
    assert.deepEqual(projectBusinessArchive([row], [], start), []);
    for (const changed of [
      {...row, title: "Different article"}, {...row, summary: entry.incomplete},
      {...row, sourceId: "other"}, {...row, publishedAt: new Date(start - 86400000).toISOString().slice(0, 10)},
      {...row, source: {...row.source, url: "https://example.org/"}},
      {...row, qualityStatus: "低可信" as const}, {...row, reviewedRss: {innovation:true}},
    ]) assert.deepEqual(project(start, [changed]), []);
    const displayed = businessArchivePresentation(row, new Set([row.id]));
    assert.equal(businessArchiveLabel(row.id), entry.label);
    assert.equal(displayed.author, entry.author);
    assert.match(displayed.item.summary, entry.caveat);
    assert.ok(!displayed.item.summary.includes(entry.summary));
    assert.deepEqual({...displayed.item, summary: row.summary}, row);
    assert.equal(businessArchivePresentation(row, new Set()).item, row);
    assert.equal(row.summary, entry.summary);
  }
});

test("reviewed operating cases enforce attribution, evidence and precise or date-only publication boundaries", () => {
  const cases = [
    {
      id: "professional-media-cmswire-97c67b33b1f6eb12", sourceId: "professional-media-cmswire", name: "CMSWire",
      url: "https://www.cmswire.com/customer-experience/2027-customer-experience-predictions-your-next-caller-may-be-an-ai-agent",
      title: "2027 Customer Experience Predictions: Your Next Caller May Be an AI Agent",
      parts: ["Personal AI agents will dispute charges", "book returns and test your verification"],
      author: "Adrian Swinscoe", label: "客户授权与客服分工", caveat: /行业预测/,
      day: "2026-12-14", start: "2026-12-15T12:00:00Z", end: "2026-12-20T10:00:00Z",
    },
    {
      id: "tmtpost-a64ce7ce62731bbd", sourceId: "tmtpost", name: "钛媒体",
      url: "https://www.tmtpost.com/8239379.html",
      title: "智驾收费困局：AI犯错，谁来买单？",
      parts: ["智驾收费", "给AI犯错定价"],
      author: "智械岛 · 曾弋", label: "智驾订阅与服务成本", caveat: /售后支出/,
      day: "2026-12-14", start: "2026-12-14T06:04:20Z", end: "2026-12-21T06:04:20Z",
    },
    {
      id: "leiphone-a50774b8c9b695eb", sourceId: "leiphone", name: "雷峰网",
      url: "https://www.leiphone.com/category/transportation/aRNv1d2S97IV0C9N.html",
      title: "智驾重卡盈利模式尚未跑通，为何新一轮入局潮又开始？",
      parts: ["干线运营", "乘用车智驾企业"],
      author: "田哲", label: "重卡智驾的运营成本", caveat: /停运损失/,
      day: "2026-12-15", start: "2026-12-15T10:45:00Z", end: "2026-12-22T10:45:00Z",
    },
    {
      id: "tmtpost-2276b7f0f760a00d", sourceId: "tmtpost", name: "钛媒体",
      url: "https://www.tmtpost.com/8240014.html",
      title: "影视行业的AI新战事：谁在重仓，谁在借力，谁在观望？",
      parts: ["影视公司", "AI路线分化"],
      author: "深响 · 吕玥", label: "影视制作的团队分工", caveat: /返工/,
      day: "2026-12-15", start: "2026-12-15T01:33:03Z", end: "2026-12-22T01:33:03Z",
    },
    {
      id: "professional-media-mit-technology-review-295fb28d665ddc08", sourceId: "professional-media-mit-technology-review", name: "MIT Technology Review",
      url: "https://www.technologyreview.com/2026/12/14/1152751/doctors-are-getting-paid-500-an-hour-to-create-ai-clones-of-themselves",
      title: "Doctors are getting paid $500 an hour to create AI clones of themselves",
      parts: ["digital replicas", "market research"],
      author: "James O'Donnell", label: "AI 市场调研的样本偏差", caveat: /真人复核/,
      day: "2026-12-14", start: "2026-12-15T12:00:00Z", end: "2026-12-20T10:00:00Z",
    },
  ];
  for (const entry of cases) {
    const row: LiveIntelligenceEvent = {
      ...fixture, id: entry.id, sourceId: entry.sourceId, title: entry.title,
      source: { name: entry.name, level: "媒体报道", url: entry.url },
      publishedAt: entry.day, summary: entry.parts.join(" … "),
    };
    const project = (time: number, rows = [row]) => projectBusinessArchive(rows, ["商业模式创新"], time);
    const start = Date.parse(entry.start), end = Date.parse(entry.end);
    assert.deepEqual(project(start - 1), []);
    assert.equal(project(start)[0], row);
    assert.equal(project(end)[0], row);
    assert.deepEqual(project(end + 1), [row]);
    assert.deepEqual(project(start, [row, row]), []);
    assert.deepEqual(projectBusinessArchive([row], [], start), []);
    for (const summary of entry.parts) assert.deepEqual(project(start, [{...row, summary}]), []);
    for (const changed of [
      {...row, source: {...row.source, url: "https://example.org/"}},
      {...row, sourceId: "unreviewed"}, {...row, title: "Other"}, {...row, publishedAt: "2026-12-13"},
      {...row, qualityStatus: "低可信" as const}, {...row, reviewedRss: {innovation:true}},
    ]) assert.deepEqual(project(start, [changed]), []);
    const displayed = businessArchivePresentation(row, new Set([row.id]));
    assert.equal(businessArchiveLabel(row.id), entry.label);
    assert.equal(displayed.author, entry.author);
    assert.match(displayed.item.summary, entry.caveat);
    assert.match(displayed.item.summary, /^研究切入点/);
    assert.deepEqual({...displayed.item, summary: row.summary}, row);
    assert.equal(businessArchivePresentation(row, new Set()).item, row);
    assert.equal(row.summary, entry.parts.join(" … "));
  }
});

test("CMSWire operations interview keeps its reviewed identity and adds only an independent research question", () => {
  const row = {
    ...fixture,
    id: "professional-media-cmswire-4dceef7e17d4b9b4",
    sourceId: "professional-media-cmswire",
    title: "Companies Keep Buying Martech Tools Their Operating Models Can't Support",
    summary: "An interview with Brian Riback about broken handoffs.",
    publishedAt: "2026-12-23",
    source: {
      ...fixture.source,
      name: "CMSWire",
      url: "https://www.cmswire.com/digital-marketing/companies-keep-buying-tools-their-operating-models-cant-support",
    },
  };
  const project = (rows: typeof fixture[], clock = "2026-12-28T02:30:00Z") =>
    projectBusinessArchive(rows, ["商业模式创新"], Date.parse(clock));
  assert.deepEqual(project([row], "2026-12-24T11:59:59Z"), []);
  assert.deepEqual(project([row, row]), []);
  assert.deepEqual(project([{ ...row, source: { ...row.source, url: "https://example.com/other" } }]), []);
  assert.deepEqual(project([{ ...row, qualityStatus: "低可信" } as typeof fixture]), []);
  assert.equal(project([row])[0], row);
  const shown = businessArchivePresentation(row, new Set([row.id]));
  assert.equal(shown.author, "Dom Nicastro");
  assert.equal(shown.item.publishedAt, row.publishedAt);
  assert.equal(shown.item.source, row.source);
  assert.equal(shown.item.importance, row.importance);
  assert.match(shown.item.summary, /处理时长和返工率/u);
  assert.equal(businessArchivePresentation(row, new Set()).item, row);
});

test("CMSWire supplier-agent case keeps the exact article identity and an independent research question", () => {
  const row = {
    ...fixture,
    id: "professional-media-cmswire-9c66afb38623a42b",
    sourceId: "professional-media-cmswire",
    title: "Why CX Leaders Should Prepare Their People Before Scaling AI Agents",
    summary: "Ricardo Saltz Gulko explains how firms can train their people and tune processes.",
    publishedAt: "2026-12-28",
    source: {
      ...fixture.source,
      name: "CMSWire",
      url: "https://www.cmswire.com/customer-experience/why-cx-leaders-should-prepare-their-people-before-scaling-ai-agents",
    },
  };
  const published = Date.parse("2026-12-28T11:01:41Z");
  const project = (rows: typeof fixture[], clock = published) =>
    projectBusinessArchive(rows, ["商业模式创新"], clock);
  assert.deepEqual(project([row], published - 1), []);
  assert.deepEqual(project([row, row]), []);
  assert.deepEqual(project([{ ...row, summary: "Unrelated article" }]), []);
  assert.deepEqual(project([{ ...row, source: { ...row.source, url: "https://example.com/other" } }]), []);
  assert.deepEqual(project([{ ...row, qualityStatus: "低可信" } as typeof fixture]), []);
  assert.equal(project([row])[0], row);
  const shown = businessArchivePresentation(row, new Set([row.id]));
  assert.equal(shown.author, "Dom Nicastro");
  assert.match(shown.item.summary, /越界报价率、接管率和成交时间/u);
  assert.deepEqual({ ...shown.item, summary: row.summary }, row);
  assert.equal(businessArchivePresentation(row, new Set()).item, row);
});
