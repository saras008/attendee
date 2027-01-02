import type { BadgeProps } from "@/components/ui/badge";
import type { DashboardRecentActivity } from "@/lib/api/types";
import { DEFAULT_TIMEZONE } from "@/lib/timezone";

import type { SiteStatus } from "./site-status";

export type AttendanceCounts = { present: number; late: number; pending_review: number };
export type AttendanceDay = AttendanceCounts & { date: string; scheduled: number };
export type Site = { id: string; name: string };
export type Coverage = {
  scheduled: number; present: number; on_leave: number; pending_review: number;
  not_started: number; not_checked_in: number; absent: number; rate: number | null;
};
export type Comparison = { current: Coverage; previous: Coverage; delta_points: number | null };
export type SiteAttendance = Site & AttendanceCounts & {
  comparison: Comparison; scheduled_today: number;
  latitude: number | null; longitude: number | null;
  timezone: string; local_date: string | null;
  status: SiteStatus; status_label: string;
  need: number; filled: number; shortfall: number; coverage_pct: number | null;
  basis: "staffing_target" | "scheduled_shift" | "mixed";
};
export type RunningShift = {
  timezone: string; local_date: string;
  need: number; filled: number; shortfall: number; coverage_pct: number | null;
  basis: "staffing_target" | "scheduled_shift" | "mixed";
  additional_bko?: number; replacement_bko?: number;
  target_sites: number; fallback_sites: number;
  on_leave: number; pending_review: number; not_checked_in: number;
  not_checked_in_overdue: number;
};
export type FinalDay = {
  scheduled: number; filled: number; shortfall: number; coverage_pct: number | null;
  pending_review: number; on_leave: number; absent: number;
};
export type Kpis = {
  pemenuhan_shift_berjalan: number | null;
  kekurangan_personel: number;
  hadir_tercatat: number;
  belum_check_in: number;
  belum_check_in_melewati_toleransi?: number;
  karyawan_aktif: number;
  terjadwal_hari_ini: number;
  terlambat: number;
  izin_sakit_cuti: number;
  hadir_vs_aktif: number | null;
};
export type SummaryAlert = {
  oldest_at?: string | null;
  id: string;
  severity: "kritis" | "tinggi" | "sedang" | "informasi";
  title: string;
  detail: string | null;
  office_id: string | null;
  href: string | null;
  target: "roster" | "shortfall" | null;
  roster_status: RosterSelection | null;
  shortfall_by_service?: Record<string, number>;
};
export type Summary = {
  generated_at: string;
  snapshot_date: string;
  snapshot_timezone: string;
  period_start: string;
  previous_start: string;
  active_employees: number;
  leave_pending: number | null;
  leave_queue: Array<{ id: string; employee_name: string; leave_type: string; stage: "supervisor" | "hr"; queued_at: string; start_date?: string; end_date?: string }>;
  roster: Coverage;
  roster_rows: Array<{ employee_name: string; office_id: string; starts_at: string; ends_at: string; status: keyof Coverage; timezone: string }>;
  roster_pages: number;
  roster_details_allowed: boolean;
  comparison?: Comparison;
  organizations: Site[];
  sites: Site[];
  employment: Array<{ status: string; count: number }>;
  attendance: AttendanceDay[];
  site_attendance: SiteAttendance[];
  recent_activity: DashboardRecentActivity[];
  activity_pages: number;
  running_shift: RunningShift | null;
  kpis: Kpis | null;
  alerts: SummaryAlert[];
  has_unfinished_shifts: boolean;
  is_historical: boolean;
  final_day: FinalDay | null;
  sites_with_different_local_date: number;
};
export type SectionPayload = Partial<Summary>;
export type RosterStatusKey = Exclude<keyof Coverage, "rate">;

export type RosterSelection = RosterStatusKey | "running" | "not_checked_in_overdue";

const alertPriority = { kritis: 0, tinggi: 1, sedang: 2, informasi: 3 };

export function mergeSummary(live?: SectionPayload, queue?: SectionPayload, trends?: SectionPayload, compactActivity = true): Summary | undefined {
  if (!live?.generated_at || !live.roster) return undefined;
  const comparisons = new Map(trends?.site_attendance?.map((site) => [site.id, site.comparison]));
  return {
    ...live, ...queue, ...trends,
    generated_at: live.generated_at,
    snapshot_date: live.snapshot_date ?? trends?.snapshot_date ?? "",
    snapshot_timezone: live.snapshot_timezone ?? DEFAULT_TIMEZONE,
    period_start: trends?.period_start ?? "",
    previous_start: trends?.previous_start ?? "",
    active_employees: live.active_employees ?? 0,
    leave_pending: queue?.leave_pending ?? null,
    leave_queue: queue?.leave_queue ?? [],
    organizations: live.organizations ?? [],
    roster: live.roster,
    roster_rows: live.roster_rows ?? [],
    roster_pages: live.roster_pages ?? 0,
    roster_details_allowed: live.roster_details_allowed === true,
    comparison: trends?.attendance ? trends.comparison : undefined,
    sites: live.sites ?? [],
    employment: live.employment ?? [],
    attendance: trends?.attendance ?? [],
    site_attendance: (live.site_attendance ?? []).map((site) => ({
      ...site,
      comparison: comparisons.get(site.id) ?? site.comparison,
    })),
    recent_activity: compactActivity ? (queue?.recent_activity ?? []).slice(0, 5) : (queue?.recent_activity ?? []),
    activity_pages: queue?.activity_pages ?? 0,
    running_shift: live.running_shift ?? null,
    kpis: live.kpis ?? null,
    alerts: [...(live.alerts ?? []), ...(queue?.alerts ?? [])]
      .sort((a, b) => alertPriority[a.severity] - alertPriority[b.severity] ||
        (a.oldest_at ? Date.parse(a.oldest_at) : Infinity) - (b.oldest_at ? Date.parse(b.oldest_at) : Infinity))
      .slice(0, 20),
    has_unfinished_shifts: live.has_unfinished_shifts ?? false,
    is_historical: live.is_historical ?? false,
    final_day: live.final_day ?? null,
    sites_with_different_local_date: live.sites_with_different_local_date ?? 0,
  };
}

export const number = new Intl.NumberFormat("id-ID");
export const percent = new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 1 });
export const percentagePoints = new Intl.NumberFormat("id-ID", { signDisplay: "exceptZero", maximumFractionDigits: 1 });

export const rosterLabels: Record<RosterStatusKey, string> = {
  scheduled: "Terjadwal", present: "Hadir", pending_review: "Perlu tinjauan",
  not_started: "Belum mulai", not_checked_in: "Sudah mulai, belum absen",
  absent: "Tidak hadir", on_leave: "Berizin (cuti/sakit/izin)",
};
export const leaveLabels: Record<string, string> = { annual: "Cuti tahunan", sick: "Sakit", permission: "Izin" };

export const statuses = [
  { key: "present", label: "Tepat waktu", color: "bg-[#187345]" },
  { key: "late", label: "Terlambat", color: "bg-[#d99400]" },
  { key: "pending_review", label: "Perlu ditinjau", color: "bg-[#155ba8]" },
] as const;

export const rosterBadge: Partial<Record<RosterStatusKey, BadgeProps["variant"]>> = {
  present: "success", not_checked_in: "warning", absent: "danger",
};

export const employmentLabels: Record<string, string> = {
  active: "Aktif",
  onboarding: "Orientasi",
  on_leave: "Cuti",
  terminated: "Hubungan kerja berakhir",
};

export function rateLabel(rate: number | null) {
  return rate == null ? "Tidak ada shift terjadwal" : percent.format(rate / 100);
}

export function accessDenied(error: Error | null) {
  return !!error && "status" in error && (error.status === 401 || error.status === 403);
}
