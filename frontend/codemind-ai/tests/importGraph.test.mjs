// CM-091: Architecture import edges are resolved per language relative to the importing
// file (no more "last file with that stem anywhere in the repo"); the graph says when it is
// capped; directory counts match Chat's (root files have no directory). Run: npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildGraphData, resolveImport } from "../src/lib/importGraph.ts";
import { summarizeRepoFiles } from "../src/lib/repoSummary.ts";

const file = (rel, language, imports = []) => ({
  path: `repositories/o__r/${rel}`, file_name: rel.split("/").pop(), language, imports,
});

// The 6-file fixture of audit/07 F5, plus a same-stem TypeScript file in another tree.
const fixture = [
  file("src/main.py", "Python", ["utils.helpers", "src.models.App", "os"]),
  file("src/utils/helpers.py", "Python", ["..models"]),
  file("src/models.py", "Python"),
  file("web/utils/helpers.ts", "TypeScript", ["react"]),
  file("web/app.tsx", "TypeScript", ["./utils/helpers", "@/lib/api", "../README"]),
  file("src/lib/api.ts", "TypeScript"),
  file("setup.py", "Python", ["src.main"]),
];

test("Python imports resolve from the importing file, not by stem anywhere", () => {
  const g = buildGraphData(fixture);
  const edges = g.edges.map((e) => `${e.from} -> ${e.to}`);
  assert.ok(edges.includes("src/main.py -> src/utils/helpers.py"));
  assert.ok(!edges.some((e) => e.startsWith("src/main.py -> web/")), "no cross-language stem match");
  assert.ok(edges.includes("src/main.py -> src/models.py"), "dotted import with a class name");
  assert.ok(edges.includes("src/utils/helpers.py -> src/models.py"), "relative import climbs a package");
  assert.ok(edges.includes("setup.py -> src/main.py"));
});

test("JS/TS imports: relative paths, the @/ alias, extensions; packages give no edge", () => {
  const edges = buildGraphData(fixture).edges.map((e) => `${e.from} -> ${e.to}`);
  assert.ok(edges.includes("web/app.tsx -> web/utils/helpers.ts"));
  assert.ok(edges.includes("web/app.tsx -> src/lib/api.ts"));
  assert.ok(!edges.some((e) => e.startsWith("web/utils/helpers.ts")), "react is external");
  assert.equal(edges.length, 6);
});

test("unresolvable and out-of-repo imports give no edge", () => {
  const known = new Set(["a.py", "b/c.ts"]);
  assert.equal(resolveImport("b/c.ts", "../../x", "TypeScript", known), null);
  assert.equal(resolveImport("a.py", "nowhere.mod", "Python", known), null);
  assert.equal(resolveImport("a.py", "a", "Go", known), null);
  assert.equal(resolveImport("pkg/a.py", "...x", "Python", known), null);
});

test("the graph reports when it is capped", () => {
  const many = Array.from({ length: 130 }, (_, i) => file(`d/f${i}.py`, "Python"));
  const g = buildGraphData(many);
  assert.equal(g.files.length, 120);
  assert.equal(g.totalFiles, 130);
  assert.equal(g.capped, true);
  assert.equal(buildGraphData(fixture).capped, false);
});

test("directory count equals Chat's (files at the root count no directory)", () => {
  const g = buildGraphData(fixture);
  assert.deepEqual(g.directories.sort(), ["src", "web"]);
  assert.equal(g.directories.length, summarizeRepoFiles(fixture).topDirs.length);
});

test("nested projects: Python packages and the @/ alias resolve from the nearest root", () => {
  const nested = [
    file("backend/app/api/routes.py", "Python", ["app.services.db.connect", "fastapi"]),
    file("backend/app/services/db.py", "Python"),
    file("frontend/web/src/app/chat/page.tsx", "TypeScript", ["@/lib/api/client", "@/components/Box"]),
    file("frontend/web/src/lib/api/client.ts", "TypeScript"),
    file("frontend/web/src/components/Box/index.tsx", "TypeScript"),
  ];
  const edges = buildGraphData(nested).edges.map((e) => `${e.from} -> ${e.to}`);
  assert.deepEqual(edges.sort(), [
    "backend/app/api/routes.py -> backend/app/services/db.py",
    "frontend/web/src/app/chat/page.tsx -> frontend/web/src/components/Box/index.tsx",
    "frontend/web/src/app/chat/page.tsx -> frontend/web/src/lib/api/client.ts",
  ]);
});
