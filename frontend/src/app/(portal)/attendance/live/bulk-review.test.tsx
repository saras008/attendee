import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { ReviewQueue } from "./review-queue";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

it("keeps a single-site selection across pages and confirms only after a per-row preview", async () => {
  const records = ["Ari", "Budi", "Citra"].map((employee_name, i) => ({
    id: String(i), employee_name, office_id: i === 1 ? "other" : "site",
    office_name: i === 1 ? "Barat" : "Timur", office_timezone: "Asia/Jayapura",
    attendance_date: "2031-12-31", review_version: "v" + i,
  }));
  vi.mocked(api.get).mockImplementation(async (_, options) => {
    const page = Number(options?.params?.page);
    return { items: page === 1 ? records.slice(0, 2) : records.slice(2), pages: 2, total: 3, page } as never;
  });
  const preview = {
    preview_id: "p1", owner: "Peninjau Uji",
    items: [
      { id: "0", status: "eligible", message: "Setelah keputusan · Hadir" },
      { id: "2", status: "individual", message: "Konflik identitas" },
    ],
  };
  vi.mocked(api.post).mockResolvedValueOnce(preview).mockResolvedValueOnce({
    ...preview, items: [{ id: "0", status: "approved", message: "Disetujui." }, preview.items[1]],
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <ReviewQueue scope="batch-test" initialRecord={null} canCorrect={false} close={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.click(screen.getByText("Gangguan bersama"));
  fireEvent.click(await screen.findByRole("checkbox", { name: /Ari/ }));
  expect(screen.getByRole("checkbox", { name: /Budi/ })).toBeDisabled();
  fireEvent.click(screen.getByText("Berikutnya"));
  fireEvent.click(await screen.findByRole("checkbox", { name: /Citra/ }));
  expect(screen.getByText(/2 dipilih/)).toBeVisible();
  fireEvent.change(screen.getByLabelText(/Alasan bersama/), { target: { value: "Gangguan GPS" } });
  fireEvent.change(screen.getByLabelText(/Referensi bukti bersama/), { target: { value: "Tiket 33" } });
  fireEvent.click(screen.getByLabelText("Setujui yang memenuhi syarat"));
  expect(api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("Pratinjau dampak"));
  expect(await screen.findByText(/Dilewati · Konflik identitas/)).toBeVisible();
  expect(screen.getByText(/Peninjau Uji/)).toBeVisible();
  expect(api.post).toHaveBeenCalledTimes(1);
  const payload = { office_id: "site", reason: "Gangguan GPS", evidence: "Tiket 33", decision: "approve",
    items: [{ id: "0", review_version: "v0" }, { id: "2", review_version: "v2" }] };
  expect(api.post).toHaveBeenCalledWith("attendance/approvals/bulk/preview", payload);
  fireEvent.click(screen.getByText("Setujui 1 pengajuan"));
  expect(await screen.findByText(/1 dari 2 diproses/)).toBeVisible();
  expect(api.post).toHaveBeenCalledWith("attendance/approvals/bulk/p1/execute", payload);
  expect(screen.queryByText("Setujui 1 pengajuan")).toBeNull();
});
