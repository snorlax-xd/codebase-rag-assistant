// Repository ids in the browser (CM-081). Same rules as backend/app/repo_paths.py:
// one component from [A-Za-z0-9._-], alphanumeric first, at most 141 characters, no "..",
// no trailing dot or space, no reserved Windows device name. An id from ?repo= or from
// localStorage is used only if it is valid AND in the saved repository list; anything
// else is ignored and announced with a visible notice.

export const ACTIVE_REPO_KEY = "codemind_active_repo";
export const REPOS_KEY = "codemind_repos";
export const ACTIVE_REPO_EVENT = "codemind-active-repo-change";
export const NOTICE_EVENT = "codemind-notice";

const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,140}$/;
const RESERVED = new Set([
  "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
  ...["COM", "LPT"].flatMap((d) => [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `${d}${n}`)),
]);

type StorageLike = Pick<Storage, "getItem">;

export type CheckedRepo = { id: string | null; rejected: string | null };

export function isValidRepoId(value: unknown): value is string {
  if (typeof value !== "string" || !ID_PATTERN.test(value)) return false;
  if (value.includes("..") || value.endsWith(".") || value.endsWith(" ")) return false;
  return !RESERVED.has(value.split(".", 1)[0].toUpperCase());
}

export function savedRepoIds(storage: StorageLike = localStorage): string[] {
  try {
    const parsed: unknown = JSON.parse(storage.getItem(REPOS_KEY) ?? "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed
      .map((r) => (r && typeof r === "object" ? (r as { name?: unknown }).name : undefined))
      .filter(isValidRepoId);
  } catch {
    return [];
  }
}

function shown(value: string): string {
  return value.length > 60 ? `${value.slice(0, 60)}…` : value;
}

/** Accept `value` only if it is a valid id and one of `known`. */
export function checkRepoId(value: string | null | undefined, known: string[]): CheckedRepo {
  if (!value) return { id: null, rejected: null };
  if (!isValidRepoId(value)) {
    return { id: null, rejected: `Ignored "${shown(value)}": not a valid repository id.` };
  }
  if (!known.includes(value)) {
    return {
      id: null,
      rejected: `Ignored "${shown(value)}": it is not in your repository list. Add it in Repositories first.`,
    };
  }
  return { id: value, rejected: null };
}

export function announce(message: string): void {
  window.dispatchEvent(new CustomEvent<string>(NOTICE_EVENT, { detail: message }));
}

/** Repository id carried by an ACTIVE_REPO_EVENT, accepted only if valid and saved. */
export function repoFromEvent(e: Event): string | null {
  return checkRepoId((e as CustomEvent<string>).detail, savedRepoIds()).id;
}

/** The active repository from localStorage, validated; a rejected value is removed. */
export function readActiveRepo(): string | null {
  const stored = localStorage.getItem(ACTIVE_REPO_KEY);
  const checked = checkRepoId(stored, savedRepoIds());
  if (checked.rejected) {
    localStorage.removeItem(ACTIVE_REPO_KEY);
    announce(checked.rejected);
  }
  return checked.id;
}

/** Make a saved repository the active one (or clear it with null) and tell every page. */
export function setActiveRepo(id: string | null): void {
  if (id === null) {
    localStorage.removeItem(ACTIVE_REPO_KEY);
    window.dispatchEvent(new CustomEvent<string>(ACTIVE_REPO_EVENT, { detail: "" }));
    return;
  }
  const checked = checkRepoId(id, savedRepoIds());
  if (!checked.id) {
    if (checked.rejected) announce(checked.rejected);
    return;
  }
  localStorage.setItem(ACTIVE_REPO_KEY, checked.id);
  window.dispatchEvent(new CustomEvent<string>(ACTIVE_REPO_EVENT, { detail: checked.id }));
}

// ── Repository URLs (CM-023, CM-087) ─────────────────────────────────────────
// Same rule as backend repo_paths.parse_github_url: https://github.com/<owner>/<repo>[.git][/]
// only. GitLab, SSH (git@github.com:...), other hosts, ports, credentials, queries and
// percent-encoding are rejected before any request is sent.

export const GITHUB_URL_HINT = "Only https://github.com/<owner>/<repo> URLs are supported.";

const OWNER_RE = /^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/;
const REPO_RE = /^[A-Za-z0-9._-]{1,100}$/;

export type CheckedUrl = { ok: true; url: string } | { ok: false; message: string };

/** Validate a GitHub https URL; `url` is the canonical form stored with the repository. */
export function checkGithubUrl(input: string): CheckedUrl {
  const url = input.trim();
  if (!url || /[^\x21-\x7E]/.test(url) || /[%\\?#@ ]/.test(url)) return { ok: false, message: GITHUB_URL_HINT };
  const match = /^https:\/\/github\.com(\/[^/]*\/[^/]*)\/?$/.exec(url);
  if (!match) return { ok: false, message: GITHUB_URL_HINT };
  const [, owner, rawName] = match[1].split("/");
  const name = rawName.endsWith(".git") ? rawName.slice(0, -4) : rawName;
  if (!OWNER_RE.test(owner) || !REPO_RE.test(name) || name === "." || name === ".." || name.endsWith(".")) {
    return { ok: false, message: GITHUB_URL_HINT };
  }
  return { ok: true, url: `https://github.com/${owner}/${name}` };
}

/** Stored URLs from before CM-086 lack the scheme ("github.com/o/r"); show them with it. */
export function withScheme(url: string): string {
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(url) || !url ? url : `https://${url}`;
}
