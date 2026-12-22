import { NextRequest } from "next/server";
import { describe, expect, it, vi } from "vitest";

import { callUpstream } from "@/lib/api/upstream";

import * as proxy from "./route";

vi.mock("@/lib/auth/csrf", () => ({ assertMutationRequest: vi.fn() }));
vi.mock("@/lib/auth/cookies", () => ({ setAuthCookies: vi.fn(), clearAuthCookies: vi.fn() }));
vi.mock("@/lib/api/upstream", () => ({
  callUpstream: vi.fn(async () => ({ status: 200, body: { ok: true } })),
  UpstreamError: class extends Error {
    status = 500;
  },
}));

describe("backend proxy", () => {
  it("forwards PUT requests upstream instead of returning 405", async () => {
    const request = new NextRequest("http://localhost/api/backend/shift-matrix/cell", { method: "PUT" });
    const response = await proxy.PUT(request, {
      params: Promise.resolve({ path: ["shift-matrix", "cell"] }),
    });

    expect(response.status).not.toBe(405);
    expect(callUpstream).toHaveBeenCalledWith(request, "/shift-matrix/cell");
  });
});
