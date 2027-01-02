import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { ContractTerms } from "./contract-terms";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

it("shows approved terms for the selected date and requires an independent reviewer", async () => {
  const entry = (version: number, minimum: number) => ({
    id: "v" + version,
    version,
    status: "approved",
    effective: version === 1 ? "2030-03-01" : "2030-04-01",
    operation: "amend",
    details: { parent: "IND-1", minimum },
  });
  const contract = {
    id: "service",
    reference: "SPK",
    client: "Klien",
    service: "cleaning",
    start: "2030-03-01",
    today: "2030-04-03",
    day: "2030-04-03",
    state: "active",
    commercial: false,
    effective_version: 2,
    versions: [
      { ...entry(3, 30), status: "pending", can_review: true },
      entry(2, 25),
      entry(1, 20),
    ],
  };
  vi.mocked(api.get)
    .mockResolvedValueOnce([contract])
    .mockResolvedValue([
      { ...contract, day: "2030-03-30", effective_version: 1 },
    ]);
  vi.mocked(api.post).mockResolvedValue({});
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ContractTerms office="site" name="Gedung A" />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Kontrak Gedung A" }));
  expect(await screen.findByText(/25 personel minimum/)).toBeVisible();
  fireEvent.change(screen.getByLabelText("Tanggal acuan"), {
    target: { value: "2030-03-30" },
  });
  expect(await screen.findByText(/20 personel minimum/)).toBeVisible();
  expect(screen.queryByText(/25 personel minimum/)).toBeNull();
  fireEvent.click(screen.getByText(/Versi 3/));
  expect(screen.queryByLabelText(/Nilai baru/)).toBeNull();
  fireEvent.change(screen.getByLabelText("Catatan keputusan"), {
    target: { value: "Cocok" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Setujui" }));
  await waitFor(() =>
    expect(api.post).toHaveBeenCalledWith("contract-terms/service/v3", {
      action: "approve",
      note: "Cocok",
    }),
  );
});
