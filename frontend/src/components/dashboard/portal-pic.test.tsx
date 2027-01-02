import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import { api } from "@/lib/api/client";
import { PortalPic } from "./portal-pic";
vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
const data = {
  contracts: [
    { id: "first", label: "Area A", active: true, today: "2027-01-02" },
  ],
  destinations: [{ id: "other", label: "Area B", sources: ["first"] }],
  requests: [
    {
      id: "change",
      operation: "change",
      profile: "viewer",
      full_name: "Tester",
      email: "test@example.com",
      contract_id: "first",
      status: "pending",
      reason: "Pindah",
    },
  ],
};
function show(admin: boolean) {
  vi.mocked(api.get).mockResolvedValue({ ...data, admin });
  vi.mocked(api.post).mockResolvedValue({});
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PortalPic scope="Area A" office={admin ? "first" : undefined} />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("Akses PIC"));
}
it("submits a dated delegation for review without credentials or approval", async () => {
  show(false);
  fireEvent.change(await screen.findByLabelText("Permintaan"), {
    target: { value: "delegate" },
  });
  expect(screen.queryByText("Setujui")).toBeNull();
  expect(screen.queryByLabelText(/Sandi/)).toBeNull();
  for (const [name, value] of [
    ["Email", "new@example.com"],
    ["Nama lengkap", "New User"],
    ["Akhir akses", "2027-01-03"],
    ["Alasan", "Pengganti"],
  ])
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  fireEvent.click(screen.getByText("Ajukan permintaan"));
  await waitFor(() =>
    expect(api.post).toHaveBeenCalledWith(
      "/client-portal/pic",
      expect.objectContaining({
        operation: "delegate",
        contract_id: "first",
        profile: "main",
        ends: "2027-01-03",
      }),
    ),
  );
});
it("admin explicitly selects the destination when verifying a change", async () => {
  show(true);
  fireEvent.change(
    await screen.findByLabelText("Lokasi dan layanan setelah verifikasi"),
    { target: { value: "other" } },
  );
  fireEvent.change(screen.getByLabelText("Catatan keputusan"), {
    target: { value: "Cocok" },
  });
  fireEvent.click(screen.getByText("Setujui"));
  await waitFor(() =>
    expect(api.post).toHaveBeenCalledWith("/client-portal/pic/change", {
      action: "approve",
      reason: "Cocok",
      destination: "other",
    }),
  );
});
