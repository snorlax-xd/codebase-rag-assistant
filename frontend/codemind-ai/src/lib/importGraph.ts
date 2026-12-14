// Architecture graph data (CM-091): which shown file imports which, resolved per language
// relative to the importing file, plus directory counts shared with Chat's summary.
//
// JavaScript/TypeScript: "./x", "../x" relative to the importing file's directory; "@/x"
// (the common Next.js / Vite alias) as "<nearest src/ above the file>/x", else "src/x";
// with the usual extensions and index files. Bare package names ("react") are external.
// Python: "pkg.mod" / "pkg.mod.Name" looked up from the importing file's directory and then
// each directory above it (nearest first, so "backend/app/api/x.py" importing "app.db"
// finds "backend/app/db.py"), then "src/"; leading dots climb from the file's package.
// A trailing name that is not a module (a class or function) is dropped and the module
// before it is tried. Imports that match no file of the repository give no edge.

import { relativeRepoPath } from "./fileTree.ts";

export const MAX_GRAPH_FILES = 120;

type GraphFile = { path: string; file_name: string; language: string; imports?: string[] };

export type ImportEdge = { from: string; to: string }; // repo-relative paths

const JS_LANGS = new Set(["JavaScript", "TypeScript"]);
const JS_SUFFIXES = ["", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", "/index.ts", "/index.tsx", "/index.js", "/index.jsx"];

function dirname(path: string): string {
  const i = path.lastIndexOf("/");
  return i < 0 ? "" : path.slice(0, i);
}

/** Join and normalise "a/b" + "../c" -> "a/c"; null when it climbs above the repo root. */
function joinPath(base: string, rel: string): string | null {
  const out: string[] = base ? base.split("/") : [];
  for (const part of rel.split("/")) {
    if (!part || part === ".") continue;
    if (part === "..") {
      if (!out.length) return null;
      out.pop();
    } else {
      out.push(part);
    }
  }
  return out.join("/");
}

/** The file's directory and every directory above it, nearest first, ending with "". */
function ancestors(from: string): string[] {
  const out: string[] = [];
  for (let dir = dirname(from); ; dir = dirname(dir)) {
    out.push(dir);
    if (!dir) return out;
  }
}

/** "a/b/src/app/x.tsx" -> "a/b/src"; no src/ above the file -> "src". */
function aliasRoot(from: string): string {
  const parts = from.split("/");
  const i = parts.lastIndexOf("src", parts.length - 2);
  return i >= 0 ? parts.slice(0, i + 1).join("/") : "src";
}

function resolveJs(from: string, target: string, known: Set<string>): string | null {
  let base: string | null;
  if (target.startsWith("./") || target.startsWith("../") || target === "." || target === "..") {
    base = joinPath(dirname(from), target);
  } else if (target.startsWith("@/")) {
    base = joinPath(aliasRoot(from), target.slice(2));
  } else {
    return null; // package import
  }
  if (base === null) return null;
  for (const suffix of JS_SUFFIXES) {
    const candidate = `${base}${suffix}`;
    if (candidate && known.has(candidate)) return candidate;
  }
  return null;
}

function pythonModuleFile(dir: string, parts: string[], known: Set<string>): string | null {
  // Longest module path first: "a.b.C" tries a/b/C.py, a/b/C/__init__.py, then a/b.py, ...
  for (let n = parts.length; n >= 1; n--) {
    const rel = joinPath(dir, parts.slice(0, n).join("/"));
    if (rel === null) continue;
    for (const candidate of [`${rel}.py`, `${rel}/__init__.py`]) {
      if (known.has(candidate)) return candidate;
    }
  }
  return null;
}

function resolvePython(from: string, target: string, known: Set<string>): string | null {
  const dots = target.match(/^\.+/)?.[0].length ?? 0;
  const parts = target.slice(dots).split(".").filter(Boolean);
  if (dots > 0) {
    let dir: string | null = dirname(from);
    for (let i = 1; i < dots && dir !== null; i++) dir = dir ? dirname(dir) : null;
    if (dir === null) return null;
    if (!parts.length) {
      const init = dir ? `${dir}/__init__.py` : "__init__.py";
      return known.has(init) ? init : null;
    }
    return pythonModuleFile(dir, parts, known);
  }
  if (!parts.length) return null;
  for (const root of [...ancestors(from), "src"]) {
    const hit = pythonModuleFile(root, parts, known);
    if (hit) return hit;
  }
  return null;
}

/** The repository file `target` (as /repo-files lists it) refers to, or null. */
export function resolveImport(from: string, target: string, language: string, known: Set<string>): string | null {
  if (JS_LANGS.has(language)) return resolveJs(from, target, known);
  if (language === "Python") return resolvePython(from, target, known);
  return null;
}

export type GraphData = {
  files: { path: string; name: string; language: string; directory: string }[];
  edges: ImportEdge[];
  directories: string[]; // top-level directories of the shown files; root files have none
  totalFiles: number;
  capped: boolean;
};

export function topDirectoryOf(relPath: string): string | null {
  const parts = relPath.split("/").filter(Boolean);
  return parts.length > 1 ? parts[0] : null;
}

export function buildGraphData(all: GraphFile[], maxFiles = MAX_GRAPH_FILES): GraphData {
  const shown = all.slice(0, maxFiles).map((f) => ({
    path: relativeRepoPath(f.path),
    name: f.file_name,
    language: f.language,
    imports: f.imports ?? [],
  }));
  const known = new Set(shown.map((f) => f.path));
  const edges: ImportEdge[] = [];
  const seen = new Set<string>();
  for (const f of shown) {
    for (const target of f.imports) {
      const to = resolveImport(f.path, target, f.language, known);
      const key = `${f.path}->${to}`;
      if (!to || to === f.path || seen.has(key)) continue;
      seen.add(key);
      edges.push({ from: f.path, to });
    }
  }
  const directories = Array.from(
    new Set(shown.map((f) => topDirectoryOf(f.path)).filter((d): d is string => d !== null))
  );
  return {
    files: shown.map(({ path, name, language }) => ({ path, name, language, directory: topDirectoryOf(path) ?? "" })),
    edges,
    directories,
    totalFiles: all.length,
    capped: all.length > shown.length,
  };
}
