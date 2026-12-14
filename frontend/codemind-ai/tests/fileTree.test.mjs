// CM-088: File Explorer tree keeps each file's repo-relative path (same-named files stay distinct).
// Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildTree, relativeRepoPath } from "../src/lib/fileTree.ts";

const files = [
  { file_name: "README.md", path: "repositories/demo\\README.md", language: "Markdown", content: "# demo" },
  { file_name: "helpers.py", path: "repositories/demo\\src\\utils\\helpers.py", language: "Python", content: "def a(): pass" },
  { file_name: "helpers.ts", path: "repositories/demo/web/utils/helpers.ts", language: "TypeScript", content: "export {}" },
  { file_name: "index.ts", path: "repositories/demo/web/index.ts", language: "TypeScript" },
  { file_name: "index.ts", path: "repositories/demo/api/index.ts", language: "TypeScript" },
];

test("relative path strips repositories/<repo>/ and normalises separators", () => {
  assert.equal(relativeRepoPath("repositories/demo\\src\\utils\\helpers.py"), "src/utils/helpers.py");
  assert.equal(relativeRepoPath("/abs/backend/repositories/demo/a.py"), "a.py");
});

test("tree nests folders and keeps the file record", () => {
  const tree = buildTree(files);
  const names = tree.map((n) => n.name);
  assert.deepEqual(names, ["README.md", "src", "web", "api"]);
  const src = tree.find((n) => n.name === "src");
  const helpers = src.children[0].children[0];
  assert.equal(helpers.type, "file");
  assert.equal(helpers.file.path, "src/utils/helpers.py");
  assert.equal(helpers.file.content, "def a(): pass");
  assert.equal(helpers.file.language, "Python");
});

test("same-named files in different folders keep different paths", () => {
  const tree = buildTree(files);
  const paths = ["web", "api"].map(
    (dir) => tree.find((n) => n.name === dir).children.find((c) => c.name === "index.ts").file.path
  );
  assert.deepEqual(paths, ["web/index.ts", "api/index.ts"]);
});
