import assert from "node:assert/strict";
import test from "node:test";
import { chinaInstitutions, guidanceFunds } from "../lib/venture-china";
import { ventureDirectory } from "../lib/venture-directory";
import { buildHomepageInnovationCapitalIndex } from "../lib/homepage-innovation-capital-channel";
import { buildVentureSignals } from "../lib/homepage-venture-channel";
import type { LiveIntelligenceEvent } from "../lib/use-articles";

const data = ventureDirectory();
const normalize = (name: string) => name.normalize("NFKC").replace(/\s+/gu, "").toLowerCase();

test("a newly listed company's own financing does not make it the investor", () => {
  const rows = ["DeepSeek 完成 A 轮融资", "芯联资本领投星火科技 A 轮融资"].map((title, i): LiveIntelligenceEvent => ({
    id: String(i), title, summary: "", type: "融资", region: "中国", sector: "AI", company: "",
    publishedAt: "2026-12-21T16:01:00Z", importance: 80,
    source: { name: "测试", level: "媒体报道", url: "https://example.org/round/" + i },
  }));
  const signals = buildVentureSignals(rows, data, buildHomepageInnovationCapitalIndex(null));
  assert.equal(signals.has("0"), false);
  assert.deepEqual(signals.get("1")?.names, ["芯联资本"]);
});

test("domestic institutions have evidence and unambiguous, searchable names", () => {
  const names = new Map<string, Set<string>>();
  for (const firm of [...data.directory, ...data.research]) {
    for (const name of [firm.name, ...firm.aliases]) {
      const key = normalize(name);
      const owners = names.get(key) ?? new Set<string>();
      owners.add(firm.name);
      names.set(key, owners);
    }
  }
  for (const firm of chinaInstitutions) {
    const matches = data.directory.filter(row => row.name === firm.name);
    assert.equal(matches.length, 1, firm.name);
    assert.equal(matches[0].source, firm.source);
    assert.equal(new URL(firm.source).protocol, "https:");
    assert.ok(firm.sectors.length && firm.region);
    for (const name of [firm.name, ...firm.aliases]) {
      assert.deepEqual(names.get(normalize(name)), new Set([firm.name]), name);
    }
  }
});

test("affiliated investment platforms and government funds keep separate identities", () => {
  const directory = new Map(data.directory.map(row => [row.name, row]));
  for (const [platform, related] of [
    ["鼎晖百孚", "鼎晖投资"], ["海尔资本", "海尔集团"], ["芯联资本", "芯联集成"],
    ["苏高新创投", "苏创投"], ["光谷创投集团", "光谷产投"], ["深圳天使母基金", "深圳市政府引导基金"],
  ]) {
    const a = directory.get(platform), b = directory.get(related);
    assert.ok(a && b);
    assert.ok(a.aliases.every(alias => !b.aliases.includes(alias)));
  }
  const guideNames = new Set(guidanceFunds.map(row => row.name));
  assert.ok(guideNames.has("上海未来产业基金") && guideNames.has("深圳天使母基金"));
  assert.ok(chinaInstitutions.every(row => !guideNames.has(row.name)));
});
