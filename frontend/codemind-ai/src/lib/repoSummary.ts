// Chat's "Repository Context" panel: file count, languages and top-level directories,
// each ranked by how many files they contain (CM-092). Shared path logic with the
// File Explorer so both describe the repo the same way.
import { relativeRepoPath } from "./fileTree.ts";

type ScanEntry = { file_name: string; path: string; language?: string };

export type RepoSummary = { fileCount: number; languages: string[]; topDirs: string[] };

function rankByCount(values: string[]): string[] {
  const counts = new Map<string, number>();
  values.forEach((v) => counts.set(v, (counts.get(v) ?? 0) + 1));
  return Array.from(counts.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([v]) => v);
}

export function summarizeRepoFiles(files: ScanEntry[]): RepoSummary {
  const languages = rankByCount(files.map((f) => f.language || "").filter(Boolean));
  const dirs = files
    .map((f) => relativeRepoPath(f.path).split("/"))
    .filter((parts) => parts.length > 1) // files at the repo root have no directory
    .map((parts) => parts[0]);
  return { fileCount: files.length, languages, topDirs: rankByCount(dirs) };
}
