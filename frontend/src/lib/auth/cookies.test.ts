import { NextResponse } from "next/server";
import { afterEach, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

it("protects production tokens and clears them under the same cookie policy", async () => {
  vi.stubEnv("COOKIE_SECURE", "true");
  vi.stubEnv("COOKIE_SAME_SITE", "strict");
  const { setAuthCookies, clearAuthCookies, setDeviceCookie } = await import("./cookies");
  const response = new NextResponse();
  setAuthCookies(response, { access_token: "test-access", refresh_token: "test-refresh" });
  setDeviceCookie(response, "test-device");
  for (const name of ["sa_access", "sa_refresh", "sa_device"]) {
    expect(response.cookies.get(name)).toMatchObject({
      secure: true, httpOnly: true, sameSite: "strict", path: "/",
    });
  }
  expect(response.cookies.get("sa_csrf")?.secure).toBe(true);
  clearAuthCookies(response);
  for (const name of ["sa_access", "sa_refresh", "sa_csrf"]) {
    expect(response.cookies.get(name)).toMatchObject({ secure: true, maxAge: 0, value: "" });
  }
});
