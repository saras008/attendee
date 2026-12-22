import { NextResponse, type NextRequest } from "next/server";

import type { PermissionsPayload, SessionPayload } from "@/lib/api/types";
import { apiError, errorMessage } from "@/lib/api/responses";
import { callUpstreamJson, refreshTokens, UpstreamError } from "@/lib/api/upstream";
import { clearAuthCookies, setAuthCookies } from "@/lib/auth/cookies";
import { isTokenExpired } from "@/lib/auth/session";
import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/config";

async function loadSession(token: string): Promise<SessionPayload> {
  const [user, permissions] = await Promise.all([
    callUpstreamJson<SessionPayload["user"]>("/auth/me", token),
    callUpstreamJson<PermissionsPayload>("/auth/permissions", token),
  ]);
  return { user, permissions };
}

export async function GET(request: NextRequest) {
  const accessToken = request.cookies.get(ACCESS_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;

  if (!accessToken && !refreshToken) return apiError("No active session", 401);

  try {
    let token = accessToken;
    let refreshed;
    if (!token || isTokenExpired(token)) {
      if (!refreshToken) throw new UpstreamError("Session expired", 401);
      refreshed = await refreshTokens(refreshToken, request);
      token = refreshed.access_token;
    }

    let session: SessionPayload;
    try {
      session = await loadSession(token);
    } catch (error) {
      if (!(error instanceof UpstreamError) || error.status !== 401 || !refreshToken) throw error;
      refreshed = await refreshTokens(refreshToken, request);
      token = refreshed.access_token;
      session = await loadSession(token);
    }

    const response = NextResponse.json(session);
    if (refreshed) setAuthCookies(response, refreshed);
    return response;
  } catch (error) {
    const response = apiError(
      error instanceof UpstreamError ? "Session expired" : errorMessage(error),
      401,
    );
    clearAuthCookies(response);
    return response;
  }
}
