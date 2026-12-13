// Chat history in localStorage (CM-041, decision D4).
// Stored: questions, answers (capped) and, per retrieved source, its path, score label and
// language. Never stored: the retrieved code itself. Sessions saved by older versions are
// stripped the first time they are read. "Clear all" on the History page removes everything.

export const MAX_SESSIONS = 30;
export const MAX_MESSAGES = 40;
export const MAX_ANSWER_CHARS = 8000;
export const MAX_QUESTION_CHARS = 2000;
export const MAX_TOTAL_CHARS = 1_000_000;

export type StoredBlock = { filename: string; badge?: string; dep?: string; language: string; code: string };
export type StoredMessage = { role: "user" | "ai"; text: string; codeBlocks?: StoredBlock[]; error?: boolean };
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

function stripMessage(m: StoredMessage): StoredMessage {
  const out: StoredMessage = {
    role: m.role === "ai" ? "ai" : "user",
    text: clip(m.text, m.role === "ai" ? MAX_ANSWER_CHARS : MAX_QUESTION_CHARS),
  };
  if (m.error) out.error = true;
  if (Array.isArray(m.codeBlocks) && m.codeBlocks.length) {
    // Source references only: the code is left out on purpose (it can contain secrets).
    out.codeBlocks = m.codeBlocks.map((b) => ({
      filename: clip(b?.filename, 300),
      ...(b?.badge ? { badge: clip(b.badge, 40) } : {}),
      ...(b?.dep ? { dep: clip(b.dep, 40) } : {}),
      language: clip(b?.language, 40),
      code: "",
    }));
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
