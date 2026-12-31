import { NextRequest } from "next/server";
import { afterEach, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

it("accepts only the configured public origin when served through the TLS balancer", async () => {
  vi.stubEnv("COOKIE_SECURE", "true");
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
