"use client";

import { useState, useEffect, useCallback } from "react";
import type { ReactNode } from "react";
import { motion } from "framer-motion";
import {
  ChevronDown,
  ChevronRight,
  FileCode2,
  Folder,
  RefreshCw,
} from "lucide-react";

import { scanRepo } from "@/lib/api/client";
import { buildTree, type ExplorerFile, type FileNode } from "@/lib/fileTree";
import { cn } from "@/lib/utils/cn";

type FileExplorerProps = {
  onSelect?: (file: ExplorerFile) => void;
  /** Extra control shown in the header (e.g. a repository switcher). */
  headerAction?: ReactNode;
  className?: string;
};

const ACTIVE_REPO_KEY = "codemind_active_repo";

function TreeNode({
  node,
  depth = 0,
  onSelect,
}: {
  node: FileNode;
  depth?: number;
  onSelect?: (file: ExplorerFile) => void;
}) {
  const [open, setOpen] = useState(depth < 1);

  if (node.type === "file" && node.file) {
    const file = node.file;
    return (
      <button
        type="button"
        onClick={() => onSelect?.(file)}
        title={file.path}
        className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-sm transition hover:bg-surface-variant text-on-surface"
        style={{ paddingLeft: `${depth * 12 + 8}px` }}
      >
        <FileCode2 size={14} className="shrink-0 text-on-surface-variant" />
        <span className="truncate font-mono text-xs">{node.name}</span>
        {file.language && (
          <span className="ml-auto shrink-0 text-[10px] text-on-surface-variant">
            {file.language.slice(0, 2).toUpperCase()}
          </span>
        )}
      </button>
    );
  }

  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-sm text-on-surface hover:bg-surface-variant"
        style={{ paddingLeft: `${depth * 12 + 8}px` }}
      >
        {open ? (
          <ChevronDown size={14} className="shrink-0 text-primary" />
        ) : (
          <ChevronRight size={14} className="shrink-0 text-on-surface-variant" />
        )}
        <Folder size={14} className="shrink-0 text-secondary" />
        <span className="truncate font-mono text-xs">{node.name}</span>
      </button>
      {open &&
        node.children?.map((child, i) => (
          <TreeNode key={`${child.name}-${i}`} node={child} depth={depth + 1} onSelect={onSelect} />
        ))}
    </div>
  );
}

export default function FileExplorer({ onSelect, headerAction, className }: FileExplorerProps) {
  const [panelOpen, setPanelOpen] = useState(false);
  const [tree, setTree] = useState<FileNode[]>([]);
  // Read after mount (not during render) so server and client HTML match (CM-094),
  // and follow repo switches made anywhere in the app (CM-088).
  const [repoName, setRepoName] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sync = () => setRepoName(localStorage.getItem(ACTIVE_REPO_KEY) || null);
    queueMicrotask(sync);
    const onChange = (e: Event) => setRepoName((e as CustomEvent<string>).detail || null);
    window.addEventListener("codemind-active-repo-change", onChange);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("codemind-active-repo-change", onChange);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const fetchTree = useCallback(async (name: string) => {
    setLoading(true);
    setError(null);
    setTree([]);
    try {
      const data = await scanRepo(name);
      setTree(buildTree(data.files ?? []));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not load files.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (repoName) {
      queueMicrotask(() => fetchTree(repoName));
    } else {
      queueMicrotask(() => {
        setTree([]);
        setError(null);
      });
    }
  }, [repoName, fetchTree]);

  return (
    <>
      <button
        type="button"
        onClick={() => setPanelOpen((o) => !o)}
        className="flex items-center gap-2 m-2 rounded-lg px-3 py-2 text-sm text-on-surface-variant hover:bg-surface-variant lg:hidden"
      >
        <Folder size={16} />
        Explorer
      </button>

      <section
        className={cn(
          "w-72 shrink-0 flex-col border-r border-outline-variant bg-surface-container-lowest",
          panelOpen ? "flex" : "hidden",
          "lg:flex",
          className
        )}
      >
        <div className="flex items-center justify-between border-b border-outline-variant p-3">
          <div className="min-w-0">
            <h2 className="font-mono text-xs uppercase tracking-widest text-on-surface-variant">
              Explorer
            </h2>
            <p className="mt-0.5 truncate font-mono text-xs text-primary">
              {repoName ?? "no repo"}
            </p>
          </div>
          <div className="flex items-center gap-1">
            {repoName && (
              <button
                type="button"
                onClick={() => fetchTree(repoName)}
                disabled={loading}
                className="rounded p-1.5 text-on-surface-variant hover:text-primary transition"
                aria-label="Refresh"
              >
                <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
              </button>
            )}
            {headerAction}
            <button
              type="button"
              onClick={() => setPanelOpen(false)}
              className="rounded p-1.5 text-on-surface-variant hover:text-primary lg:hidden"
              aria-label="Close explorer"
            >
              <ChevronDown size={14} />
            </button>
          </div>
        </div>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="flex-1 space-y-0.5 overflow-y-auto p-2"
        >
          {loading && (
            <p className="px-2 py-4 text-center text-xs text-on-surface-variant">
              Loading file tree...
            </p>
          )}
          {error && (
            <p className="px-2 py-4 text-center text-xs text-tertiary">{error}</p>
          )}
          {!loading && !error && tree.length === 0 && (
            <p className="px-2 py-4 text-center text-xs text-on-surface-variant">
              {repoName
                ? "No supported source files found in this repository."
                : "No active repository. Add one in Repositories."}
            </p>
          )}
          {!loading &&
            tree.map((node, i) => (
              <TreeNode key={`${node.name}-${i}`} node={node} onSelect={onSelect} />
            ))}
        </motion.div>
      </section>
    </>
  );
}
