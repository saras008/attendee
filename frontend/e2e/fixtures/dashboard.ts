export const officeSessionFixture = {
  user: {
    id: "visual-office",
    email: "office@example.com",
    full_name: "Admin Lokasi",
    is_active: true,
  },
  permissions: {
    user_id: "visual-office",
    email: "office@example.com",
    full_name: "Admin Lokasi",
    organization_id: "org-1",
    roles: ["office_admin"],
    scope: "office",
    organization_ids: ["org-1"],
    office_ids: ["office-1"],
    employee_id: null,
    is_super_admin: false,
    is_auditor: false,
    can_read_all: false,
    permissions: {
      "dashboard.read": true,
      "attendance.read": true,
      "attendance.approve": true,
      "employees.read": true,
      "offices.read": true,
      "reports.read": true,
      "biometrics.read": true,
      "schedules.read": true,
      "client_portal.read": true,
    },
  },
};

const office = { id: "office-1", name: "Kantor Pusat" };
const organization = { id: "org-1", name: "Organisasi Uji" };
const coverage = { scheduled: 18, present: 12, pending_review: 1, not_started: 2, not_checked_in: 1, absent: 1, on_leave: 1 };
const comparison = { current: coverage, previous: { ...coverage, present: 13, absent: 0 } };

export const dashboardFixture = {
  generated_at: "2026-12-13T09:15:00+07:00",
  snapshot_date: "2026-12-13",
  period_start: "2026-12-07",
  previous_start: "2026-11-30",
  active_employees: 18,
  leave_pending: 1,
  leave_queue: [{
    id: "leave-1", employee_name: "Petugas Cuti", leave_type: "annual",
    stage: "hr", queued_at: "2026-12-12T15:05:00+07:00",
  }],
  roster: coverage,
  roster_rows: [{
    employee_name: "Petugas Belum Absen", office_id: office.id, starts_at: "2026-12-13T08:00:00+07:00",
    ends_at: "2026-12-13T16:00:00+07:00", status: "not_checked_in",
  }],
  comparison,
  sites: [office],
  organizations: [organization],
  employment: [{ status: "active", count: 18 }],
  attendance: [0, 9, 0, 10, 8, 7, 11].map((present, index) => ({
    date: `2026-12-${String(7 + index).padStart(2, "0")}`,
    present, late: index ? 1 : 0, pending_review: index === 6 ? 1 : 0,
    scheduled: index ? 18 : 0,
  })),
  site_attendance: [{ ...office, present: 11, late: 1, pending_review: 1, scheduled_today: 18, comparison }],
  recent_activity: [{
    id: "activity-1", employee_name: "Petugas Cleaning", office_name: office.name,
    event_type: "check_in", status: "present", occurred_at: "2026-12-13T08:00:00+07:00",
  }],
  activity_pages: 1,
};

export const superAdminSessionFixture = {
  ...officeSessionFixture,
  user: { ...officeSessionFixture.user, full_name: "Super Admin" },
  permissions: {
    ...officeSessionFixture.permissions, roles: ["super_admin"], is_super_admin: true,
    scope: "all_organizations",
  },
};

export const superAdminDashboardFixture = {
  ...dashboardFixture,
  active_employees: 26,
  employment: [{ status: "active", count: 26 }, { status: "onboarding", count: 2 }],
};
