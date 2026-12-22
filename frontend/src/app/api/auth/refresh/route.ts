import { NextResponse, type NextRequest } from "next/server";

import type { PermissionsPayload, SessionPayload } from "@/lib/api/types";
import { apiError, errorMessage } from "@/lib/api/responses";
import { callUpstreamJson, refreshTokens, UpstreamError } from "@/lib/api/upstream";
import { assertCsrf } from "@/lib/auth/csrf";
import { setAuthCookies } from "@/lib/auth/cookies";
import { REFRESH_COOKIE } from "@/lib/config";

export async function POST(request: NextRequest) {
  try {
    assertCsrf(request);
    const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
    if (!refreshToken) return apiError("No active session", 401);

    const tokens = await refreshTokens(refreshToken, request);
    const [user, permissions] = await Promise.all([
      callUpstreamJson<SessionPayload["user"]>("/auth/me", tokens.access_token),
      callUpstreamJson<PermissionsPayload>("/auth/permissions", tokens.access_token),
    ]);

    const response = NextResponse.json({ user, permissions } satisfies SessionPayload);
    setAuthCookies(response, tokens);
    return response;
  } catch (error) {
    if (error instanceof UpstreamError) return apiError("Session expired", error.status);
    return apiError(errorMessage(error), 403);
  }
}
