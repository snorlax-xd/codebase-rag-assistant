// CM-096 / decision D2: backend status and model names come from GET /health, never from
// fixed labels. Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { modelNames, summarizeHealth } from "../src/lib/health.ts";

const ok = { status: "ok", problems: [], qdrant: { reachable: true, collection_exists: true },
  gemini: { key_configured: true, generation_model: "gemini-2.5-flash", embedding_model: "gemini-embedding-001" } };

test("ok, degraded, offline and pending are told apart", () => {
  assert.equal(summarizeHealth({ health: ok, error: null, checkedAt: 1 }).label, "Ready");
  const degraded = summarizeHealth({ health: { ...ok, status: "degraded",
    problems: ["GOOGLE_API_KEY is not set: indexing, search and chat are unavailable."] }, error: null, checkedAt: 1 });
  assert.equal(degraded.label, "Degraded");
  assert.match(degraded.detail, /GOOGLE_API_KEY is not set/);
  assert.equal(summarizeHealth({ health: null, error: "Cannot reach the backend.", checkedAt: 1 }).label, "Backend offline");
  assert.equal(summarizeHealth({ health: null, error: null, checkedAt: null }).label, "Checking backend...");
});

test("model names are the backend's, empty until it answers", () => {
  assert.deepEqual(modelNames({ health: ok, error: null, checkedAt: 1 }),
    { generation: "gemini-2.5-flash", embedding: "gemini-embedding-001" });
  assert.deepEqual(modelNames({ health: null, error: null, checkedAt: null }), { generation: "", embedding: "" });
});
