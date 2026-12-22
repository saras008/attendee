import { NextResponse, type NextRequest } from "next/server";

import { ACCESS_COOKIE, PREVIEW_PAGES_ENABLED, REFRESH_COOKIE } from "@/lib/config";

const PUBLIC_PATHS = ["/login", "/api/auth/login", "/api/auth/refresh"];

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (PUBLIC_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`))) {
    return NextResponse.next();
  }
  if (!PREVIEW_PAGES_ENABLED && ["/client-portal"].some((p) => pathname === p || pathname.startsWith(`${p}/`))) {
    const url = new URL("/dashboard", request.url);
    url.searchParams.set("preview", "disabled");
    return NextResponse.redirect(url);
  }
  if (pathname.startsWith("/api/") || pathname.startsWith("/_next/") || pathname === "/favicon.ico") {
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
