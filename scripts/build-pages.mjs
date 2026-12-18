#!/usr/bin/env node
// Runs `next build` with GITHUB_PAGES=true on every platform. The previous
// inline `GITHUB_PAGES=true next build` npm script only works in POSIX shells
// and fails on Windows, where npm executes scripts through cmd.exe.
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const nextBin = require.resolve("next/dist/bin/next");
const result = spawnSync(process.execPath, [nextBin, "build"], {
  stdio: "inherit",
  env: { ...process.env, GITHUB_PAGES: "true" },
});
if (result.status !== 0) process.exit(result.status ?? 1);

// Next copies public/data verbatim. Do not publish an independent raw index
// that the scoped page reader would reject (or that contains expired rows).
const companyIndex = spawnSync(process.execPath, ["--import", "tsx", "scripts/guard-prelisting-index-export.ts"], {
  stdio: "inherit",
});
if (companyIndex.status !== 0) process.exit(companyIndex.status ?? 1);

// Write directly to the fresh export, before the existing public-artifact and link audits.
const kindle = spawnSync(process.execPath, ["--import", "tsx", "scripts/build-kindle.ts"], {
  stdio: "inherit",
});
process.exit(kindle.status ?? 1);
