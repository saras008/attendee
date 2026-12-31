import type { NextRequest } from "next/server";

import { DEVICE_COOKIE, type TokenPair } from "@/lib/auth/cookies";
import { ACCESS_COOKIE, REFRESH_COOKIE, backendUrl } from "@/lib/config";

export interface UpstreamResult {
  status: number;
  contentType: string | null;
  contentDisposition: string | null;
  body: ArrayBuffer | ReadableStream<Uint8Array>;
  refreshedTokens?: TokenPair;
}

const HOP_BY_HOP_HEADERS = new Set([
  "authorization",
  "connection",
  "content-length",
  "cookie",
  "host",
  "origin",
  "referer",
  "sec-fetch-dest",
  "sec-fetch-mode",
  "sec-fetch-site",
  "upgrade",
  "x-csrf-token",
  "x-device-bff-key",
]);

function forwardHeaders(request: NextRequest, token?: string): Headers {
  const headers = new Headers();
  for (const [key, value] of request.headers.entries()) {
    if (HOP_BY_HOP_HEADERS.has(key.toLowerCase())) continue;
    headers.set(key, value);
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return headers;
}

async function requestBody(request: NextRequest): Promise<BodyInit | undefined> {
  if (request.method === "GET" || request.method === "HEAD") return undefined;
  const contentType = request.headers.get("content-type") ?? "";
  if (contentType.includes("multipart/form-data") || contentType.includes("application/x-www-form-urlencoded")) {
    return request.formData();
  }
  return request.arrayBuffer();
}

async function readError(response: Response): Promise<string> {
  try {
    const text = await response.text();
    try {
      const body = JSON.parse(text) as { detail?: unknown };
      if (typeof body.detail === "string") return body.detail;
      if (Array.isArray(body.detail) && body.detail[0]) {
        const first = body.detail[0] as { msg?: string };
        return first.msg ?? "Upstream request failed";
      }
    } catch {
      // Non-JSON upstream response.
    }
    return text.slice(0, 300) || `Upstream request failed (${response.status})`;
  } catch {
    return `Upstream request failed (${response.status})`;
  }
}

export class UpstreamError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "UpstreamError";
  }
}

export async function refreshTokens(refreshToken: string, request: NextRequest): Promise<TokenPair> {
  const response = await fetch(backendUrl("/auth/refresh"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken, device_id: request.cookies.get(DEVICE_COOKIE)?.value }),
    cache: "no-store",
  });
  if (!response.ok) {
    throw new UpstreamError(await readError(response), response.status);
  }
  return (await response.json()) as TokenPair;
}

export async function callUpstream(
  request: NextRequest,
  pathWithQuery: string,
  options: { token?: string; attemptRefresh?: boolean } = {},
): Promise<UpstreamResult> {
  const url = backendUrl(pathWithQuery);
  const accessToken =
    options.token ?? request.cookies.get(ACCESS_COOKIE)?.value ?? undefined;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value ?? undefined;
  const method = request.method;

  const requestPayload = await requestBody(request);
  const send = async (token?: string) => {
    const headers = forwardHeaders(request, token);
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    return fetch(url, {
      method,
      headers,
      body: requestPayload,
      cache: "no-store",
    });
  };

  let response = await send(accessToken);
  let tokens: TokenPair | undefined;

  if (response.status === 401 && options.attemptRefresh !== false && refreshToken) {
    try {
      tokens = await refreshTokens(refreshToken, request);
      response = await send(tokens.access_token);
    } catch (error) {
      const status = error instanceof UpstreamError ? error.status : 401;
      throw new UpstreamError("Session expired", status);
    }
  }

  const contentDisposition = response.headers.get("content-disposition");
  const contentType = response.headers.get("content-type");
  if (response.ok && response.body && contentType === "application/octet-stream" &&
      pathWithQuery === "/admin/database-backups/download") {
    return { status: response.status, contentType, contentDisposition, body: response.body, refreshedTokens: tokens };
  }
  if (response.ok && response.body && contentType === "application/zip" &&
      (pathWithQuery.startsWith("/reports/photos/") || pathWithQuery.startsWith("/reports/backups/"))) {
    return { status: response.status, contentType, contentDisposition, body: response.body, refreshedTokens: tokens };
  }
  const body = await response.arrayBuffer();

  if (!response.ok) {
    // Preserve only the actionable identity warning, including any refreshed cookies.
    if (response.status === 409 && /^\/employees(?:\?|\/|$)/.test(pathWithQuery)) {
      const warning = await new Response(body).json().catch(() => null);
      if (warning?.code === "employee_identity_review" && typeof warning.detail === "string") {
        return {
          status: 409, contentDisposition: null, contentType: "application/json",
          body: new TextEncoder().encode(JSON.stringify({ error: warning.detail, code: warning.code })).buffer,
          refreshedTokens: tokens,
        };
      }
    }
    throw new UpstreamError(await readError(new Response(body, { status: response.status })), response.status);
  }

  return {
    status: response.status,
    contentType,
    contentDisposition,
    body,
    refreshedTokens: tokens,
  };
}

export async function callUpstreamJson<T>(
  path: string,
  token: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(backendUrl(path), {
    ...init,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${token}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new UpstreamError(await readError(response), response.status);
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}
