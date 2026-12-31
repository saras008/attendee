import { NextResponse, type NextRequest } from "next/server";

import { legacyUrl } from "./lib/workspace";
import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/config";

const PUBLIC_PATHS = ["/login", "/api/auth/login", "/api/auth/refresh"];

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const legacy = new Map([
    ["/site-client", "/offices"], ["/users", "/settings"],
    ["/audit-logs", "/audit"], ["/driver/dashboard", "/driver/monitor"],
  ]).get(pathname);
  if (legacy && ["GET", "HEAD"].includes(request.method)) {
    const params = request.nextUrl.searchParams;
    const safe = Object.fromEntries(Array.from(params.keys(), key => [key, params.getAll(key).length === 1 ? params.get(key)! : undefined]));
    return NextResponse.redirect(new URL(legacyUrl(legacy, safe), request.url), pathname === "/site-client" ? 308 : 307);
  }
  if (PUBLIC_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`))) {
    return NextResponse.next();
  }
  if (
    pathname.startsWith("/api/") ||
    pathname.startsWith("/_next/") ||
    ["/favicon.ico", "/grm.png", "/icon.png"].includes(pathname)
  ) {
    return NextResponse.next();
  }

  const hasSession = request.cookies.has(ACCESS_COOKIE) || request.cookies.has(REFRESH_COOKIE);
  if (!hasSession) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", `${pathname}${request.nextUrl.search}`);
    return NextResponse.redirect(loginUrl);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
