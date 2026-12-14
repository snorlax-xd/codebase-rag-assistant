"use client";

import { useState, useCallback, useEffect } from "react";
import { motion } from "framer-motion";
import { ChevronDown, Network, Search, Sparkles, Terminal, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import AppShell from "@/components/layout/AppShell";
import FileExplorer from "@/components/layout/FileExplorer";
import type { ExplorerFile } from "@/lib/fileTree";
import { readActiveRepo, repoFromEvent, setActiveRepo as makeActive } from "@/lib/repoId";
import { Button } from "@/components/ui/button";
import SystemIndicator from "@/components/ui/SystemIndicator";
import { Card, GlassPanel } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { searchCode, getRepoFile } from "@/lib/api/client";
import { displayPath, lineLabel, scoreLabel, toSources, type Source } from "@/lib/sources";
import { cn } from "@/lib/utils/cn";

// ── Types ─────────────────────────────────────────────────────────────────────

// /search results have the same shape as Chat's sources (CM-089): path inside the repo,
// line range, score, whole piece.
type SearchResult = Source;

type StoredRepo = { name?: string; url?: string };

// ── Constants ─────────────────────────────────────────────────────────────────

const REPOS_KEY = "codemind_repos";

// ── Helpers ───────────────────────────────────────────────────────────────────

function loadStoredRepos(): StoredRepo[] {
  try {
    const raw = localStorage.getItem(REPOS_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed)
      ? parsed.filter((r: StoredRepo) => typeof r.name === "string" && r.name)
      : [];
  } catch {
    return [];
  }
}


// ── Main page ─────────────────────────────────────────────────────────────────

export default function SemanticSearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Repo switcher state
  const [activeRepo, setActiveRepoState] = useState<string>("");
  const [repos, setRepos] = useState<StoredRepo[]>([]);
  const [repoDropOpen, setRepoDropOpen] = useState(false);
  const [preview, setPreview] = useState<ExplorerFile | null>(null);
  const [previewState, setPreviewState] = useState<
    { status: "loading" } | { status: "error"; message: string } | { status: "ready"; content: string }
  >({ status: "loading" });

  // The file list has no content (CM-032): fetch the one file the user opened.
  const openPreview = async (file: ExplorerFile) => {
    setPreview(file);
    setPreviewState({ status: "loading" });
    if (!activeRepo) return;
    try {
      const data = await getRepoFile(activeRepo, file.path);
      setPreviewState({ status: "ready", content: data.content });
    } catch (err: unknown) {
      setPreviewState({ status: "error", message: err instanceof Error ? err.message : "Could not load the file." });
    }
  };

  const router = useRouter();

  // ── Sync active repo on mount and on changes ──
  useEffect(() => {
    queueMicrotask(() => {
      setActiveRepoState(readActiveRepo() ?? "");
      setRepos(loadStoredRepos());
    });

    const handleRepoChange = (e: Event) => {
      const newRepo = repoFromEvent(e) ?? "";
      setActiveRepoState(newRepo);
      setRepos(loadStoredRepos());
      // Clear results when switching repos
      setPreview(null);
      setResults([]);
      setSearched(false);
      setQuery("");
    };

    window.addEventListener("codemind-active-repo-change", handleRepoChange);
    return () =>
      window.removeEventListener("codemind-active-repo-change", handleRepoChange);
  }, []);

  const switchRepo = (repoName: string) => {
    makeActive(repoName);
    setActiveRepoState(readActiveRepo() ?? "");
    setRepoDropOpen(false);
    // Clear previous results
    setPreview(null);
    setResults([]);
    setSearched(false);
    setQuery("");
  };

  // ── Search ──
  const runSearch = useCallback(async (q: string) => {
    if (!q.trim()) return;
    setSearching(true);
    setError(null);
    setSearched(false);
    try {
      const repo = readActiveRepo();
      const data = await searchCode(q.trim(), repo);
      setResults(toSources(data.results));
      setSearched(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Search failed");
      setResults([]);
    } finally {
      setSearching(false);
    }
  }, []);

  // Enter follows the Search button's disabled state (CM-089): no search without a repository.
  const canSearch = !searching && query.trim().length > 0 && Boolean(activeRepo);
  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && canSearch) runSearch(query);
  };

  const clearSearch = () => {
    setQuery("");
    setResults([]);
    setSearched(false);
    setError(null);
  };

  const askAbout = (result: SearchResult) => {
    const where = [displayPath(result), lineLabel(result) && `lines ${lineLabel(result).slice(1)}`]
      .filter(Boolean)
      .join(" ");
    const q = `Explain ${result.name ? `${result.name} in ` : ""}${where} in ${activeRepo}`;
    localStorage.setItem("codemind_prefill_query", q);
    router.push("/chat");
  };

  const askAboutFile = (file: ExplorerFile) => {
    localStorage.setItem("codemind_prefill_query", `Explain ${file.path} in ${activeRepo}`);
    router.push("/chat");
  };

  const topScore = results.length > 0 ? scoreLabel(results[0]) : "";

  return (
    <AppShell title="CodeMind AI" showBrand fullBleed>
      <div className="flex min-h-0 flex-1 overflow-hidden">

        {/* ── Left: File Explorer (repo switcher in its header) ── */}
        <div className="flex flex-col border-r border-outline-variant/60">
          <FileExplorer
            onSelect={(file) => openPreview(file)}
            headerAction={
                <div className="relative shrink-0">
                  <button
                    type="button"
                    onClick={() => setRepoDropOpen((o) => !o)}
                    className="flex items-center gap-1 rounded-lg border border-outline-variant bg-surface-container-highest/80 px-2 py-1 font-mono text-xs text-on-surface-variant transition hover:border-primary/50"
                    title="Switch repository"
                  >
                    <Terminal size={11} className="text-secondary" />
                    <ChevronDown
                      size={11}
                      className={repoDropOpen ? "rotate-180 transition" : "transition"}
                    />
                  </button>

                  {repoDropOpen && (
                    <>
                      <div
                        className="fixed inset-0 z-[55]"
                        onClick={() => setRepoDropOpen(false)}
                      />
                      <div className="absolute right-0 top-8 z-[60] w-56 overflow-hidden rounded-xl border border-outline-variant bg-surface-container-low shadow-2xl">
                        <p className="px-3 py-2 font-mono text-[10px] uppercase tracking-widest text-on-surface-variant">
                          Switch Repository
                        </p>
                        {repos.length === 0 ? (
                          <p className="px-3 pb-3 text-xs text-on-surface-variant">
                            No repos added yet.
                          </p>
                        ) : (
                          repos.map((repo) => (
                            <button
                              key={repo.name}
                              type="button"
                              onClick={() => switchRepo(repo.name!)}
                              className={cn(
                                "flex w-full items-center gap-2 px-3 py-2 text-left text-sm transition hover:bg-surface-variant",
                                repo.name === activeRepo
                                  ? "text-primary"
                                  : "text-on-surface"
                              )}
                            >
                              <Terminal size={13} />
                              <span className="truncate">{repo.name}</span>
                              {repo.name === activeRepo && (
                                <span className="ml-auto h-1.5 w-1.5 rounded-full bg-secondary" />
                              )}
                            </button>
                          ))
                        )}
                      </div>
                    </>
                  )}
                </div>
            }
          />
        </div>

        {/* ── Main search section ── */}
        <section className="flex min-w-0 flex-1 flex-col overflow-y-auto bg-background p-[var(--container-padding)]">
          <div className="mx-auto w-full max-w-4xl space-y-6">

            {/* Search bar */}
            <div className="relative">
              <Search
                className="absolute left-4 top-1/2 -translate-y-1/2 text-on-surface-variant"
                size={20}
              />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={
                  activeRepo
                    ? `Search ${activeRepo} semantically...`
                    : "Select a repository, then search..."
                }
                className="h-14 pl-12 pr-24 text-base"
                autoFocus
              />
              <div className="absolute right-3 top-1/2 flex -translate-y-1/2 items-center gap-2">
                {query && (
                  <button
                    type="button"
                    onClick={clearSearch}
                    aria-label="Clear search"
                    className="rounded p-1 text-on-surface-variant hover:text-on-surface"
                  >
                    <X size={16} />
                  </button>
                )}
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => runSearch(query)}
                  disabled={!canSearch}
                >
                  Search
                </Button>
              </div>
            </div>

            {/* No repo warning */}
            {!activeRepo && (
              <p className="font-mono text-xs text-on-surface-variant">
                ↑ Select a repository from the explorer dropdown to enable search.
              </p>
            )}

            {/* File preview (File Explorer click) */}
            {preview && (
              <Card className="overflow-hidden">
                <div className="flex items-center justify-between border-b border-outline-variant bg-surface-container-high px-4 py-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="truncate font-mono text-sm font-bold text-on-surface">
                      {preview.path}
                    </span>
                    <span className="shrink-0 rounded bg-surface-variant px-1.5 py-0.5 font-mono text-xs text-on-surface-variant">
                      {preview.language}
                    </span>
                  </div>
                  <div className="ml-4 flex shrink-0 items-center gap-2">
                    <Button variant="ghost" size="sm" onClick={() => askAboutFile(preview)}>
                      <Sparkles size={14} />
                      Ask AI
                    </Button>
                    <button
                      type="button"
                      onClick={() => setPreview(null)}
                      className="rounded p-1 text-on-surface-variant hover:text-on-surface"
                      aria-label="Close preview"
                    >
                      <X size={16} />
                    </button>
                  </div>
                </div>
                <pre className="max-h-[28rem] overflow-auto p-4 font-mono text-sm leading-relaxed text-on-surface-variant">
                  {previewState.status === "loading"
                    ? "Loading file..."
                    : previewState.status === "error"
                      ? previewState.message
                      : previewState.content || "(empty file)"}
                </pre>
              </Card>
            )}

            {/* Status row */}
            {searching && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex flex-wrap items-center gap-4"
              >
                <SystemIndicator label="Retrieving semantic vectors..." />
              </motion.div>
            )}

            {/* Error */}
            {error && (
              <div className="rounded-lg border border-tertiary-container/30 bg-tertiary-container/10 p-4 font-mono text-sm text-tertiary">
                {error}
              </div>
            )}

            {/* Results summary */}
            {searched && !searching && (
              <div className="flex flex-wrap items-center justify-between gap-4">
                <p className="font-mono text-sm text-on-surface-variant">
                  {results.length} {results.length === 1 ? "RESULT" : "RESULTS"}
                  {topScore && ` | TOP SCORE: ${topScore}`}
                </p>
              </div>
            )}

            {/* Jump links to each result (one per piece, so keys stay unique: CM-089) */}
            {results.length > 0 && (
              <nav aria-label="Results" className="flex flex-wrap gap-2">
                {results.map((r, i) => (
                  <a
                    key={`${r.path}:${r.startLine ?? ""}:${i}`}
                    href={`#search-result-${i}`}
                    className="rounded border border-outline-variant bg-surface-container-high px-3 py-1 font-mono text-sm text-primary transition hover:border-primary"
                  >
                    {displayPath(r).split("/").pop()}
                    {lineLabel(r) && <span className="text-on-surface-variant"> {lineLabel(r)}</span>}{" "}
                    <span className="text-on-surface-variant">{scoreLabel(r)}</span>
                  </a>
                ))}
              </nav>
            )}

            {/* Result cards */}
            {results.map((hit, i) => (
              <motion.div
                key={`${hit.path}:${hit.startLine ?? ""}:${i}`}
                id={`search-result-${i}`}
                className="scroll-mt-4"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.06 }}
              >
                <Card className="overflow-hidden transition hover:border-primary/40">
                  <div className="flex items-center justify-between border-b border-outline-variant bg-surface-container-high px-4 py-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="truncate font-mono font-bold text-on-surface" title={displayPath(hit)}>
                        {displayPath(hit)}
                      </span>
                      {(lineLabel(hit) || hit.name) && (
                        <span className="shrink-0 font-mono text-xs text-on-surface-variant">
                          {[lineLabel(hit), hit.name].filter(Boolean).join(" · ")}
                        </span>
                      )}
                      {hit.language && (
                        <span className="shrink-0 rounded bg-surface-variant px-1.5 py-0.5 font-mono text-xs text-on-surface-variant">
                          {hit.language}
                        </span>
                      )}
                    </div>
                    <div className="ml-4 flex shrink-0 items-center gap-3">
                      <span className="font-mono text-xs text-primary" title="Similarity score from Qdrant (cosine)">
                        {scoreLabel(hit)}
                      </span>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => askAbout(hit)}
                      >
                        <Sparkles size={14} />
                        Ask AI
                      </Button>
                    </div>
                  </div>
                  {/* The whole piece (at most CHUNK_MAX_CHARS); scrolls instead of being cut. */}
                  <pre className="max-h-72 overflow-auto p-4 font-mono text-sm leading-relaxed text-on-surface-variant">
                    {hit.code}
                  </pre>
                </Card>
              </motion.div>
            ))}

            {/* Empty state */}
            {searched && results.length === 0 && !searching && (
              <div className="flex flex-col items-center gap-3 py-16 text-center">
                <Search size={32} className="text-on-surface-variant" />
                <p className="text-lg font-medium text-on-surface">No results found</p>
                <p className="text-sm text-on-surface-variant">
                  Try different keywords or make sure a repository is indexed
                  first.
                </p>
              </div>
            )}

            {/* Architecture CTA */}
            <Link href="/architecture">
              <Card className="group relative cursor-pointer overflow-hidden p-0 transition hover:border-primary/40">
                <div className="relative flex items-center justify-between p-6">
                  <div>
                    <h3 className="text-lg font-bold text-on-surface">
                      Explore Architecture
                    </h3>
                    <p className="mt-1 text-sm text-on-surface-variant">
                      Visualize your codebase dependencies and clusters.
                    </p>
                  </div>
                  <Network
                    className="text-primary transition group-hover:scale-110"
                    size={32}
                  />
                </div>
              </Card>
            </Link>
          </div>
        </section>

        {/* ── Right panel — relevant entities ── */}
        <aside className="hidden w-72 shrink-0 flex-col border-l border-outline-variant bg-surface-container-low p-4 lg:flex">
          <p className="font-mono text-xs font-medium uppercase tracking-widest text-on-surface-variant">
            Relevant Entities
          </p>
          <div className="mt-4 space-y-3">
            {results.slice(0, 3).map((r, i) => (
              <Card key={`${r.path}:${r.startLine ?? ""}:${i}`} className="flex items-start gap-3 p-3">
                <span className="font-mono text-lg text-primary">▣</span>
                <div className="min-w-0">
                  <p className="truncate font-mono text-sm font-bold text-on-surface" title={displayPath(r)}>
                    {r.name || displayPath(r).split("/").pop()}
                  </p>
                  <p className="truncate text-xs text-on-surface-variant">
                    {[displayPath(r), lineLabel(r)].filter(Boolean).join(" ")}
                  </p>
                </div>
              </Card>
            ))}
            {results.length === 0 && (
              <p className="text-xs text-on-surface-variant">
                Run a search to see relevant entities here.
              </p>
            )}
          </div>

          <GlassPanel className="mt-6">
            <div className="mb-2 flex items-center gap-2 text-primary">
              <Sparkles size={16} />
              <span className="font-mono text-xs uppercase tracking-widest">
                AI Insight
              </span>
            </div>
            <p className="text-sm leading-relaxed text-on-surface-variant">
              {results.length > 0
                ? `Found ${results.length} semantic ${results.length === 1 ? "match" : "matches"}. Top match score: ${topScore}. Click "Ask AI" on any result for a detailed explanation.`
                : "Search your codebase to get AI-powered insights about the results."}
            </p>
          </GlassPanel>
        </aside>
      </div>
    </AppShell>
  );
}