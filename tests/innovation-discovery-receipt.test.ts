import test from "node:test";
import assert from "node:assert/strict";
import { discoveryReceipt } from "../lib/innovation-discovery-receipt";

const at = "2026-12-16T03:17:41+00:00";
const sourceStatus = ["google-cn", "google-us", "bing", "toutiao"].map((suffix, i) => ({
  id: "user-track-innovation-capital-" + suffix, lastAttemptAt: at,
  scanned: [7,1,0,18][i], accepted: [7,1,0,0][i], candidateCount: [7,1,0,0][i],
  duplicateCount: 0, publishedCount: 0, withheldCount: 0, droppedCount: [7,1,0,0][i],
  status: i < 2 ? "ok" : "empty",
}));
test("snapshot history is not counted as a discovery publication or independent confirmation", () => {
  const old = { matchedArticles: 537, independentSources: 537 };
  const parsed = discoveryReceipt({ sourceStatus, trackCoverage: { "innovation-capital": old } });
  assert.equal(parsed.matched, 537);
  assert.equal(parsed.domains, null);
  assert.equal(parsed.urls, null);
  assert.deepEqual(parsed.total, { scanned: 26, accepted: 8, candidateCount: 8, publishedCount: 0,
    duplicateCount: 0, droppedCount: 8, withheldCount: 0 });
  const updated = discoveryReceipt({ sourceStatus, trackCoverage: { "innovation-capital": { ...old,
    distinctSourceUrls: 537, sourceCountBasis: "publisher-domain-estimate", publisherDomainGroups: 81,
    publisherUnresolvedArticles: 144 } } });
  assert.equal(updated.domains, 81);
  assert.equal(updated.unresolved, 144);
  assert.equal(updated.urls, 537);
});
test("failed, duplicate, stale, estimated or inconsistent receipts never become a false zero", () => {
  for (const patch of [{ lastAttemptAt: "2026-12-15T01:00:00Z" }, { lastAttemptAt: "" },
    { publishedCount: 3 }, { publishedCount: undefined }, { status: "error" }, { failed: 1 },
    { retainedPrevious: true }, { candidateMetricEstimated: true }, { droppedCount: -1 }]) {
    const parsed = discoveryReceipt({ sourceStatus: [{ ...sourceStatus[0], ...patch }, ...sourceStatus.slice(1)] });
    assert.equal(parsed.total, null);
    assert.equal(parsed.rows[1].result?.metrics.droppedCount, 1);
  }
  assert.equal(discoveryReceipt({ sourceStatus: [...sourceStatus, sourceStatus[0]] }).total, null);
  assert.equal(discoveryReceipt(null).total, null);
});
