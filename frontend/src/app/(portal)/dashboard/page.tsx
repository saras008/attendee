"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle, ArrowRight, BellRing, CheckCircle2, CircleCheck, ClipboardCheck,
  Clock3, Info, MapPin, RefreshCw, UserCheck, Users,
} from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { Badge, type BadgeProps } from "@/components/ui/badge";
import { MetricCard, metricTones } from "@/components/shared/metric-card";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { DashboardRecentActivity } from "@/lib/api/types";
import { useSummaryFilters } from "@/lib/dashboard-context";
import { cn, toQueryString } from "@/lib/utils";

import { SiteMap } from "./site-map";
import { siteStatusFor, type SiteStatus } from "./site-status";

type AttendanceCounts = { present: number; late: number; pending_review: number };
type AttendanceDay = AttendanceCounts & { date: string; scheduled: number };
type Site = { id: string; name: string };
type Coverage = {
  scheduled: number; present: number; on_leave: number; pending_review: number;
  not_started: number; not_checked_in: number; absent: number; rate: number | null;
};
type Comparison = { current: Coverage; previous: Coverage; delta_points: number | null };
type SiteAttendance = Site & AttendanceCounts & {
  comparison: Comparison; scheduled_today: number;
  latitude: number | null; longitude: number | null;
  timezone: string; local_date: string | null;
  status: SiteStatus; status_label: string;
  need: number; filled: number; shortfall: number; coverage_pct: number | null;
  basis: "staffing_target" | "scheduled_shift";
};
type RunningShift = {
  timezone: string; local_date: string;
  need: number; filled: number; shortfall: number; coverage_pct: number | null;
  basis: "staffing_target" | "scheduled_shift" | "mixed";
  target_sites: number; fallback_sites: number;
  on_leave: number; pending_review: number; not_checked_in: number;
  not_checked_in_overdue: number;
};
type FinalDay = {
  scheduled: number; filled: number; shortfall: number; coverage_pct: number | null;
  pending_review: number; on_leave: number; absent: number;
};
type Kpis = {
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
type SummaryAlert = {
  id: string;
  severity: "kritis" | "tinggi" | "sedang" | "informasi";
  title: string;
  detail: string | null;
  office_id: string | null;
  href: string | null;
  target: "roster" | null;
  roster_status: string | null;
};
type Summary = {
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
  comparison: Comparison;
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
type SectionPayload = Partial<Summary>;

function mergeSummary(live?: SectionPayload, queue?: SectionPayload, trends?: SectionPayload, compactActivity = true): Summary | undefined {
  if (!live?.generated_at || !live.roster || !queue || !trends?.comparison || !trends.attendance) return undefined;
  return {
    ...live, ...queue, ...trends,
    generated_at: live.generated_at,
    snapshot_date: live.snapshot_date ?? trends.snapshot_date ?? "",
    snapshot_timezone: live.snapshot_timezone ?? "Asia/Jakarta",
    period_start: trends.period_start ?? "",
    previous_start: trends.previous_start ?? "",
    active_employees: live.active_employees ?? 0,
    leave_pending: queue.leave_pending ?? null,
    leave_queue: queue.leave_queue ?? [],
    organizations: live.organizations ?? [],
    roster: live.roster,
    roster_rows: live.roster_rows ?? [],
    roster_pages: live.roster_pages ?? 0,
    comparison: trends.comparison,
    sites: live.sites ?? [],
    employment: live.employment ?? [],
    attendance: trends.attendance,
    site_attendance: (live.site_attendance ?? []).map((site) => ({
      ...site,
      comparison: trends.site_attendance?.find((item) => item.id === site.id)?.comparison ?? site.comparison,
    })),
    recent_activity: compactActivity ? (queue.recent_activity ?? []).slice(0, 5) : (queue.recent_activity ?? []),
    activity_pages: queue.activity_pages ?? 0,
    running_shift: live.running_shift ?? null,
    kpis: live.kpis ?? null,
    alerts: live.alerts ?? [],
    has_unfinished_shifts: live.has_unfinished_shifts ?? false,
    is_historical: live.is_historical ?? false,
    final_day: live.final_day ?? null,
    sites_with_different_local_date: live.sites_with_different_local_date ?? 0,
  };
}

const number = new Intl.NumberFormat("id-ID");
const calendar = new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", timeZone: "UTC" });
const dateLabel = (day: string) => calendar.format(new Date(day));
const percent = new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 1 });
const percentagePoints = new Intl.NumberFormat("id-ID", { signDisplay: "exceptZero", maximumFractionDigits: 1 });
const timestampIn = (zone: string) => new Intl.DateTimeFormat("id-ID", {
  dateStyle: "medium", timeStyle: "short", timeZone: zone,
});
const clockIn = (zone: string) => new Intl.DateTimeFormat("id-ID", {
  hour: "2-digit", minute: "2-digit", timeZone: zone,
});
const zoneLabel = (zone: string) => ({
  "Asia/Jakarta": "WIB", "Asia/Makassar": "WITA", "Asia/Jayapura": "WIT",
}[zone] ?? zone);
type RosterStatusKey = Exclude<keyof Coverage, "rate">;
const rosterLabels: Record<RosterStatusKey, string> = {
  scheduled: "Terjadwal", present: "Hadir", pending_review: "Perlu tinjauan",
  not_started: "Belum mulai", not_checked_in: "Sudah mulai, belum absen",
  absent: "Tidak hadir", on_leave: "Berizin (cuti/sakit/izin)",
};
const leaveLabels: Record<string, string> = { annual: "Cuti tahunan", sick: "Sakit", permission: "Izin" };
const severityLabels: Record<SummaryAlert["severity"], string> = {
  kritis: "Kritis", tinggi: "Tinggi", sedang: "Sedang", informasi: "Informasi",
};
const severityBadges: Record<SummaryAlert["severity"], { badge: BadgeProps["variant"]; icon: typeof BellRing }> = {
  kritis: { badge: "danger", icon: AlertTriangle },
  tinggi: { badge: "warning", icon: Clock3 },
  sedang: { badge: "info", icon: ClipboardCheck },
  informasi: { badge: "secondary", icon: Info },
};

const statuses = [
  { key: "present", label: "Tepat waktu", color: "bg-emerald-600" },
  { key: "late", label: "Terlambat", color: "bg-amber-600" },
  { key: "pending_review", label: "Perlu ditinjau", color: "bg-sky-600" },
] as const;

const rosterBadge: Partial<Record<RosterStatusKey, BadgeProps["variant"]>> = {
  present: "success", not_checked_in: "warning", absent: "danger",
};

const employmentLabels: Record<string, string> = {
  active: "Aktif",
  onboarding: "Orientasi",
  on_leave: "Cuti",
  terminated: "Hubungan kerja berakhir",
};

function rateLabel(rate: number | null) {
  return rate == null ? "Tidak ada shift terjadwal" : percent.format(rate / 100);
}

function AttendanceTrend({ days }: { days: AttendanceDay[] }) {
  const [selectedDate, setSelectedDate] = useState("");
  const total = (day: AttendanceDay) => day.present + day.late + day.pending_review;
  const step = Math.max(1, Math.ceil(Math.max(0, ...days.map(total)) / 4));
  const max = step * 4;
  const today = days.at(-1);
  const selected = days.find((day) => day.date === selectedDate) ?? today;
  const dayLabel = (day: AttendanceDay) => {
    if (total(day)) return statuses.map(({ key, label }) => `${label} ${number.format(day[key])}`).join(" · ");
    return day.scheduled ? "0 absensi tercatat" : "Tidak ada shift terjadwal";
  };
  return (
    <Card>
      <CardHeader>
        <CardTitle>Tren kehadiran{today && ` · ${dateLabel(days[0].date)}–${dateLabel(today.date)}`}</CardTitle>
      </CardHeader>
      <CardContent>
        {selected && <>
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-1 text-xs">
            <span className="font-medium text-muted-foreground">Jumlah karyawan</span>
            <div role="status" className="flex flex-wrap items-center gap-1.5">
              {statuses.map(({ key, label }) => (
                <Badge key={key} variant={key === "present" ? "success" : key === "late" ? "warning" : "default"}>
                  {selected.date === today?.date && key === "present" ? "Hari ini · " : ""}{label} {number.format(selected[key])}
                </Badge>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto px-1">
            <div className="grid grid-cols-[2rem_1fr] gap-1 py-1" style={{ minWidth: days.length > 7 ? days.length * 22 : undefined }}>
              <div className="flex h-32 flex-col justify-between text-right text-[10px] tabular-nums text-muted-foreground" aria-hidden="true">
                {[4, 3, 2, 1, 0].map((tick) => <span key={tick}>{tick * step}</span>)}
              </div>
              <div className="relative">
                <div className="pointer-events-none absolute inset-x-0 top-0 flex h-32 flex-col justify-between" aria-hidden="true">
                  {[4, 3, 2, 1, 0].map((tick) => <span key={tick} className="border-t border-slate-100" />)}
                </div>
                <div className="relative -mt-4 grid" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}>
                  {days.map((day, index) => (
                    <button key={day.date} type="button" onClick={() => setSelectedDate(day.date)}
                      onFocus={() => setSelectedDate(day.date)} onMouseEnter={() => setSelectedDate(day.date)}
                      aria-pressed={selected.date === day.date}
                      aria-label={`${dateLabel(day.date)} · ${dayLabel(day)}`}
                      className={cn("relative flex min-w-0 flex-col items-center rounded-lg pt-4 focus-visible:z-10 focus-visible:outline-2 focus-visible:outline-blue-600",
                        selected.date === day.date && "bg-slate-100")}>
                      {total(day) > 0 && <span aria-hidden="true" className="pointer-events-none absolute text-[10px] font-semibold text-slate-700"
                        style={{ bottom: `calc(1.75rem + ${(total(day) / max) * 8}rem + 2px)` }}>{number.format(total(day))}</span>}
                      <span className={cn("flex h-32 w-3/5 max-w-7 flex-col justify-end overflow-hidden rounded-t sm:w-1/2",
                        selected.date === day.date && "bg-blue-50")}>
                        {[...statuses].reverse().map(({ key, color }) => (
                          <span key={key} className={color} style={{ height: `${(day[key] / max) * 100}%` }} />
                        ))}
                        {!total(day) && <span className={cn("h-1", day.scheduled ? "bg-slate-400" : "border-b border-dashed border-slate-300")} />}
                      </span>
                      <span className="mt-2 h-5 whitespace-nowrap text-[10px] text-muted-foreground">
                        {day.date === today?.date ? "Hari ini" : (days.length <= 7 || index % 7 === 0) && dateLabel(day.date)}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </>}
        <ul className="mt-4 flex flex-wrap gap-4 text-xs text-muted-foreground">
          {statuses.map(({ key, label, color }) => (
            <li key={key} className="flex items-center gap-2">
              <span aria-hidden="true" className={cn("size-2.5 rounded-full", color)} />{label}
            </li>
          ))}
        </ul>
        {days.length > 0 && <details className="mt-4 text-sm">
          <summary className="cursor-pointer font-medium text-blue-700">Lihat angka per hari</summary>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left">
              <thead><tr><th scope="col" className="py-2">Tanggal</th>{statuses.map(({ key, label }) => (
                <th key={key} scope="col" className="px-2 text-right">{label}</th>
              ))}<th scope="col" className="px-2 text-right">Shift terjadwal</th></tr></thead>
              <tbody>{days.map((day) => (
                <tr key={day.date} className="border-t">
                  <th scope="row" className="py-2 font-normal">{dateLabel(day.date)}</th>
                  {statuses.map(({ key }) => <td key={key} className="px-2 text-right tabular-nums">{number.format(day[key])}</td>)}
                  <td className="px-2 text-right tabular-nums">{day.scheduled ? number.format(day.scheduled) : "Tidak terjadwal"}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </details>}
      </CardContent>
    </Card>
  );
}

function ActivityList({ items, zone }: { items: DashboardRecentActivity[]; zone: string }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">Tidak ada aktivitas pada periode ini.</p>;
  const formatter = timestampIn(zone);
  return (
    <ul aria-label="Daftar aktivitas" className="space-y-2">
      {items.map((item, index) => {
        const event = item.event_type === "check_in" ? "Absen Masuk" : item.event_type === "check_out"
          ? "Absen Pulang" : item.event_type.replaceAll("_", " ");
        const outcome: { label: string; tone: BadgeProps["variant"] } = item.status === "rejected" ? { label: "Ditolak", tone: "danger" }
          : item.status === "pending_review" ? { label: "Perlu ditinjau", tone: "warning" }
          : item.status === "cancelled" ? { label: "Dibatalkan", tone: "secondary" }
          : item.status === "present" || item.status === "late"
            ? { label: "Tercatat", tone: "success" }
            : { label: item.status?.replaceAll("_", " ") ?? "Status belum tersedia", tone: "secondary" };
        return (
          <li key={item.id ?? index} className="flex items-start gap-2.5 rounded-md bg-slate-100 px-3 py-2.5 text-sm hover:bg-slate-200/60">
            <span aria-hidden="true" className="flex size-7 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-[10px] font-semibold text-indigo-800">
              {item.employee_name?.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join("").toLocaleUpperCase("id-ID") || "—"}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-start justify-between gap-1">
                <p className="font-semibold">{item.employee_name ?? "Petugas tidak diketahui"}</p>
                <Badge variant={outcome.tone}>{outcome.label}</Badge>
              </div>
              <p className="text-xs text-muted-foreground">{event} · {item.office_name ?? "Tanpa lokasi"}</p>
              {item.occurred_at && <time className="text-xs tabular-nums text-muted-foreground" dateTime={item.occurred_at}>
                {formatter.format(new Date(item.occurred_at))}
              </time>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export default function DashboardPage() {
  const { session, can } = useSession();
  const filters = useSummaryFilters();
  const [rosterStatus, setRosterStatus] = useState<RosterStatusKey>("scheduled");
  const [rosterPage, setRosterPage] = useState<number | null>(null);
  const [rosterOpen, setRosterOpen] = useState(false);
  const rosterDetails = useRef<HTMLDetailsElement>(null);
  const [activityPage, setActivityPage] = useState<number | null>(null);
  const permissions = session?.permissions;
  const allowed = can("dashboard.read");
  const scopeKey = [
    permissions?.user_id, permissions?.organization_ids, permissions?.office_ids, permissions?.roles,
    filters.organization, filters.service, filters.office, filters.date, filters.days, rosterPage,
  ];
  const baseParams = {
    office_id: filters.office || undefined,
    ...(filters.organization && { organization_id: filters.organization }),
    ...(filters.service && { service_line: filters.service }),
    ...(filters.date && { target_date: filters.date }),
    days: filters.days,
  };
  const liveQuery = useQuery({
    queryKey: ["dashboard-summary", "live", ...scopeKey],
    queryFn: ({ signal }) => api.get<SectionPayload>(endpoints.dashboard.summary, {
      params: { ...baseParams, sections: "live", ...(rosterPage != null && { roster_page: rosterPage }) }, signal,
    }),
    enabled: allowed,
    refetchInterval: 30_000,
    retry: false,
    placeholderData: keepPreviousData,
  });
  const queueQuery = useQuery({
    queryKey: ["dashboard-summary", "queue", ...scopeKey, activityPage],
    queryFn: ({ signal }) => api.get<SectionPayload>(endpoints.dashboard.summary, {
      params: { ...baseParams, sections: "queue", ...(activityPage != null && { activity_page: activityPage }) }, signal,
    }),
    enabled: allowed,
    refetchInterval: 60_000,
    retry: false,
    placeholderData: keepPreviousData,
  });
  const trendQuery = useQuery({
    queryKey: ["dashboard-summary", "trends", ...scopeKey],
    queryFn: ({ signal }) => api.get<SectionPayload>(endpoints.dashboard.summary, {
      params: { ...baseParams, sections: "trends" }, signal,
    }),
    enabled: allowed,
    refetchInterval: 300_000,
    retry: false,
    placeholderData: keepPreviousData,
  });

  const data = mergeSummary(liveQuery.data, queueQuery.data, trendQuery.data, activityPage == null);

  const zone = data?.snapshot_timezone ?? "Asia/Jakarta";
  const formatter = timestampIn(zone);
  const zoneText = zoneLabel(zone);
  const failed = liveQuery.isError || queueQuery.isError || trendQuery.isError;
  const lastUpdated = Math.max(liveQuery.dataUpdatedAt, queueQuery.dataUpdatedAt, trendQuery.dataUpdatedAt);
  const attendanceHref = (status?: string, site = filters.office) => `/attendance/live${toQueryString({
    date: data?.snapshot_date, status, office_id: site,
    organization_id: filters.organization, all_organizations: !filters.organization && !site ? true : undefined,
    service_line: filters.service,
  })}`;
  const rosterRows = data?.roster_rows.filter((row) => rosterStatus === "scheduled" || row.status === rosterStatus) ?? [];
  const canReview = can("employees.read");
  const kpis = data?.kpis;
  const running = data?.running_shift;
  const visibleSiteCount = data?.site_attendance.length;
  const updateFilters = (next: Partial<typeof filters>) => {
    filters.update(next);
    setActivityPage(null);
    setRosterPage(null);
  };
  const canOpenRoster = (alert: SummaryAlert) => {
    setRosterStatus((alert.roster_status as RosterStatusKey) ?? "scheduled");
    setRosterPage(null);
    setRosterOpen(true);
    const details = rosterDetails.current;
    if (details) details.querySelector("summary")?.focus();
  };
  const finalDay = data?.final_day;
  const todayLate = data?.attendance.find((day) => day.date === data.snapshot_date)?.late;
  const cards = data?.is_historical && finalDay ? [
    { label: "Pemenuhan shift (final)", value: finalDay.coverage_pct == null ? undefined : percent.format(finalDay.coverage_pct / 100), icon: CheckCircle2,
      detail: `${finalDay.filled} dari ${finalDay.scheduled} shift terjadwal terisi`, tone: metricTones.green, href: undefined, linkLabel: undefined },
    { label: "Tidak hadir", value: finalDay.absent, icon: AlertTriangle, detail: "Status akhir hari, bukan kekurangan shift berjalan",
      tone: metricTones.orange, href: attendanceHref("absent"), linkLabel: "Lihat absensi tidak hadir" },
    { label: "Hadir tercatat", value: finalDay.filled, icon: UserCheck, detail: "Tepat waktu dan terlambat", tone: metricTones.green,
      href: attendanceHref("confirmed"), linkLabel: "Lihat absensi hadir tercatat" },
    { label: "Perlu tinjauan", value: finalDay.pending_review, icon: ClipboardCheck, detail: "Catatan absensi menunggu keputusan final", tone: metricTones.violet,
      href: attendanceHref("pending_review"), linkLabel: "Lihat absensi perlu tinjauan" },
    { label: "Karyawan aktif", value: kpis?.karyawan_aktif, icon: Users, detail: "Status kepegawaian saat ini", tone: metricTones.blue,
      href: "/employees", linkLabel: "Lihat karyawan aktif" },
    { label: "Terjadwal hari ini", value: finalDay.scheduled, icon: ClipboardCheck, detail: "Jumlah shift terjadwal pada tanggal ini", tone: metricTones.blue,
      href: attendanceHref(), linkLabel: "Lihat shift terjadwal" },
    { label: "Terlambat", value: todayLate, icon: Clock3, detail: "Termasuk dalam hadir tercatat", tone: metricTones.violet,
      href: attendanceHref("late"), linkLabel: "Lihat absensi terlambat" },
    { label: "Izin/sakit/cuti", value: finalDay.on_leave, icon: CircleCheck, detail: "Shift terjadwal dengan izin disetujui", tone: metricTones.orange,
      href: undefined, linkLabel: undefined },
  ] : [
    { label: "Pemenuhan shift berjalan", value: kpis?.pemenuhan_shift_berjalan == null ? undefined : percent.format(kpis.pemenuhan_shift_berjalan / 100), icon: CheckCircle2,
      detail: running?.basis === "staffing_target" ? "Dibanding kebutuhan personel yang dikonfigurasi" : "Perkiraan dari shift berjalan yang terjadwal",
      tone: metricTones.green, href: undefined, linkLabel: undefined },
    { label: "Kekurangan personel", value: kpis?.kekurangan_personel, icon: AlertTriangle,
      detail: [
        running?.pending_review ? `${running.pending_review} menunggu tinjauan, belum terisi (bukan alpa)` : "",
        running?.on_leave ? `${running.on_leave} berizin tidak mengurangi kebutuhan` : "",
      ].filter(Boolean).join(" · ") || "Kebutuhan shift berjalan yang belum terisi",
      tone: metricTones.orange, href: undefined, linkLabel: undefined },
    { label: "Hadir tercatat", value: kpis?.hadir_tercatat, icon: UserCheck, detail: "Tepat waktu dan terlambat", tone: metricTones.green,
      href: attendanceHref("confirmed"), linkLabel: "Lihat absensi hadir tercatat" },
    { label: "Belum check-in", value: kpis?.belum_check_in, icon: Clock3,
      detail: [
        "Seluruh petugas shift berjalan tanpa catatan masuk; bukan alpa",
        kpis?.belum_check_in_melewati_toleransi != null
          ? `${kpis.belum_check_in_melewati_toleransi} melewati toleransi`
          : "",
      ].filter(Boolean).join(" · "),
      tone: metricTones.violet,
      href: attendanceHref(), linkLabel: "Lihat absensi belum check-in" },
    { label: "Karyawan aktif", value: kpis?.karyawan_aktif, icon: Users, detail: "Status kepegawaian saat ini", tone: metricTones.blue,
      href: "/employees", linkLabel: "Lihat karyawan aktif" },
    { label: "Terjadwal hari ini", value: kpis?.terjadwal_hari_ini, icon: ClipboardCheck, detail: "Jumlah shift terjadwal", tone: metricTones.blue,
      href: attendanceHref(), linkLabel: "Lihat shift terjadwal" },
    { label: "Terlambat", value: kpis?.terlambat, icon: Clock3, detail: "Termasuk dalam hadir tercatat", tone: metricTones.violet,
      href: attendanceHref("late"), linkLabel: "Lihat absensi terlambat" },
    { label: "Izin/sakit/cuti", value: kpis?.izin_sakit_cuti, icon: CircleCheck, detail: "Shift terjadwal dengan izin disetujui", tone: metricTones.orange,
      href: undefined, linkLabel: undefined },
  ];

  return (
    <div className="space-y-6">
      <PageHeader compact title="Ringkasan" description="Pemenuhan shift berjalan, kehadiran, dan pengajuan yang menunggu persetujuan Anda."
        actions={allowed ? (
            <div className="flex flex-wrap items-center gap-2">
              {data && <p className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600" role="status">
                <Clock3 aria-hidden="true" className={cn("size-3", failed ? "text-amber-700" : "text-emerald-700")} />
                {`Diperbarui ${formatter.format(new Date(data.generated_at))} ${zoneText}`}
              </p>}
              <Button type="button" variant="outline" onClick={() => {
                void liveQuery.refetch();
                void queueQuery.refetch();
                void trendQuery.refetch();
              }} disabled={liveQuery.isFetching || queueQuery.isFetching || trendQuery.isFetching}>
                <RefreshCw aria-hidden="true" className={cn("size-4", liveQuery.isFetching && "animate-spin")} /> Perbarui
              </Button>
            </div>
        ) : undefined} />
      {!allowed ? <p className="text-sm text-muted-foreground">{session ? "Ringkasan tidak tersedia untuk akun ini." : "Memuat sesi…"}</p> : <>
        <Card aria-label="Filter ringkasan" role="region" className="border-slate-200 bg-white shadow-sm">
          <CardContent className="p-4">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-5 [&>div]:min-w-0">
              <div>
                <label htmlFor="summary-organization" className="mb-1 block text-sm font-medium">Organisasi</label>
                <Select id="summary-organization" value={filters.organization} onChange={(event) => {
                  updateFilters({ organization: event.target.value, office: "" });
                }}>
                  <option value="">Semua organisasi</option>
                  {filters.organization && !data && <option value={filters.organization}>Organisasi terpilih</option>}
                  {data?.organizations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-service" className="mb-1 block text-sm font-medium">Lini layanan</label>
                <Select id="summary-service" value={filters.service} onChange={(event) => {
                  updateFilters({ service: event.target.value });
                }}>
                  <option value="">Semua layanan</option>
                  <option value="security">Sekuriti</option>
                  <option value="cleaning">Cleaning</option>
                  <option value="manpower">Manpower</option>
                </Select>
              </div>
              <div>
                <label htmlFor="summary-site" className="mb-1 block text-sm font-medium">Lokasi</label>
                <Select id="summary-site" value={filters.office} onChange={(event) => {
                  updateFilters({ office: event.target.value });
                }}>
                  <option value="">Semua lokasi</option>
                  {filters.office && !data && <option value={filters.office}>Lokasi terpilih</option>}
                  {data?.sites.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-date" className="mb-1 block text-sm font-medium">Tanggal</label>
                <input id="summary-date" type="date" value={filters.date}
                  max={running?.local_date}
                  onChange={(event) => updateFilters({ date: event.target.value })}
                  className="flex h-9 w-full rounded-md border border-slate-200 bg-white px-3 py-1 text-sm shadow-xs" />
              </div>
              <div>
                <label htmlFor="summary-period" className="mb-1 block text-sm font-medium">Periode tren</label>
                <Select id="summary-period" value={filters.days} onChange={(event) => {
                  updateFilters({ days: event.target.value as "7" | "30" });
                }}>
                  <option value="7">7 hari</option>
                  <option value="30">30 hari</option>
                </Select>
              </div>
            </div>
          </CardContent>
        </Card>
        {failed && <Alert variant="warning">
          <p>{data ? `Pembaruan gagal. Data tertunda sejak ${formatter.format(new Date(lastUpdated))} masih ditampilkan.` : "Ringkasan gagal dimuat."}</p>
          <Button variant="link" className="px-0" onClick={() => {
            void liveQuery.refetch(); void queueQuery.refetch(); void trendQuery.refetch();
          }}>Coba lagi</Button>
        </Alert>}
        {!data && (liveQuery.isPending || queueQuery.isPending || trendQuery.isPending) && <LoadingBlock label="Memuat ringkasan…" />}
        {data && <>
          <section aria-labelledby="summary-alerts" className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="summary-alerts" className="text-lg font-semibold text-slate-900">Peringatan</h2>
              <Badge variant="default" className="gap-1.5"><MapPin aria-hidden="true" className="size-3.5" />
                {visibleSiteCount === 0 ? "Tidak ada lokasi dalam cakupan" : `${number.format(visibleSiteCount ?? 0)} lokasi dalam cakupan Ringkasan`}
                {filters.office && data.site_attendance[0] ? ` · ${data.site_attendance[0].name}` : ""}
              </Badge>
            </div>
            {data.is_historical ? <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
              Tanggal historis · peringatan aktif disembunyikan dan diganti status akhir hari.
            </div> : data.alerts.length ? <ul aria-label="Peringatan Ringkasan" className="space-y-2">
              {data.alerts.map((alert) => {
                const style = severityBadges[alert.severity];
                const Icon = style.icon;
                return <li key={alert.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-xs">
                  <div className="flex min-w-0 items-start gap-3">
                    <Icon aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-slate-700" />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant={style.badge}>{severityLabels[alert.severity]}</Badge>
                        <span className="font-semibold text-slate-900">{alert.title}</span>
                      </div>
                      {alert.detail && <p className="mt-0.5 text-xs text-muted-foreground">{alert.detail}</p>}
                    </div>
                  </div>
                  {alert.target === "roster" ? (
                    <button type="button" aria-controls="summary-roster-list"
                      className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline"
                      onClick={() => canOpenRoster(alert)}>Lihat rincian <ArrowRight aria-hidden="true" className="size-4" /></button>
                  ) : alert.href ? (
                    <Link className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline" href={alert.href}>
                      Lihat rincian <ArrowRight aria-hidden="true" className="size-4" />
                    </Link>
                  ) : null}
                </li>;
              })}
            </ul> : <div className="flex items-center gap-2 rounded-lg border border-emerald-100 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
              <BellRing aria-hidden="true" className="size-4" /> Tidak ada peringatan aktif.
            </div>}
          </section>
          <section aria-labelledby="summary-today" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="summary-today" className="text-lg font-semibold text-slate-900">
                {data.is_historical ? "Tanggal historis" : "Hari ini"} · {dateLabel(data.snapshot_date)} · {zoneText}
              </h2>
              {data.sites_with_different_local_date > 0 && <Badge variant="info">
                {number.format(data.sites_with_different_local_date)} lokasi memiliki tanggal bertugas berbeda menurut waktu setempat
              </Badge>}
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {cards.slice(0, 4).map(({ label, value, icon, detail, tone, href, linkLabel }) => (
                <MetricCard stacked key={label} label={label} icon={icon} detail={detail} tone={tone}
                  value={value == null ? "—" : typeof value === "number" ? number.format(value) : value}
                  valueNote={label === "Hadir tercatat" && kpis?.hadir_vs_aktif != null
                    ? <Badge variant="success" title="Hadir tercatat dibanding jumlah karyawan aktif">{percent.format(kpis.hadir_vs_aktif / 100)}</Badge>
                    : undefined}
                  href={canReview ? href : undefined} linkLabel={linkLabel} />
              ))}
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {cards.slice(4).map(({ label, value, icon, detail, tone, href, linkLabel }) => (
                <MetricCard stacked key={label} label={label} icon={icon} detail={detail} tone={tone}
                  value={value == null ? "—" : typeof value === "number" ? number.format(value) : value}
                  href={canReview ? href : undefined} linkLabel={linkLabel} />
              ))}
            </div>
          </section>
          <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>{data.is_historical ? "Status akhir hari" : "Cakupan shift berjalan"} · {dateLabel(data.snapshot_date)}</CardTitle>
                {!data.is_historical && running?.coverage_pct != null && <Badge>{percent.format(running.coverage_pct / 100)} terisi</Badge>}
                {data.is_historical && finalDay?.coverage_pct != null && <Badge>{percent.format(finalDay.coverage_pct / 100)} terisi</Badge>}
              </div>
              <CardDescription>{data.is_historical && finalDay
                ? `${number.format(finalDay.filled)} dari ${number.format(finalDay.scheduled)} shift terjadwal terisi · ${number.format(finalDay.absent)} tidak hadir`
                : running ? `${number.format(running.filled)} dari ${number.format(running.need)} kebutuhan shift berjalan terisi` : "Menunggu data"}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {!data.is_historical && running?.coverage_pct != null && (() => {
                const pct = running.coverage_pct as number;
                return <div role="progressbar" aria-label="Cakupan shift berjalan" aria-valuenow={Math.round(pct)}
                  className="flex h-2 overflow-hidden rounded-full bg-slate-100">
                  <div className="bg-emerald-700" style={{ width: `${pct}%` }} />
                  <div className="bg-rose-200" style={{ width: `${Math.min(100 - pct, running.need ? 100 * running.shortfall / running.need : 0)}%` }} />
                </div>;
              })()}
              <div className="flex flex-wrap gap-2" role="group" aria-label="Filter status roster">
                {(Object.keys(rosterLabels) as Array<RosterStatusKey>).map((key) => (
                  <Button type="button" size="sm" className={cn("h-7 rounded-full px-2.5 text-xs shadow-none", rosterStatus !== key && (
                    rosterBadge[key] === "success" ? "border-emerald-100 bg-emerald-50 text-emerald-800"
                      : rosterBadge[key] === "warning" ? "border-amber-100 bg-amber-50 text-amber-900"
                        : rosterBadge[key] === "danger" ? "border-rose-100 bg-rose-50 text-rose-800" : "bg-slate-50"
                  ))} variant={rosterStatus === key ? "default" : "outline"} key={key}
                      aria-pressed={rosterStatus === key} onClick={() => {
                        setRosterStatus(key);
                        setRosterPage(null);
                        setRosterOpen(true);
                      }}>
                      {rosterLabels[key]} · {number.format(data.roster[key])}
                    </Button>
                  ))}
                </div>
              <details className="text-xs text-muted-foreground">
                <summary className="cursor-pointer font-medium">Cara dihitung</summary>
                <p className="mt-2">{data.is_historical
                  ? "Status akhir hari dihitung dari catatan kehadiran final pada tanggal bertugas setempat; indikator shift berjalan dan peringatan aktif tidak ditampilkan."
                  : "Pemenuhan adalah petugas hadir dibagi kebutuhan personel pada shift berjalan menurut waktu lokasi, termasuk shift yang mulai kemarin. Izin yang disetujui tidak mengurangi kebutuhan lokasi. Bila target kebutuhan belum dikonfigurasi, jumlah shift berjalan yang terjadwal dipakai sebagai perkiraan. Catatan berstatus perlu tinjauan belum dihitung terisi dan bukan alpa. Pemenuhan dibatasi maksimal 100%; kelebihan petugas dan jenis BKO belum dibedakan."}</p>
              </details>
              <details id="summary-roster-list" ref={rosterDetails} open={rosterOpen}
                onToggle={(event) => setRosterOpen(event.currentTarget.open)} className="text-sm">
                <summary className="cursor-pointer font-medium text-blue-700">Lihat shift · {rosterLabels[rosterStatus]}</summary>
                {rosterRows.length ? <div className="mt-3 max-h-72 overflow-auto">
                  <table className="w-full text-left">
                    <thead><tr className="border-b"><th scope="col" className="py-2">Petugas</th><th scope="col">Lokasi</th><th scope="col">Shift (waktu lokasi)</th><th scope="col">Status</th></tr></thead>
                    <tbody className="divide-y">{rosterRows.map((row, index) => {
                      const rowZone = row.timezone || zone;
                      const rowClock = clockIn(rowZone);
                      return <tr key={index}>
                        <th scope="row" className="py-2 pr-2 font-normal">{row.employee_name}</th>
                        <td className="pr-2">{data.sites.find((site) => site.id === row.office_id)?.name ?? "—"}</td>
                        <td className="pr-2">{rowClock.format(new Date(row.starts_at))}–{rowClock.format(new Date(row.ends_at))} {zoneLabel(rowZone)}</td>
                        <td>{rosterLabels[row.status as RosterStatusKey]}</td>
                      </tr>;
                    })}</tbody>
                  </table>
                </div> : <p className="mt-2 text-muted-foreground">Tidak ada shift dengan status ini.</p>}
                {data.roster_pages > 1 && <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Button size="sm" variant="outline" disabled={(rosterPage ?? 1) <= 1}
                    onClick={() => setRosterPage((rosterPage ?? 1) - 1)}>Sebelumnya</Button>
                  <span className="text-xs text-muted-foreground">Halaman {rosterPage ?? 1} dari {data.roster_pages}</span>
                  <Button size="sm" variant="outline" disabled={(rosterPage ?? 1) >= data.roster_pages}
                    onClick={() => setRosterPage((rosterPage ?? 1) + 1)}>Berikutnya</Button>
                </div>}
              </details>
            </CardContent>
          </Card>
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
              <CardHeader>
                <CardTitle>Peta lokasi</CardTitle>
                <CardDescription>Klik titik lokasi untuk memfilter Ringkasan sesuai kewenangan Anda.</CardDescription>
              </CardHeader>
              <CardContent>
                <SiteMap sites={data.site_attendance} selectedId={filters.office}
                  onSelect={(siteId) => updateFilters({ office: siteId })} />
              </CardContent>
            </Card>
            <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
              <CardHeader>
                <CardTitle>Pemantauan lokasi</CardTitle>
                <CardDescription>Absen masuk pada {dateLabel(data.snapshot_date)} · {data.is_historical ? "status akhir hari setempat." : "status menurut shift berjalan setempat."}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <ul className="space-y-2 text-sm">
                  {data.site_attendance.map((site) => {
                    const style = siteStatusFor(site.status);
                    return <li key={site.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-100 px-3 py-2">
                      <div className="min-w-0">
                        <button type="button" className="text-left font-medium text-blue-700 hover:underline"
                          onClick={() => updateFilters({ office: site.id })}>{site.name}</button>
                        <p className="text-xs text-muted-foreground">{site.filled}/{site.need} terisi · {site.status_label}
                          {site.local_date && site.local_date !== data.snapshot_date && ` · tanggal bertugas ${dateLabel(site.local_date)}`}</p>
                      </div>
                      <Badge variant={style.badge} className="gap-1">
                        <span aria-hidden="true">{style.marker}</span> {site.status_label}
                      </Badge>
                    </li>;
                  })}
                  {!data.site_attendance.length && <li className="text-sm text-muted-foreground">Belum ada lokasi dalam cakupan ini.</li>}
                </ul>
                {data.employment.length > 1 && <details className="text-xs text-muted-foreground">
                  <summary className="cursor-pointer font-medium text-blue-700">Status kepegawaian</summary>
                  <dl className="mt-2 divide-y">
                    {data.employment.map(({ status, count }) => <div key={status} className="flex justify-between gap-3 py-1.5">
                      <dt>{employmentLabels[status] ?? status}</dt><dd className="font-semibold tabular-nums">{number.format(count)}</dd>
                    </div>)}
                  </dl>
                </details>}
              </CardContent>
            </Card>
          </div>
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
              <CardHeader>
                <CardTitle>Kehadiran per lokasi</CardTitle>
                <CardDescription>Absen masuk pada {dateLabel(data.snapshot_date)}. Perbandingan mengikuti periode tren.</CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                {data.site_attendance.length ? (
                  <Table className="min-w-[36rem]" containerClassName="rounded-md border border-slate-200">
                    <TableHeader className="bg-slate-50">
                      <TableRow className="hover:bg-slate-50">
                        <TableHead scope="col">Lokasi</TableHead>
                        <TableHead scope="col">Status</TableHead>
                        {statuses.map(({ key, label }) => <TableHead key={key} scope="col" className="text-right">{label}</TableHead>)}
                        <TableHead scope="col" className="text-right">Periode ini</TableHead>
                        <TableHead scope="col" className="text-right">Sebelumnya</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {data.site_attendance.map((site) => {
                        const style = siteStatusFor(site.status);
                        return <TableRow key={site.id} className="border-slate-100 hover:bg-slate-50">
                          <th scope="row" className="px-4 py-3 text-left font-medium">
                            <button type="button" className="text-left text-blue-700 hover:underline" onClick={() => {
                              updateFilters({ office: site.id });
                            }}>{site.name}</button>
                            {site.scheduled_today === 0 && <span className="block text-xs font-normal text-muted-foreground">Tanpa shift terjadwal hari ini</span>}
                          </th>
                          <TableCell><Badge variant={style.badge} className="gap-1"><span aria-hidden="true">{style.marker}</span> {site.status_label}</Badge></TableCell>
                          {statuses.map(({ key }) => <TableCell key={key} className="text-right tabular-nums">{number.format(site[key])}</TableCell>)}
                          <TableCell className="text-right text-xs tabular-nums">{rateLabel(site.comparison.current.rate)}</TableCell>
                          <TableCell className="text-right text-xs tabular-nums">{rateLabel(site.comparison.previous.rate)}</TableCell>
                        </TableRow>;
                      })}
                    </TableBody>
                  </Table>
                ) : <p className="text-sm text-muted-foreground">Belum ada lokasi dalam cakupan ini.</p>}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Perbandingan cakupan shift</CardTitle>
                <CardDescription>{data.has_unfinished_shifts
                  ? "Periode berjalan masih mencakup shift hari ini yang belum selesai."
                  : "Bandingkan dua periode dengan jumlah hari yang sama."}</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
                <div className="flex min-h-36 flex-col justify-between gap-3 rounded-md bg-indigo-100 p-3 text-indigo-950">
                  <p className="text-xs font-medium">{dateLabel(data.period_start)}–{dateLabel(data.snapshot_date)} · Berjalan</p>
                  <div className="space-y-1">
                    <p className="text-lg font-semibold tabular-nums">{rateLabel(data.comparison.current.rate)}</p>
                    {data.comparison.delta_points != null && <Badge variant={data.comparison.delta_points > 0 ? "success" : data.comparison.delta_points < 0 ? "danger" : "secondary"}>
                      {percentagePoints.format(data.comparison.delta_points)} poin persentase
                    </Badge>}
                  </div>
                </div>
                <div className="flex min-h-36 flex-col justify-between gap-3 rounded-md bg-slate-100 p-3">
                  <p className="text-xs font-medium text-slate-600">{dateLabel(data.previous_start)}–{dateLabel(new Date(Date.parse(data.period_start) - 86400000).toISOString().slice(0, 10))} · Sebelumnya</p>
                  <p className="text-lg font-semibold tabular-nums">{rateLabel(data.comparison.previous.rate)}</p>
                </div>
              </CardContent>
            </Card>
          </div>
          <AttendanceTrend days={data.attendance} />
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <Card className="border-slate-200 bg-white shadow-sm">
              <CardHeader className="flex-row items-start justify-between gap-3">
                <div className="space-y-1.5">
                  <CardTitle>Persetujuan cuti, izin, dan sakit</CardTitle>
                  {data.leave_pending != null && data.leave_pending > 0 && (
                    <CardDescription>{number.format(data.leave_pending)} pengajuan siap ditinjau</CardDescription>
                  )}
                </div>
                {data.leave_pending === 0 && <CircleCheck aria-hidden="true" className="size-5 shrink-0 text-emerald-700" />}
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {data.leave_queue.length > 0 && (
                  <ul aria-label="Pengajuan menunggu persetujuan" className="divide-y divide-slate-100">
                    {data.leave_queue.map((item) => (
                      <li className="flex items-start justify-between gap-3 py-3 first:pt-0" key={item.id}>
                        <div className="min-w-0 space-y-1">
                          <p className="font-medium text-slate-900">{item.employee_name}</p>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge variant={item.leave_type === "sick" ? "warning" : item.leave_type === "permission" ? "info" : "default"}>
                              {leaveLabels[item.leave_type] ?? item.leave_type}
                            </Badge>
                            {item.start_date && item.end_date && <span className="text-xs text-slate-600">
                              {dateLabel(item.start_date)}{item.end_date !== item.start_date && `–${dateLabel(item.end_date)}`}
                            </span>}
                          </div>
                          <p className="text-xs text-muted-foreground">
                            {item.stage === "hr" ? "Menunggu HRD" : "Menunggu Atasan"} · {formatter.format(new Date(item.queued_at))}
                          </p>
                        </div>
                        <Link className="shrink-0 font-medium text-blue-700 hover:underline"
                          aria-label={`Tinjau pengajuan ${item.employee_name}`}
                          href={`/leave${toQueryString({ stage: item.stage, request: item.id })}`}>Tinjau</Link>
                      </li>
                    ))}
                  </ul>
                )}
                {data.leave_pending != null && data.leave_pending > 0 && (
                  <Link href="/leave" className="inline-flex items-center gap-2 font-medium text-blue-700 hover:underline">
                    Lihat semua pengajuan menunggu <ArrowRight aria-hidden="true" className="size-4" />
                  </Link>
                )}
                {data.leave_pending === 0 && (
                  <div className="rounded-md bg-indigo-50 px-4 py-5 text-indigo-950">
                    <p className="font-semibold">Antrean persetujuan kosong</p>
                    <p className="mt-1 text-xs">Tidak ada pengajuan cuti, izin, atau sakit yang menunggu tinjauan Anda.</p>
                  </div>
                )}
                {data.leave_pending == null && <p className="text-muted-foreground">Antrean persetujuan tidak tersedia untuk cakupan ini.</p>}
              </CardContent>
            </Card>
            <Card className="border-slate-200 bg-white shadow-sm">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle>Aktivitas terbaru</CardTitle>
                  {data.recent_activity.some((item) => item.status === "rejected") && <Badge variant="danger">
                    {number.format(data.recent_activity.filter((item) => item.status === "rejected").length)} ditolak
                  </Badge>}
                </div>
                <CardDescription>{dateLabel(data.period_start)}–{dateLabel(data.snapshot_date)} · {zoneText}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {activityPage != null && queueQuery.isPending ? <LoadingBlock label="Memuat aktivitas…" /> :
                  activityPage != null && queueQuery.isError ? <Alert variant="warning"><Button variant="link" onClick={() => void queueQuery.refetch()}>Aktivitas gagal dimuat. Coba lagi</Button></Alert> :
                  <ActivityList items={data.recent_activity} zone={zone} />}
                {activityPage == null ? (
                  <Button variant="link" className="h-auto px-0 text-blue-700" onClick={() => setActivityPage(1)}>Lihat semua aktivitas <ArrowRight aria-hidden="true" className="size-4" /></Button>
                ) : (
                  <div className="flex flex-wrap items-center gap-2">
                    <Button size="sm" variant="outline" disabled={activityPage === 1} onClick={() => setActivityPage(activityPage - 1)}>Sebelumnya</Button>
                    <Button size="sm" variant="outline" disabled={activityPage >= (data.activity_pages ?? 0)} onClick={() => setActivityPage(activityPage + 1)}>Berikutnya</Button>
                    <Button size="sm" variant="link" onClick={() => setActivityPage(null)}>Ringkas</Button>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>}
      </>}
    </div>
  );
}
