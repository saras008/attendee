import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AttendanceLivePage from "./page";
import { api } from "@/lib/api/client";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("date=2026-12-13"),
}));

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));

const summaryFixture = (overrides?: Record<string, unknown>) => ({
  generated_at: "2026-12-13T14:30:00+09:00",
  snapshot_date: "2026-12-13",
  snapshot_timezone: "Asia/Makassar",
  is_historical: false,
  sites_with_different_local_date: 2,
  final_day: null,
  running_shift: {
    timezone: "Asia/Makassar", local_date: "2026-12-13",
    need: 10, filled: 6, shortfall: 4, coverage_pct: 60, basis: "staffing_target",
    target_sites: 1, fallback_sites: 0, on_leave: 1, pending_review: 1,
    not_checked_in: 3, not_checked_in_overdue: 2,
  },
  kpis: {
    pemenuhan_shift_berjalan: 60, kekurangan_personel: 4, hadir_tercatat: 6,
    belum_check_in: 3, belum_check_in_melewati_toleransi: 2,
    karyawan_aktif: 22, terjadwal_hari_ini: 10, terlambat: 1,
    izin_sakit_cuti: 1, hadir_vs_aktif: 27.3,
  },
  alerts: [],
  unavailable_signals: [],
  ...overrides,
});

const recordsFixture = () => ({
  items: [
    {
      id: "rec-1", organization_id: "org-1", employee_id: "emp-1",
      employee_name: "Petugas Satu", employee_number: "NIP-1",
      office_id: "office-1", office_name: "Kantor Pusat", shift_name: "Pagi",
      attendance_type: "check_in", status: "present", attendance_date: "2026-12-13",
      attendance_status: "present", approval_status: "approved",
      verification_status: "terverifikasi", exception_codes: [],
      check_in_status: null, check_out_status: null,
      scheduled_check_in: "2026-12-13T08:00:00+09:00",
      scheduled_check_out: "2026-12-13T16:00:00+09:00",
      actual_check_in: "2026-12-13T08:02:00+09:00",
      actual_check_out: "2026-12-13T16:00:00+09:00",
      late_minutes: 0, early_departure_minutes: 0, actual_work_minutes: 478,
      overtime_minutes: 0, occurred_at: "2026-12-13T08:02:00+09:00", received_at: null,
    },
    {
      id: "rec-2", organization_id: "org-1", employee_id: "emp-2",
      employee_name: "Petugas Dua", employee_number: "NIP-2",
      office_id: "office-1", office_name: "Kantor Pusat", shift_name: "Siang",
      attendance_type: "check_in", status: "pending_review", attendance_date: "2026-12-13",
      attendance_status: "pending_review", approval_status: "pending",
      verification_status: "bukti_tidak_lengkap", exception_codes: ["outside_geofence"],
      check_in_status: null, check_out_status: null,
      scheduled_check_in: "2026-12-13T14:00:00+09:00",
      scheduled_check_out: "2026-12-13T22:00:00+09:00",
      actual_check_in: "2026-12-13T14:05:00+09:00", actual_check_out: null,
      late_minutes: 5, early_departure_minutes: 0, actual_work_minutes: 0,
      overtime_minutes: 0, occurred_at: "2026-12-13T14:05:00+09:00", received_at: null,
    },
  ],
  total: 2, page: 1, page_size: 20, pages: 1,
});

describe("Shift berjalan & Catatan absensi", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockImplementation(async (path) => {
      if (path === "admin/dashboard/summary") return summaryFixture() as never;
      if (path === "attendance/records") return recordsFixture() as never;
      if (path === "offices") return { items: [{ id: "office-1", name: "Kantor Pusat" }], total: 1, page: 1, page_size: 100, pages: 1 } as never;
      if (String(path).endsWith("/attempts")) return [] as never;
      if (String(path).endsWith("/location-audit")) return { attempts: [], decisions: [] } as never;
      throw new Error(`Unexpected GET ${path}`);
    });
  });

  afterEach(() => vi.clearAllMocks());

  it("uses only the summary endpoint for KPIs and shows canonical labels and freshness", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);

    const kpiBlock = await screen.findByRole("region", { name: "Shift berjalan · 13 Des 2026" });
    await within(kpiBlock).findByText("60%");
    for (const label of ["Pemenuhan shift berjalan", "Kekurangan personel", "Hadir tercatat", "Belum check-in"]) {
      expect(within(kpiBlock).getByText(label)).toBeVisible();
    }
    expect(within(kpiBlock).getByText("60%")).toBeVisible();
    expect(within(kpiBlock).getByText("2 melewati toleransi · bukan alpa")).toBeVisible();
    expect(screen.getByRole("region", { name: "Angka pendukung shift berjalan" })).toBeVisible();
    expect(screen.getByText(/Asia\/Makassar/)).toBeVisible();
    expect(screen.getByText("2 lokasi memiliki tanggal bertugas berbeda menurut waktu setempat")).toBeVisible();

    expect(api.get).not.toHaveBeenCalledWith("attendance/overview", expect.anything());
    expect(api.get).toHaveBeenCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ target_date: "2026-12-13", days: 7 }),
    }));
    expect(api.get).toHaveBeenCalledWith("attendance/records", expect.objectContaining({
      params: expect.objectContaining({ date_from: "2026-12-13", date_to: "2026-12-13" }),
    }));

    const table = within(screen.getByRole("region", { name: "Catatan absensi" }));
    expect(table.getByRole("heading", { name: "Daftar catatan absensi" })).toBeVisible();
    expect(table.getByText(/hanya mempersempit tabel Catatan absensi, bukan angka KPI/)).toBeVisible();
    const tableBody = within(table.getByRole("table"));
    expect(tableBody.getByText("Terverifikasi")).toBeVisible();
    expect(tableBody.getByText("Bukti tidak lengkap")).toBeVisible();
    expect(tableBody.getByText("Perlu tinjauan")).toBeVisible();
    expect(table.queryByText("Perlu Review")).not.toBeInTheDocument();
    expect(table.queryByText("Alpa")).not.toBeInTheDocument();
    expect(screen.queryByText(/Belum terhubung ke Ringkasan/)).not.toBeInTheDocument();
    client.clear();
  });

  it("applies common scope to both endpoints and table-only filters to records only", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    expect(await screen.findByText("Petugas Satu")).toBeVisible();

    fireEvent.change(screen.getByLabelText("Filter site"), { target: { value: "office-1" } });
    fireEvent.change(screen.getByLabelText("Filter shift"), { target: { value: "Pagi" } });

    await waitFor(() => expect(api.get).toHaveBeenCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ office_id: "office-1" }),
    })));
    expect(api.get).toHaveBeenCalledWith("attendance/records", expect.objectContaining({
      params: expect.objectContaining({ office_id: "office-1", shift_search: "Pagi" }),
    }));
    const summaryCalls = vi.mocked(api.get).mock.calls.filter(([path]) => path === "admin/dashboard/summary");
    expect(summaryCalls.every(([, options]) => !("shift_search" in (options?.params ?? {})))).toBe(true);
    client.clear();
  });

  it("shows final day figures with a date label for a historical date and no shift berjalan label", async () => {
    vi.mocked(api.get).mockImplementation(async (path) => {
      if (path === "admin/dashboard/summary") return summaryFixture({
        is_historical: true,
        running_shift: null,
        final_day: {
          scheduled: 10, filled: 8, shortfall: 2, coverage_pct: 80,
          pending_review: 1, on_leave: 1, absent: 1,
        },
      }) as never;
      if (path === "attendance/records") return recordsFixture() as never;
      if (path === "offices") return { items: [] } as never;
      return [] as never;
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);

    const historical = await screen.findByRole("region", { name: "Status akhir hari · 13 Des 2026" });
    expect(within(historical).getByText("Pemenuhan akhir hari")).toBeVisible();
    expect(within(historical).getByText("Tidak hadir")).toBeVisible();
    expect(screen.queryByRole("region", { name: /Shift berjalan/ })).not.toBeInTheDocument();
    expect(screen.queryByText("Pemenuhan shift berjalan")).not.toBeInTheDocument();
    client.clear();
  });

  it("keeps the detail dialog read-only with a link to the approval workflow", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);

    const details = await screen.findAllByRole("button", { name: "Detail" });
    fireEvent.click(details[1]);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Bukti tidak lengkap")).toBeVisible();
    expect(within(dialog).getByRole("link", { name: "Buka alur persetujuan" })).toHaveAttribute("href", "/leave");
    expect(within(dialog).queryByRole("button", { name: "Setujui" })).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Tolak" })).not.toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: "Percobaan ditolak" })).toBeVisible();
    await waitFor(() =>
      expect(within(dialog).getByText("Tidak ada percobaan ditolak lainnya.")).toBeVisible(),
    );
    expect(api.get).toHaveBeenCalledWith(expect.stringContaining("/attempts"));
    expect(api.get).toHaveBeenCalledWith(expect.stringContaining("/location-audit"));
    client.clear();
  });
});
