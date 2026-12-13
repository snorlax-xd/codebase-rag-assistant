"use client";

import { useMemo, useState, useEffect, useCallback } from "react";
import { motion } from "framer-motion";
import { ChevronRight, Clock, MessageSquare, Trash2, RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";

import { parseHistory } from "@/lib/chatHistory";
import AppShell from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const HISTORY_KEY = "codemind_chat_history";
const SESSION_KEY = "codemind_current_session_id";

type ChatSession = {
  id: string;
  title: string;
  repo: string;
  timestamp: number;
  messageCount: number;
  preview: string;
};

function isChatSession(value: unknown): value is ChatSession {
  if (!value || typeof value !== "object") return false;
  const session = value as Partial<ChatSession>;
  return (
    typeof session.id === "string" &&
    typeof session.title === "string" &&
    typeof session.timestamp === "number"
  );
}

function loadHistory(): ChatSession[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    if (!raw) return [];
    // Strip retrieved code from sessions saved by older versions and apply the caps (CM-041).
    const cleaned = parseHistory(raw);
    const cleanedJson = JSON.stringify(cleaned);
    if (cleanedJson !== raw) localStorage.setItem(HISTORY_KEY, cleanedJson);
    return cleaned
      .filter(isChatSession)
      .map((session) => ({
        id: session.id,
        title: session.title || "Untitled session",
        repo: session.repo || "",
        timestamp: session.timestamp,
        messageCount: Number.isFinite(session.messageCount)
          ? session.messageCount
          : 0,
        preview: session.preview || "",
      }))
      .sort((a, b) => b.timestamp - a.timestamp);
  } catch {
    localStorage.removeItem(HISTORY_KEY);
    return [];
  }
}

function formatTime(timestamp: number): string {
  const diff = Math.max(0, Date.now() - timestamp);
  const mins = Math.floor(diff / 60000);
  const hours = Math.floor(diff / 3600000);
  const days = Math.floor(diff / 86400000);

  if (mins < 1) return "Just now";
  if (mins < 60) return `${mins}m ago`;
  if (hours < 24) return `${hours}h ago`;
  if (days === 1) return "Yesterday";
  return `${days} days ago`;
}

function getGroupLabel(timestamp: number): string {
  const diff = Math.max(0, Date.now() - timestamp);
  const days = Math.floor(diff / 86400000);
  if (days === 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return "This week";
  return "Older";
}

export default function HistoryPage() {
  const router = useRouter();
  const [sessions, setSessions] = useState<ChatSession[]>([]);

  // Load on mount — NOT just in useState initializer so we can also refresh
  const refresh = useCallback(() => {
    setSessions(loadHistory());
  }, []);

  useEffect(() => {
    queueMicrotask(refresh);
  }, [refresh]);

  // ── Listen for storage events from chat page saving sessions ──
  useEffect(() => {
    const handleStorage = () => refresh();
    window.addEventListener("storage", handleStorage);
    // Also listen for same-tab custom events (chat page fires window storage)
    return () => window.removeEventListener("storage", handleStorage);
  }, [refresh]);

  const groupedSessions = useMemo(() => {
    return sessions.reduce<Record<string, ChatSession[]>>((acc, session) => {
      const group = getGroupLabel(session.timestamp);
      if (!acc[group]) acc[group] = [];
      acc[group].push(session);
      return acc;
    }, {});
  }, [sessions]);

  // Deletes ask first and never leave the Chat page pointing at a deleted session (CM-093).
  const forgetCurrentIf = (ids: Set<string>) => {
    const current = localStorage.getItem(SESSION_KEY);
    if (current && ids.has(current)) localStorage.removeItem(SESSION_KEY);
  };

  const deleteSession = (session: ChatSession, event: React.MouseEvent) => {
    event.preventDefault();
    event.stopPropagation();
    if (!window.confirm(`Delete the session "${session.title}"? This cannot be undone.`)) return;
    setSessions((current) => {
      const updated = current.filter((s) => s.id !== session.id);
      localStorage.setItem(HISTORY_KEY, JSON.stringify(updated));
      return updated;
    });
    forgetCurrentIf(new Set([session.id]));
  };

  const clearAll = () => {
    if (!window.confirm(`Delete all ${sessions.length} saved sessions? This cannot be undone.`)) return;
    forgetCurrentIf(new Set(sessions.map((s) => s.id)));
    localStorage.removeItem(HISTORY_KEY);
    setSessions([]);
  };

  const openSession = (session: ChatSession) => {
    localStorage.setItem(SESSION_KEY, session.id);
    router.push("/chat");
  };

  const groupOrder = ["Today", "Yesterday", "This week", "Older"];

  return (
    <AppShell title="Session History">
      <div className="mx-auto max-w-3xl space-y-8 p-[var(--container-padding)]">

        {/* Header row with refresh button */}
        <div className="flex items-center justify-between">
          <p className="text-sm text-on-surface-variant">
            {sessions.length > 0
              ? `${sessions.length} session${sessions.length !== 1 ? "s" : ""} saved`
              : ""}
          </p>
          <div className="flex items-center gap-2">
          {sessions.length > 0 && (
            <button
              type="button"
              onClick={clearAll}
              className="flex items-center gap-1.5 rounded-lg border border-outline-variant px-3 py-1.5 text-xs text-on-surface-variant transition hover:border-tertiary/50 hover:text-tertiary"
            >
              <Trash2 size={12} />
              Clear all
            </button>
          )}
          <button
            type="button"
            onClick={refresh}
            className="flex items-center gap-1.5 rounded-lg border border-outline-variant px-3 py-1.5 text-xs text-on-surface-variant transition hover:border-primary hover:text-primary"
          >
            <RefreshCw size={12} />
            Refresh
          </button>
          </div>
        </div>

        {sessions.length === 0 ? (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            className="flex flex-col items-center gap-4 py-24 text-center"
          >
            <div className="flex h-14 w-14 items-center justify-center rounded-xl border border-outline-variant bg-surface-container-high">
              <MessageSquare size={24} className="text-on-surface-variant" />
            </div>
            <p className="text-lg font-medium text-on-surface">
              No chat history yet
            </p>
            <p className="text-sm text-on-surface-variant">
              Start a conversation in the Chat page and your sessions will
              appear here.
            </p>
            <Button variant="primary" onClick={() => router.push("/chat")}>
              Go to Chat
            </Button>
          </motion.div>
        ) : (
          groupOrder.map((group) => {
            const groupSessions = groupedSessions[group];
            if (!groupSessions?.length) return null;

            return (
              <section key={group}>
                <p className="mb-3 text-xs font-medium uppercase tracking-widest text-on-surface-variant">
                  {group}
                </p>
                <div className="space-y-3">
                  {groupSessions.map((session, index) => (
                    <motion.div
                      key={session.id}
                      initial={{ opacity: 0, x: -8 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: index * 0.05 }}
                    >
                      <Card
                        className="group flex cursor-pointer items-center justify-between p-4 transition hover:border-primary/40"
                        onClick={() => openSession(session)}
                      >
                        <div className="flex min-w-0 items-center gap-4">
                          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-surface-container-high text-primary">
                            <MessageSquare size={18} />
                          </div>
                          <div className="min-w-0">
                            <p className="truncate font-medium text-on-surface">
                              {session.title}
                            </p>
                            <p className="flex items-center gap-2 text-sm text-on-surface-variant">
                              <Clock size={12} />
                              {formatTime(session.timestamp)}
                              {session.repo && (
                                <>
                                  <span>·</span>
                                  <span className="truncate font-mono text-xs text-secondary">
                                    {session.repo}
                                  </span>
                                </>
                              )}
                            </p>
                            {session.preview && (
                              <p className="mt-0.5 truncate text-xs text-on-surface-variant">
                                {session.preview}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="ml-4 flex shrink-0 items-center gap-2">
                          <span className="font-mono text-xs text-on-surface-variant">
                            {session.messageCount} msgs
                          </span>
                          <button
                            type="button"
                            onClick={(e) => deleteSession(session, e)}
                            className="rounded p-1.5 text-on-surface-variant opacity-0 transition hover:bg-surface-variant hover:text-tertiary group-hover:opacity-100"
                            aria-label="Delete session"
                          >
                            <Trash2 size={14} />
                          </button>
                          <ChevronRight
                            size={16}
                            className="text-on-surface-variant"
                          />
                        </div>
                      </Card>
                    </motion.div>
                  ))}
                </div>
              </section>
            );
          })
        )}
      </div>
    </AppShell>
  );
}