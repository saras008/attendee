import { CSRF_COOKIE } from "@/lib/config";
import { toQueryString } from "@/lib/utils";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  params?: Record<string, unknown>;
  json?: unknown;
  form?: FormData;
  binary?: Blob;
  asBlob?: boolean;
}

function readCsrfCookie(): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${CSRF_COOKIE}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : "";
}

function backendPath(path: string): string {
  const normalized = path.replace(/^\/+/, "");
  return `/api/backend/${normalized}`;
}

function formatValidationIssues(detail: unknown): string | null {
  if (!Array.isArray(detail)) return null;
  const issues = detail
    .filter((item): item is { loc?: unknown; msg?: string } => Boolean(item) && typeof item === "object")
    .map((item) => {
      const loc = Array.isArray(item.loc)
        ? item.loc.filter((part) => part !== "body" && part !== "query" && part !== "path").join(".")
        : "";
      const msg = item.msg ?? "Invalid value";
      return loc ? `${loc}: ${msg}` : msg;
    })
    .filter(Boolean);
  return issues.length ? issues.join("; ") : null;
}

async function parseError(response: Response): Promise<string> {
  const text = await response.text().catch(() => "");
  try {
    const body = JSON.parse(text) as { error?: string; detail?: unknown; message?: string; errors?: unknown };
    if (typeof body.error === "string" && body.error) {
      const issues = formatValidationIssues(body.errors ?? body.detail);
      return issues && body.error === "Validation error" ? `Validation error: ${issues}` : body.error;
    }
    if (typeof body.detail === "string" && body.detail) {
      const issues = formatValidationIssues((body as { errors?: unknown }).errors);
      return issues && body.detail === "Validation error" ? `Validation error: ${issues}` : body.detail;
    }
    const issues = formatValidationIssues(body.detail);
    if (issues) return `Validation error: ${issues}`;
    if (typeof body.message === "string" && body.message) return body.message;
  } catch {
    // Plain-text error.
  }
  return text.slice(0, 300) || `Request failed (${response.status})`;
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const { params, json, form, binary, asBlob, headers: incomingHeaders, ...rest } = options;
  const headers = new Headers(incomingHeaders);
  const method = (rest.method ?? "GET").toUpperCase();

  if (method !== "GET" && method !== "HEAD") {
    headers.set("x-csrf-token", readCsrfCookie());
  }
  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  if (!headers.has("Accept")) headers.set("Accept", "application/json");

  let body: BodyInit | undefined;
  if (binary) body = binary;
  else if (form) body = form;
  else if (json !== undefined) body = JSON.stringify(json);

  const url = `${backendPath(path)}${toQueryString(params ?? {})}`;
  const response = await fetch(url, {
    ...rest,
    method,
    headers,
    body,
    credentials: "same-origin",
    cache: "no-store",
  });

  if (response.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("sa:unauthorized"));
    throw new ApiError("Session expired", 401);
  }

  if (!response.ok) {
    const code = response.status === 409
      ? await response.clone().json().then(body => body?.code).catch(() => undefined)
      : undefined;
    const message = await parseError(response);
    if (response.status === 503 && message.includes("Pemeliharaan database") && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("sa:maintenance"));
    }
    throw new ApiError(message, response.status, code);
  }
  if (response.status === 204) return undefined as T;

  if (asBlob) return (await response.blob()) as T;
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }
  return (await response.text()) as T;
}

export const api = {
  get: <T>(path: string, options?: ApiRequestOptions) =>
    apiRequest<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, json?: unknown, options?: ApiRequestOptions) =>
    apiRequest<T>(path, { ...options, method: "POST", json }),
  patch: <T>(path: string, json?: unknown, options?: ApiRequestOptions) =>
    apiRequest<T>(path, { ...options, method: "PATCH", json }),
  put: <T>(path: string, json?: unknown, options?: ApiRequestOptions) =>
    apiRequest<T>(path, { ...options, method: "PUT", json }),
  delete: <T>(path: string, options?: ApiRequestOptions) =>
    apiRequest<T>(path, { ...options, method: "DELETE" }),
};

export async function apiDownload(path: string, params: Record<string, unknown>, filename: string) {
  const response = await fetch(`${backendPath(path)}${toQueryString(params)}`, {
    method: "GET",
    credentials: "same-origin",
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(await parseError(response), response.status);
  saveBlob(await response.blob(), filename);
}

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function sessionRequest<T>(path: string, options?: ApiRequestOptions): Promise<T> {
  return fetch(path, {
    ...options,
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      ...(options?.method && options.method !== "GET"
        ? { "x-csrf-token": readCsrfCookie() }
        : {}),
      ...options?.headers,
    },
  }).then(async (response) => {
    if (!response.ok) throw new ApiError(await parseError(response), response.status);
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  });
}
