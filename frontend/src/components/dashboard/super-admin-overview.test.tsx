import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SuperAdminOverview } from "@/components/dashboard/super-admin-overview";
import type { DashboardData } from "@/lib/api/types";

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: {
      permissions: {
        permissions: {
          "organizations.read": true,
          "reports.read": true,
          "audit.read": true,
        },
      },
    },
  }),
}));

const dashboardData: DashboardData = {
  scope: "all_organizations",
  view: "super_admin",
  generated_at: "2025-01-30T12:00:00Z",
  filters: {
    date_from: "2025-01-30",
    date_to: "2025-01-30",
  },
  time_contexts: {
    snapshot: { date: "2025-01-30", label: "Snapshot kehadiran" },
    period: { date_from: "2025-01-30", date_to: "2025-01-30", label: "Periode" },
    current: { as_of: "2025-01-30T12:00:00Z", label: "Backlog saat ini" },
    inventory: { as_of: "2025-01-30T12:00:00Z", label: "Inventaris saat ini" },
  },
  metric_definitions: {},
  action_queue: [],
  cards: [],
  attendance: {
    present: 2,
    late: 1,
    expected: 5,
    attendance_rate: 60,
    active_employees: 4,
    pending_offline_sync: 3,
    pending_approvals: 4,
  },
  attendance_distribution: [],
  trends: [],
  office_performance: [],
  department_distribution: [],
  recent_activity: [],
  organization_overview: [],
  client_service_overview: [
    {
      service_line: "security",
      active_clients: 2,
      active_contracts: 3,
      active_offices: 4,
      roster_assignments: 7,
      bko_assignments: 1,
      patrol_scans: 12,
      patrol_incidents: 1,
      cleaning_activities: 0,
      open_cleaning_issues: 0,
    },
    {
      service_line: "cleaning",
      active_clients: 1,
      active_contracts: 2,
      active_offices: 3,
      roster_assignments: 5,
      bko_assignments: 0,
      patrol_scans: 0,
      patrol_incidents: 0,
      cleaning_activities: 9,
      open_cleaning_issues: 0,
    },
  ],
  system_health: [],
  command_center: {
    metrics: [
      { key: "handover_pending", label: "Serah terima tertunda", value: 2, tone: "warning" },
      { key: "open_sos", label: "SOS terbuka", value: 1, tone: "danger" },
    ],
    roster_today: [
      {
        id: "roster-1",
        post_name: "Pos Depan",
        employee_name: "Petugas Contoh",
        employee_number: "EMP-01",
        duty_date: "2025-01-30",
        planned_start: "2025-01-30T08:00:00+07:00",
        planned_end: "2025-01-30T16:00:00+07:00",
        status: "assigned",
        is_bko: false,
      },
    ],
    recent_patrols: [],
    recent_sos: [],
    notifications: [],
  },
};

describe("SuperAdminOverview", () => {
  it("uses dashboard values and operational activity from the API response", () => {
    render(<SuperAdminOverview data={dashboardData} />);

    expect(screen.getByText("3 / 5")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Ringkasan KPI operasional" })).getByText("12")).toBeInTheDocument();
    expect(screen.getByText("Pos Depan")).toBeInTheDocument();
    expect(screen.getByText("Petugas Contoh · EMP-01")).toBeInTheDocument();
  });

  it("filters only the service portfolio cards", () => {
    render(<SuperAdminOverview data={dashboardData} />);

    fireEvent.change(screen.getByRole("combobox", { name: "Filter layanan pada portofolio" }), {
      target: { value: "cleaning" },
    });

    const portfolio = within(screen.getByRole("region", { name: "Portofolio layanan" }));
    expect(portfolio.getByText("Aktivitas kebersihan")).toBeInTheDocument();
    expect(portfolio.queryByText("Scan patroli")).not.toBeInTheDocument();
    expect(screen.getByText("3 / 5")).toBeInTheDocument();
  });
});
