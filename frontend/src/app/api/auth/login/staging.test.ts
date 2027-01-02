import { NextRequest } from "next/server";
import { afterEach, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

it("binds the initial passkey ceremony to the staging dashboard before issuing secure cookies", async () => {
  const origin = "https://staging.attendance.test";
  const api = "http://stage-api:8000";
  vi.stubEnv("APP_URL", origin);
  vi.stubEnv("NEXT_PUBLIC_APP_URL", "https://old.example.test");
  vi.stubEnv("COOKIE_SECURE", "true");
  vi.stubEnv("BACKEND_ORIGIN", api);
  vi.stubEnv("BACKEND_BASE_PATH", "/api/v1");
  vi.stubEnv("DEVICE_WEB_BFF_KEY", "synthetic-server-key");
  const { POST } = await import("./route");
  const { DEVICE_COOKIE } = await import("@/lib/auth/cookies");
  const { ACCESS_COOKIE, REFRESH_COOKIE } = await import("@/lib/config");

  const upstream = vi.fn<typeof fetch>();
  vi.stubGlobal("fetch", upstream);
  function login(from: string, cookie = "", extra: Record<string, unknown> = {}) {
    return POST(new NextRequest("http://stage-web:3000/api/auth/login", {
      method: "POST",
      headers: { origin: from, cookie, "x-forwarded-host": "old.example.test", "x-forwarded-proto": "https" },
      body: JSON.stringify({
        email: "admin@dashboard-staging.example.org",
        password: "synthetic",
        ...extra,
      }),
    }));
  }

  const wrong = await login("https://old.example.test");
  expect(wrong.status).toBe(403);
  expect(wrong.cookies.getAll()).toHaveLength(0);
  expect(upstream).not.toHaveBeenCalled();

  const challenge = "ade1331b-6054-4b8b-9154-18f14b17a001";
  const proof = { challenge_id: challenge, credential: { type: "public-key" } };
  const code = { onboarding_code: "synthetic-code" };
  let device = "";
  for (const [action, payload] of [
    ["onboarding", {}],
    ["register", code],
    ["registered", { ...code, proof }],
    ["authenticate", {}],
  ] as const) {
    upstream.mockResolvedValueOnce(Response.json({ action, access_token: "private", refresh_token: "private" }));
    const response = await login(origin, device && `${DEVICE_COOKIE}=${device}`, payload);
    expect(response.status).toBe(202);
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(await response.json()).toEqual({ action });
    expect(response.cookies.getAll()).toHaveLength(1);
    const cookie = response.cookies.get(DEVICE_COOKIE);
    expect(cookie).toMatchObject({ secure: true, httpOnly: true });
    device ||= cookie!.value;
    expect(cookie!.value).toBe(device);
    const [url, init] = upstream.mock.lastCall!;
    expect(url).toBe(`${api}/api/v1/auth/login`);
    expect(new Headers(init?.headers).get("X-Device-BFF-Key")).toBe("synthetic-server-key");
    expect(JSON.parse(String(init?.body))).toMatchObject({
      ...payload, web_origin: origin, device_id: device, device_platform: "web",
    });
  }

  upstream.mockResolvedValueOnce(Response.json({ access_token: "opaque-access", refresh_token: "opaque-refresh" }))
    .mockResolvedValueOnce(Response.json({ id: "admin" }))
    .mockResolvedValueOnce(Response.json({ roles: ["super_admin"] }));
  const success = await login(origin, `${DEVICE_COOKIE}=${device}`, { proof });
  expect(success.status).toBe(200);
  for (const name of [ACCESS_COOKIE, REFRESH_COOKIE, DEVICE_COOKIE]) {
    expect(success.cookies.get(name)).toMatchObject({ secure: true, httpOnly: true });
  }
  expect(success.cookies.get(DEVICE_COOKIE)?.value).toBe(device);
  expect(await success.json()).toEqual({ user: { id: "admin" }, permissions: { roles: ["super_admin"] } });
});
