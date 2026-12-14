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

// CM-023 / CM-087: the browser accepts exactly the URLs the backend accepts.
import { GITHUB_URL_HINT, checkGithubUrl, withScheme } from "../src/lib/repoId.ts";

test("GitHub https URLs are accepted and canonicalised", () => {
  for (const [input, url] of [
    ["https://github.com/octo/repo", "https://github.com/octo/repo"],
    ["https://github.com/octo/repo.git", "https://github.com/octo/repo"],
    ["  https://github.com/octo-cat/my.repo_1/  ", "https://github.com/octo-cat/my.repo_1"],
  ]) {
    assert.deepEqual(checkGithubUrl(input), { ok: true, url }, input);
  }
});

test("GitLab, SSH, other hosts and tricky URLs are rejected with the backend's message", () => {
  for (const input of [
    "https://gitlab.com/octo/repo", "git@github.com:octo/repo.git", "http://github.com/octo/repo",
    "https://github.com/octo", "https://github.com/octo/repo/tree/main", "https://user@github.com/o/r",
    "https://github.com:443/o/r", "https://github.com/o/r?x=1", "https://github.com/o/r%2e", "https://github.com/-o/r",
    "https://github.com/o/..", "https://github.com/o/r.", "github.com/o/r", "", "https://github.com/o/ré",
  ]) {
    assert.deepEqual(checkGithubUrl(input), { ok: false, message: GITHUB_URL_HINT }, JSON.stringify(input));
  }
});

test("URLs stored without a scheme are shown with https:// (CM-086)", () => {
  assert.equal(withScheme("github.com/o/r"), "https://github.com/o/r");
  assert.equal(withScheme("https://github.com/o/r"), "https://github.com/o/r");
  assert.equal(withScheme(""), "");
});
