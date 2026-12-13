// Map the backend's GET /index-status answer to what a repository card shows
// (CM-013 real status, CM-085 rejected key, CM-086 no more endless "Indexing").

export type IndexState = "queued" | "running" | "done" | "failed" | "unknown";

export type IndexStatus = {
  repo: string;
  state: IndexState;
  total_files?: number;
  processed_files?: number;
  indexed_chunks?: number;
  skipped_chunks?: number;
  secret_chunks?: number;
  skipped_files?: Record<string, number>;
  error?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
};

export type RepoIndexView = {
  status: "synced" | "indexing" | "error";
  progress?: number;
  lastSync: string;
  error?: string;
};

export const INDEX_POLL_MS = 2000;

function when(iso?: string | null): string {
  const date = iso ? new Date(iso) : new Date();
  return Number.isNaN(date.getTime()) ? new Date().toLocaleString() : date.toLocaleString();
}

export function repoViewFromStatus(s: IndexStatus): RepoIndexView {
  const total = s.total_files ?? 0;
  const processed = s.processed_files ?? 0;
  const indexed = s.indexed_chunks ?? 0;
  const skipped = s.skipped_chunks ?? 0;
  const withheld = s.secret_chunks ?? 0;

  switch (s.state) {
    case "queued":
      return { status: "indexing", progress: 0, lastSync: "Queued..." };
    case "running":
      if (total === 0) return { status: "indexing", progress: 0, lastSync: "Scanning files..." };
      return {
        status: "indexing",
        progress: total > 0 ? Math.round((processed / total) * 100) : 0,
        lastSync: `Indexing ${processed}/${total} files · ${indexed} chunks`,
      };
    case "done":
      if (indexed === 0) {
        return {
          status: "error",
          lastSync: when(s.finished_at),
          error: s.error || "Indexing finished but stored no chunks.",
        };
      }
      return {
        status: "synced",
        lastSync: `${when(s.finished_at)} · ${indexed} chunks${skipped ? `, ${skipped} skipped` : ""}${
          withheld ? `, ${withheld} withheld (possible secrets)` : ""
        }`,
      };
    case "failed":
      return {
        status: "error",
        lastSync: when(s.finished_at),
        error: s.error || "Indexing failed.",
      };
    default:
      return {
        status: "error",
        lastSync: "Unknown",
        error: "Indexing status unknown (the backend was restarted?). Re-index to refresh.",
      };
  }
}
