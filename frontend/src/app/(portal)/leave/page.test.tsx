import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Suspense } from "react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import LeaveRequestsPage from "./page";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() }, ApiError: Error }));
vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
}));

it("shows HR a read-only supervisor queue and confirms final approval from the HR queue", async () => {
  const first = {
    id: "req-1", employee_id: "emp-1", employee_name: "Petugas Uji",
    leave_type: "annual", start_date: "2031-01-01", end_date: "2031-01-02",
    days: 2, status: "pending", review_stage: "supervisor", can_decide: false, has_supervisor: true,
  };
  const ready = { ...first, review_stage: "hr", can_decide: true, supervisor_note: "Pengganti siap" };
  vi.mocked(api.get).mockImplementation(async (_path, options) => [
    options?.params?.review_stage === "hr" ? ready : first,
  ]);
  vi.mocked(api.post).mockResolvedValue({ ...ready, status: "approved", review_stage: null });
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Suspense fallback={<div>Memuat...</div>}>
        <LeaveRequestsPage />
      </Suspense>
    </QueryClientProvider>,
  );

  await screen.findByText("Petugas Uji");
  expect(screen.queryByRole("button", { name: "Setujui Cuti" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Menunggu HRD" }));
  await user.click(await screen.findByRole("button", { name: "Setujui Cuti" }));
  const dialog = within(screen.getByRole("dialog"));
  await user.type(dialog.getByLabelText("Catatan keputusan"), "Disetujui");
  await user.click(dialog.getByRole("button", { name: "Konfirmasi" }));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("leave/requests/req-1/approve", { note: "Disetujui" }));
});
