// CM-013 / CM-085 / CM-086: repo cards follow the backend's real index status.
// Run: npm test
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";

import { repoViewFromStatus } from "../src/lib/indexing.ts";
import { getIndexStatus } from "../src/lib/api/client.ts";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

test("running shows indexing with real file progress", () => {
  const v = repoViewFromStatus({
    repo: "r", state: "running", total_files: 8, processed_files: 2, indexed_chunks: 5, skipped_chunks: 0,
  });
  assert.equal(v.status, "indexing");
  assert.equal(v.progress, 25);
  assert.match(v.lastSync, /2\/8 files/);
});

test("queued shows indexing at 0%", () => {
  const v = repoViewFromStatus({ repo: "r", state: "queued", total_files: 0, processed_files: 0 });
  assert.equal(v.status, "indexing");
  assert.equal(v.progress, 0);
});

test("done with chunks is synced and reports the count", () => {
  const v = repoViewFromStatus({
    repo: "r", state: "done", indexed_chunks: 42, skipped_chunks: 0, finished_at: "2026-12-13T08:00:00+00:00",
  });
  assert.equal(v.status, "synced");
  assert.match(v.lastSync, /42 chunks/);
  assert.equal(v.error, undefined);
});

test("done with skipped chunks says so", () => {
  const v = repoViewFromStatus({ repo: "r", state: "done", indexed_chunks: 40, skipped_chunks: 2 });
  assert.equal(v.status, "synced");
  assert.match(v.lastSync, /2 skipped/);
});

test("done with zero chunks is not presented as synced", () => {
  const v = repoViewFromStatus({
    repo: "r", state: "done", indexed_chunks: 0, skipped_chunks: 0, error: "No indexable code found in this repository.",
  });
  assert.equal(v.status, "error");
  assert.match(v.error, /No indexable code/);
});

test("failed carries the backend error (e.g. rejected key)", () => {
  const v = repoViewFromStatus({
    repo: "r", state: "failed", indexed_chunks: 0, skipped_chunks: 0,
    error: "Gemini API key rejected. Check GOOGLE_API_KEY and restart the backend.",
  });
  assert.equal(v.status, "error");
  assert.match(v.error, /API key rejected/);
});

test("unknown (backend restarted) is an error that invites a re-index", () => {
  const v = repoViewFromStatus({ repo: "r", state: "unknown" });
  assert.equal(v.status, "error");
  assert.match(v.error, /re-index/i);
});

test("getIndexStatus calls /index-status with the repo name", async () => {
  let called = "";
  globalThis.fetch = async (url) => {
    called = String(url);
    return new Response(JSON.stringify({ repo: "a b", state: "unknown" }), {
      status: 200, headers: { "content-type": "application/json" },
    });
  };
  const s = await getIndexStatus("a b");
  assert.match(called, /\/index-status\?repo_name=a%20b$/);
  assert.equal(s.state, "unknown");
});

test("running before the scan finished says scanning, not 0/0 files", () => {
  const v = repoViewFromStatus({ repo: "r", state: "running", total_files: 0, processed_files: 0 });
  assert.equal(v.status, "indexing");
  assert.match(v.lastSync, /Scanning files/);
});

test("withheld secret chunks are mentioned (CM-030)", () => {
  const v = repoViewFromStatus({ repo: "r", state: "done", indexed_chunks: 10, skipped_chunks: 0, secret_chunks: 2 });
  assert.equal(v.status, "synced");
  assert.match(v.lastSync, /2 withheld \(possible secrets\)/);
});
