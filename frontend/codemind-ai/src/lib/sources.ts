// Retrieved sources as /ask returns them, for Chat (CM-026 UI part, CM-027, CM-040).
// Every value shown comes from the backend: no fallback file name, language or score.

/** One entry of /ask `sources` or /search `results` (backend repo_service.format_source). */
export type ApiSource = {
  score?: number | null;
  file_name?: string | null;
  language?: string | null;
  repo_name?: string | null;
  path?: string | null;
  relative_path?: string | null;
  start_line?: number | null;
  end_line?: number | null;
  chunk_type?: string | null;
  chunk_name?: string | null;
  content?: string | null;
};

/** What Chat shows and History keeps (History keeps it with `code` emptied). */
export type Source = {
  path: string; // inside the repository, "/" separators; "" when the backend sent none
  language: string; // backend language name ("Python", "C++", ...); "" when unknown
  score?: number;
  startLine?: number;
  endLine?: number;
  name?: string; // function / class / method name of the piece, when known
  code: string;
};

function num(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function str(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function toSource(s: ApiSource): Source {
  const startLine = num(s.start_line);
  const endLine = num(s.end_line);
  const name = str(s.chunk_name);
  return {
    path: (str(s.relative_path) || str(s.path) || str(s.file_name)).replace(/\\/g, "/"),
    language: str(s.language),
    ...(num(s.score) !== undefined ? { score: num(s.score) } : {}),
    ...(startLine && startLine > 0 ? { startLine } : {}),
    ...(endLine && endLine > 0 ? { endLine } : {}),
    ...(name && name !== "module" ? { name } : {}),
    code: str(s.content),
  };
}

/** All sources the backend returned, in its order (best first). */
export function toSources(list: unknown): Source[] {
  return Array.isArray(list) ? list.filter((s) => s && typeof s === "object").map((s) => toSource(s as ApiSource)) : [];
}

/** "L12–40", "L7", or "" when the range is unknown. */
export function lineLabel(s: Pick<Source, "startLine" | "endLine">): string {
  if (!s.startLine) return "";
  return s.endLine && s.endLine !== s.startLine ? `L${s.startLine}–${s.endLine}` : `L${s.startLine}`;
}

/** Cosine similarity as returned by Qdrant, three decimals; "" when unknown. */
export function scoreLabel(s: Pick<Source, "score">): string {
  return s.score === undefined ? "" : s.score.toFixed(3);
}

export function displayPath(s: Pick<Source, "path">): string {
  return s.path || "(file name not returned)";
}

// Backend language names (file_service.SUPPORTED_EXTENSIONS) → Monaco language ids
// (monaco-editor 0.58). Languages Monaco has no grammar for are shown as plain text.
const MONACO_LANGUAGES: Record<string, string> = {
  Python: "python",
  JavaScript: "javascript",
  TypeScript: "typescript",
  Java: "java",
  "C++": "cpp",
  C: "c",
  "C/C++ Header": "cpp",
  "C++ Header": "cpp",
  Go: "go",
  Rust: "rust",
  HTML: "html",
  CSS: "css",
  SCSS: "scss",
  JSON: "json",
  Markdown: "markdown",
  YAML: "yaml",
  TOML: "ini",
  XML: "xml",
  Gradle: "plaintext",
  Kotlin: "kotlin",
};

export function monacoLanguage(language: string): string {
  return MONACO_LANGUAGES[language] ?? "plaintext";
}
