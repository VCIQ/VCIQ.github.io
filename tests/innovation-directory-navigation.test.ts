import assert from "node:assert/strict";
import test from "node:test";
import { replaceFilters, selectedOption } from "../app/innovation-capital/directory-query";
import { reviewedProjectLinks } from "../app/innovation-capital/project-evidence";
import watchlist from "../config/innovation_listing_watchlist.json";
import lifecycle from "../config/innovation_listing_lifecycle.json";
import roster from "../config/innovation_global_investors.json";
import evidence from "../config/innovation_investor_evidence.json";

test("directory links preserve unrelated state and round-trip names without changing the previous URL", () => {
  const original = new URL("https://vciq.github.io/innovation-capital/?lang=zh&broker=old#projects");
  const next = replaceFilters(original, { q: "A+H & 样本#1", broker: null, theme: "航空航天" }, "listing-lifecycle");
  assert.equal(original.searchParams.get("broker"), "old");
  assert.equal(next.searchParams.get("q"), "A+H & 样本#1");
  assert.equal(next.searchParams.get("lang"), "zh");
  assert.equal(next.searchParams.get("theme"), "航空航天");
  assert.equal(next.searchParams.has("broker"), false);
  assert.equal(next.hash, "#listing-lifecycle");
  assert.equal(selectedOption("广发证券", watchlist.brokers), "广发证券");
  assert.equal(selectedOption("未登记", watchlist.brokers), "all");
  assert.equal(selectedOption(null, [], "全部"), "全部");
});

test("only unique exact project aliases can surface a reviewed portfolio relationship", () => {
  const projects = [...watchlist.projects, ...lifecycle.projects];
  const links = reviewedProjectLinks(projects, roster.institutions, evidence.records);
  const unitree = links["citic-unitree-lifecycle"];
  const relation = unitree.find((item) => item.id === "source-code-unitree-review-20261013");
  assert.equal(relation?.kind, "portfolio-relationship");
  assert.equal(relation?.institution, "源码资本");
  assert.equal(relation?.url, evidence.records.find((item) => item.id === relation?.id)?.source.url);
  const source = evidence.records.find((item) => item.id === relation?.id);
  assert.ok(source);
  const row = { id: "unitree", company: "宇树科技股份有限公司" };
  assert.deepEqual(reviewedProjectLinks([row], roster.institutions, [source]), {});
  const exact = { ...row, aliases: ["宇树科技"] };
  assert.deepEqual(reviewedProjectLinks([exact, { ...exact, id: "other" }], roster.institutions, [source]), {});
  assert.deepEqual(reviewedProjectLinks([exact], [], [source]), {});
  assert.deepEqual(reviewedProjectLinks([exact], roster.institutions, [{ ...source, kind: "viewpoint" }]), {});
  assert.deepEqual(reviewedProjectLinks([exact], roster.institutions, [{ ...source, kind: "outcome" }]), {});
});
