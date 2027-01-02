import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Suspense } from "react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import LeaveRequestsPage from "./page";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() }, ApiError: Error }));
vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
const params = vi.hoisted(() => ({ value: "" }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(params.value),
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

it("does not pin a dashboard request under an unrelated status", async () => {
  params.value = "stage=hr&request=selected";
  const request = {
    id: "selected", employee_name: "Pemohon", leave_type: "annual", days: 1,
    start_date: "2031-01-01", end_date: "2031-01-01", status: "pending", review_stage: "hr",
  };
  vi.mocked(api.get).mockImplementation(async (path) => path.endsWith("/selected") ? request : []);
  const user = userEvent.setup();
  render(<QueryClientProvider client={new QueryClient()}><LeaveRequestsPage /></QueryClientProvider>);
  await screen.findByText("Pemohon");
  await user.click(screen.getByRole("button", { name: "Ditolak" }));
  await screen.findByText("Belum ada pengajuan");
  expect(screen.queryByText("Pemohon")).toBeNull();
  params.value = "";
});

it("records a separate HR receipt without approving sick leave", async () => {
  params.value = "";
  vi.mocked(api.get).mockResolvedValue([{
    id:"sick-74", employee_name:"Driver", leave_type:"sick", days:1,
    start_date:"2031-04-20", end_date:"2031-04-20", status:"pending", can_receive_sick_proof:true,
  }]);
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  try {
    render(<QueryClientProvider client={new QueryClient()}><LeaveRequestsPage /></QueryClientProvider>);
    await userEvent.click(await screen.findByRole("button", {name:"Catat penerimaan bukti"}));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(expect.stringContaining("/sick-74/proof-received"), {}));
  } finally {
    confirm.mockRestore();
  }
});
