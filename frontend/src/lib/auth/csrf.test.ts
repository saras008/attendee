import { NextRequest } from "next/server";
import { afterEach, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

it("accepts only the configured public origin when served through the TLS balancer", async () => {
  vi.stubEnv("COOKIE_SECURE", "true");
  vi.stubEnv("APP_URL", undefined);
  vi.stubEnv("NEXT_PUBLIC_APP_URL", "https://portal.test");
  const { assertSameOrigin } = await import("./csrf");
  const check = (origin: string) => assertSameOrigin(new NextRequest("http://web:3000/api/auth/login", {
    method: "POST",
    headers: { origin, "x-forwarded-host": "untrusted.test", "x-forwarded-proto": "https" },
  }));
  expect(() => check("https://portal.test")).not.toThrow();
  expect(() => check("https://untrusted.test")).toThrow("untrusted Origin");
  expect(() => check("http://web:3000")).toThrow("untrusted Origin");
});

it("pins login to the deployed origin even if the build used a different host", async () => {
  const portal = "https://attendance.griyaresikmandiri.com";
  vi.stubEnv("COOKIE_SECURE", "true");
  vi.stubEnv("APP_URL", portal);
  vi.stubEnv("NEXT_PUBLIC_APP_URL", "https://previous.example.test");
  const { assertSameOrigin } = await import("./csrf");
  const login = (origin: string) => assertSameOrigin(new NextRequest("http://web:3000/api/auth/login", {
    method: "POST",
    headers: { origin, "x-forwarded-host": "previous.example.test", "x-forwarded-proto": "https" },
  }));
  expect(() => login(portal)).not.toThrow();
  for (const other of ["https://previous.example.test", "https://api.griyaresikmandiri.com",
    "http://attendance.griyaresikmandiri.com", "http://web:3000"]) {
    expect(() => login(other)).toThrow("untrusted Origin");
  }
});
