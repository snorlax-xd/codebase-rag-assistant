// CM-092: Chat's repository panel ranks languages and directories by file count.
// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { summarizeRepoFiles } from "../src/lib/repoSummary.ts";

const f = (path, language) => ({ file_name: path.split("/").pop(), path: `repositories/demo/${path}`, language });

test("languages are ordered by number of files, not first seen", () => {
  const s = summarizeRepoFiles([
    f("README.md", "Markdown"),
    f("src/a.py", "Python"),
    f("src/b.py", "Python"),
    f("web/c.ts", "TypeScript"),
    f("src/d.py", "Python"),
    f("web/e.ts", "TypeScript"),
  ]);
  assert.deepEqual(s.languages, ["Python", "TypeScript", "Markdown"]);
});

test("top directories are ordered by file count; root files are not a directory", () => {
  const s = summarizeRepoFiles([
    f("README.md", "Markdown"),
    f("web/a.ts", "TypeScript"),
    f("src/a.py", "Python"),
    f("src/x/b.py", "Python"),
    f("src/c.py", "Python"),
  ]);
  assert.deepEqual(s.topDirs, ["src", "web"]);
  assert.equal(s.fileCount, 5);
});

test("backslash paths from Windows are handled", () => {
  const s = summarizeRepoFiles([
    { file_name: "a.py", path: "repositories/demo\\pkg\\a.py", language: "Python" },
  ]);
  assert.deepEqual(s.topDirs, ["pkg"]);
});

test("empty input", () => {
  assert.deepEqual(summarizeRepoFiles([]), { fileCount: 0, languages: [], topDirs: [] });
});
