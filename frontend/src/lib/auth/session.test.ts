import { describe, expect, it } from "vitest";

import { decodeJwtExpiry, isTokenExpired } from "@/lib/auth/session";

function token(exp: number): string {
  const payload = Buffer.from(JSON.stringify({ exp })).toString("base64url");
  return `header.${payload}.signature`;
}

describe("session expiry handling", () => {
  it("decodes JWT expiry without exposing token contents", () => {
    expect(decodeJwtExpiry(token(2_000_000_000))).toBe(2_000_000_000);
  });

  it("treats missing or malformed tokens as expired", () => {
    expect(isTokenExpired(undefined)).toBe(true);
    expect(isTokenExpired("not-a-jwt")).toBe(true);
    expect(decodeJwtExpiry("")).toBeNull();
  });

  it("detects expired tokens and respects skew", () => {
    const now = Math.floor(Date.now() / 1000);
    expect(isTokenExpired(token(now - 60))).toBe(true);
    expect(isTokenExpired(token(now + 3600))).toBe(false);
    expect(isTokenExpired(token(now + 5))).toBe(true);
  });
});
