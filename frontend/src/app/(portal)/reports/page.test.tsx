import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PermissionsPayload } from "@/lib/api/types";

const apiGet = vi.fn();
const apiDownload = vi.fn();
vi.mock("@/lib/api/client", () => ({
  api: { get: (...args: unknown[]) => apiGet(...args) },
  apiDownload: (...args: unknown[]) => apiDownload(...args),
  ApiError: class extends Error {},
}));

const navigation = vi.hoisted(() => ({
  params: new URLSearchParams(),
  push: vi.fn(),
  replace: vi.fn(),
}));
vi.mock("next/navigation", () => ({
  useSearchParams: () => navigation.params,
  useRouter: () => ({ push: navigation.push, replace: navigation.replace }),
}));

const sessionState = vi.hoisted(() => ({
  permissions: {
    roles: ["super_admin"],
    organization_ids: ["org-1"],
    is_super_admin: true,
    permissions: {
      "reports.read": true,
      "reports.export": true,
      "reports.personal_detail": true,
      "client_portal.read": true,
    },
    reports_modes: ["monitoring", "rekap", "tata-kelola"],
    reports_monitoring_source: "summary",
  } as unknown as PermissionsPayload,
}));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: sessionState.permissions } }),
}));

import ReportsPage from "./page";

const offices = {
  items: [
    {
      id: "office-1",
      name: "Griya Resik Mandiri HQ",
      organization_id: "org-1",
    },
    { id: "office-2", name: "Gudang Timur", organization_id: "org-1" },
  ],
  total: 2,
  page: 1,
  page_size: 100,
};

const summary = {
  generated_at: "2026-12-11T01:00:00Z",
  snapshot_date: "2026-12-11",
  snapshot_timezone: "Asia/Jakarta",
  organizations: [{ id: "org-1", name: "Primary Org" }],
  sites: [
    {
      id: "office-1",
      name: "Griya Resik Mandiri HQ",
      organization_id: "org-1",
    },
    { id: "office-2", name: "Gudang Timur", organization_id: "org-1" },
  ],
  site_attendance: [
    {
      id: "office-1",
      name: "Griya Resik Mandiri HQ",
      need: 10,
      filled: 8,
      shortfall: 2,
      coverage_pct: 80,
      basis: "scheduled_shift",
      status: "kekurangan",
      status_label: "Kekurangan personel",
      present: 8,
      late: 1,
      pending_review: 0,
    },
  ],
  running_shift: {
    timezone: "Asia/Jakarta",
    local_date: "2026-12-11",
    need: 10,
    filled: 8,
    shortfall: 2,
    coverage_pct: 80,
    basis: "scheduled_shift",
    target_sites: 0,
    fallback_sites: 1,
  },
  kpis: {
    pemenuhan_shift_berjalan: 80,
    kekurangan_personel: 2,
    hadir_tercatat: 8,
    belum_check_in: 2,
    karyawan_aktif: 12,
    terjadwal_hari_ini: 10,
    terlambat: 1,
    izin_sakit_cuti: 0,
    hadir_vs_aktif: 66.7,
  },
  alerts: [
    {
      id: "a1",
      severity: "tinggi",
      title: "Kekurangan di Griya Resik Mandiri HQ",
      detail: "2 slot kosong",
      office_id: "office-1",
      href: null,
    },
  ],
};

const clientOverview = {
  summary: {
    generated_at: "2026-12-11T01:00:00Z",
    site_count: 2,
    on_duty_count: 8,
    expected_count: 10,
    late_count: 1,
    incident_count: 1,
  },
  service_metrics: [
    {
      service_line: "security",
      scheduled_count: 5,
      on_duty_count: 4,
      late_count: 1,
      patrol_scan_count_today: 6,
      cleaning_checklist_submission_count_today: 0,
      cleaning_open_issue_count: 0,
      security_incident_count_today: 1,
    },
  ],
  sites: [
    {
      office_id: "office-1",
      office_name: "Griya Resik Mandiri HQ",
      service_lines: ["security"],
    },
  ],
  on_duty: [
    {
      employee_id: "emp-1",
      employee_name: "Security Satu",
      employee_code: "GRM-SEC-001",
      service_line: "security",
      post_name: "Pos Utama",
      office_id: "office-1",
      office_name: "Griya Resik Mandiri HQ",
      check_in_at: "2026-12-11T00:07:00Z",
      status: "present",
      late: false,
      evidence_available: true,
    },
  ],
  roster: [],
  patrol_logs: [
    {
      id: "scan-1",
      time: "2026-12-11T01:15:00Z",
      office_id: "office-1",
      office_name: "Griya Resik Mandiri HQ",
      location: "Gate Depan",
      status: "normal",
      detail: "Checkpoint Gate Depan",
      resolution: null,
    },
  ],
};

const rekap = {
  group_by: "day",
  date_from: "2026-12-01",
  date_to: "2026-12-11",
  rows: [
    {
      key: "2026-12-11",
      label: "2026-12-11",
      metrics: {
        total: 10,
        present: 8,
        late: 1,
        pending_review: 1,
        approved: 9,
        rejected: 0,
        early_departures: 0,
        overtime_entries: 0,
        work_minutes: 4000,
        overtime_minutes: 0,
        late_minutes_total: 15,
        average_late_minutes: 1.5,
      },
    },
  ],
  summary: {
    total: 10,
    present: 8,
    late: 1,
    pending_review: 1,
    approved: 9,
    rejected: 0,
    early_departures: 0,
    overtime_entries: 0,
    work_minutes: 4000,
    overtime_minutes: 0,
    late_minutes_total: 15,
    average_late_minutes: 1.5,
    expected: 10,
    absent: 0,
    on_leave: 0,
    attendance_rate: 90,
  },
  metric_definitions: { total: "Jumlah catatan absensi" },
  generated_at: "2026-12-11T01:00:00Z",
};

const governance = {
  as_of: "2026-12-11T01:00:00Z",
  organization_id: "org-1",
  access: {
    total_accounts: 20,
    active_accounts: 18,
    inactive_accounts: 2,
    role_grants_by_role: { super_admin: 1 },
  },
  retention_policies: {
    organizations_total: 2,
    organizations_with_custom_policy: 1,
    organizations_using_global_default: 1,
    global_retention_days: 90,
  },
  attendance_evidence: {
    enabled: true,
    storage_backend: "local",
    total_artifacts: 15,
    total_bytes: 2048,
    expired_pending_prune: 1,
    expiring_within_7_days: 2,
    missing_expiry: 0,
    by_storage_backend: { local: 15 },
  },
  biometrics: {
    pending_enrollments: 1,
    active_templates: 12,
    expired_templates: 3,
    active_templates_past_expiry: 0,
    active_templates_without_expiry: 0,
  },
};

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ReportsPage />
    </QueryClientProvider>,
  );
}

describe("Laporan tab", () => {
  beforeEach(() => {
    navigation.params = new URLSearchParams();
    navigation.push.mockReset();
    navigation.replace.mockReset();
    apiGet.mockReset();
    apiDownload.mockReset();
    apiGet.mockImplementation((path: string) => {
      if (path === "admin/dashboard/summary") return Promise.resolve(summary);
      if (path === "client-portal/overview")
        return Promise.resolve(clientOverview);
      if (path === "reports/attendance") return Promise.resolve(rekap);
      if (path === "reports/governance") return Promise.resolve(governance);
      if (path === "offices") return Promise.resolve(offices);
      if (path === "organizations")
        return Promise.resolve({
          items: [{ id: "org-1", name: "Primary Org" }],
          total: 1,
          page: 1,
          page_size: 100,
        });
      return Promise.reject(new Error(`Unexpected path: ${path}`));
    });
    sessionState.permissions = {
      roles: ["super_admin"],
      organization_ids: ["org-1"],
      is_super_admin: true,
      permissions: {
        "reports.read": true,
        "reports.export": true,
        "reports.personal_detail": true,
        "client_portal.read": true,
      },
      reports_modes: ["monitoring", "rekap", "tata-kelola"],
      reports_monitoring_source: "summary",
    } as unknown as PermissionsPayload;
  });

  it("renders live fulfillment from /admin/dashboard/summary without role preview tabs", async () => {
    renderPage();

    expect(
      await screen.findByText("Pemenuhan shift berjalan"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("80%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Kekurangan personel").length).toBeGreaterThan(
      0,
    );
    expect(
      screen.getAllByText(/Perkiraan dari shift berjalan/).length,
    ).toBeGreaterThan(0);
    expect(
      screen.getAllByText("Griya Resik Mandiri HQ").length,
    ).toBeGreaterThan(0);
    expect(screen.queryByText("Pratinjau peran")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("tablist", { name: "Pilih Peran Monitoring" }),
    ).not.toBeInTheDocument();
    expect(apiGet).toHaveBeenCalledWith("admin/dashboard/summary", {
      params: { sections: "live,trends", days: 7 },
    });
  });

  it("uses final day figures and no live labels on historical dates", async () => {
    navigation.params = new URLSearchParams("target_date=2026-12-10");
    apiGet.mockImplementation((path: string) =>
      Promise.resolve(
        path === "admin/dashboard/summary"
          ? {
              ...summary,
              snapshot_date: "2026-12-10",
              is_historical: true,
              kpis: null,
              running_shift: null,
              final_day: {
                scheduled: 20,
                filled: 19,
                coverage_pct: 95,
                shortfall: 1,
                pending_review: 0,
              },
            }
          : { items: [] },
      ),
    );
    renderPage();
    expect(await screen.findByText("Pemenuhan harian")).toBeInTheDocument();
    expect(screen.getByText("95%")).toBeInTheDocument();
    expect(screen.queryByText(/shift berjalan/i)).not.toBeInTheDocument();
  });

  it("shows site detail from backend alerts", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("button", {
      name: "Detail Griya Resik Mandiri HQ",
    });

    await user.click(
      screen.getByRole("button", { name: "Detail Griya Resik Mandiri HQ" }),
    );
    const dialog = screen.getByRole("dialog");
    expect(
      within(dialog).getByText(
        "Kekurangan di Griya Resik Mandiri HQ — 2 slot kosong",
      ),
    ).toBeInTheDocument();
  });

  it("limits HR to monitoring and rekap modes", async () => {
    sessionState.permissions = {
      ...sessionState.permissions,
      roles: ["hr_admin"],
      is_super_admin: false,
      reports_modes: ["monitoring", "rekap"],
      reports_monitoring_source: "summary",
    } as unknown as PermissionsPayload;
    renderPage();

    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual([
      "Monitoring Operasional",
      "Rekap",
    ]);
  });

  it("uses contract-scoped overview for client viewers with a single mode", async () => {
    sessionState.permissions = {
      ...sessionState.permissions,
      roles: ["client_viewer"],
      permissions: { "client_portal.read": true },
      is_super_admin: false,
      reports_modes: ["monitoring"],
      reports_monitoring_source: "client_portal",
    } as unknown as PermissionsPayload;
    renderPage();

    expect(await screen.findByText("Ringkasan layanan")).toBeInTheDocument();
    expect(screen.queryByText("Security Satu")).not.toBeInTheDocument();
    expect(screen.queryByText("Gate Depan")).not.toBeInTheDocument();
    expect(apiGet).toHaveBeenCalledWith("client-portal/overview", {
      params: { office_id: undefined },
    });
    expect(
      screen.queryByRole("tablist", { name: "Mode Laporan" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("group", { name: "Filter kategori monitoring" }),
    ).not.toBeInTheDocument();
  });

  it("renders Rekap from URL filters and exports the same scope as CSV", async () => {
    navigation.params = new URLSearchParams(
      "mode=rekap&group_by=day&date_from=2026-12-01&date_to=2026-12-11&office_id=office-1",
    );
    const user = userEvent.setup();
    renderPage();

    expect(await screen.findByText("Rekap kehadiran")).toBeInTheDocument();
    expect(
      await screen.findByRole("option", { name: "Primary Org" }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("2026-12-11").length).toBeGreaterThan(0);
    expect(apiGet).toHaveBeenCalledWith("reports/attendance", {
      params: {
        include_detail: true,
        group_by: "day",
        date_from: "2026-12-01",
        date_to: "2026-12-11",
        office_id: "office-1",
      },
    });

    await user.click(screen.getByRole("button", { name: "Ekspor CSV" }));
    expect(apiDownload).toHaveBeenCalledWith(
      "reports/attendance/export",
      {
        group_by: "day",
        date_from: "2026-12-01",
        date_to: "2026-12-11",
        office_id: "office-1",
      },
      "laporan-kehadiran-2026-12-01-2026-12-11.csv",
    );
  });

  it("renders Tata kelola aggregates scoped by organization", async () => {
    navigation.params = new URLSearchParams(
      "mode=tata-kelola&organization_id=org-1&office_id=office-1",
    );
    renderPage();

    expect(
      await screen.findByText("Status template biometrik"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Lokasi operasional:/)).not.toBeInTheDocument();
    expect(screen.getByText("90 hari")).toBeInTheDocument();
    expect(screen.queryByText(/private\//)).not.toBeInTheDocument();
    expect(apiGet).toHaveBeenCalledWith("reports/governance", {
      params: { organization_id: "org-1" },
    });
  });

  it("writes filter changes to the URL query contract", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Pemenuhan shift berjalan");

    await user.selectOptions(
      screen.getByRole("combobox", { name: "Pilih lokasi operasional" }),
      "office-2",
    );
    expect(navigation.replace).toHaveBeenCalledWith(
      "/reports?office_id=office-2",
    );
  });

  it("denies access when backend allows no report modes", () => {
    sessionState.permissions = {
      ...sessionState.permissions,
      roles: ["bujp_admin"],
      is_super_admin: false,
      reports_modes: [],
      reports_monitoring_source: null,
    } as unknown as PermissionsPayload;
    renderPage();

    expect(
      screen.getByText("Anda tidak memiliki akses ke tab Laporan."),
    ).toBeInTheDocument();
    expect(apiGet).not.toHaveBeenCalled();
  });
});
