import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DashboardAnalytics } from "@/components/dashboard/dashboard-analytics";
import type { DashboardData } from "@/lib/api/types";

function dashboardData(view: DashboardData["view"]): DashboardData {
  return {
    scope: "office",
    view,
    generated_at: "2026-12-03T08:00:00Z",
    filters: { date_from: "2026-12-03", date_to: "2026-12-03" },
    time_contexts: {
      snapshot: { date: "2026-12-03", label: "Snapshot" },
      period: { date_from: "2026-12-03", date_to: "2026-12-03", label: "Periode" },
      current: { as_of: "2026-12-03T08:00:00Z", label: "Saat ini" },
      inventory: { as_of: "2026-12-03T08:00:00Z", label: "Inventaris" },
    },
    metric_definitions: {},
    action_queue: [],
    cards: [],
    attendance: {},
    attendance_distribution: [],
    trends: [],
    office_performance: [],
    department_distribution: [],
    recent_activity: [],
    organization_overview: [],
    client_service_overview: [],
    system_health: [],
  };
}

describe("DashboardAnalytics", () => {
  it("shows only role-relevant tabs for office administration", () => {
    render(
      <DashboardAnalytics
        data={dashboardData("office_admin")}
        range="7"
        onRangeChange={vi.fn()}
      />,
    );

    expect(screen.getByRole("tab", { name: /Hari ini/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Periode/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Lokasi/ })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Departemen/ })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Tenant\/klien/ })).toBeInTheDocument();
  });

  it("does not expose inventory analytics to an employee", () => {
    render(
      <DashboardAnalytics
        data={dashboardData("employee")}
        range="7"
        onRangeChange={vi.fn()}
      />,
    );

    expect(screen.queryByRole("tab", { name: /Lokasi/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Departemen/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /Tenant\/klien/ })).not.toBeInTheDocument();
  });
});
