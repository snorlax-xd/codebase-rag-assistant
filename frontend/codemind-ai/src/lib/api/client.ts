import type { Health } from "@/lib/health";
import type { IndexStatus } from "@/lib/indexing";

import { API_BASE_URL } from "../config.ts"; // relative: also loaded by the Node test runner

// One entry of GET /repo-files: no file content (CM-032). Content comes from getRepoFile().
export type ScannedFile = {
  file_name: string;
  language: string;
  path: string; // "repositories/<repo id>/<relative path>", "/" separators
  size: number;
  lines: number;
  imports: string[];
};

export type RepoFile = { path: string; language: string; size: number; content: string };

function withRepoParam(url: string, repoName?: string | null) {
  if (!repoName) return url;
  return `${url}&repo_name=${encodeURIComponent(repoName)}`;
}

type ValidationIssue = { loc?: (string | number)[]; msg?: string };

/** Readable message for a failed response: JSON `detail` (string or FastAPI 422 list),
 *  else the plain-text body, else the HTTP status. Never throws while reading the body. */
export async function errorFromResponse(res: Response): Promise<Error> {
  const text = await res.text().catch(() => "");
  let detail: unknown = undefined;
  let errorId: unknown = undefined;
  try {
    const body = JSON.parse(text) as { detail?: unknown; error_id?: unknown };
    detail = body?.detail;
    errorId = body?.error_id;
  } catch {
    // not JSON: plain-text bodies (Host / Origin checks) are used as they are
  }

  if (typeof detail === "string" && detail.trim()) {
    // CM-009: the backend returns a generic message plus an id that matches its log entry.
    return new Error(typeof errorId === "string" && errorId ? `${detail} (error id ${errorId})` : detail);
  }
  if (Array.isArray(detail) && detail.length) {
    const parts = (detail as ValidationIssue[]).map((d) => {
      const loc = d.loc ?? [];
      // FastAPI puts the location kind first ("query", "body", ...); the field name follows.
      const where = (["query", "body", "path", "header"].includes(String(loc[0])) ? loc.slice(1) : loc).join(".");
      return where ? `${where}: ${d.msg ?? "invalid"}` : d.msg ?? "invalid";
    });
    return new Error(parts.join("; "));
  }
  if (text.trim() && detail === undefined) return new Error(text.trim());
  return new Error(`Request failed with status ${res.status}`);
}

export async function askQuestion(
  query: string,
  repoName?: string | null,
  signal?: AbortSignal
) {
  // Every question is scoped to one repository (CM-010); the UI never searches all repos.
  if (!repoName) throw new Error("Select a repository first.");
  const res = await fetch(withRepoParam(`${API_BASE_URL}/ask?query=${encodeURIComponent(query)}`, repoName), {
    signal,
  });
  if (!res.ok) throw await errorFromResponse(res);
  return res.json();
}

export async function searchCode(query: string, repoName?: string | null) {
  // Every question is scoped to one repository (CM-010); the UI never searches all repos.
  if (!repoName) throw new Error("Select a repository first.");
  const res = await fetch(
    withRepoParam(`${API_BASE_URL}/search?query=${encodeURIComponent(query)}`, repoName)
  );
  if (!res.ok) throw await errorFromResponse(res);
  return res.json();
}

export type CloneResult = { status: "cloned" | "already_exists"; repo_id: string };

export async function cloneRepo(repoUrl: string): Promise<CloneResult> {
  const res = await fetch(
    `${API_BASE_URL}/clone-repo?repo_url=${encodeURIComponent(repoUrl)}`,
    { method: "POST" }
  );
  if (!res.ok) throw await errorFromResponse(res);
  return res.json();
}

export async function indexRepo(repoName: string) {
  const res = await fetch(
    `${API_BASE_URL}/index-repo?repo_name=${encodeURIComponent(repoName)}`,
    { method: "POST" }
  );
  if (!res.ok) throw await errorFromResponse(res);
  return res.json();
}

export async function listRepoFiles(repoName: string) {
  const res = await fetch(`${API_BASE_URL}/repo-files?repo_name=${encodeURIComponent(repoName)}`);
  if (!res.ok) throw await errorFromResponse(res);
  return res.json() as Promise<{
    repository: string;
    total_files: number;
    files: ScannedFile[];
    skipped: { path: string; reason: string }[];
  }>;
}

/** One file's content, validated and with secrets redacted by the backend (CM-032). */
export async function getRepoFile(repoName: string, relativePath: string): Promise<RepoFile> {
  const res = await fetch(
    `${API_BASE_URL}/repo-file?repo_name=${encodeURIComponent(repoName)}&path=${encodeURIComponent(relativePath)}`
  );
  if (!res.ok) throw await errorFromResponse(res);
  return res.json() as Promise<RepoFile>;
}


export async function getIndexStatus(repoName: string): Promise<IndexStatus> {
  const res = await fetch(`${API_BASE_URL}/index-status?repo_name=${encodeURIComponent(repoName)}`);
  if (!res.ok) throw await errorFromResponse(res);
  return res.json() as Promise<IndexStatus>;
}

export type ConfigEntry = { group: string; label: string; env: string; value: string | number | boolean };
export type EffectiveConfig = { gemini_key_configured: boolean; settings: ConfigEntry[] };

/** The backend's settings in effect, without secrets (decision D3). */
export async function getConfig(): Promise<EffectiveConfig> {
  const res = await fetch(`${API_BASE_URL}/config`, { cache: "no-store" });
  if (!res.ok) throw await errorFromResponse(res);
  return res.json() as Promise<EffectiveConfig>;
}

/** Backend readiness (CM-045): never calls Gemini, safe to poll. */
export async function getHealth(): Promise<Health> {
  const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
  if (!res.ok) throw await errorFromResponse(res);
  return res.json() as Promise<Health>;
}
