import type { NextRequest } from "next/server";

import { apiError, errorMessage, upstreamResponse } from "@/lib/api/responses";
import { callUpstream, UpstreamError } from "@/lib/api/upstream";
import { assertMutationRequest } from "@/lib/auth/csrf";
import { clearAuthCookies, setAuthCookies } from "@/lib/auth/cookies";

type RouteContext = { params: Promise<{ path: string[] }> };

async function handle(request: NextRequest, context: RouteContext) {
  try {
    assertMutationRequest(request);
    const { path } = await context.params;
    const pathname = Array.isArray(path) ? path.join("/") : "";
    const query = request.nextUrl.search;
    const result = await callUpstream(request, `/${pathname}${query}`);
    const response = upstreamResponse(result);
    if (result.refreshedTokens) setAuthCookies(response, result.refreshedTokens);
    return response;
  } catch (error) {
    if (error instanceof UpstreamError) {
      const response = apiError(error.message, error.status);
      if (error.status === 401) clearAuthCookies(response);
      return response;
    }
    return apiError(errorMessage(error), 403);
  }
}

export const GET = handle;
export const POST = handle;
export const PUT = handle;
export const PATCH = handle;
export const DELETE = handle;
