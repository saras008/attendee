import { describe, expect, it } from "vitest";

import { dashboardHref, withDashboardContext, type DashboardFilters } from "@/lib/dashboard-context";

const filters: DashboardFilters = {
  organizationId: "org-1",
  officeId: "office-2",
  dateFrom: "2026-12-01",
  dateTo: "2026-12-03",
  trendRange: "custom",
};

describe("dashboard filter links", () => {
  it("preserves global filters in dashboard return links", () => {
    expect(dashboardHref(filters)).toContain("organization_id=org-1");
    expect(dashboardHref(filters)).toContain("office_id=office-2");
    expect(dashboardHref(filters)).toContain("date_from=2026-12-01");
  });

  it("adds origin and filter context without replacing destination parameters", () => {
    const href = withDashboardContext("/reports?missing_checkout=true", filters);
    expect(href).toContain("missing_checkout=true");
    expect(href).toContain("from=dashboard");
    expect(href).toContain("date_to=2026-12-03");
  });
});
