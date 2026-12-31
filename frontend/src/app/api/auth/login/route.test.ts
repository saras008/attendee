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

it("uses only the server credential to identify the web BFF", async () => {
  vi.stubEnv("DEVICE_WEB_BFF_KEY", "server-only-test-value");
  try {
    const upstream = vi.fn<typeof fetch>().mockResolvedValue(Response.json({}, { status: 403 }));
    vi.stubGlobal("fetch", upstream);
    await POST(new NextRequest("http://localhost/api/auth/login", {
      method: "POST",
      headers: { "X-Device-BFF-Key": "untrusted" },
      body: JSON.stringify({ email: "employee@example.com", password: "test-password" }),
    }));
    expect(new Headers(upstream.mock.calls[0][1]?.headers).get("X-Device-BFF-Key")).toBe("server-only-test-value");
  } finally {
    vi.unstubAllEnvs();
  }
});

it("returns only public challenge options and preserves the HttpOnly browser cookie until verification", async () => {
  const challenge = { action: "authenticate", challenge_id: "ade1331b-6054-4b8b-9154-18f14b17a001",
    options: { challenge: "synthetic" } };
  const upstream = vi.fn<typeof fetch>().mockImplementation(async () =>
    Response.json({ ...challenge, access_token: "must-not-leak", refresh_token: "must-not-leak" }));
  vi.stubGlobal("fetch", upstream);
  const response = await POST(new NextRequest("http://localhost/api/auth/login", {
    method: "POST", body: JSON.stringify({ email: "employee@example.com", password: "test-password" }),
  }));
  expect(response.status).toBe(202);
  expect(await response.json()).toEqual(challenge);
  expect(response.cookies.getAll().map(c => c.name)).toEqual([DEVICE_COOKIE]);
  expect(response.cookies.get(DEVICE_COOKIE)?.httpOnly).toBe(true);
  expect(upstream).toHaveBeenCalledTimes(1);
});

it("keeps Authenticator setup out of cookies and disables caching", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({
    action: "totp", setup_key: "synthetic", access_token: "must-not-leak",
  })));
  const response = await POST(new NextRequest("http://localhost/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email: "employee@example.com", password: "test-password", use_totp: true }),
  }));
  expect(response.status).toBe(202);
  expect(response.headers.get("cache-control")).toBe("no-store");
  expect(await response.json()).toEqual({ action: "totp", setup_key: "synthetic" });
  expect(response.cookies.getAll().map(c => c.name)).toEqual([DEVICE_COOKIE]);
});

it("forwards the browser origin instead of trusting a form field", async () => {
  const upstream = vi.fn<typeof fetch>().mockResolvedValue(Response.json({action: "onboarding"}));
  vi.stubGlobal("fetch", upstream);
  await POST(new NextRequest("http://localhost/api/auth/login", {
    method: "POST", headers: { Origin: "https://portal.example.test" },
    body: JSON.stringify({ email: "employee@example.com", password: "test-password", web_origin: "https://other.example.test" }),
  }));
  expect(JSON.parse(String(upstream.mock.calls[0][1]?.body)).web_origin).toBe("https://portal.example.test");
});
