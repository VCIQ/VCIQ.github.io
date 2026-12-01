import assert from "node:assert/strict";
import test from "node:test";
import { selectTrackCompanyDisplayNames } from "../lib/track-company-display";

test("all 22 configured observation companies remain visible", () => {
  const companies = [
    ...Array.from({ length: 20 }, (_, index) => `观察企业${index + 1}`),
    "仁烁光能",
    "欣旺达动力",
  ];
  const actual = selectTrackCompanyDisplayNames(companies, ["事件识别企业"], new Set());
  assert.deepEqual(actual, companies);
  assert.equal(actual.length, 22);
});

test("existing 20-company limit remains for event-only additions", () => {
  const observed = Array.from({ length: 30 }, (_, index) => `事件企业${index + 1}`);
  assert.deepEqual(
    selectTrackCompanyDisplayNames(["配置企业"], observed, new Set()),
    ["配置企业", ...observed.slice(0, 19)],
  );
});

test("configured companies keep priority and names are normalized and deduplicated", () => {
  assert.deepEqual(
    selectTrackCompanyDisplayNames(
      [" A  B ", "仁烁光能", "a b", ""],
      ["A B", "欣旺达动力", "仁烁光能"],
      new Set(),
    ),
    ["A B", "仁烁光能", "欣旺达动力"],
  );
});

test("companies with catalog cards are not duplicated in custom cards", () => {
  const companies = Array.from({ length: 22 }, (_, index) => `公司${index + 1}`);
  const actual = selectTrackCompanyDisplayNames(companies, ["事件企业"], new Set(["公司1"]));
  assert.deepEqual(actual, companies.slice(1));
});
