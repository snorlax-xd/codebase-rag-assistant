// CM-084: API client must turn every error response into a readable Error message.
// Run: npm test   (Node >= 22.18 / 23.6 strips TypeScript types; no packages needed)
import { test, afterEach } from "node:test";
import assert from "node:assert/strict";

import { askQuestion, cloneRepo, getRepoFile, listRepoFiles, searchCode } from "../src/lib/api/client.ts";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

function respondWith(status, body, contentType) {
  globalThis.fetch = async () =>
    new Response(body, { status, headers: contentType ? { "content-type": contentType } : {} });
}

async function messageOf(promise) {
  try {
    await promise;
  } catch (err) {
    assert.ok(err instanceof Error, "rejects with an Error");
    return err.message;
  }
  assert.fail("expected the call to reject");
}

test("JSON string detail is used as the message", async () => {
  respondWith(404, JSON.stringify({ detail: "Repository is not cloned on the backend." }), "application/json");
  assert.equal(await messageOf(listRepoFiles("x")), "Repository is not cloned on the backend.");
});

test("422 array detail is readable, not [object Object]", async () => {
  respondWith(
    422,
    JSON.stringify({ detail: [{ type: "missing", loc: ["query", "query"], msg: "Field required" }] }),
    "application/json"
  );
  const msg = await messageOf(searchCode("q", "r"));
  assert.ok(!msg.includes("[object Object]"), msg);
  assert.match(msg, /Field required/);
  assert.match(msg, /query/);
});

test("plain-text 403 from the Origin check keeps its text", async () => {
  respondWith(403, "Cross-origin request rejected", "text/plain; charset=utf-8");
  assert.equal(await messageOf(cloneRepo("https://github.com/a/b")), "Cross-origin request rejected");
});

test("plain-text 400 from the Host check keeps its text", async () => {
  respondWith(400, "Invalid host header", "text/plain; charset=utf-8");
  assert.equal(await messageOf(listRepoFiles("x")), "Invalid host header");
});

test("empty error body falls back to the status code", async () => {
  respondWith(502, "", undefined);
  assert.match(await messageOf(askQuestion("q", "r")), /502/);
});

test("success still returns the parsed JSON", async () => {
  respondWith(200, JSON.stringify({ results: [1, 2] }), "application/json");
  assert.deepEqual(await searchCode("q", "r"), { results: [1, 2] });
});


test("an error id from the backend is shown with the message (CM-009)", async () => {
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ detail: "Internal server error", error_id: "a1b2c3d4e5f6" }), {
      status: 500, headers: { "content-type": "application/json" },
    });
  await assert.rejects(searchCode("q", "r"), /Internal server error \(error id a1b2c3d4e5f6\)/);
});


test("listRepoFiles and getRepoFile call the new endpoints (CM-032)", async () => {
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    return new Response(JSON.stringify({ files: [], path: "a b/c.py", content: "x" }), {
      status: 200, headers: { "content-type": "application/json" },
    });
  };
  await listRepoFiles("owner__repo");
  await getRepoFile("owner__repo", "a b/c.py");
  assert.match(calls[0], /\/repo-files\?repo_name=owner__repo$/);
  assert.match(calls[1], /\/repo-file\?repo_name=owner__repo&path=a%20b%2Fc\.py$/);
  assert.ok(calls.every((u) => !u.includes("scan-repo")));
});


test("ask and search require a repository (CM-010)", async () => {
  let called = false;
  globalThis.fetch = async () => { called = true; return new Response("{}"); };
  await assert.rejects(searchCode("q", null), /Select a repository first/);
  await assert.rejects(askQuestion("q", ""), /Select a repository first/);
  assert.equal(called, false);
});
