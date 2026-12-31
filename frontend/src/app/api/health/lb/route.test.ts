import { afterEach, expect, it, vi } from "vitest";
import { backendUrl } from "@/lib/config";
import { GET } from "./route";

afterEach(() => { vi.unstubAllGlobals(); });

it("checks the local API without forwarding credentials", async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ status: "ready" }));
  vi.stubGlobal("fetch", fetch);
  const response = await GET();
  expect(response.status).toBe(200);
  expect(response.headers.get("Cache-Control")).toBe("no-store");
  expect(fetch).toHaveBeenCalledWith(backendUrl("/health/lb"), {
    cache: "no-store", redirect: "error", signal: expect.anything(),
  });
});

it("rejects failures and unexpected responses without exposing details", async () => {
  vi.stubGlobal("fetch", vi.fn()
    .mockRejectedValueOnce(new Error("internal"))
    .mockResolvedValueOnce(Response.json({ status: "ready" }, { status: 503 }))
    .mockResolvedValueOnce(new Response("internal"))
    .mockResolvedValueOnce(Response.json({ status: "alive" })));
  for (let i = 0; i < 4; i++) {
    const response = await GET();
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ status: "unavailable" });
  }
});
