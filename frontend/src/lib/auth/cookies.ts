import type { NextResponse } from "next/server";
import { randomBytes } from "node:crypto";

import {
  ACCESS_COOKIE,
  COOKIE_SAME_SITE,
  COOKIE_SECURE,
  CSRF_COOKIE,
  REFRESH_COOKIE,
  SESSION_MAX_AGE_SECONDS,
} from "@/lib/config";

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  expires_in?: number;
}

export const DEVICE_COOKIE = "sa_device";

export function setDeviceCookie(response: NextResponse, deviceId: string): void {
  response.cookies.set(DEVICE_COOKIE, deviceId, baseOptions(60 * 60 * 24 * 400));
}

function baseOptions(maxAge: number) {
  return {
    httpOnly: true,
    secure: COOKIE_SECURE,
    sameSite: COOKIE_SAME_SITE as "lax" | "strict",
    path: "/",
    maxAge,
  } as const;
}

export function newCsrfToken(): string {
  return randomBytes(32).toString("hex");
}

export function setAuthCookies(response: NextResponse, tokens: TokenPair, csrf?: string): void {
  const accessMaxAge = Math.min(tokens.expires_in ?? 900, SESSION_MAX_AGE_SECONDS);
  response.cookies.set(ACCESS_COOKIE, tokens.access_token, baseOptions(accessMaxAge));
  response.cookies.set(REFRESH_COOKIE, tokens.refresh_token, baseOptions(SESSION_MAX_AGE_SECONDS));
  response.cookies.set(CSRF_COOKIE, csrf ?? newCsrfToken(), {
    httpOnly: false,
    secure: COOKIE_SECURE,
    sameSite: COOKIE_SAME_SITE as "lax" | "strict",
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  });
}

export function clearAuthCookies(response: NextResponse): void {
  for (const name of [ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE]) {
    response.cookies.set(name, "", {
      httpOnly: name !== CSRF_COOKIE,
      secure: COOKIE_SECURE,
      sameSite: COOKIE_SAME_SITE as "lax" | "strict",
      path: "/",
      maxAge: 0,
    });
  }
}
