import assert from "node:assert/strict";
import test from "node:test";
import rawSnapshot from "../public/data/research_reports.json";
import {
  getResearchReportLinks,
  historicalResearchReports,
  relatedResearchReports,
  researchReportBySlug,
  researchReportSlugs,
  researchReports,
  safeReportExternalUrl,
} from "../lib/research-report-data";

test("report snapshots retain metadata and valid external links without local PDF dependencies", () => {
  assert.equal(rawSnapshot.storageMode, "external-links");
  assert.equal(rawSnapshot.archiveBytes, 0);
  for (const report of [...researchReports, ...historicalResearchReports]) {
    assert.ok(report.id);
    assert.ok(report.slug);
    assert.ok(report.title);
    if (report.publishedAt) assert.match(report.publishedAt, /^\d{4}-\d{2}-\d{2}$/u);
    assert.ok(Number.isFinite(Date.parse(report.indexedAt)));
    assert.equal(report.storageMode, "external");
    const links = getResearchReportLinks(report);
    assert.ok(links.original || links.source);
    assert.equal("localPdfUrl" in report, false);
  }
});

test("canonical reports and all legacy slugs remain routable without duplicate cards", () => {
  assert.equal(new Set(researchReports.map((report) => report.id)).size, researchReports.length);
  for (const report of [...researchReports, ...historicalResearchReports]) {
    for (const slug of [report.slug, ...(report.aliases ?? [])]) {
      assert.equal(researchReportBySlug.get(slug), report);
      assert.ok(researchReportSlugs.includes(slug));
    }
  }
  for (const slug of rawSnapshot.preservedSlugs) {
    assert.ok(researchReportSlugs.includes(slug), `Missing preserved reader: ${slug}`);
  }
  assert.equal(researchReportBySlug.get("public-32cc6f30852cc5d076f7"), researchReportBySlug.get("public-42c1a99ef2f25c726a55"));
  assert.ok(researchReportBySlug.get("public-42c1a99ef2f25c726a55"));
});

test("unsafe original URLs use the HTTPS source fallback and never render an empty download", () => {
  const links = getResearchReportLinks({
    originalPdfUrl: "javascript:alert(1)",
    sourcePageUrl: "https://example.com/reports",
    alternatePdfUrls: ["data:application/pdf,x", "https://example.com/backup.pdf", "https://example.com/backup.pdf"],
  });
  assert.equal(links.original, "");
  assert.equal(links.source, "https://example.com/reports");
  assert.deepEqual(links.alternatives, ["https://example.com/backup.pdf"]);
  for (const url of ["", "/research-reports/missing.pdf", "http://example.com/a.pdf", "https://user:secret@example.com/a.pdf"]) {
    assert.equal(safeReportExternalUrl(url), "");
  }
});

test("company reports outrank sector-only matches", () => {
  const reports = relatedResearchReports({
    companySlug: "cambricon",
    ticker: "688256",
    sector: "半导体",
  });
  const firstCompanyMatch = reports.findIndex(
    (report) => report.companySlug === "cambricon" || report.ticker === "688256",
  );
  const firstSectorOnly = reports.findIndex(
    (report) => report.sector === "半导体" && report.companySlug !== "cambricon",
  );
  if (firstCompanyMatch >= 0 && firstSectorOnly >= 0) {
    assert.ok(firstCompanyMatch < firstSectorOnly);
  }
});
