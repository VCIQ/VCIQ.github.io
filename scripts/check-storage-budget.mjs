#!/usr/bin/env node

import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

// A project budget with room above the measured 44 MB baseline. This does not
// represent the hosting provider's quota, Git history, or database usage.
export const MAX_PUBLIC_BYTES = 80_000_000;

export function inspectPublicStorage(publicRoot, { maxPublicBytes = MAX_PUBLIC_BYTES } = {}) {
  const errors = [];
  const files = [];
  const duplicateUploads = [];
  const uploadHashes = new Map();
  let totalBytes = 0;

  function walk(directory) {
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
      const absolute = path.join(directory, entry.name);
      const relative = path.relative(publicRoot, absolute).split(path.sep).join("/");
      if (entry.isDirectory()) {
        walk(absolute);
      } else if (entry.isFile()) {
        const bytes = statSync(absolute).size;
        totalBytes += bytes;
        files.push({ path: relative, bytes });
        if (relative.startsWith("research-reports/") && /\.pdf$/i.test(relative)) {
          errors.push(`automatic report PDF must remain an external link: ${relative}`);
        }
        if (relative.startsWith("data/uploads/")) {
          const sha256 = createHash("sha256").update(readFileSync(absolute)).digest("hex");
          const existing = uploadHashes.get(sha256);
          if (existing) {
            duplicateUploads.push({ original: existing, duplicate: relative, bytes, sha256 });
            errors.push(`identical uploaded files must share one stored file: ${existing}, ${relative}`);
          } else {
            uploadHashes.set(sha256, relative);
          }
        }
      } else {
        errors.push(`unsupported public file type: ${relative}`);
      }
    }
  }

  try {
    walk(publicRoot);
  } catch (error) {
    errors.push(`cannot inspect public files: ${error.code ?? "read-error"}`);
  }
  if (totalBytes > maxPublicBytes) {
    errors.push(`public files use ${totalBytes} bytes; project budget is ${maxPublicBytes}`);
  }
  return {
    passed: errors.length === 0,
    publicBytes: totalBytes,
    maxPublicBytes,
    fileCount: files.length,
    uniqueUploadedFiles: uploadHashes.size,
    duplicateUploads,
    largestFiles: files.sort((a, b) => b.bytes - a.bytes).slice(0, 5),
    errors,
  };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const result = inspectPublicStorage(path.join(process.cwd(), "public"));
  console.log(JSON.stringify(result, null, 2));
  if (!result.passed) process.exitCode = 1;
}
