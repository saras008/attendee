import { expect, it, vi } from "vitest";
import { api } from "./client";
import { fetchOffsetList } from "./offset-list";

vi.mock("./client", () => ({ api: { get: vi.fn() } }));

it("retains the filter while loading older requests and removes duplicate IDs", async () => {
  const rows = Array.from({ length: 200 }, (_, i) => ({ id: String(i) }));
  vi.mocked(api.get).mockResolvedValueOnce(rows).mockResolvedValueOnce([rows[199], { id: "200" }]);
  const items = await fetchOffsetList("leave/requests", { review_stage: "hr" });
  expect(items).toHaveLength(201);
  expect(items.at(-1)?.id).toBe("200");
  expect(api.get).toHaveBeenLastCalledWith("leave/requests", {
    params: { review_stage: "hr", offset: 200, limit: 200 },
  });
});
