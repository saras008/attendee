import type { NextRequest } from "next/server";

import { APP_URL, COOKIE_SECURE, CSRF_COOKIE } from "@/lib/config";

function allowedOrigins(request: NextRequest): string[] {
  // Deployed web nodes share one configured public origin behind the LB.
  // NEXT_PUBLIC_APP_URL can be frozen into an image built for another host.
  // Trust only the configured server origin, never forwarded request headers.
  if (COOKIE_SECURE) return [process.env.APP_URL ?? APP_URL];
  const origins = new Set<string>([APP_URL, new URL(request.url).origin]);
  const forwardedHost = request.headers.get("x-forwarded-host");
  const forwardedProto = request.headers.get("x-forwarded-proto");
  if (forwardedHost && forwardedProto) {
    origins.add(`${forwardedProto}://${forwardedHost}`);
  }
  return [...origins];
}

export function assertSameOrigin(request: NextRequest): void {
  const origin = request.headers.get("origin");
  if (!origin) {
    throw new Error("CSRF origin check failed: missing Origin header");
  }
  if (!allowedOrigins(request).includes(origin)) {
    throw new Error("CSRF origin check failed: untrusted Origin");
  }
}

export function assertCsrf(request: NextRequest): void {
  assertSameOrigin(request);
  const cookieToken = request.cookies.get(CSRF_COOKIE)?.value;
  const headerToken = request.headers.get("x-csrf-token");
  if (!cookieToken || !headerToken || cookieToken !== headerToken) {
    throw new Error("CSRF token mismatch");
  }
}

export function assertMutationRequest(request: NextRequest): void {
  if (request.method === "GET" || request.method === "HEAD" || request.method === "OPTIONS") return;
  assertCsrf(request);
}
