// The one place the frontend reads its configuration (CM-050, CM-055).
//
// NEXT_PUBLIC_API_URL is the backend's base URL. Next.js inlines it into the bundle when
// the app is built (`next dev` reads it at start-up), so changing it needs a rebuild or a
// dev-server restart. Unset, the backend on this machine is used: http://localhost:8000.

export const DEFAULT_API_BASE_URL = "http://localhost:8000";

/** Trimmed, without a trailing slash; the default when the value is empty. */
export function normalizeApiBaseUrl(value: string | undefined): string {
  const trimmed = (value ?? "").trim().replace(/\/+$/, "");
  return trimmed || DEFAULT_API_BASE_URL;
}

export const API_BASE_URL = normalizeApiBaseUrl(process.env.NEXT_PUBLIC_API_URL);
