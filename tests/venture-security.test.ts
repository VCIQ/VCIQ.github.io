import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import type { LiveIntelligenceEvent } from "../lib/use-articles";
import { securityDeals, securityFirms, securityProof, securitySources } from "../lib/venture-security-data";
import { chinaDay, parseTouches, securitySelection, securitySignals, securityWeek, type Touch } from "../lib/venture-security";

test("AI4 security separates cash, transfers, M&A and procurement", () => {
  for (const r of [...securityDeals,...securityFirms,...securityProof]) assert.ok(r.url.startsWith("https://"));
  for (const url of Object.values(securitySources)) assert.equal(new URL(url).protocol,"https:");
  assert.equal(new Set(securityDeals.map(d=>d.url)).size,securityDeals.length);
  assert.equal(new Set(securityFirms.map(d=>d.name)).size,securityFirms.length);
  assert.equal(securitySelection("融资","").length,14);
  assert.equal(securitySelection("并购","").length,2);
  assert.equal(securitySelection("融资","北极光")[0].round,"B+ 轮");
  assert.equal(securitySelection("融资","瑞莱智慧").length,2);
  assert.equal(securitySelection("融资","采购合同").length,0);
  const mx = securitySelection("源堡科技","闽信")[0];
  assert.match(mx.amount,/2,987/u);
  assert.doesNotMatch(mx.amount,/2,843|8,170/u);
  assert.match(mx.note,/2,843/u);
});
test("security candidate feed preserves exclusions, original URLs, time window and title dedup", () => {
  const now = Date.parse("2026-12-31T03:30:00Z");
  const title = "智能体安全平台完成天使轮融资";
  const item = (t=title,url="https://example.org/a",publishedAt="2026-12-31",qualityStatus="可信") =>
    ({title:t,publishedAt,qualityStatus,source:{url,name:"例"}} as unknown as LiveIntelligenceEvent);
  const r=securitySignals([item("AI广告完成融资"),item("传闻"+title),item(title,"javascript:void(0)"),
    item(title,"https://name:pass@example.org/"), item(title,securitySources.eg2),
    item(title,undefined,"2026-12-31T04:30:00Z"),item(title,undefined,"2026-09-01"),item(title,undefined,"2026-11-31"),
    item(title,undefined,undefined,"低可信"),item(),item(title,"https://example.org/duplicate"),
    item("源堡科技入股","https://example.org/a?utm_source=news")],now);
  assert.equal(r.length,1); assert.equal(r[0].title,title);
  assert.equal(chinaDay(Date.parse("2026-12-31T16:00:00Z")),"2027-01-01");
});
const touch:Touch = {firm:securityFirms[0].name,status:"已联系",day:"2026-12-28",proof:"A01",next:"核对时间",due:"2027-01-04"};
test("no record and contacted are not waiting, no reply inferred or timed out", () => {
  const empty=securityWeek([],"2026-12-31");
  assert.equal(empty.unknown,securityFirms.length);
  const w=securityWeek([touch],"2026-12-31");
  assert.equal(w.counts.find(c=>c.label==="等待反馈")?.count,0);
  assert.equal(w.active,1); assert.equal(w.tasks.length,1);
  assert.equal(securityWeek([touch],"2027-01-25").latest.get(touch.firm)?.status,"已联系");
});
test("latest explicit evidence, local Monday boundary, backfill and next-week tasks", () => {
  const other={...touch,firm:securityFirms[1].name,status:"待补材料",due:""};
  const w=securityWeek([touch,{...touch,status:"已回复"},{...touch,status:"已经约谈"},
    {...touch,day:"2026-12-27",status:"等待反馈"},other,{...other,day:"2027-01-01",status:"暂缓"}],"2026-12-31");
  assert.equal(w.active,2); assert.equal(w.week.length,4); assert.equal(w.risk.length,1);
  assert.deepEqual([...w.latest.values()].map(t=>t.status),["已经约谈","待补材料"]);
  assert.equal(w.tasks.length,1); assert.equal(w.start,"2026-12-28");
});
test("damaged or unsupported local records are protected", () => {
  for(const entry of [{...touch,proof:" "},{...touch,day:"2026-11-31"},{...touch,status:"未回复"},{...touch,firm:"未知"}])
    assert.equal(parseTouches(JSON.stringify([entry])),null);
  assert.equal(parseTouches("{"),null);
  assert.deepEqual(parseTouches(JSON.stringify([touch])),[touch]);
  assert.deepEqual(parseTouches(null),[]);
});
test("new tab coexists with adwatch and saves no data to a backend", () => {
  const root=readFileSync("components/homepage-news-feed.tsx","utf8");
  const panel=readFileSync("components/venture-channel.tsx","utf8");
  assert.match(root,/ventureView = selection\(.*"adwatch", "security"/u);
  assert.match(panel,/view === "security" && <SecurityWatch/u);
  assert.match(panel,/view === "adwatch" && <AdWatch/u);
  const component=readFileSync("components/venture-security.tsx","utf8");
  assert.doesNotMatch(component,/fetch\(|innerHTML|sendBeacon|XMLHttpRequest|dangerouslySetInnerHTML/u);
});
