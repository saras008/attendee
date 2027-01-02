import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { mergeSummary, type SiteAttendance } from "./model";
import DashboardPage from "./page";
import { api } from "@/lib/api/client";

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { user_id: "summary-user" } }, can: () => true }),
}));

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));

const coverage = (scheduled: number, present: number, on_leave = 0, not_checked_in = 0, not_started = 0, absent = 0) => ({
  scheduled, present, on_leave, pending_review: 0, not_started, not_checked_in, absent,
  rate: scheduled ? Math.round(100 * present / scheduled * 10) / 10 : null,
});
const emptyComparison = { current: coverage(0, 0), previous: coverage(0, 0), delta_points: null };

type RosterRowFixture = {
  employee_name: string; office_id: string; starts_at: string; ends_at: string; status: string; timezone: string;
};
type FixtureOptions = {
  office_id?: string; target_date?: string; activity_page?: number; roster_rows?: RosterRowFixture[];
};
type Fixture = {
  generated_at: string; snapshot_date: string; snapshot_timezone: string;
  period_start: string; previous_start: string; active_employees: number;
  leave_pending: number | null; leave_queue: unknown[]; organizations: unknown[];
  sites: unknown[]; employment: unknown[]; roster: unknown; roster_rows: RosterRowFixture[];
  roster_details_allowed: boolean; roster_pages: number; comparison: unknown; attendance: unknown[]; site_attendance: unknown[];
  recent_activity: unknown[]; activity_pages: number; is_historical: boolean;
  final_day: unknown; sites_with_different_local_date: number;
  running_shift?: unknown; kpis?: unknown; alerts?: unknown[];
  unavailable_signals: string[]; has_unfinished_shifts?: boolean;
};

function fixture(options?: FixtureOptions): Fixture {
  const snapshotDate = options?.target_date ?? "2026-12-13";
  const scoped = Boolean(options?.office_id);
  const site = { id: "site-a", name: "Kantor Pusat" };
  const running_shift = {
    timezone: "Asia/Makassar", local_date: "2026-12-13",
    need: 3, filled: 1, shortfall: 2, coverage_pct: 33.3, basis: "staffing_target",
    target_sites: 1, fallback_sites: 0, on_leave: 1, pending_review: 0, not_checked_in: 1,
    not_checked_in_overdue: 1,
  };
  const kpis = {
    pemenuhan_shift_berjalan: 33.3, kekurangan_personel: 2, hadir_tercatat: 3,
    belum_check_in: 1, belum_check_in_melewati_toleransi: 1,
    karyawan_aktif: scoped ? 4 : 22, terjadwal_hari_ini: 2,
    terlambat: 1, izin_sakit_cuti: 1, hadir_vs_aktif: scoped ? 75 : 13.6,
  };
  const alerts = [
    { id: "shortfall-site-a", severity: "kritis", title: "2 kekurangan personel di Kantor Pusat",
      detail: "1 dari 3 kebutuhan shift berjalan terisi", office_id: "site-a", href: null, target: "shortfall", shortfall_by_service: { security: 2 }, roster_status: null },
    { id: "not-checked-in", severity: "tinggi", title: "1 shift berjalan belum check-in melewati toleransi",
      detail: "Lihat petugas, lokasi, dan jam mulai", office_id: null, href: null, target: "roster", roster_status: "not_checked_in_overdue" },
    { id: "leave-queue", severity: "sedang", title: "3 pengajuan cuti, izin, atau sakit menunggu persetujuan",
      detail: null, office_id: null, href: "/leave", target: null, roster_status: null },
  ];
  const site_attendance = [{
    ...site, present: 2, late: 1, pending_review: 0, scheduled_today: 2,
    latitude: -5.1, longitude: 119.4, timezone: "Asia/Makassar", local_date: "2026-12-13",
    status: "kekurangan", status_label: "Kekurangan personel", need: 3, filled: 1, shortfall: 2,
    coverage_pct: 33.3, basis: "staffing_target", comparison: emptyComparison,
  }];
  const common = {
    generated_at: "2026-12-13T14:30:00+09:00", snapshot_date: "2026-12-13",
    snapshot_timezone: "Asia/Makassar", period_start: "2026-12-07", previous_start: "2026-11-30",
    organizations: [], sites: [site], employment: [], has_unfinished_shifts: true,
    is_historical: Boolean(options?.target_date),
    final_day: options?.target_date ? {
      scheduled: 2, filled: 2, shortfall: 0, coverage_pct: 100,
      pending_review: 0, on_leave: 1, absent: 0,
    } : null,
    sites_with_different_local_date: options?.target_date ? 2 : 0,
  };
  return {
    ...common,
    snapshot_date: snapshotDate,
    active_employees: scoped ? 4 : 22,
    leave_pending: scoped ? 0 : 3,
    leave_queue: scoped ? [] : ["annual", "permission", "sick"].map((type) => ({
      id: type, employee_name: `Petugas ${type}`, leave_type: type,
      stage: type === "sick" ? "hr" : "supervisor", queued_at: "2026-12-13T10:00:00+09:00",
      start_date: "2026-12-15", end_date: "2026-12-16",
    })),
    roster: coverage(2, 0, 0, 1, 1),
    roster_details_allowed: true, roster_pages: 1,
    comparison: { current: coverage(2, 0), previous: coverage(1, 0), delta_points: null },
    roster_rows: options?.roster_rows ?? [
      { employee_name: "Petugas mulai", office_id: "site-a", starts_at: "2026-12-13T13:00:00+09:00",
        ends_at: "2026-12-13T15:00:00+09:00", status: "not_checked_in", timezone: "Asia/Makassar" },
      { employee_name: "Petugas berikutnya", office_id: "site-a", starts_at: "2026-12-13T16:00:00+09:00",
        ends_at: "2026-12-13T22:00:00+09:00", status: "not_started", timezone: "Asia/Makassar" },
    ],
    attendance: [
      { date: "2026-12-11", present: 0, late: 0, pending_review: 0, scheduled: 0 },
      { date: "2026-12-12", present: 0, late: 0, pending_review: 0, scheduled: 1 },
      { date: "2026-12-13", present: 2, late: 1, pending_review: 0, scheduled: 2 },
    ],
    site_attendance,
    recent_activity: [], activity_pages: 0,
    running_shift, kpis, alerts,
    unavailable_signals: [],
    ...(options?.activity_page ? {
      recent_activity: [
        { id: "event-1", employee_name: "Staf Aktivitas", event_type: "check_out", status: "present",
          office_name: "Kantor Pusat", occurred_at: "2026-12-13T10:00:00+09:00" },
      ],
      activity_pages: 2, leave_pending: null, leave_queue: [],
    } : {}),
  } as Fixture;
}

function sectionPayload(full: Fixture, sections?: string, rosterPage?: number): Partial<Fixture> {
  if (!sections || sections === "all") return full;
  const keys = new Set(sections.split(","));
  const base = {
    generated_at: full.generated_at, snapshot_date: full.snapshot_date,
    snapshot_timezone: full.snapshot_timezone, organizations: full.organizations,
    sites: full.sites, sites_with_different_local_date: full.sites_with_different_local_date,
    is_historical: full.is_historical,
  };
  const live = {
    active_employees: full.active_employees, employment: full.employment, roster: full.roster,
    roster_rows: full.roster_rows.filter((_, index) => Math.floor(index / 50) === (rosterPage ?? 1) - 1),
    roster_details_allowed: full.roster_details_allowed, roster_pages: full.roster_pages, site_attendance: full.site_attendance,
    running_shift: full.running_shift, kpis: full.kpis, alerts: full.alerts?.slice(0, 2),
    unavailable_signals: full.unavailable_signals, has_unfinished_shifts: full.has_unfinished_shifts,
    final_day: full.final_day,
  };
  const queue = {
    alerts: full.alerts?.slice(2),
    leave_pending: full.leave_pending, leave_queue: full.leave_queue,
    recent_activity: full.recent_activity, activity_pages: full.activity_pages,
  };
  const trends = {
    period_start: full.period_start, previous_start: full.previous_start,
    attendance: full.attendance, comparison: full.comparison, site_attendance: full.site_attendance,
  };
  return {
    ...base,
    ...(keys.has("live") ? live : {}),
    ...(keys.has("queue") ? queue : {}),
    ...(keys.has("trends") ? trends : {}),
  };
}

it("ranks queue alerts before informational alerts and caps the combined list", () => {
  const info = {
    severity: "informasi" as const, title: "Shift", detail: null, office_id: null,
    href: null, target: null, roster_status: null,
  };
  const result = mergeSummary({
    generated_at: "2026-12-13T00:00:00Z", roster: coverage(0, 0),
    alerts: Array.from({ length: 20 }, (_, index) => ({
      ...info, id: String(index), oldest_at: new Date(2026, 0, 20 - index).toISOString(),
    })),
  }, { alerts: [{ ...info, id: "rejected-activity", severity: "sedang" }] });
  expect(result?.alerts).toHaveLength(20);
  expect(result?.alerts[0].id).toBe("rejected-activity");
  expect(result?.alerts[1].id).toBe("19");
  expect(result?.alerts.some(alert => alert.id === "0")).toBe(false);
});

it("matches reversed site trends by ID with linear lookup work", () => {
  const template = fixture().site_attendance[0] as SiteAttendance;
  const sites = Array.from({ length: 1000 }, (_, index) => ({ ...template, id: String(index) }));
  let reads = 0;
  const trends = sites.slice().reverse().map((site) => ({
    ...site,
    get id() { reads++; return site.id; },
    comparison: { ...emptyComparison, delta_points: Number(site.id) },
  }));
  const result = mergeSummary({
    generated_at: "2026-12-13T00:00:00Z", roster: coverage(0, 0), site_attendance: sites,
  }, undefined, { site_attendance: trends });
  expect(result?.site_attendance.map((site) => site.comparison.delta_points))
    .toEqual(sites.map((site) => Number(site.id)));
  expect(reads).toBeLessThanOrEqual(2 * sites.length);
});

describe("Ringkasan", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.history.replaceState(null, "", "/dashboard");
    vi.mocked(api.get).mockImplementation(async (_path, options) => {
      const params = (options?.params ?? {}) as Record<string, string | undefined>;
      const full = fixture({
        office_id: params.office_id,
        target_date: params.target_date,
        activity_page: params.activity_page ? Number(params.activity_page) : undefined,
      });
      if (params.roster_status === "not_checked_in_overdue") full.roster_rows = full.roster_rows.slice(0, 1);
      return sectionPayload(full, params.sections, params.roster_page ? Number(params.roster_page) : undefined) as never;
    });
  });

  afterEach(() => {
    window.localStorage.clear();
    window.history.replaceState(null, "", "/dashboard");
    vi.clearAllMocks();
  });

  it("hides stale activity while paging and returns to the last available page", async () => {
    const client = new QueryClient();
    let release!: () => void;
    const delay = new Promise<void>((resolve) => { release = resolve; });
    const pages: number[] = [];
    vi.mocked(api.get).mockImplementation(async (_, config) => {
      const { sections, activity_page } = config?.params as Record<string, string>;
      const page = Number(activity_page);
      if (page) pages.push(page);
      if (page === 2) await delay;
      const full = fixture({ activity_page: page });
      if (pages.length >= 2) full.activity_pages = 1;
      if (page === 2) full.recent_activity = [];
      return sectionPayload(full, sections) as never;
    });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    fireEvent.click(await screen.findByText("Lihat semua aktivitas"));
    await screen.findByText("Staf Aktivitas");
    fireEvent.click(screen.getByText("Berikutnya"));
    expect(await screen.findByText("Memuat aktivitas…")).toBeVisible();
    expect(screen.queryByText("Staf Aktivitas")).toBeNull();
    expect(screen.getByText("Berikutnya")).toBeDisabled();
    release();
    await waitFor(() => expect(pages).toEqual([1, 2, 1]));
    expect(await screen.findByText("Staf Aktivitas")).toBeVisible();
    await waitFor(() => expect(screen.getByText("Berikutnya")).toBeDisabled());
    client.clear();
  });

  it.each(["trends", "queue"])("shows live KPIs while %s is pending", async (pending) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    let release!: () => void;
    const delay = new Promise<void>((resolve) => { release = resolve; });
    vi.mocked(api.get).mockImplementation(async (_, config) => {
      const { sections } = config?.params as Record<string, string>;
      if (sections === pending) await delay;
      return sectionPayload(fixture({}), sections) as never;
    });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText("Hadir tercatat")).toBeVisible();
    fireEvent.click(screen.getByText("Lihat indikator pendukung"));
    expect(screen.getByText("22")).toBeVisible();
    const loading = pending === "trends" ? "Memuat tren kehadiran…" : "Memuat pengajuan dan aktivitas…";
    expect(screen.getByText(loading)).toBeVisible();
    release();
    await waitFor(() => expect(screen.queryByText(loading)).not.toBeInTheDocument());
    expect(screen.getByText("Kehadiran per lokasi")).toBeVisible();
    expect(screen.getByRole("list", { name: "Pengajuan menunggu persetujuan" })).toBeVisible();
    client.clear();
  });

  it("renders backend-authoritative KPIs, alerts, map and section-polled data", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);

    expect(await screen.findByText("22")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Lihat indikator pendukung"));
    expect(screen.getByText("13,6%")).toBeVisible();
    expect(screen.getByRole("progressbar", { name: "Cakupan shift berjalan" })).toHaveAttribute("aria-valuenow", "33");
    for (const label of ["Pemenuhan shift berjalan", "Kekurangan personel", "Hadir tercatat", "Belum check-in",
      "Karyawan aktif", "Terjadwal hari ini", "Terlambat", "Izin/sakit/cuti"]) {
      expect(screen.getAllByText(label).length).toBeGreaterThan(0);
    }
    expect(screen.queryByRole("link", { name: "Lihat absensi perlu tinjauan" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Lihat karyawan aktif" })).toHaveAttribute("href", "/employees");
    expect(screen.getByRole("link", { name: "Lihat absensi terlambat" })).toHaveAttribute(
      "href", "/attendance/live?date=2026-12-13&status=late&all_organizations=true",
    );
    expect(screen.getByRole("region", { name: "Peta lokasi Ringkasan" })).toBeVisible();
    expect(screen.getByText(/Seluruh petugas shift berjalan tanpa catatan masuk; bukan alpa/)).toBeVisible();
    expect(screen.getByText(/1 melewati toleransi/)).toBeVisible();
    expect(screen.queryByText(/Belum terhubung ke Ringkasan/)).not.toBeInTheDocument();
    expect(screen.getByText("Periode berjalan masih mencakup shift hari ini yang belum selesai.")).toBeVisible();

    const alerts = within(screen.getByRole("list", { name: "Peringatan Ringkasan" }));
    expect(alerts.getByText(/3 pengajuan cuti/)).toBeVisible();
    expect(alerts.getByText("2 kekurangan personel di Kantor Pusat")).toBeVisible();
    expect(alerts.getByText("1 shift berjalan belum check-in melewati toleransi")).toBeVisible();
    fireEvent.click(within(alerts.getByText("1 shift berjalan belum check-in melewati toleransi").closest("li")!).getByRole("button", { name: /Lihat rincian/ }));
    expect(await screen.findByText("Petugas mulai")).toBeVisible();
    expect(api.get).toHaveBeenLastCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ roster_status: "not_checked_in_overdue", roster_page: 1 }),
    }));
    fireEvent.click(screen.getByText("Lihat rincian kebutuhan"));
    expect(screen.getByText("Sekuriti · 2 belum terisi")).toBeVisible();
    expect(screen.getByText(/Kantor Pusat · Kebutuhan 3 · Terisi 1 · Kekurangan 2/)).toBeVisible();
    expect(screen.queryByText("Petugas berikutnya")).not.toBeInTheDocument();

    expect(screen.getByRole("heading", { name: "Persetujuan cuti, izin, dan sakit" })).toBeVisible();
    expect(screen.getByText("3 pengajuan siap ditinjau")).toBeVisible();
    expect(screen.getByRole("link", { name: "Lihat semua pengajuan menunggu" })).toHaveAttribute("href", "/leave");
    const approvals = within(screen.getByRole("list", { name: "Pengajuan menunggu persetujuan" }));
    for (const label of ["Cuti tahunan", "Izin", "Sakit"]) expect(approvals.getByText(label)).toBeVisible();
    expect(approvals.getByRole("link", { name: "Tinjau pengajuan Petugas sick" })).toHaveAttribute("href", "/leave?stage=hr&request=sick");

    const chartDay = screen.getByRole("button", { name: "12 Des · 0 absensi tercatat" });
    fireEvent.focus(chartDay);
    expect(chartDay).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "11 Des · Tidak ada shift terjadwal" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Lihat semua aktivitas" }));
    expect(await screen.findByText("Staf Aktivitas", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByText("Tercatat")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Berikutnya" }));
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ sections: "queue", activity_page: 2 }),
    })));
    const sections = vi.mocked(api.get).mock.calls.map((call) => (call[1]?.params as Record<string, string>)?.sections);
    expect(new Set(sections)).toEqual(new Set(["live", "queue", "trends"]));
    client.clear();
  });

  it("persists filters in URL/localStorage and sends target_date and office scope", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText("22")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Lokasi"), { target: { value: "site-a" } });
    fireEvent.change(screen.getByLabelText("Tanggal"), { target: { value: "2026-12-12" } });
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ office_id: "site-a", target_date: "2026-12-12" }),
    })));
    expect(window.location.search).toContain("office_id=site-a");
    expect(window.location.search).toContain("target_date=2026-12-12");
    expect(window.localStorage.getItem("smart-attendance:summary-filters:v1:summary-user:::")).toContain("site-a");
    expect(await screen.findByText("1 lokasi dalam cakupan Ringkasan · Kantor Pusat")).toBeInTheDocument();
    client.clear();
  });

  it("shows final day status and hides live alerts for a historical date", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText("22")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Tanggal"), { target: { value: "2026-12-12" } });
    expect(await screen.findByText("Pemenuhan shift (final)")).toBeInTheDocument();
    expect(screen.getByText("Tidak hadir")).toBeInTheDocument();
    expect(screen.getByText("Tanggal historis · peringatan aktif disembunyikan dan diganti status akhir hari.")).toBeVisible();
    expect(screen.getByText("2 lokasi memiliki tanggal bertugas berbeda menurut waktu setempat")).toBeVisible();
    expect(screen.queryByRole("progressbar", { name: "Cakupan shift berjalan" })).not.toBeInTheDocument();
    expect(screen.queryByText("Belum check-in")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Status akhir hari/ })).toBeInTheDocument();
    client.clear();
  });

  it("labels approved leave separately and states pending review is not filled or absent", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText("22")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Berizin \(cuti\/sakit\/izin\)/ })).toBeVisible();
    fireEvent.click(screen.getByText("Cara dihitung"));
    expect(screen.getByText(/belum dihitung terisi dan bukan alpa/)).toBeVisible();
    expect(screen.getByText(/Pemenuhan dibatasi maksimal 100%/)).toBeVisible();
    client.clear();
  });

  it("disables restricted drill-downs while retaining summary counts", async () => {
    vi.mocked(api.get).mockImplementation(async (_path, options) => {
      const full = fixture({ roster_rows: [] });
      full.roster_details_allowed = false;
      full.roster_pages = 0;
      return sectionPayload(full, String(options?.params?.sections)) as never;
    });
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText(/Akun Anda hanya dapat melihat jumlah shift/)).toBeVisible();
    expect(screen.getByRole("button", { name: /Terjadwal · 2/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Lihat rincian" })).toBeDisabled();
    expect(screen.queryByText(/Lihat shift ·/)).not.toBeInTheDocument();
    client.clear();
  });

  it("requests only live rows for selection and resets the drill-down on scope change", async () => {
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    await screen.findByText("22");
    vi.mocked(api.get).mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Shift berjalan" }));
    expect(await screen.findByText("Petugas mulai")).toBeVisible();
    expect(api.get).toHaveBeenCalledTimes(1);
    expect(api.get).toHaveBeenCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ sections: "live", roster_status: "running", roster_page: 1 }),
    }));
    fireEvent.change(screen.getByLabelText("Lokasi"), { target: { value: "site-a" } });
    expect((await screen.findByText("Lihat shift · Terjadwal")).closest("details")).not.toHaveAttribute("open");
    expect(api.get).toHaveBeenCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ office_id: "site-a", roster_status: "scheduled", roster_page: 1 }),
    }));
    client.clear();
  });

  it("paginates live detail only and recovers the last matching page after refresh", async () => {
    let count = 105;
    vi.mocked(api.get).mockImplementation(async (_path, options) => {
      const params = (options?.params ?? {}) as Record<string, string | undefined>;
      const full = fixture({
        roster_rows: Array.from({ length: count }, (_, index) => ({
          employee_name: `Petugas ${index + 1}`, office_id: "site-a",
          starts_at: "2026-12-13T13:00:00+09:00", ends_at: "2026-12-13T15:00:00+09:00",
          status: "not_started" as const, timezone: "Asia/Makassar",
        })),
      });
      full.roster_pages = Math.ceil(count / 50);
      full.roster = coverage(count, 0, 0, 0, count);
      return sectionPayload(full, params.sections, params.roster_page ? Number(params.roster_page) : undefined) as never;
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText("22")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Belum mulai · 105/ }));
    expect(await screen.findByText("Petugas 1")).toBeVisible();
    vi.mocked(api.get).mockClear();
    expect(screen.queryByText("Petugas 51")).not.toBeInTheDocument();
    expect(screen.getByText("Halaman 1 dari 3")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Berikutnya" }));
    expect(await screen.findByText("Petugas 51")).toBeVisible();
    expect(api.get).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Berikutnya" }));
    expect(await screen.findByText("Petugas 101")).toBeVisible();
    count = 55;
    vi.mocked(api.get).mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Perbarui" }));
    expect(await screen.findByText("Halaman 2 dari 2")).toBeVisible();
    expect(screen.getByText("Petugas 51")).toBeVisible();
    expect(screen.getByRole("button", { name: /Belum mulai · 55/ })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("admin/dashboard/summary", expect.objectContaining({
      params: expect.objectContaining({ sections: "live", roster_page: 2, roster_status: "not_started" }),
    })));
    client.clear();
  });

  it("renders redacted employee names supplied by the server", async () => {
    vi.mocked(api.get).mockImplementation(async (_path, options) => {
      const params = (options?.params ?? {}) as Record<string, string | undefined>;
      const full = fixture({
        roster_rows: [{ employee_name: "Petugas", office_id: "site-a",
          starts_at: "2026-12-13T13:00:00+09:00", ends_at: "2026-12-13T15:00:00+09:00",
          status: "not_checked_in", timezone: "Asia/Makassar" }],
      });
      return sectionPayload(full, params.sections) as never;
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText("22")).toBeInTheDocument();
    fireEvent.click(screen.getByText(/1 shift berjalan belum check-in melewati toleransi/)
      .closest("li")!.querySelector("button")!);
    expect(await screen.findByRole("rowheader", { name: "Petugas" })).toBeVisible();
    client.clear();
  });

  it("shows stale-data failure indicator without replacing the last successful counts", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    expect(await screen.findByText("22")).toBeInTheDocument();
    vi.mocked(api.get).mockRejectedValueOnce(new Error("network down"));
    fireEvent.click(screen.getByRole("button", { name: /Perbarui/ }));
    expect(await screen.findByText(/Pembaruan gagal\. Data tertunda sejak/)).toBeVisible();
    expect(screen.getByText("22")).toBeInTheDocument();
    client.clear();
  });

  it("counts consecutive failures by source and clears them only after that source recovers", async () => {
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    await screen.findByText("22");
    const refresh = screen.getByRole("button", { name: /Perbarui/ });
    for (let cycle = 1; cycle <= 2; cycle++) {
      vi.mocked(api.get).mockRejectedValueOnce(new Error("attendance unavailable"));
      fireEvent.click(refresh);
      await waitFor(() => expect(client.getQueryCache().findAll({
        queryKey: ["dashboard-summary", "live"],
      })[0].state.errorUpdateCount).toBe(cycle));
      await waitFor(() => expect(refresh).toBeEnabled());
      expect(screen.getByText("22")).toBeInTheDocument();
      expect(screen.queryByText(/Tren gagal/)).toBeNull();
      if (cycle === 1) expect(screen.queryByText(/Kehadiran gagal/)).toBeNull();
    }
    expect(await screen.findByText(/Kehadiran gagal diperbarui 2 kali/)).toBeVisible();
    fireEvent.click(refresh);
    await waitFor(() => expect(screen.queryByText(/Kehadiran gagal/)).toBeNull());
    client.clear();
  });

  it("discards a late live result and hides old counts while the new site is unavailable", async () => {
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    await screen.findByText("22");
    let release!: () => void;
    const delay = new Promise<void>((resolve) => { release = resolve; });
    vi.mocked(api.get).mockImplementation(async (_, config) => {
      const params = config?.params;
      if (params?.sections === "live") {
        if (params.office_id) throw new Error("site unavailable");
        await delay;
      }
      return sectionPayload(fixture(), String(params?.sections)) as never;
    });
    fireEvent.click(screen.getByRole("button", { name: /Perbarui/ }));
    fireEvent.change(screen.getByLabelText("Lokasi"), { target: { value: "site-a" } });
    await screen.findByText("Data tidak tersedia");
    expect(await screen.findByText(/Tren kehadiran ·/)).toBeVisible();
    expect(screen.getByText("Persetujuan cuti, izin, dan sakit")).toBeVisible();
    release();
    await delay;
    expect(screen.queryByText("22")).toBeNull();
    expect(screen.getByLabelText("Lokasi")).toHaveValue("site-a");
    client.clear();
  });

  it("hides the last snapshot if a new request loses office permission", async () => {
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><DashboardPage /></QueryClientProvider>);
    await screen.findByText("22");
    vi.mocked(api.get).mockRejectedValueOnce(Object.assign(new Error("forbidden"), { status: 403 }));
    fireEvent.click(screen.getByRole("button", { name: /Perbarui/ }));
    await screen.findByText(/Akses ringkasan untuk pilihan/);
    expect(screen.queryByText("22")).toBeNull();
    expect(screen.queryByText("Petugas sick")).toBeNull();
    client.clear();
  });
});
