import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { inspectPublicStorage } from "../scripts/check-storage-budget.mjs";

function fixture(run: (root: string, put: (file: string, content: string) => void) => void) {
  const root = mkdtempSync(path.join(os.tmpdir(), "vciq-storage-"));
  try {
    run(root, (file, content) => {
      const absolute = path.join(root, file);
      mkdirSync(path.dirname(absolute), { recursive: true });
      writeFileSync(absolute, content);
    });
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

test("storage budget rejects byte-identical uploads with different filenames", () => {
  fixture((root, put) => {
    put("data/uploads/reports/original.pdf", "%PDF-same-content");
    put("data/uploads/reports/renamed.pdf", "%PDF-same-content");
    const result = inspectPublicStorage(root);
    assert.equal(result.passed, false);
    assert.equal(result.duplicateUploads.length, 1);
    assert.equal(result.uniqueUploadedFiles, 1);
  });
});

test("storage budget catches duplicate physical files across upload channels", () => {
  fixture((root, put) => {
    put("data/uploads/technology/one.pdf", "%PDF-shared");
    put("data/uploads/people/two.pdf", "%PDF-shared");
    const result = inspectPublicStorage(root);
    assert.equal(result.passed, false);
    assert.equal(result.duplicateUploads.length, 1);
  });
});

test("storage budget preserves different content with equal size and shared document aliases", () => {
  fixture((root, put) => {
    put("data/uploads/reports/a.pdf", "%PDF-version-A");
    put("data/uploads/reports/b.pdf", "%PDF-version-B");
    put("data/channel_documents.json", JSON.stringify([
      { id: "original", filePath: "/data/uploads/reports/a.pdf" },
      { id: "alias", filePath: "/data/uploads/reports/a.pdf" },
    ]));
    const result = inspectPublicStorage(root);
    assert.equal(result.passed, true);
    assert.equal(result.uniqueUploadedFiles, 2);
  });
});

test("storage budget rejects regenerated automatic report PDFs while allowing uploaded originals", () => {
  fixture((root, put) => {
    put("data/uploads/reports/manual.pdf", "%PDF-manual");
    assert.equal(inspectPublicStorage(root).passed, true);
    put("research-reports/download.PDF", "%PDF-downloaded");
    const result = inspectPublicStorage(root);
    assert.equal(result.passed, false);
    assert.match(result.errors.join(" "), /external link/);
  });
});

test("storage budget measures all public files and fails at the configured byte limit", () => {
  fixture((root, put) => {
    put("data/example.json", "12345");
    put("icon.svg", "123456");
    const result = inspectPublicStorage(root, { maxPublicBytes: 10 });
    assert.equal(result.publicBytes, 11);
    assert.equal(result.passed, false);
    assert.match(result.errors.join(" "), /project budget is 10/);
  });
});

test("storage budget cannot pass when the public directory is missing", () => {
  fixture((root) => {
    const result = inspectPublicStorage(path.join(root, "missing"));
    assert.equal(result.passed, false);
    assert.match(result.errors.join(" "), /cannot inspect/);
  });
});
