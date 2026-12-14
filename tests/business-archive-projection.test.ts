import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { projectBusinessArchive } from "../lib/business-archive-projection";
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
test("unknown clock, future and conservative seven-day boundary hold without changing publication date",()=>{
 for(const time of [NaN,Date.parse("2026-12-10T02:00:00Z"),Date.parse("2026-12-17T00:00:00Z")])
   assert.deepEqual(projectBusinessArchive([fixture],["商业模式创新"],time),[]);
});
test("actual pinned public archive snapshot contains one reviewed candidate; future snapshots are not forced to retain it",()=>{
 const raw=JSON.parse(readFileSync(new URL("../public/data/articles.json",import.meta.url),"utf8"));
 if(raw.generatedAt!=="2026-12-14T01:50:16+00:00")return;
 assert.equal(raw.articles.length,862);assert.equal(raw.qualityGate.passed,true);
 const output=projectBusinessArchive(raw.articles,["商业模式创新"],now);
 assert.equal(output.length,1);assert.equal(output[0].id,fixture.id);
 assert.equal(raw.articles.filter((x:LiveIntelligenceEvent)=>x.id===fixture.id).length,1);
});
