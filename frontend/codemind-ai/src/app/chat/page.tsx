"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { motion } from "framer-motion";
import {
  Send,
  Sparkles,
  Plus,
  GitBranch,
  Layers,
  FileCode,
  AlertCircle,
  RefreshCw,
  User,
} from "lucide-react";

import CodeEditor from "@/components/features/CodeEditor";
import AppShell from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import SystemIndicator from "@/components/ui/SystemIndicator";
import { Card, GlassPanel } from "@/components/ui/card";
import { askQuestion, listRepoFiles, type ScannedFile } from "@/lib/api/client";
import { summarizeRepoFiles } from "@/lib/repoSummary";
import { capHistory, parseHistory } from "@/lib/chatHistory";
import { readPreferences } from "@/lib/preferences";
import { modelNames, summarizeHealth } from "@/lib/health";
import { displayPath, lineLabel, monacoLanguage, scoreLabel, toSources, type Source } from "@/lib/sources";
import { useHealth } from "@/lib/useHealth";
import {
  announce,
  checkRepoId,
  readActiveRepo,
  repoFromEvent,
  savedRepoIds,
  setActiveRepo as makeActive,
} from "@/lib/repoId";

// ── Types ─────────────────────────────────────────────────────────────────────

type Message = {
  role: "user" | "ai";
  text: string;
  /** Every source /ask returned, best first (CM-026); `code` is "" once saved to History. */
  sources?: Source[];
  /** The request failed; text is the error message (CM-092). */
  error?: boolean;
};

// ── Constants ─────────────────────────────────────────────────────────────────

const HISTORY_KEY = "codemind_chat_history";
const SESSION_KEY = "codemind_current_session_id";
// The backend gives up after ASK_DEADLINE_SECONDS (40 s) and answers 504; the UI waits a
// little longer so that the backend, not the browser, ends a slow request (CM-028).
const ASK_TIMEOUT_MS = 45000;
const CONTEXT_PANEL_KEY = "codemind_chat_context_panel";

// ── Session helpers ───────────────────────────────────────────────────────────

type ChatSession = {
  id: string;
  title: string;
  repo: string;
  timestamp: number;
  messageCount: number;
  preview: string;
  messages?: Message[];
};

function saveSession(sessionId: string, messages: Message[], repoName: string) {
  if (!sessionId) return;
  // Chat history can be switched off in Settings (decision D3).
  if (!readPreferences().chatHistory) return;
  try {
    const userMessages = messages.filter((m) => m.role === "user");
    // Failed replies alone do not make a History session (CM-092).
    const aiMessages = messages.filter((m) => m.role === "ai" && !m.error);
    if (userMessages.length === 0 || aiMessages.length === 0) return;

    const session: ChatSession = {
      id: sessionId,
      title:
        userMessages[0].text.slice(0, 60) +
        (userMessages[0].text.length > 60 ? "..." : ""),
      repo: repoName,
      timestamp: Date.now(),
      messageCount: messages.length,
      preview:
        aiMessages.at(-1)?.text.slice(0, 100) || "",
      messages,
    };

    const history = parseHistory(localStorage.getItem(HISTORY_KEY)) as ChatSession[];
    const idx = history.findIndex((s) => s.id === sessionId);
    if (idx >= 0) {
      history[idx] = session;
    } else {
      history.unshift(session);
    }
    // Answers and source references only, never retrieved code; capped (CM-041).
    localStorage.setItem(HISTORY_KEY, JSON.stringify(capHistory(history)));
    // Notify other tabs / history page
    window.dispatchEvent(new Event("storage"));
  } catch {
    // silently fail
  }
}

function generateSessionId(): string {
  return `session_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
}

// ── Sub-components ────────────────────────────────────────────────────────────

function UserMessage({ text }: { text: string }) {
  return (
    <div className="flex items-start gap-3">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-outline-variant bg-surface-container-highest">
        <User size={14} className="text-on-surface-variant" aria-label="You" />
      </div>
      <p className="pt-1 text-sm text-on-surface">{text}</p>
    </div>
  );
}

function LoadingMessage() {
  return (
    <div className="flex items-start gap-3">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-outline-variant bg-primary/10">
        <Sparkles size={14} className="animate-pulse text-primary" />
      </div>
      <div className="flex items-center gap-2 pt-2">
        {[0, 1, 2].map((i) => (
          <motion.span
            key={i}
            className="h-2 w-2 rounded-full bg-primary"
            animate={{ opacity: [0.3, 1, 0.3] }}
            transition={{ duration: 1.2, repeat: Infinity, delay: i * 0.2 }}
          />
        ))}
        <span className="ml-1 text-xs text-on-surface-variant">
          Retrieving context and generating answer...
        </span>
      </div>
    </div>
  );
}

function SourceList({
  sources,
  active,
  onSelect,
}: {
  sources: Source[];
  active: number;
  onSelect: (index: number) => void;
}) {
  return (
    <ol className="divide-y divide-outline-variant/60" aria-label="Retrieved sources">
      {sources.map((src, i) => (
        <li key={`${src.path}:${src.startLine ?? ""}:${i}`}>
          <button
            type="button"
            onClick={() => onSelect(i)}
            aria-current={active === i}
            className={`flex w-full items-center gap-3 px-3 py-2 text-left font-mono text-xs transition hover:bg-surface-variant/60 ${
              active === i ? "bg-surface-container-highest text-primary" : "text-on-surface"
            }`}
          >
            <span className="w-5 shrink-0 text-on-surface-variant">{i + 1}.</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate" title={displayPath(src)}>
                {displayPath(src)}
              </span>
              {(lineLabel(src) || src.name) && (
                <span className="block truncate text-[10px] text-on-surface-variant">
                  {[lineLabel(src), src.name].filter(Boolean).join(" · ")}
                </span>
              )}
            </span>
            {scoreLabel(src) && (
              <span className="shrink-0 text-secondary" title="Similarity score from Qdrant (cosine)">
                {scoreLabel(src)}
              </span>
            )}
          </button>
        </li>
      ))}
    </ol>
  );
}

function AiMessage({ message }: { message: Message }) {
  const [activeIndex, setActiveIndex] = useState(0);
  const sources = message.sources ?? [];
  const active = sources[activeIndex];

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-outline-variant bg-primary/10">
          <Sparkles size={14} className="text-primary" />
        </div>

        <div className="min-w-0 flex-1 space-y-4">
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-on-surface">
            {message.text}
          </p>

          {sources.length > 0 ? (
            <Card className="overflow-hidden">
              <p className="border-b border-outline-variant bg-surface-container-high px-3 py-2 font-mono text-[10px] uppercase tracking-widest text-on-surface-variant">
                Retrieved sources ({sources.length})
              </p>
              <SourceList sources={sources} active={activeIndex} onSelect={setActiveIndex} />
              {active?.code ? (
                <div className="h-64 border-t border-outline-variant">
                  <CodeEditor
                    value={active.code}
                    language={monacoLanguage(active.language)}
                    path={`${active.path || "source"}#${activeIndex}`}
                    firstLine={active.startLine ?? 1}
                  />
                </div>
              ) : (
                <p className="border-t border-outline-variant p-4 text-sm text-on-surface-variant">
                  Retrieved code is not kept in your history. Ask again to see it.
                </p>
              )}
            </Card>
          ) : (
            <p className="text-xs text-on-surface-variant">No sources were returned for this answer.</p>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

function ErrorMessage({
  text,
  onRetry,
  disabled,
}: {
  text: string;
  onRetry: () => void;
  disabled: boolean;
}) {
  return (
    <div className="flex items-start gap-3">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-tertiary-container/40 bg-tertiary-container/10">
        <AlertCircle size={14} className="text-tertiary" />
      </div>
      <div className="flex flex-1 flex-wrap items-center justify-between gap-3 rounded-lg border border-tertiary-container/30 bg-tertiary-container/10 px-4 py-3">
        <p className="font-mono text-sm text-tertiary">{text}</p>
        <Button variant="ghost" size="sm" onClick={onRetry} disabled={disabled}>
          <RefreshCw size={14} />
          Retry
        </Button>
      </div>
    </div>
  );
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string>("");
  const [activeRepo, setActiveRepo] = useState<string>("");

  // Sidebar state — real data from /scan-repo
  const [repoFiles, setRepoFiles] = useState<ScannedFile[]>([]);
  const [repoLoading, setRepoLoading] = useState(false);
  const [repoError, setRepoError] = useState<string | null>(null);
  const [contextOpen, setContextOpen] = useState(true);
  const healthState = useHealth();
  const health = summarizeHealth(healthState);
  const models = modelNames(healthState);

  const bottomRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<boolean>(false);

  // ── Load repo scan data for the sidebar ──
  const loadRepoData = useCallback(async (repo: string) => {
    if (!repo) return;
    setRepoLoading(true);
    setRepoError(null);
    try {
      const data = await listRepoFiles(repo);
      setRepoFiles(data.files ?? []);
    } catch (err: unknown) {
      setRepoFiles([]);
      setRepoError(err instanceof Error ? err.message : "Could not read the repository.");
    } finally {
      setRepoLoading(false);
    }
  }, []);

  // ── On mount: sync repo, load prefill, restore or start session ──
  useEffect(() => {
    abortRef.current = false;

    const init = () => {
      setContextOpen(localStorage.getItem(CONTEXT_PANEL_KEY) !== "closed");
      const storedRepo = readActiveRepo() ?? "";
      setActiveRepo(storedRepo);
      if (storedRepo) loadRepoData(storedRepo);

      // Prefill from "Ask AI" on semantic search
      const prefill = localStorage.getItem("codemind_prefill_query");
      if (prefill) {
        localStorage.removeItem("codemind_prefill_query");
        setInput(prefill);
      }

      // Try to restore a session if one was clicked from history
      const activeSessionId = localStorage.getItem(SESSION_KEY);
      if (activeSessionId) {
        try {
          const history = parseHistory(localStorage.getItem(HISTORY_KEY)) as ChatSession[];
          const session = history.find((s) => s.id === activeSessionId);

          if (session?.messages?.length) {
            setSessionId(activeSessionId);
            setMessages(session.messages);
            const sessionRepo = checkRepoId(session.repo, savedRepoIds());
            if (sessionRepo.rejected) announce(sessionRepo.rejected);
            if (sessionRepo.id) {
              makeActive(sessionRepo.id);
              setActiveRepo(sessionRepo.id);
              loadRepoData(sessionRepo.id);
            }
            return; // Don't generate a new session — we're restoring
          }
        } catch {
          localStorage.removeItem(SESSION_KEY);
        }
      }

      // Fresh session
      const newId = generateSessionId();
      localStorage.setItem(SESSION_KEY, newId);
      setSessionId(newId);
    };

    queueMicrotask(init);

    const syncRepo = (e: Event) => {
      const newRepo = repoFromEvent(e) ?? "";
      setActiveRepo(newRepo);
      loadRepoData(newRepo);
    };

    window.addEventListener("codemind-active-repo-change", syncRepo);

    return () => {
      window.removeEventListener("codemind-active-repo-change", syncRepo);
      abortRef.current = true;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Auto-scroll ──
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  // ── Save to history after every AI response ──
  useEffect(() => {
    if (!sessionId || messages.length === 0) return;
    const hasAi = messages.some((m) => m.role === "ai");
    const hasUser = messages.some((m) => m.role === "user");
    if (hasAi && hasUser) {
      saveSession(sessionId, messages, activeRepo);
    }
  }, [messages, sessionId, activeRepo]);

  // Prefill requested while Chat is already open (Topbar file menu, CM-090).
  useEffect(() => {
    const onPrefill = () => {
      const prefill = localStorage.getItem("codemind_prefill_query");
      if (prefill) {
        localStorage.removeItem("codemind_prefill_query");
        setInput(prefill);
      }
    };
    window.addEventListener("codemind-prefill", onPrefill);
    return () => window.removeEventListener("codemind-prefill", onPrefill);
  }, []);

  const toggleContext = useCallback(() => {
    setContextOpen((open) => {
      localStorage.setItem(CONTEXT_PANEL_KEY, open ? "closed" : "open");
      return !open;
    });
  }, []);

  const startNewChat = useCallback(() => {
    setMessages([]);
    setInput("");
    setIsLoading(false);
    const newId = generateSessionId();
    setSessionId(newId);
    localStorage.setItem(SESSION_KEY, newId);
  }, []);

  // Ask the backend and append the answer (or an error bubble) for userText.
  const ask = async (userText: string) => {
    setIsLoading(true);
    abortRef.current = false;

    let timeout: ReturnType<typeof setTimeout> | undefined;

    try {
      const controller = new AbortController();
      timeout = setTimeout(() => controller.abort(), ASK_TIMEOUT_MS);
      const repoName = readActiveRepo();
      const data = await askQuestion(userText, repoName, controller.signal);

      if (abortRef.current) return;

      const sources = toSources(data.sources);

      setMessages((prev) => [
        ...prev,
        {
          role: "ai",
          text: data.answer ?? "No answer returned.",
          sources,
        },
      ]);
    } catch (err: unknown) {
      if (abortRef.current) return;
      const msg =
        err instanceof DOMException && err.name === "AbortError"
          ? "No answer within 45 seconds. Gemini may be slow or rate limited; try again or ask a narrower question."
          : err instanceof TypeError
            ? "Cannot reach the backend. Is it running? (audit/local/status.ps1)"
            : err instanceof Error
              ? err.message
              : "Could not reach backend.";
      setMessages((prev) => [
        ...prev,
        { role: "ai", text: msg, error: true },
      ]);
    } finally {
      if (timeout) clearTimeout(timeout);
      if (!abortRef.current) setIsLoading(false);
    }
  };

  const send = async () => {
    if (!input.trim() || isLoading) return;
    const userText = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: userText }]);
    await ask(userText);
  };

  // Re-ask the question that produced the error at errorIndex (CM-092).
  const retry = (errorIndex: number) => {
    if (isLoading) return;
    const question = messages
      .slice(0, errorIndex)
      .reverse()
      .find((m) => m.role === "user")?.text;
    if (!question) return;
    setMessages((prev) => prev.filter((_, i) => i !== errorIndex));
    ask(question);
  };

  const lastSources = messages.filter((m) => m.role === "ai" && m.sources?.length).at(-1)?.sources ?? [];

  // ── Derive sidebar data from real scan (ranked by file count) ──
  const summary = summarizeRepoFiles(repoFiles);
  const techStack = summary.languages.slice(0, 8);
  const topDirs = summary.topDirs.slice(0, 5);

  const repoSummary = activeRepo
    ? repoLoading
      ? "Loading repository info..."
      : repoError
        ? `Could not read the repository: ${repoError}`
        : repoFiles.length > 0
          ? `${repoFiles.length} files across ${summary.topDirs.length} top-level directories. Primary languages: ${techStack.slice(0, 3).join(", ") || "unknown"}.`
          : "No supported source files found in this repository."
    : "Select or add a repository to generate a summary.";

  return (
    <AppShell
      title="Code Intelligence Chat"
      showRepoPills
      showContextButton
      contextOpen={contextOpen}
      onToggleContext={toggleContext}
      fullBleed
    >
      <div className="flex min-h-0 flex-1 overflow-hidden">

        {/* ── Main chat column ── */}
        <section className="flex min-w-0 flex-1 flex-col bg-background">
          <div className="flex-1 overflow-y-auto px-[var(--container-padding)] py-8">
            <div className="mx-auto max-w-3xl space-y-8">

              {/* Empty state */}
              {messages.length === 0 && !isLoading && (
                <motion.div
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="flex flex-col items-center gap-4 py-24 text-center"
                >
                  <div className="flex h-14 w-14 items-center justify-center rounded-xl border border-outline-variant bg-surface-container-high">
                    <Sparkles size={24} className="text-primary" />
                  </div>
                  <p className="text-xl font-semibold text-on-surface">
                    Ask about your codebase
                  </p>
                  <p className="max-w-md text-sm text-on-surface-variant">
                    {activeRepo
                      ? `Chatting with ${activeRepo}. Ask about its architecture, functions, bugs, or patterns.`
                      : "Index a repository first, then ask questions about its architecture, functions, bugs, or patterns."}
                  </p>
                  <div className="mt-2 flex flex-wrap justify-center gap-2">
                    {[
                      "What classes are defined?",
                      "Explain the main entry point",
                      "Find all functions that use self",
                    ].map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        onClick={() => setInput(suggestion)}
                        className="rounded-full border border-outline-variant px-4 py-2 text-sm text-on-surface-variant transition hover:border-primary hover:text-primary"
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                </motion.div>
              )}

              {messages.map((m, i) =>
                m.role === "user" ? (
                  <UserMessage key={i} text={m.text} />
                ) : m.error ? (
                  <ErrorMessage key={i} text={m.text} onRetry={() => retry(i)} disabled={isLoading} />
                ) : (
                  <AiMessage key={i} message={m} />
                )
              )}
              {isLoading && <LoadingMessage />}
              <div ref={bottomRef} />
            </div>
          </div>

          {/* ── Input bar ── */}
          <div className="border-t border-outline-variant/60 bg-surface-container-low/90 p-4 backdrop-blur-xl">
            <div className="mx-auto max-w-3xl">
              <div className="mb-2 flex flex-wrap items-center gap-4 font-mono text-xs text-on-surface-variant">
                <SystemIndicator
                  label={isLoading ? "Generating answer..." : health.label}
                  variant={isLoading ? "primary" : health.variant}
                  className="mr-2"
                />
                {!isLoading && health.variant === "tertiary" && (
                  <span className="text-tertiary" role="status">
                    {health.detail}
                  </span>
                )}
                {models.generation && (
                  <span className="flex items-center gap-1.5" title="Generation model reported by /health">
                    <span className="h-1.5 w-1.5 rounded-full bg-secondary" />
                    {models.generation}
                  </span>
                )}
                {models.embedding && (
                  <span title="Embedding model reported by /health">{models.embedding}</span>
                )}
                {messages.length > 0 && (
                  <button
                    type="button"
                    onClick={startNewChat}
                    className="ml-auto flex items-center gap-1 rounded border border-outline-variant px-2 py-0.5 text-[10px] uppercase tracking-widest text-on-surface-variant transition hover:border-primary hover:text-primary"
                  >
                    <Plus size={10} />
                    New Chat
                  </button>
                )}
              </div>

              <div className="flex items-end gap-3 rounded-xl border border-outline-variant/80 bg-surface-container-lowest/90 p-3 shadow-[0_0_32px_rgba(128,131,255,0.08)] backdrop-blur-md transition focus-within:border-primary/60 focus-within:shadow-[0_0_40px_rgba(128,131,255,0.15)] focus-within:ring-1 focus-within:ring-primary/40">
                <textarea
                  rows={2}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      send();
                    }
                  }}
                  placeholder={
                    isLoading
                      ? "Waiting for response..."
                      : activeRepo
                        ? `Ask about ${activeRepo}...`
                        : "Ask about your codebase..."
                  }
                  disabled={isLoading}
                  className="flex-1 resize-none bg-transparent text-sm text-on-surface outline-none placeholder:text-on-surface-variant disabled:opacity-50"
                />
                <Button
                  variant="primary"
                  size="icon"
                  onClick={send}
                  disabled={isLoading || !input.trim()}
                  className="shrink-0"
                >
                  <Send size={18} />
                </Button>
              </div>
            </div>
          </div>
        </section>

        {/* ── Right sidebar — real repo data ── */}
        {contextOpen && (
        <aside id="chat-context-panel" className="hidden w-80 shrink-0 flex-col border-l border-outline-variant/60 bg-surface-container-low/80 backdrop-blur-xl xl:flex">
          <div className="border-b border-outline-variant p-4">
            <p className="font-mono text-xs uppercase tracking-widest text-on-surface-variant">
              Repository Context
            </p>
            {activeRepo && (
              <p className="mt-1 truncate font-mono text-sm text-primary">
                {activeRepo}
              </p>
            )}
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto p-4">

            {/* Summary — derived from real scan */}
            <Card className="p-3">
              <div className="mb-2 flex items-center gap-2">
                <GitBranch size={13} className="text-secondary" />
                <p className="font-mono text-xs uppercase tracking-widest text-on-surface-variant">
                  Repository Summary
                </p>
              </div>
              <p className="text-sm leading-relaxed text-on-surface-variant">
                {repoSummary}
              </p>
              {repoFiles.length > 0 && (
                <div className="mt-3 grid grid-cols-2 gap-2">
                  <div className="rounded bg-surface-container-high p-2 text-center">
                    <p className="font-mono text-lg font-bold text-primary">
                      {repoFiles.length}
                    </p>
                    <p className="font-mono text-[10px] text-on-surface-variant">
                      FILES
                    </p>
                  </div>
                  <div className="rounded bg-surface-container-high p-2 text-center">
                    <p className="font-mono text-lg font-bold text-secondary">
                      {summary.topDirs.length}
                    </p>
                    <p className="font-mono text-[10px] text-on-surface-variant">
                      DIRS
                    </p>
                  </div>
                </div>
              )}
            </Card>

            {/* Tech stack — from real scan */}
            <GlassPanel animate={false}>
              <div className="mb-3 flex items-center gap-2">
                <Layers size={13} className="text-secondary" />
                <p className="font-mono text-xs uppercase tracking-widest text-on-surface-variant">
                  Tech Stack
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {techStack.length > 0 ? (
                  techStack.map((lang) => (
                    <span
                      key={lang}
                      className="rounded border border-outline-variant bg-surface-container-high px-2 py-1 font-mono text-xs text-primary"
                    >
                      {lang}
                    </span>
                  ))
                ) : (
                  <p className="text-sm text-on-surface-variant">
                    {activeRepo
                      ? repoLoading
                        ? "Loading..."
                        : repoError
                          ? "Not available."
                          : "No supported source files found."
                      : "Select a repository first."}
                  </p>
                )}
              </div>
            </GlassPanel>

            {/* Top directories */}
            {topDirs.length > 0 && (
              <Card className="p-3">
                <div className="mb-2 flex items-center gap-2">
                  <FileCode size={13} className="text-secondary" />
                  <p className="font-mono text-xs uppercase tracking-widest text-on-surface-variant">
                    Top Directories
                  </p>
                </div>
                <ul className="space-y-1">
                  {topDirs.map((dir) => (
                    <li
                      key={dir}
                      className="flex items-center gap-2 font-mono text-xs text-on-surface-variant"
                    >
                      <span className="h-1 w-1 rounded-full bg-secondary" />
                      {dir}
                    </li>
                  ))}
                </ul>
              </Card>
            )}

            {/* Sources of the last answer */}
            {lastSources.length > 0 && (
              <Card className="p-3">
                <p className="mb-2 font-mono text-xs uppercase tracking-widest text-on-surface-variant">
                  Last answer&apos;s sources
                </p>
                <ul className="space-y-1.5 font-mono text-xs">
                  {lastSources.map((src, i) => (
                    <li key={`${src.path}:${src.startLine ?? ""}:${i}`} className="flex gap-2 text-on-surface-variant">
                      <span className="min-w-0 flex-1 truncate text-on-surface" title={displayPath(src)}>
                        {displayPath(src)}
                        {lineLabel(src) && <span className="text-on-surface-variant"> {lineLabel(src)}</span>}
                      </span>
                      {scoreLabel(src) && <span className="shrink-0 text-secondary">{scoreLabel(src)}</span>}
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        </aside>
        )}
      </div>
    </AppShell>
  );
}