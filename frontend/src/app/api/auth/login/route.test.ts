import { NextRequest } from "next/server";
import { afterEach, expect, it, vi } from "vitest";

import { refreshTokens } from "@/lib/api/upstream";
import { DEVICE_COOKIE } from "@/lib/auth/cookies";

import { POST } from "./route";

vi.mock("@/lib/auth/csrf", () => ({ assertSameOrigin: vi.fn() }));

afterEach(() => vi.unstubAllGlobals());

it("stores the bound browser identity and forwards it on subsequent login and refresh", async () => {
  const tokens = { access_token: "test-access", refresh_token: "test-refresh" };
  const fetchUpstream = vi.fn<typeof fetch>().mockImplementation(async () => Response.json(tokens));
  vi.stubGlobal("fetch", fetchUpstream);

  const login = (cookie?: string) => POST(new NextRequest("http://localhost/api/auth/login", {
    method: "POST",
    headers: cookie ? { cookie } : undefined,
    body: JSON.stringify({ email: "employee@example.com", password: "test-password" }),
  }));

  const first = await login();
  expect(first.status).toBe(200);
  const device = first.cookies.get(DEVICE_COOKIE);
  expect(device).toMatchObject({ httpOnly: true, value: expect.any(String) });
  const cookie = `${DEVICE_COOKIE}=${device?.value}`;

  expect((await login(cookie)).status).toBe(200);
  await refreshTokens(tokens.refresh_token, new NextRequest("http://localhost/api/auth/refresh", {
    headers: { cookie },
  }));

  const upstreamBodies = fetchUpstream.mock.calls
    .map(([, init]) => init?.body)
    .filter((body): body is string => typeof body === "string")
    .map((body) => JSON.parse(body));
  expect(upstreamBodies).toEqual([
    expect.objectContaining({ device_id: device?.value, device_platform: "web" }),
    expect.objectContaining({ device_id: device?.value, device_platform: "web" }),
    { refresh_token: tokens.refresh_token, device_id: device?.value },
  ]);
});
