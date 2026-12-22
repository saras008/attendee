import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api/client";

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "sa_csrf=; max-age=0";
});

describe("browser API client", () => {
  it("routes calls through the BFF and attaches the CSRF token on mutations", async () => {
    document.cookie = "sa_csrf=test-csrf-token";
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.post("organizations", { name: "Acme" })).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/backend/organizations");
    expect((init.headers as Headers).get("x-csrf-token")).toBe("test-csrf-token");
    expect(init.body).toBe(JSON.stringify({ name: "Acme" }));
  });

  it("does not attach a CSRF token to reads", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await api.get("organizations", { params: { page: 2 } });
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect((init.headers as Headers).has("x-csrf-token")).toBe(false);
    expect((fetchMock.mock.calls[0] as [string])[0]).toBe("/api/backend/organizations?page=2");
  });
});
