// Chat history in localStorage (CM-041, decision D4).
// Stored: questions, answers (capped) and, per retrieved source, its path, line range, score,
// language and piece name. Never stored: the retrieved code itself. Sessions saved by older
// versions (codeBlocks) are converted and stripped the first time they are read.
// "Clear all" on the History page removes everything.
import type { Source } from "./sources.ts";

export const MAX_SESSIONS = 30;
export const MAX_MESSAGES = 40;
export const MAX_ANSWER_CHARS = 8000;
export const MAX_QUESTION_CHARS = 2000;
export const MAX_TOTAL_CHARS = 1_000_000;
export const MAX_SOURCES = 20;

/** Format written before Section C (read only, converted to `sources`). */
export type LegacyBlock = { filename?: string; badge?: string; dep?: string; language?: string; code?: string };
export type StoredMessage = {
  role: "user" | "ai";
  text: string;
  sources?: Source[];
  codeBlocks?: LegacyBlock[];
  error?: boolean;
};
export type StoredSession = {
  id: string;
  title: string;
  repo: string;
  timestamp: number;
  messageCount: number;
  preview: string;
  messages?: StoredMessage[];
};

function clip(text: unknown, max: number): string {
  const s = typeof text === "string" ? text : "";
  return s.length > max ? `${s.slice(0, max)}…` : s;
}

function fromLegacy(b: LegacyBlock): Source {
  const score = Number.parseFloat(String(b?.dep ?? "").replace("Score: ", ""));
  return {
    path: typeof b?.filename === "string" ? b.filename : "",
    language: typeof b?.language === "string" ? b.language : "",
    ...(Number.isFinite(score) && score > 0 ? { score } : {}),
    code: "",
  };
}

function stripMessage(m: StoredMessage): StoredMessage {
  const out: StoredMessage = {
    role: m.role === "ai" ? "ai" : "user",
    text: clip(m.text, m.role === "ai" ? MAX_ANSWER_CHARS : MAX_QUESTION_CHARS),
  };
  if (m.error) out.error = true;
  const sources: Source[] = Array.isArray(m.sources)
    ? m.sources
    : Array.isArray(m.codeBlocks)
      ? m.codeBlocks.map(fromLegacy)
      : [];
  if (sources.length) {
    // Source references only: the code is left out on purpose (it can contain secrets).
    out.sources = sources.slice(0, MAX_SOURCES).map((src) => {
      const kept: Source = { path: clip(src?.path, 300), language: clip(src?.language, 40), code: "" };
      if (typeof src?.score === "number" && Number.isFinite(src.score)) kept.score = src.score;
      if (Number.isInteger(src?.startLine)) kept.startLine = src.startLine;
      if (Number.isInteger(src?.endLine)) kept.endLine = src.endLine;
      if (src?.name) kept.name = clip(src.name, 120);
      return kept;
    });
  }
  return out;
}

function isSession(value: unknown): value is StoredSession {
  if (!value || typeof value !== "object") return false;
  const s = value as Partial<StoredSession>;
  return typeof s.id === "string" && typeof s.title === "string" && typeof s.timestamp === "number";
}

/** Apply every cap; newest sessions first (the caller keeps that order). */
export function capHistory(sessions: StoredSession[]): StoredSession[] {
  const kept = sessions.filter(isSession).slice(0, MAX_SESSIONS).map((s) => {
    const messages = Array.isArray(s.messages) ? s.messages.slice(-MAX_MESSAGES).map(stripMessage) : undefined;
    return {
      id: s.id,
      title: clip(s.title, 80),
      repo: clip(s.repo, 200),
      timestamp: s.timestamp,
      messageCount: typeof s.messageCount === "number" ? s.messageCount : messages?.length ?? 0,
      preview: clip(s.preview, 120),
      ...(messages ? { messages } : {}),
    };
  });
  while (kept.length > 1 && JSON.stringify(kept).length > MAX_TOTAL_CHARS) kept.pop();
  return kept;
}

/** Read the stored JSON (any version) and return capped, code-free sessions. */
export function parseHistory(raw: string | null): StoredSession[] {
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? capHistory(parsed as StoredSession[]) : [];
  } catch {
    return [];
  }
}
