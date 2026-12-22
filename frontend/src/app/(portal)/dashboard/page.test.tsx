import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import DashboardPage from "./page";
import { api } from "@/lib/api/client";

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { user_id: "summary-user" } }, can: () => true }),
}));

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));

describe("Ringkasan", () => {
  it("reads real counts from the API and requests fresh data when switching locations", async () => {
    vi.mocked(api.get).mockImplementation(async (_path, options) => ({
      generated_at: "2026-12-13T14:30:00+07:00",
      snapshot_date: "2026-12-13",
      period_start: "2026-12-07",
      previous_start: "2026-11-30",
      active_employees: options?.params?.office_id ? 4 : 22,
      leave_pending: options?.params?.office_id ? 0 : 3,
      leave_queue: options?.params?.office_id ? [] : ["annual", "permission", "sick"].map((type) => ({
        id: type, employee_name: `Petugas ${type}`, leave_type: type,
        stage: type === "sick" ? "hr" : "supervisor", queued_at: "2026-12-13T10:00:00+07:00",
        start_date: "2026-12-15", end_date: "2026-12-16",
      })),
      organizations: [],
      roster: { scheduled: 2, present: 0, on_leave: 0, pending_review: 0, not_started: 1, not_checked_in: 1, absent: 0 },
      roster_rows: [
        { employee_name: "Petugas mulai", office_id: "site-a", starts_at: "2026-12-13T13:00:00+07:00", ends_at: "2026-12-13T15:00:00+07:00", status: "not_checked_in" },
        { employee_name: "Petugas berikutnya", office_id: "site-a", starts_at: "2026-12-13T16:00:00+07:00", ends_at: "2026-12-13T22:00:00+07:00", status: "not_started" },
      ],
      comparison: {
        current: { scheduled: 2, present: 0, on_leave: 0, pending_review: 0, not_started: 1, not_checked_in: 1, absent: 0 },
        previous: { scheduled: 0, present: 0, on_leave: 0, pending_review: 0, not_started: 0, not_checked_in: 0, absent: 0 },
      },
      sites: [{ id: "site-a", name: "Kantor Pusat" }],
      employment: [],
      attendance: [
        { date: "2026-12-11", present: 0, late: 0, pending_review: 0, scheduled: 0 },
        { date: "2026-12-12", present: 0, late: 0, pending_review: 0, scheduled: 1 },
        { date: "2026-12-13", present: 2, late: 1, pending_review: 0, scheduled: 2 },
      ],
      site_attendance: [{ id: "site-a", name: "Kantor Pusat", present: 2, late: 1, pending_review: 0, scheduled_today: 2,
        comparison: {
          current: { scheduled: 2, present: 0, on_leave: 0, pending_review: 0, not_started: 1, not_checked_in: 1, absent: 0 },
          previous: { scheduled: 0, present: 0, on_leave: 0, pending_review: 0, not_started: 0, not_checked_in: 0, absent: 0 },
        },
      }],
      recent_activity: options?.params?.activity_page ? [
        { id: "event-1", employee_name: "Staf Aktivitas", event_type: "check_out", status: "present" },
      ] : [],
      activity_pages: options?.params?.activity_page ? 2 : 0,
    }) as never);

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);

    expect(await screen.findByText("22")).toBeInTheDocument();
    expect(screen.getByText("13,6%")).toBeVisible();
    expect(screen.getByRole("progressbar", { name: "Cakupan kehadiran shift" })).toHaveAttribute("aria-valuenow", "0");
    expect(screen.getByRole("link", { name: "Lihat karyawan aktif" })).toHaveAttribute("href", "/employees");
    expect(screen.getByText("3 pengajuan siap ditinjau")).toBeVisible();
    expect(screen.getByRole("link", { name: "Lihat semua pengajuan menunggu" })).toHaveAttribute("href", "/leave");
    const approvals = within(screen.getByRole("list", { name: "Pengajuan menunggu persetujuan" }));
    for (const label of ["Cuti tahunan", "Izin", "Sakit"]) expect(approvals.getByText(label)).toBeVisible();
    expect(approvals.getByRole("link", { name: "Tinjau pengajuan Petugas sick" })).toHaveAttribute("href", "/leave?stage=hr&request=sick");
    expect(screen.queryByRole("button", { name: /approve|reject/i })).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Lokasi"), { target: { value: "site-a" } });
    const today = await screen.findByRole("region", { name: "Hari ini · 13 Des" });
    expect(within(today).getByText("4")).toBeInTheDocument();
    expect(screen.getByText("Tidak ada pengajuan cuti, izin, atau sakit yang menunggu tinjauan Anda.")).toBeVisible();
    const followUp = screen.getByRole("heading", { name: "Persetujuan cuti, izin, dan sakit" });
    const comparison = screen.getByRole("heading", { name: "Perbandingan cakupan shift" });
    expect(followUp.compareDocumentPosition(comparison) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("1 lokasi dalam cakupan Ringkasan · Kantor Pusat")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /1 shift sudah mulai, belum absen/ }));
    expect(screen.getByText("Petugas mulai")).toBeVisible();
    expect(screen.queryByText("Petugas berikutnya")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Lihat absensi terlambat" })).toHaveAttribute(
      "href", "/attendance/live?date=2026-12-13&status=late&office_id=site-a",
    );
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: { office_id: "site-a", days: "7" },
    })));
    const chartDay = screen.getByRole("button", { name: "12 Des · 0 absensi tercatat" });
    fireEvent.focus(chartDay);
    expect(chartDay).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "11 Des · Tidak ada shift terjadwal" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Lihat semua aktivitas" }));
    expect(await screen.findByText("Staf Aktivitas")).toBeInTheDocument();
    expect(screen.getByText("Tercatat")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Berikutnya" }));
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ office_id: "site-a", activity_page: 2 }),
    })));
    client.clear();
  });
});
