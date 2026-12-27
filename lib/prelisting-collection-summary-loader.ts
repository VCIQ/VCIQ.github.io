import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { articleCompany, buildPrelistingCollectionSummary, type PrelistingCollectionView, type PrelistingCompany } from "./prelisting-collection-summary";
import { readIndependentRows } from "./prelisting-independent-index";
import { governanceSha256 } from "./prelisting-index-governance";
import { homepageMaterialUrl } from "./homepage-event-identity";

const read = (path: string) => readFileSync(join(process.cwd(), path));

function load(relativePath: string): unknown {
  try { return JSON.parse(read(relativePath).toString("utf8")); }
  catch { return null; }
}

// Use the same snapshot, governance policy and expiry checks as the company pages.
// Index membership is independent of the crawler ledger and live display receipts.
export function readIndexCoverage(snapshot: Uint8Array, companies: PrelistingCompany[],
  today: string, readFile: (path: string) => Uint8Array) {
  try {
    const rows = readIndependentRows(snapshot, readFile("public/data/prelisting_independent_index.json"),
      companies, articleCompany, homepageMaterialUrl, today, governanceSha256(readFile));
    if (!rows) return null;
    const counts = new Map<string, number>();
    for (const { company } of rows) counts.set(company, (counts.get(company) ?? 0) + 1);
    return { counts, articleCount: rows.length };
  } catch { return null; }
}

export type CollectionReport = PrelistingCollectionView & {
  indexCoverage?: ReturnType<typeof readIndexCoverage>;
};

export function loadPrelistingCollectionSummary(): CollectionReport {
  let articles: unknown = null;
  let articlesSha256: string | null = null;
  let bytes: Buffer | null = null;
  try {
    bytes = read("public/data/articles.json");
    articles = JSON.parse(bytes.toString("utf8"));
    articlesSha256 = createHash("sha256").update(bytes).digest("hex");
  } catch { /* A missing or invalid observation remains unknown. */ }
  const summary = buildPrelistingCollectionSummary({
    tracking: load("config/user_tracking.json"), registry: load("config/company_registry.json"),
    articles, articlesSha256,
    publicSummary: load("public/data/prelisting_collection_summary.json"),
    officialSources: load("config/prelisting_direct_sources.json"),
  });
  const indexCoverage = bytes && summary.snapshotGeneratedAt
    ? readIndexCoverage(bytes, summary.rows, new Date().toISOString().slice(0, 10), read)
    : null;
  return { ...summary, indexCoverage };
}
