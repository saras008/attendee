import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { SyncQueue } from "./sync-queue";
import { api } from "@/lib/api/client";

const access = vi.hoisted(() => ({ roles: ["hr_admin"] }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: access } }),
}));
vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
function mount(role = "hr_admin") {
  access.roles = [role];
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SyncQueue officeId="site" />
    </QueryClientProvider>,
  );
}
it("menyembunyikan antrean dari auditor", () => {
  mount("auditor");
  expect(screen.queryByText("Antrean sinkronisasi")).toBeNull();
});
it("menampilkan kegagalan server", async () => {
  vi.mocked(api.get).mockRejectedValueOnce(new Error("503"));
  mount();
  fireEvent.click(screen.getByText("Antrean sinkronisasi"));
  expect((await screen.findByRole("alert")).textContent).toContain("503");
});
it("membedakan izin terbuka dari kasus manual dan mengirim konfirmasi identitas", async () => {
  vi.mocked(api.get).mockResolvedValue({
    items: ["waiting", "review", "manual"].map((state) => ({
      state,
      case_id: state === "manual" ? "late" : null,
      employee_name: "Contoh",
      office_name: "Lokasi",
      office_timezone: "Asia/Jayapura",
      event_type: "check_in",
      workday: "2031-01-01",
      seen_at: "2030-12-31T16:00:00Z",
    })),
    total: 3,
    pages: 1,
    page: 1,
    page_size: 10,
  });
  vi.mocked(api.post).mockResolvedValue({});
  mount();
  fireEvent.click(screen.getByText("Antrean sinkronisasi"));
  await screen.findByText(/Menunggu sinkronisasi/);
  expect(screen.getAllByText(/WIT$/)).toHaveLength(3);
  screen.getByText(/Perlu tinjauan/);
  fireEvent.click(screen.getByText("Ajukan verifikasi manual"));
  const send = screen.getByText("Ajukan ke HR");
  fireEvent.click(send);
  expect(api.post).not.toHaveBeenCalled();
  const change = (name: RegExp, value: string) =>
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  change(/Cara pemeriksaan/, "employee_badge");
  change(/Alasan/, "Jaringan putus");
  change(/Bukti pendukung/, "Daftar piket lokasi");
  fireEvent.click(screen.getByLabelText(/Saya telah/));
  fireEvent.click(send);
  await screen.findByText(/Bukti diajukan/);
  expect(api.post).toHaveBeenCalledWith("attendance/sync/queue/late/manual", {
    identity_verified: true,
    identity_check: "employee_badge",
    reason: "Jaringan putus",
    evidence: "Daftar piket lokasi",
  });
});
