import { createHash } from "node:crypto";

const manifestPath = "config/prelisting_index_governance.json";

/** Server-only version binding. Missing inputs or changed policy fail closed. */
export function governanceSha256(read: (path: string) => Uint8Array): string {
  const manifest = read(manifestPath);
  const paths: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(manifest));
  if (!Array.isArray(paths) || !paths.length || paths.some(path => typeof path !== "string"
    || !(path.startsWith("config/") || path === "public/data/source_health.json")
    || !path.endsWith(".json") || path.split("/").includes(".."))
    || JSON.stringify(paths) !== JSON.stringify([...new Set(paths)].sort())) {
    throw new Error("invalid governance input manifest");
  }
  const hash = createHash("sha256");
  for (const path of [manifestPath, ...paths]) {
    const digest = createHash("sha256").update(path === manifestPath ? manifest : read(path)).digest("hex");
    hash.update(`${path}:${digest}\n`, "utf8");
  }
  return hash.digest("hex");
}
