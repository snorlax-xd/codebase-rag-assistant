// Browser-only preferences (decision D3): saved to localStorage as soon as they change, no
// Save button. Everything else on the Settings page is the backend's read-only config.

export const PREFERENCES_KEY = "codemind_preferences";
export const PREFERENCES_EVENT = "codemind-preferences-change";

export const FONT_SIZES = [12, 13, 14, 16, 18, 20] as const;

export type Preferences = {
  editorFontSize: number; // Monaco editor font size in px
  chatHistory: boolean; // save Chat sessions to History (answers and source references only)
};

export const DEFAULT_PREFERENCES: Preferences = { editorFontSize: 13, chatHistory: true };

type StorageLike = Pick<Storage, "getItem" | "setItem">;

/** Stored preferences, each value checked; anything invalid falls back to its default. */
export function parsePreferences(raw: string | null): Preferences {
  let value: Partial<Preferences> = {};
  try {
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) value = parsed as Partial<Preferences>;
  } catch {
    // corrupt JSON: defaults
  }
  return {
    editorFontSize: (FONT_SIZES as readonly number[]).includes(value.editorFontSize as number)
      ? (value.editorFontSize as number)
      : DEFAULT_PREFERENCES.editorFontSize,
    chatHistory: typeof value.chatHistory === "boolean" ? value.chatHistory : DEFAULT_PREFERENCES.chatHistory,
  };
}

export function readPreferences(storage: Pick<Storage, "getItem"> = localStorage): Preferences {
  try {
    return parsePreferences(storage.getItem(PREFERENCES_KEY));
  } catch {
    return { ...DEFAULT_PREFERENCES };
  }
}

/** Merge, validate, store and announce the change to every open page. */
export function updatePreferences(patch: Partial<Preferences>, storage: StorageLike = localStorage): Preferences {
  const next = parsePreferences(JSON.stringify({ ...readPreferences(storage), ...patch }));
  try {
    storage.setItem(PREFERENCES_KEY, JSON.stringify(next));
  } catch {
    // storage full or blocked: the change applies to this page only
  }
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent<Preferences>(PREFERENCES_EVENT, { detail: next }));
  }
  return next;
}
