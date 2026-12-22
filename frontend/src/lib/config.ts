export const BACKEND_ORIGIN = (
  process.env.BACKEND_ORIGIN ?? "http://localhost:8000"
).replace(/\/$/, "");

export const BACKEND_BASE_PATH = (
  process.env.BACKEND_BASE_PATH ?? "/api/v1"
).replace(/\/$/, "");

export const APP_URL = (process.env.NEXT_PUBLIC_APP_URL ?? "http://localhost:3000").replace(
  /\/$/,
  "",
);

export const COOKIE_SECURE = process.env.COOKIE_SECURE === "true";
export const COOKIE_SAME_SITE =
  process.env.COOKIE_SAME_SITE === "strict" ? "strict" : "lax";

// The client portal uses live API data but remains preview-gated in production.
// Hidden in production by default; enable explicitly with NEXT_PUBLIC_PREVIEW_PAGES_ENABLED=true.
export const PREVIEW_PAGES_ENABLED =
  process.env.NODE_ENV !== "production" ||
  process.env.NEXT_PUBLIC_PREVIEW_PAGES_ENABLED === "true";

export const ACCESS_COOKIE = "sa_access";
export const REFRESH_COOKIE = "sa_refresh";
export const CSRF_COOKIE = "sa_csrf";

export const SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7;

export function backendUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  const normalized = path.startsWith("/") ? path : `/${path}`;
  if (normalized.startsWith("/health")) return `${BACKEND_ORIGIN}${normalized}`;
  return `${BACKEND_ORIGIN}${BACKEND_BASE_PATH}${normalized}`;
}
