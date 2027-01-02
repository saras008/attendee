import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { Renewal } from "./renewal";
import { Settlement } from "../client-portal/settlement";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
it("shows proposed terms and submits the exact revision", async () => {
  vi.mocked(api.get).mockResolvedValue({
    end: "2030-04-30",
    pending: true,
    can_review: true,
    people: ["Synthetic"],
    open_duties: 1,
    complaints: 2,
    history: [
      {
        at: "2030-04-10",
        note: "Test",
        action: "propose",
        extend: "2031-01-31",
      },
    ],
  });
  vi.mocked(api.post).mockResolvedValue({});
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Renewal id="abc" driver={false} />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("Perpanjangan dan penyelesaian"));
  expect(await screen.findByText(/Sampai 2031-01-31/)).toBeVisible();
  fireEvent.change(screen.getByLabelText(/Catatan keputusan/), {
    target: { value: "Diperiksa" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Setujui perubahan" }));
  await waitFor(() =>
    expect(api.post).toHaveBeenCalledWith("contract-renewals/abc", {
      action: "approve",
      revision: 1,
      note: "Diperiksa",
      end: "2030-04-30",
    }),
  );
});
it("removes settlement data when changing clients", async () => {
  vi.mocked(api.get)
    .mockResolvedValueOnce([
      {
        site: "Area",
        service: "security",
        end: "2030-01-01",
        until: "2030-01-31",
        cases: [{ category: "quality", status: "closed", response: "Selesai" }],
      },
    ])
    .mockResolvedValue([]);
  const client = new QueryClient();
  const panel = (scope: string) => (
    <QueryClientProvider client={client}>
      <Settlement scope={scope} />
    </QueryClientProvider>
  );
  const view = render(panel("one"));
  expect(await screen.findByText(/Selesai/)).toBeVisible();
  view.rerender(panel("two"));
  expect(screen.queryByText(/Selesai/)).toBeNull();
});
