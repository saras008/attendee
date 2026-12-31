import { NextRequest } from "next/server";
import { expect, it, vi } from "vitest";
import { callUpstream, UpstreamError } from "./upstream";

vi.mock("@/lib/config", () => ({
  backendUrl: (path: string) => "https://api.example.test" + path,
  ACCESS_COOKIE: "access", REFRESH_COOKIE: "refresh",
}));
vi.mock("@/lib/auth/cookies", () => ({ DEVICE_COOKIE: "device" }));

it("forwards only the safe review warning and keeps other conflicts as errors", async () => {
  const request = () => new NextRequest("https://web.example.test/api/backend/employees", { method: "POST", body: "{}" });
  const fetch = vi.spyOn(globalThis, "fetch");
  try {
    fetch.mockResolvedValueOnce(Response.json({
      detail: "Nama serupa", code: "employee_identity_review", contact: "private",
    }, { status: 409 }));
    const result = await callUpstream(request(), "/employees?organization_id=test");
    expect(result.status).toBe(409);
    expect(await new Response(result.body).json()).toEqual({ error: "Nama serupa", code: "employee_identity_review" });
    fetch.mockResolvedValueOnce(Response.json({ code: "conflict", detail: "Conflict" }, { status: 409 }));
    await expect(callUpstream(request(), "/employees")).rejects.toBeInstanceOf(UpstreamError);
  } finally {
    fetch.mockRestore();
  }
});
