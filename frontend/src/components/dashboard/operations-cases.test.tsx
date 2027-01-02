import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiRequest } from "@/lib/api/client";
import { OperationsCases } from "./operations-cases";

vi.mock("@/lib/api/client", () => ({ apiRequest: vi.fn() }));

const item = {
  id: "case-001", revision: 3, site: "Kantor B", date: "2026-04-01", service_line: "security",
  shortage: 2, level: 1, status: "new", priority: "high", actions: ["accept"], history: [],
};

describe("OperationsCases", () => {
  it("discards late results for a previous site and sends the revision from the selected case", async () => {
    const client = new QueryClient();
    let finish!: (result: unknown) => void;
    vi.mocked(apiRequest).mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
      .mockResolvedValueOnce({ items: [item], more: false })
      .mockResolvedValueOnce({ status: "accepted" }).mockResolvedValue({ items: [], more: false });
    const view = (office: string) => <QueryClientProvider client={client}><OperationsCases officeId={office} /></QueryClientProvider>;
    const { rerender } = render(view("a"));
    rerender(view("b"));
    expect(await screen.findByText(/Kantor B/)).toBeInTheDocument();
    await act(async () => { finish({ items: [{ ...item, site: "Kantor A" }], more: false }); });
    expect(screen.queryByText(/Kantor A/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByText(/Kantor B/));
    const accept = screen.getByRole("button", { name: "Terima" });
    expect(accept).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Catatan tindakan"), { target: { value: "Mencari pengganti" } });
    fireEvent.click(accept);
    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/admin/dashboard/cases/case-001", {
      method: "POST", json: { action: "accept", revision: 3, note: "Mencari pengganti", evidence: undefined },
    }));
  });

  it("submits a site policy with the current revision and distinct duty roles", async () => {
    const policy = { revision: 2, settings: { high: 15, critical: 5, route: ["supervisor", "korlap", "office_admin", "hr_admin"] } };
    vi.mocked(apiRequest).mockResolvedValueOnce({ items: [], more: false, policy })
      .mockResolvedValueOnce({ revision: 3 }).mockResolvedValue({ items: [], more: false });
    render(<QueryClientProvider client={new QueryClient()}><OperationsCases officeId="site" /></QueryClientProvider>);
    fireEvent.click(await screen.findByText(/Atur eskalasi lokasi/));
    fireEvent.change(screen.getByLabelText(/Penerima awal/), { target: { value: "korlap" } });
    fireEvent.click(screen.getByRole("button", { name: "Simpan pengaturan" }));
    await waitFor(() => expect(apiRequest).toHaveBeenCalledWith("/admin/dashboard/cases/policy/site", {
      method: "PUT", json: { revision: 2, settings: { high: 15, critical: 5, route: ["korlap", "supervisor", "office_admin", "hr_admin"] } },
    }));
  });

  it("shows a localized failure and retries separately from other dashboard data", async () => {
    vi.mocked(apiRequest).mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce({ items: [], more: false });
    render(<QueryClientProvider client={new QueryClient()}><OperationsCases /></QueryClientProvider>);
    expect(await screen.findByRole("alert")).toHaveTextContent("gagal dimuat");
    fireEvent.click(screen.getByRole("button", { name: "Coba lagi" }));
    expect(await screen.findByText(/Tidak ada masalah aktif/)).toBeInTheDocument();
  });
});
