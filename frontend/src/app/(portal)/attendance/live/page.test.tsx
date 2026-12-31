import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AttendanceLivePage from "./page";
import { api } from "@/lib/api/client";

const navigation = vi.hoisted(() => ({ params: "date=2026-12-13" }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(navigation.params),
}));

const access = vi.hoisted(() => ({ user: "viewer-1", role: "auditor", export: false, read: true }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: { permissions: {
      user_id: access.user, organization_id: "org-1", roles: [access.role],
      organization_ids: ["org-1"], office_ids: ["office-1"], reports_modes: ["rekap"],
    } },
    can: (permission: string) => permission === "employees.read" ? access.read : permission === "reports.export" && access.export,
  }),
}));

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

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
      id: "rec-1", roster_assignment_id: "duty-1", organization_id: "org-1", employee_id: "emp-1",
      employee_name: "Petugas Satu", employee_number: "NIP-1",
      office_id: "office-1", office_name: "Kantor Pusat", office_timezone: "Asia/Jayapura", shift_name: "Pagi",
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
      id: "rec-2", roster_assignment_id: "duty-2", organization_id: "org-1", employee_id: "emp-2",
      employee_name: "Petugas Dua", employee_number: "NIP-2",
      office_id: "office-1", office_name: "Kantor Pusat", office_timezone: "Asia/Jayapura", shift_name: "Siang",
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
  let records: ReturnType<typeof recordsFixture>;
  beforeEach(() => {
    records = recordsFixture();
    access.export = false;
    access.role = "auditor";
    access.read = true;
    access.user = "viewer-1";
    localStorage.clear();
    vi.mocked(api.get).mockImplementation(async (path) => {
      if (path === "admin/dashboard/summary") return summaryFixture() as never;
      if (path === "attendance/matrix") {
        const { employee_id, employee_name, employee_number } = records.items[0];
        return {
          items: [{ employee_id, employee_name, employee_number, records: records.items }],
          total: 1, page: 1, page_size: 10, pages: 1,
        } as never;
      }
      if (path === "attendance/records") return records as never;
      if (path === "offices") return { items: [{ id: "office-1", name: "Kantor Pusat" }], total: 1, page: 1, page_size: 100, pages: 1 } as never;
      if (String(path).endsWith("/timeline")) return { events: [], corrections: [] } as never;
      if (path === "/photo-reviews") return [] as never;
      if (String(path).endsWith("/attempts")) return [] as never;
      if (String(path).endsWith("/location-audit")) return { attempts: [], decisions: [] } as never;
      throw new Error(`Unexpected GET ${path}`);
    });
  });

  afterEach(() => { navigation.params = "date=2026-12-13"; vi.clearAllMocks(); });

  it.each([true, false])("memeriksa hak sumber selisih di luar halaman aktif %s", async allowed => {
    const id = "c819132a-de7c-41cf-a289-ee9c3a0a2346";
    navigation.params += "&record_id=" + id;
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path === "attendance/records/" + id) {
        if (!allowed) throw new Error("403");
        return { ...records.items[0], id, employee_name: "Sumber malam" } as never;
      }
      return fallback(path, options);
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    if (allowed) expect(await screen.findByRole("dialog")).toHaveTextContent("Sumber malam");
    else {
      await screen.findByText(/Catatan sumber tidak tersedia/);
      expect(screen.queryByRole("dialog")).toBeNull();
    }
    client.clear();
  });

  it("keeps Driver and the rejected event period when opening a dashboard alert", async () => {
    navigation.params += "&service_line=driver&rejected_activity=true&date_from=2026-12-07&office_id=office-1";
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    expect(await screen.findByLabelText("Filter jenis jasa")).toHaveValue("driver");
    expect(api.get).toHaveBeenCalledWith("attendance/records", expect.objectContaining({
      params: expect.objectContaining({ service_line: "driver", office_id: "office-1",
        rejected_activity: true, date_from: "2026-12-07", date_to: "2026-12-13", primary_only: false }),
    }));
    fireEvent.click(screen.getByText("Hapus filter aktivitas"));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("attendance/records", expect.objectContaining({
      params: expect.objectContaining({ service_line: "driver", date_from: "2026-12-13", primary_only: true }),
    })));
  });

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
      if (path === "attendance/records") return records as never;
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

  function consecutiveShifts() {
    const first = records.items[0];
    if (!first.actual_check_out) throw new Error("Fixture shift pertama harus sudah selesai");
    records.items[1] = {
      ...first, id: "rec-night", roster_assignment_id: "duty-night", shift_name: "Malam",
      scheduled_check_in: first.scheduled_check_out,
      actual_check_in: first.actual_check_out,
      occurred_at: first.scheduled_check_out,
      scheduled_check_out: "2026-12-14T03:00:00+09:00",
      actual_check_out: "2026-12-14T03:00:00+09:00",
      actual_work_minutes: 660,
    };
  }

  it("groups both shifts in the same monthly cell and opens the selected record in site time", async () => {
    consecutiveShifts();
    navigation.params += "&office_id=office-1&service_line=security";
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Matriks Kehadiran" }));
    const matrix = within(await screen.findByRole("table", { name: "Matriks Kehadiran Desember 2026" }));
    expect(api.get).toHaveBeenCalledWith("attendance/matrix", {
      params: expect.objectContaining({
        date_from: "2026-12-01", date_to: "2026-12-31", office_id: "office-1",
        service_line: "security", primary_only: true, page: 1, page_size: 10,
      }),
    });
    const days = matrix.getAllByRole("cell");
    expect(days).toHaveLength(31);
    expect(days[13]).toHaveTextContent("—");
    const shifts = within(days[12]);
    expect(shifts.getAllByRole("button")).toHaveLength(2);
    for (const [name, id] of [[/Pagi · Kantor Pusat · 08:00 WIT/, "rec-1"], [/Malam · Kantor Pusat · 16:00 WIT/, "rec-night"]] as const) {
      fireEvent.click(shifts.getByRole("button", { name }));
      const dialog = await screen.findByRole("dialog");
      expect(dialog).toHaveTextContent("Petugas Satu · 2026-12-13");
      await waitFor(() => expect(api.get).toHaveBeenCalledWith(`attendance/records/${id}/attempts`));
      fireEvent.keyDown(dialog, { key: "Escape" });
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    }
    client.clear();
  });

  it("keeps consecutive shifts separate and shows the original duty date after midnight", async () => {
    consecutiveShifts();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);

    const table = within(await screen.findByRole("table"));
    const shifts = await table.findAllByRole("row", { name: /Petugas Satu/ });
    expect(shifts).toHaveLength(2);
    expect(within(shifts[0]).getByText("Pagi")).toBeVisible();
    expect(within(shifts[1]).getByText("Malam")).toBeVisible();
    expect(within(shifts[1]).getByText("03:00 WIT")).toBeVisible();
    for (const shift of shifts) {
      expect(within(shift).getByText("13 Des 2026")).toBeVisible();
    }
    fireEvent.click(within(shifts[1]).getByRole("button", { name: "Detail" }));
    const dialog = within(await screen.findByRole("dialog"));
    expect(dialog.getByText(/Petugas Satu · 2026-12-13/)).toBeVisible();
    expect(dialog.getByText(/Kantor Pusat · Malam · WIT/)).toBeVisible();
    expect(dialog.getByText("Pulang aktual").nextElementSibling).toHaveTextContent(/14 Des 2026.*03[.:]00/);
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("attendance/records/rec-night/attempts"));
    client.clear();
  });

  it("requests the whole leap month and distinguishes a failed matrix from an empty result", async () => {
    navigation.params = "date=2028-01-31&status=late";
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    let failed = false;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path === "attendance/matrix" && options?.params?.date_from === "2028-02-01") {
        if (!failed) {
          failed = true;
          throw { status: 503 };
        }
        return { items: [], page: 1, pages: 0, total: 0, page_size: 10 } as never;
      }
      return fallback(path, options);
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Matriks Kehadiran" }));
    fireEvent.change(screen.getByLabelText("Bulan matriks"), { target: { value: "2028-02" } });
    const retry = await screen.findByRole("button", { name: "Coba lagi" });
    expect(screen.getByLabelText("Tanggal bertugas")).toHaveValue("2028-02-29");
    expect(screen.queryByText("Tidak ada hasil untuk filter ini")).toBeNull();
    expect(api.get).toHaveBeenCalledWith("attendance/matrix", {
      params: expect.objectContaining({ date_from: "2028-02-01", date_to: "2028-02-29", attendance_status: "late" }),
    });
    fireEvent.click(retry);
    expect(await screen.findByText("Tidak ada hasil untuk filter ini")).toBeVisible();
    client.clear();
  });

  it("applies sorting before pagination and saves only scoped non-personal options", async () => {
    access.export = true;
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = <QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>;
    const { rerender } = render(view);
    await screen.findByText("Petugas Satu");
    fireEvent.change(screen.getByLabelText("Cari catatan absensi karyawan"), { target: { value: "NIP-123" } });
    fireEvent.change(screen.getByLabelText("Urutkan"), { target: { value: "employee_name:asc" } });
    fireEvent.change(screen.getByLabelText("Baris"), { target: { value: "25" } });
    fireEvent.change(screen.getByLabelText("Filter status kehadiran"), { target: { value: "late" } });
    expect(api.get).toHaveBeenCalledWith("attendance/records", {
      params: expect.objectContaining({ page: 1, page_size: 25, sort_by: "employee_name", sort_order: "asc", attendance_status: "late" }),
    });
    const href = screen.getByRole("link", { name: /Buka Rekap/ }).getAttribute("href");
    expect(href).toContain("attendance_status=late");
    expect(href).not.toContain("NIP-123");
    fireEvent.click(screen.getByText("Kolom dan filter tersimpan"));
    fireEvent.click(screen.getByRole("checkbox", { name: "Verifikasi" }));
    fireEvent.click(screen.getByText("Simpan tampilan"));
    expect(JSON.stringify(localStorage)).not.toContain("NIP-123");
    fireEvent.click(screen.getByText("Atur ulang"));
    expect(await screen.findByRole("columnheader", { name: "Verifikasi" })).toBeVisible();
    fireEvent.click(screen.getByText("Terapkan tampilan"));
    await screen.findByText("Petugas Satu");
    expect(screen.queryByRole("columnheader", { name: "Verifikasi" })).toBeNull();
    expect(screen.getByLabelText("Filter status kehadiran")).toHaveValue("late");
    access.user = "viewer-2";
    rerender(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    fireEvent.click(screen.getByText("Kolom dan filter tersimpan"));
    fireEvent.click(screen.getByText("Terapkan tampilan"));
    expect(screen.getByText("Belum ada tampilan tersimpan.")).toBeVisible();
    client.clear();
  });

  it("orders events, corrections and reviews without exposing raw evidence", async () => {
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path.endsWith("/timeline")) return {
        events: [
          { id: "out", at: "2026-12-13T16:00:00+09:00", kind: "check_out", source: "online" },
          { id: "in", at: "2026-12-13T08:02:00+09:00", kind: "check_in", source: "offline",
            face_score: "SECRET-SCORE", photo_url: "SECRET-PHOTO", latitude: "SECRET-COORD" },
        ],
        corrections: [{ id: "c", created_at: "2026-12-13T16:15:00+09:00", approval_status: "approved" }],
      } as never;
      if (path.endsWith("/location-audit")) return { attempts: [], decisions: [
        { id: "approval", created_at: "2026-12-13T17:00:00+09:00", decision: "approved" },
      ] } as never;
      return fallback(path, options);
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    fireEvent.click((await screen.findAllByRole("button", { name: "Detail" }))[0]);
    const list = await screen.findByRole("list", { name: "Kronologi penugasan" });
    await waitFor(() => expect(within(list).getAllByRole("listitem")).toHaveLength(4));
    const entries = within(list).getAllByRole("listitem");
    expect(entries[0]).toHaveTextContent("Absen masuk · Luring");
    expect(entries[1]).toHaveTextContent("Absen pulang · Daring");
    expect(entries[2]).toHaveTextContent("Pengajuan koreksi · Disetujui");
    expect(entries[3]).toHaveTextContent("Tinjauan · Disetujui");
    expect(screen.getByRole("dialog").innerHTML).not.toContain("SECRET-");
    expect(screen.queryByRole("img")).toBeNull();
    client.clear();
  });

  it("suppresses restricted location evidence and clears the table on revoked access", async () => {
    Object.assign(records.items[0], {
      location_review: { event_type: "check_in", attempted_at: records.items[0].occurred_at, employee_reason: "Alasan privat" },
      latest_review_decision: "approved", latest_review_comments: "Catatan privat",
    });
    let revoked = false;
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path.endsWith("/location-audit") || (revoked && path === "attendance/records")) throw { status: 403 };
      return fallback(path, options);
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    fireEvent.click((await screen.findAllByRole("button", { name: "Detail" }))[0]);
    expect(await screen.findByText("Akses ke riwayat lokasi dibatasi.")).toBeVisible();
    expect(screen.getByRole("dialog")).not.toHaveTextContent("privat");
    revoked = true;
    await client.invalidateQueries({ queryKey: ["attendance-records"] });
    expect(await screen.findByText("Akses ke catatan absensi tidak tersedia.")).toBeVisible();
    expect(screen.queryByText("Petugas Satu")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByRole("link", { name: /Buka Rekap/ })).toBeNull();
    client.clear();
  });

  it("blocks requests when the session lacks read permission", () => {
    access.read = false;
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    expect(screen.getByRole("alert")).toHaveTextContent("Akses ke catatan absensi tidak tersedia.");
    expect(api.get).not.toHaveBeenCalled();
  });

  it("opens a separate assignment queue and submits a missing overnight checkout with its original version", async () => {
    access.role = "supervisor";
    const record = {
      ...records.items[0], review_version: "before", actual_check_in: "2020-12-13T14:00:30Z",
      actual_check_out: null, attendance_date: "2020-12-13", shift_name: "Malam",
    };
    navigation.params = "date=2020-12-13";
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path === "attendance/records") return { ...records, items: [record] } as never;
      if (path === "attendance/records/rec-1") return record as never;
      if (path === "attendance/approvals/pending") return { items: [], pages: 0 } as never;
      if (path === "attendance/records/rec-1/time-corrections") return [] as never;
      return fallback(path, options);
    });
    vi.mocked(api.post).mockResolvedValue({ status: "pending" });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);
    fireEvent.click(await screen.findByRole("button", { name: "Detail" }));
    const detail = within(await screen.findByRole("dialog"));
    expect(detail.queryByRole("button", { name: "Setujui" })).toBeNull();
    fireEvent.click(detail.getByRole("button", { name: "Buka antrean tinjauan" }));
    expect(await screen.findByLabelText("Usulan masuk")).toHaveValue("2020-12-13T23:00");
    expect(api.get).toHaveBeenCalledWith("attendance/approvals/pending", {
      params: expect.objectContaining({ record_id: "rec-1" }),
    });
    expect(screen.queryByRole("table")).toBeNull();
    fireEvent.change(screen.getByLabelText("Usulan pulang"), { target: { value: "2020-12-14T07:00" } });
    fireEvent.click(screen.getByText("Periksa usulan"));
    expect(screen.getByRole("alert")).toHaveTextContent("referensi bukti");
    expect(api.post).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Alasan koreksi"), { target: { value: "Kelalaian pencatatan" } });
    fireEvent.change(screen.getByLabelText("Referensi bukti"), { target: { value: "Log uji 21" } });
    fireEvent.click(screen.getByText("Periksa usulan"));
    expect(screen.getByText(/peninjau lain yang berwenang/)).toBeVisible();
    fireEvent.click(screen.getByText("Kirim koreksi"));
    expect(await screen.findByText("Koreksi diajukan untuk persetujuan independen.")).toBeVisible();
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith("attendance/records/rec-1/time-corrections", {
      original_check_in: "2020-12-13T14:00:30Z", original_check_out: null, review_version: "before",
      actual_check_out: "2020-12-13T22:00:00.000Z", reason: "Kelalaian pencatatan", evidence: "Log uji 21",
    });
    client.clear();
  });

  it("keeps auditor detail read-only without access to the review queue", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><AttendanceLivePage /></QueryClientProvider>);

    const details = await screen.findAllByRole("button", { name: "Detail" });
    fireEvent.click(details[1]);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Bukti tidak lengkap")).toBeVisible();
    expect(within(dialog).getByText(/menunggu keputusan peninjau/)).toBeVisible();
    expect(within(dialog).queryByRole("button", { name: "Buka antrean tinjauan" })).toBeNull();
    expect(within(dialog).queryByRole("link", { name: "Buka alur persetujuan" })).toBeNull();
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
