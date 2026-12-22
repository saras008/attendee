import { NextResponse, type NextRequest } from "next/server";

import { apiError, errorMessage } from "@/lib/api/responses";
import { UpstreamError } from "@/lib/api/upstream";
import { assertCsrf } from "@/lib/auth/csrf";
import { clearAuthCookies } from "@/lib/auth/cookies";
import { ACCESS_COOKIE, REFRESH_COOKIE, backendUrl } from "@/lib/config";

export async function POST(request: NextRequest) {
  try {
    assertCsrf(request);
    const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
    const accessToken = request.cookies.get(ACCESS_COOKIE)?.value;
    if (refreshToken) {
      await fetch(backendUrl("/auth/logout"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
        cache: "no-store",
      });
    }
    const response = new NextResponse(null, { status: 204 });
    clearAuthCookies(response);
    return response;
  } catch (error) {
    if (error instanceof UpstreamError) return apiError(error.message, error.status);
    return apiError(errorMessage(error), 403);
  }
}
