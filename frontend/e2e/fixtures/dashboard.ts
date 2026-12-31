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
const coverage = {
  scheduled: 18, present: 12, pending_review: 1, not_started: 2,
  not_checked_in: 1, absent: 1, on_leave: 1, rate: 66.7,
};
const comparison = {
  current: coverage,
  previous: { ...coverage, present: 13, absent: 0, rate: 72.2 },
  delta_points: -5.5,
};

export const dashboardFixture = {
  generated_at: "2026-12-13T09:15:00+07:00",
  snapshot_date: "2026-12-13",
  snapshot_timezone: "Asia/Jakarta",
  period_start: "2026-12-07",
  previous_start: "2026-11-30",
  active_employees: 18,
  leave_pending: 1,
  leave_queue: [{
    id: "leave-1", employee_name: "Petugas Cuti", leave_type: "annual",
    stage: "hr", queued_at: "2026-12-12T15:05:00+07:00",
    start_date: "2026-12-15", end_date: "2026-12-16",
  }],
  roster: coverage,
  comparison,
  roster_rows: [{
    employee_name: "Petugas Belum Absen", office_id: office.id,
    starts_at: "2026-12-13T08:00:00+07:00", ends_at: "2026-12-13T16:00:00+07:00",
    status: "not_checked_in", timezone: "Asia/Jakarta",
  }],
  roster_pages: 1,
  running_shift: {
    timezone: "Asia/Jakarta", local_date: "2026-12-13",
    need: 18, filled: 12, shortfall: 6, coverage_pct: 66.7, basis: "scheduled_shift",
    target_sites: 0, fallback_sites: 1, on_leave: 1, pending_review: 1,
    not_checked_in: 1, not_checked_in_overdue: 1,
  },
  kpis: {
    pemenuhan_shift_berjalan: 66.7, kekurangan_personel: 6, hadir_tercatat: 13,
    belum_check_in: 1, belum_check_in_melewati_toleransi: 1,
    karyawan_aktif: 18, terjadwal_hari_ini: 18,
    terlambat: 1, izin_sakit_cuti: 1, hadir_vs_aktif: 72.2,
  },
  alerts: [{
    id: "shortfall-office-1", severity: "kritis",
    title: "6 kekurangan personel di Kantor Pusat",
    detail: "12 dari 18 kebutuhan shift berjalan terisi",
    office_id: office.id, href: null, target: "shortfall", shortfall_by_service: { security: 6 }, roster_status: null,
  }, {
    id: "not-checked-in", severity: "tinggi",
    title: "1 shift berjalan belum check-in melewati toleransi",
    detail: "Lihat petugas, lokasi, dan jam mulai",
    office_id: null, href: null, target: "roster", roster_status: "not_checked_in_overdue",
  }],
  unavailable_signals: [],
  has_unfinished_shifts: true,
  is_historical: false,
  final_day: null,
  sites_with_different_local_date: 0,
  organizations: [organization],
  sites: [office],
  employment: [{ status: "active", count: 18 }],
  attendance: [0, 9, 0, 10, 8, 7, 11].map((present, index) => ({
    date: `2026-12-${String(7 + index).padStart(2, "0")}`,
    present, late: index ? 1 : 0, pending_review: index === 6 ? 1 : 0,
    scheduled: index ? 18 : 0,
  })),
  site_attendance: [{
    ...office, present: 11, late: 1, pending_review: 1, scheduled_today: 18,
    latitude: -6.2, longitude: 106.8, timezone: "Asia/Jakarta", local_date: "2026-12-13",
    status: "kekurangan", status_label: "Kekurangan personel",
    need: 18, filled: 12, shortfall: 6, coverage_pct: 66.7, basis: "scheduled_shift",
    comparison,
  }],
  recent_activity: [{
    id: "activity-1", employee_name: "Petugas Cleaning", office_name: office.name,
    event_type: "check_in", status: "present", occurred_at: "2026-12-13T08:00:00+07:00",
  }],
  activity_pages: 1,
};

export const sosFixture = {
  active: 0,
  latest_received_at: null,
  checked_at: dashboardFixture.generated_at,
};

export function summarySectionResponse(fixture: typeof dashboardFixture, sections?: string | null) {
  if (!sections || sections === "all") return fixture;
  const keys = new Set(sections.split(","));
  const base = {
    generated_at: fixture.generated_at, snapshot_date: fixture.snapshot_date,
    snapshot_timezone: fixture.snapshot_timezone, organizations: fixture.organizations,
    sites: fixture.sites, sites_with_different_local_date: fixture.sites_with_different_local_date,
    is_historical: fixture.is_historical,
  };
  const live = {
    active_employees: fixture.active_employees, employment: fixture.employment,
    roster: fixture.roster, roster_rows: fixture.roster_rows, roster_details_allowed: true, roster_pages: fixture.roster_pages,
    site_attendance: fixture.site_attendance, running_shift: fixture.running_shift,
    kpis: fixture.kpis, alerts: fixture.alerts, unavailable_signals: fixture.unavailable_signals,
    has_unfinished_shifts: fixture.has_unfinished_shifts, final_day: fixture.final_day,
  };
  const queue = {
    leave_pending: fixture.leave_pending, leave_queue: fixture.leave_queue,
    recent_activity: fixture.recent_activity, activity_pages: fixture.activity_pages,
  };
  const trends = {
    period_start: fixture.period_start, previous_start: fixture.previous_start,
    attendance: fixture.attendance, comparison: fixture.comparison,
    site_attendance: fixture.site_attendance,
  };
  return {
    ...base,
    ...(keys.has("live") ? live : {}),
    ...(keys.has("queue") ? queue : {}),
    ...(keys.has("trends") ? trends : {}),
  };
}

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
