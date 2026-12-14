// CM-026 (UI part), CM-027, CM-040: Chat shows what the backend returned for each source
// (path inside the repo, line range, score, piece name) with no invented fallbacks, and
// maps backend language names to Monaco language ids.
// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { displayPath, lineLabel, monacoLanguage, scoreLabel, toSources } from "../src/lib/sources.ts";

const api = {
  score: 0.81234, file_name: "app.py", language: "Python", repo_name: "o__r",
  path: "repositories/o__r/src/app.py", relative_path: "src/app.py", start_line: 40, end_line: 75,
  chunk_type: "method", chunk_name: "App.run", content: "def run(self):\n    pass",
};

test("every source is kept, in order, with its own path, lines, score and name", () => {
  const list = toSources([api, { ...api, relative_path: "b.py", score: 0.5 }, { ...api, relative_path: "c.py" },
    { ...api, relative_path: "d.py" }, { ...api, relative_path: "e.py" }]);
  assert.equal(list.length, 5, "all five sources, not three");
  assert.deepEqual(list[0], { path: "src/app.py", language: "Python", score: 0.81234, startLine: 40, endLine: 75,
    name: "App.run", code: "def run(self):\n    pass" });
  assert.equal(lineLabel(list[0]), "L40–75");
  assert.equal(scoreLabel(list[0]), "0.812");
});

test("missing values stay missing instead of fake defaults", () => {
  const [s] = toSources([{ content: "x" }]);
  assert.deepEqual(s, { path: "", language: "", code: "x" });
  assert.equal(displayPath(s), "(file name not returned)");
  assert.equal(scoreLabel(s), "");
  assert.equal(lineLabel(s), "");
  assert.equal(monacoLanguage(s.language), "plaintext");
});

test("module pieces have no name; single-line pieces show one line; non-lists give nothing", () => {
  const [s] = toSources([{ ...api, chunk_name: "module", start_line: 7, end_line: 7 }]);
  assert.equal(s.name, undefined);
  assert.equal(lineLabel(s), "L7");
  assert.deepEqual(toSources(undefined), []);
  assert.deepEqual(toSources([null, 3, "x"]), []);
});

test("backend language names map to Monaco ids (CM-040)", () => {
  const expected = { Python: "python", "C++": "cpp", "C/C++ Header": "cpp", "C++ Header": "cpp", C: "c",
    TypeScript: "typescript", Go: "go", Rust: "rust", TOML: "ini", Gradle: "plaintext", Kotlin: "kotlin",
    YAML: "yaml", Markdown: "markdown", Unknown: "plaintext" };
  for (const [name, id] of Object.entries(expected)) assert.equal(monacoLanguage(name), id, name);
});
