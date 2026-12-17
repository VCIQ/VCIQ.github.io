import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import {
  APPROVED_WEBSITE_RESEARCH,
  projectApprovedWebsiteResearch,
  projectReviewedWebsiteResearch,
  type ApprovedWebsiteResearchRecord,
} from "../lib/approved-website-research";
import { websiteResearchId } from "../lib/website-research-links";

const now = Date.parse("2026-12-17T14:50:00.000Z");
const input = { existing: [], enabledTracks: ["商业模式创新", "新消费"], nowMs: now };

test("approved BCG links retain real authors, date and URL but expose no copied content", async () => {
  const rows = projectApprovedWebsiteResearch(input);
  assert.equal(rows.length, 2);
  assert.deepEqual(rows.map(row => row.id), APPROVED_WEBSITE_RESEARCH.map(row => row.id));
  for (let index = 0; index < rows.length; index += 1) {
    const row = rows[index], record = APPROVED_WEBSITE_RESEARCH[index];
    assert.equal(row.id, await websiteResearchId(record.href));
    assert.equal(row.source.url, record.href);
    assert.equal(row.source.name, record.publisher);
    assert.deepEqual(row.authors, record.authors);
    assert.equal(row.publishedAt, record.publicationDate);
    assert.equal(row.title, record.question);
    assert.equal(row.summary, "");
    assert.equal(row.source.platform, "官网研究原文链接");
    assert.equal(JSON.stringify(row).includes(record.approvalReference), false);
    assert.equal(JSON.stringify(row).includes("Key Takeaways"), false);
    assert.equal(JSON.stringify(row).includes("image"), false);
  }
});

test("homepage uses the reviewed static projection, preserves bylines and suppresses placeholder summaries", () => {
  const component = readFileSync(new URL("../components/homepage-news-feed.tsx", import.meta.url), "utf8");
  assert.match(component, /projectApprovedWebsiteResearch\(\{/u);
  assert.match(component, /isWebsiteResearch && item\.authors\?\.length/u);
  assert.match(component, /!isWebsiteResearch && \(!innovation/u);
  assert.match(component, /channel === "business"/u);
});

test("unapproved, expired, withdrawn, duplicated and source-invalid records fail closed", () => {
  const base = APPROVED_WEBSITE_RESEARCH[0];
  const project = (records: readonly ApprovedWebsiteResearchRecord[], patch = {}) =>
    projectReviewedWebsiteResearch(records, { ...input, ...patch });
  assert.deepEqual(project([{ ...base, approval: "held" }]), []);
  assert.deepEqual(project([{ ...base, approvalReference: "unrelated-approval" }]), []);
  assert.deepEqual(project([{ ...base, publisher: "Other" }]), []);
  assert.deepEqual(project([{ ...base, withdrawn: true }]), []);
  assert.deepEqual(project([{ ...base, href: "https://example.org/report" }]), []);
  assert.deepEqual(project([base, base]), []);
  assert.deepEqual(project([base], { nowMs: Date.parse(base.expiresAt) }), []);
  assert.deepEqual(project([base], { existing: [project([base])[0]] }), []);
  assert.deepEqual(project([base], { enabledTracks: [] }), []);
});

test("expired OECD row is not carried into the simplified publication", () => {
  const base = APPROVED_WEBSITE_RESEARCH[0];
  const expiredOecd: ApprovedWebsiteResearchRecord = {
    ...base,
    id: "website-research-ab2a21062e3defee005bdd99",
    href: "https://www.bcg.com/publications/2026/expired-oecd-placeholder",
    publisher: "OECD",
    publicationDate: "2026-12-11",
    expiresAt: "2026-12-17T10:00:00.000Z",
    question: "企业如何判断人工智能采用深度是否带来生产率改善？",
  };
  assert.deepEqual(projectReviewedWebsiteResearch([expiredOecd], input), []);
  assert.equal(APPROVED_WEBSITE_RESEARCH.some(row => row.id === expiredOecd.id), false);
});
