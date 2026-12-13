// CM-081: repository ids from ?repo= or localStorage are validated (same rules as the backend's
// app/repo_paths.py) and must be in the saved repository list before they are used.
// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { checkRepoId, isValidRepoId, savedRepoIds } from "../src/lib/repoId.ts";

test("valid ids", () => {
  for (const id of ["owner__repo", "alice__my.github.io", "a", "legit", "x-y_z.1", "a".repeat(141)]) {
    assert.equal(isValidRepoId(id), true, id);
  }
});

test("invalid ids: traversal, separators, Windows forms, length", () => {
  for (const id of [
    "", "..", "../..", "..%2F..", "a/b", "a\\b", "C:\\x", "C:..\\..", "\\\\host\\share",
    "repo:stream", "repo::$INDEX_ALLOCATION", "repo.", "repo ", ".hidden", "-dash",
    "NUL", "con", "COM1.txt", "lpt9", "a..b", "a".repeat(142), "re po", "répo",
  ]) {
    assert.equal(isValidRepoId(id), false, JSON.stringify(id));
  }
});

test("savedRepoIds reads valid names from codemind_repos only", () => {
  const storage = new Map([["codemind_repos", JSON.stringify([
    { name: "owner__repo" }, { name: "../evil" }, { name: 5 }, { nope: true }, { name: "legit" },
  ])]]);
  assert.deepEqual(savedRepoIds({ getItem: (k) => storage.get(k) ?? null }), ["owner__repo", "legit"]);
  assert.deepEqual(savedRepoIds({ getItem: () => "{not json" }), []);
});

test("checkRepoId: unknown or invalid values are ignored with a message", () => {
  const known = ["owner__repo"];
  assert.deepEqual(checkRepoId("owner__repo", known), { id: "owner__repo", rejected: null });
  assert.deepEqual(checkRepoId(null, known), { id: null, rejected: null });
  assert.deepEqual(checkRepoId("", known), { id: null, rejected: null });
  const unknown = checkRepoId("not-in-my-list", known);
  assert.equal(unknown.id, null);
  assert.match(unknown.rejected, /not in your repository list/);
  const bad = checkRepoId("../..", known);
  assert.equal(bad.id, null);
  assert.match(bad.rejected, /not a valid repository id/);
  const long = checkRepoId("x".repeat(500), known);
  assert.ok(long.rejected.length < 200, "message truncates the value");
});
