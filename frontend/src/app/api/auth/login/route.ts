import { NextResponse, type NextRequest } from "next/server";
import { randomUUID } from "node:crypto";
import { z } from "zod";

import type { PermissionsPayload, SessionPayload } from "@/lib/api/types";
import { apiError, errorMessage } from "@/lib/api/responses";
import { callUpstreamJson, UpstreamError } from "@/lib/api/upstream";
import { assertSameOrigin } from "@/lib/auth/csrf";
import { DEVICE_COOKIE, setAuthCookies, setDeviceCookie, type TokenPair } from "@/lib/auth/cookies";
import { backendUrl } from "@/lib/config";

const loginSchema = z.object({
  email: z.email(),
  password: z.string().min(1).max(128),
});

export async function POST(request: NextRequest) {
  let deviceId: string | undefined;
  try {
    assertSameOrigin(request);
    const payload = loginSchema.parse(await request.json());
    const storedDeviceId = request.cookies.get(DEVICE_COOKIE)?.value;
    deviceId = z.uuid().safeParse(storedDeviceId).data ?? randomUUID();

    const tokenResponse = await fetch(backendUrl("/auth/login"), {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ ...payload, device_id: deviceId, device_platform: "web", device_label: "Browser web" }),
      cache: "no-store",
    });
    if (!tokenResponse.ok) {
      const detail = await tokenResponse.json().catch(() => ({ detail: "Login failed" }));
      return apiError(
        typeof detail.detail === "string" ? detail.detail : "Invalid email or password",
        tokenResponse.status,
      );
    }
    const tokens = (await tokenResponse.json()) as TokenPair;

    const [user, permissions] = await Promise.all([
      callUpstreamJson<SessionPayload["user"]>("/auth/me", tokens.access_token),
      callUpstreamJson<PermissionsPayload>("/auth/permissions", tokens.access_token),
    ]);

    const response = NextResponse.json({ user, permissions } satisfies SessionPayload);
    setAuthCookies(response, tokens);
    setDeviceCookie(response, deviceId);
    return response;
  } catch (error) {
    if (error instanceof z.ZodError) {
      return apiError("Enter a valid email and password", 400);
    }
    const response = error instanceof UpstreamError
      ? apiError(error.message, error.status)
      : apiError(errorMessage(error), 403);
    if (deviceId) setDeviceCookie(response, deviceId);
    return response;
  }
}
