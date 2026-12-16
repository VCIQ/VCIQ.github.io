import test from "node:test";
import assert from "node:assert/strict";
import type { LiveIntelligenceEvent } from "../lib/use-articles";
import { selection, EVIDENCE, VIEWS, evidenceLabel, matchesInnovationView, objectHref, searchHref, trackedArticleCompanies } from "../lib/innovation-reader";
import { configuredPrelistingCompanies } from "../lib/prelisting-collection-summary";
import { recentInnovationNodes } from "../lib/innovation-recent-nodes";
import tracking from "../config/user_tracking.json";
import registry from "../config/company_registry.json";

const companies = configuredPrelistingCompanies(tracking, registry);
const row: LiveIntelligenceEvent = {
  id: "a", title: "后摩智能、青禾晶元与开源中国", summary: "", company: "科技产业",
  type: "公司动态", sector: "半导体", region: "中国", importance: 80, publishedAt: "2026-11-11",
  source: { name: "媒体", url: "https://example.org/r", level: "媒体报道" },
};

test("tracked channel uses exact structured company identities, rejects ambiguous assignments and title hits", () => {
  const exact = companies.map(({company}, i) => ({...row, id: String(i), company}));
  const result = trackedArticleCompanies([...exact, row,
    { ...row, id: "b", company: "青禾晶元", entityResolutionStatus: "ambiguous" },
  ], companies);
  assert.equal(result.size, 42);
  assert.ok(!result.has("a") && !result.has("b"));
  for (const name of ["后摩智能", "青禾晶元", "开源中国", "脑虎科技"]) assert.ok([...result.values()].includes(name));
  assert.ok(matchesInnovationView("重点企业", row, null, true, false));
  assert.ok(!matchesInnovationView("上市进程", row, null, true, false));
});

test("quality is separate from source evidence and article selection", () => {
  const primary = {...row, source: {...row.source, level: "官方披露" as const}};
  assert.equal(evidenceLabel(primary, false), "原始披露");
  assert.equal(evidenceLabel(primary, true), "待核验");
  assert.equal(evidenceLabel({ ...primary, qualityStatus: "低可信" }, false), "待核验");
  assert.equal(evidenceLabel(row, false), "媒体及其他");
  assert.equal(selection(EVIDENCE, "bogus"), "全部证据");
  assert.equal(selection(VIEWS, null), "全部动态");
  assert.ok(matchesInnovationView("融资与并购", {...row, type: "融资"}, null, false, false));
  assert.ok(!matchesInnovationView("机构投资", row, null, false, false));
});

test("company, project, institution, broker and lifecycle links retain their own target", () => {
  const name = "A+H # 企业&项目";
  for (const [type, query, hash] of [
    ["project", "q", "#projects"], ["broker", "broker", "#projects"],
    ["lifecycle-project", "q", "#listing-lifecycle"], ["institution", "q", "#directory"],
    ["mature-candidate", "candidate", "#opportunity-pool"],
  ] as const) {
    const url = new URL(objectHref({type, name}), "https://example.org");
    assert.equal(url.searchParams.get(query), name);
    assert.equal(url.hash, hash);
  }
  assert.equal(objectHref({type:"discovered-company", name}), searchHref(name));
  const nodes = recentInnovationNodes();
  assert.ok(nodes.length && nodes.length <= 3);
  assert.ok(nodes.every((node, i) => node.date && node.url.startsWith("http") && (!i || node.date <= nodes[i-1].date)));
});
