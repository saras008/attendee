import { describe, expect, it } from "vitest";

import type { PermissionsPayload } from "@/lib/api/types";
import { canAccessNavHref, findActiveNavHref, flattenNavItems, hasAnyPermission, hasPermission, NAV_SECTIONS, visibleNavigation } from "@/lib/auth/permissions";

function payload(permissions: Partial<PermissionsPayload["permissions"]>): PermissionsPayload {
  return {
    user_id: "u1",
    email: "admin@example.com",
    full_name: "Admin",
    organization_id: "org1",
    roles: ["hr_admin"],
    organization_ids: ["org1"],
    office_ids: [],
    employee_id: null,
    is_super_admin: false,
    is_auditor: false,
    can_read_all: false,
    permissions: {
      "dashboard.read": true,
      "organizations.read": true,
      "positions.read": false,
      "positions.metrics.read": false,
      "employees.read": true,
      "employees.metrics.read": false,
      "reports.read": true,
      "audit.read": true,
      "users.read": false,
      ...permissions,
    } as PermissionsPayload["permissions"],
  };
}

describe("backend-authoritative permission mapping", () => {
  it("returns false without a permissions payload", () => {
    expect(hasPermission(null, "dashboard.read")).toBe(false);
    expect(hasAnyPermission(undefined, ["dashboard.read"])).toBe(false);
  });

  it("reads explicit grants only", () => {
    const session = payload({ "employees.write": false });
    expect(hasPermission(session, "employees.read")).toBe(true);
    expect(hasPermission(session, "employees.write")).toBe(false);
    expect(hasAnyPermission(session, ["employees.write", "reports.read"])).toBe(true);
  });

  it("hides navigation entries the backend did not grant", () => {
    const session = payload({ "users.read": false });
    const sections = visibleNavigation(session);
    const labels = sections.flatMap((section) => section.items.map((item) => item.label));
    expect(labels).toContain("Ringkasan");
    expect(labels).toContain("Karyawan");
    expect(labels).not.toContain("Pengaturan");
    expect(labels).not.toContain("Kesehatan sistem");
  });

  it("shows system health only with the dedicated super-admin grant", () => {
    const session = payload({ "system_health.read": true });
    const labels = visibleNavigation(session).flatMap((section) =>
      section.items.map((item) => item.label),
    );
    expect(labels).toContain("Kesehatan sistem");
  });

  it("hides the employee directory from client viewers", () => {
    const clientSession = payload({
      "employees.read": false,
      "employees.metrics.read": false,
      "client_portal.read": true,
    });
    const labels = visibleNavigation(clientSession).flatMap((section) => section.items.map((item) => item.label));
    expect(labels).not.toContain("Karyawan");
    expect(labels).toContain("Portal operasional klien");
  });

  it("never infers visibility from role names", () => {
    const session = payload({ "dashboard.read": false });
    expect(hasPermission(session, "dashboard.read")).toBe(false);
    const hrefs = visibleNavigation(session).flatMap((section) => section.items.map((item) => item.href));
    expect(hrefs).not.toContain("/dashboard");
    expect(hrefs).toContain("/employees");
  });

  it("keeps the operational group without the removed routes", () => {
    const navigation = visibleNavigation(payload({}));
    const leaves = flattenNavItems(navigation.flatMap((section) => section.items)).map(
      (item) => item.href,
    );
    expect(leaves).not.toContain("/biometrics");
    expect(leaves).not.toContain("/attendance");
    expect(leaves).not.toContain("/roster");
    expect(leaves).not.toContain("/schedules?tab=shifts");
    expect(leaves).toContain("/attendance/live");
    expect(leaves).toContain("/schedules");
    expect(leaves).toContain("/shift-templates");
    expect(NAV_SECTIONS.map((section) => section.title)).toContain("Kehadiran & Shift");
    expect(NAV_SECTIONS.map((section) => section.title)).not.toContain("Operasional");
    const labels = navigation
      .find((section) => section.title === "Kehadiran & Shift")
      ?.items.flatMap((item) => item.children?.map((child) => child.label) ?? []);
    expect(labels).toEqual(["Live Attendance", "Penjadwalan Shift", "Shift Templates", "Cuti & Izin"]);
  });

  it("activates the most specific nav href", () => {
    const items = NAV_SECTIONS.flatMap((section) => section.items);
    expect(findActiveNavHref("/employees", items)).toBe("/employees");
    expect(findActiveNavHref("/employees/123", items)).toBe("/employees");
    expect(findActiveNavHref("/reports", items)).toBe("/reports");
    expect(findActiveNavHref("/unknown", items)).toBeNull();
  });
});

describe("announcements access", () => {
  it("limits the Pengumuman page to admin and HR roles", () => {
    const supervisor = { ...payload({}), roles: ["supervisor"] };
    const hr = { ...payload({}), roles: ["hr_admin"] };
    expect(canAccessNavHref("/announcements", supervisor)).toBe(false);
    expect(canAccessNavHref("/announcements", hr)).toBe(true);
    expect(canAccessNavHref("/employees", supervisor)).toBe(true);
  });
});
