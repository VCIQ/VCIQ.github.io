import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { buildPrelistingCollectionSummary } from "./prelisting-collection-summary";

function load(relativePath: string): unknown {
  try { return JSON.parse(readFileSync(join(process.cwd(), relativePath), "utf8")); }
  catch { return null; }
}

export function loadPrelistingCollectionSummary() {
  let articles: unknown = null;
  let articlesSha256: string | null = null;
  try {
    const bytes = readFileSync(join(process.cwd(), "public/data/articles.json"));
    articles = JSON.parse(bytes.toString("utf8"));
    articlesSha256 = createHash("sha256").update(bytes).digest("hex");
  } catch { /* A missing or invalid observation remains unknown. */ }
  return buildPrelistingCollectionSummary({
    tracking: load("config/user_tracking.json"), registry: load("config/company_registry.json"),
    articles, articlesSha256,
    publicSummary: load("public/data/prelisting_collection_summary.json"),
    officialSources: load("config/prelisting_direct_sources.json"),
  });
}
