"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CircleCheck, ClipboardCheck, Clock3, MapPin, RefreshCw, UserCheck, Users } from "lucide-react";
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
import { cn, toQueryString } from "@/lib/utils";

type AttendanceCounts = { present: number; late: number; pending_review: number };
type AttendanceDay = AttendanceCounts & { date: string; scheduled: number };
type Site = { id: string; name: string };
type Coverage = { scheduled: number; present: number; on_leave: number; pending_review: number; not_started: number; not_checked_in: number; absent: number };
type Comparison = { current: Coverage; previous: Coverage };
type Summary = {
  generated_at: string;
  snapshot_date: string;
  period_start: string;
  previous_start: string;
  active_employees: number;
  leave_pending: number | null;
  leave_queue: Array<{ id: string; employee_name: string; leave_type: string; stage: "supervisor" | "hr"; queued_at: string; start_date?: string; end_date?: string }>;
  roster: Coverage;
  roster_rows: Array<{ employee_name: string; office_id: string; starts_at: string; ends_at: string; status: keyof Coverage }>;
  comparison: Comparison;
  organizations: Site[];
  sites: Site[];
  employment: Array<{ status: string; count: number }>;
  attendance: AttendanceDay[];
  site_attendance: Array<Site & AttendanceCounts & { comparison: Comparison; scheduled_today: number }>;
  recent_activity: DashboardRecentActivity[];
  activity_pages: number;
};

const number = new Intl.NumberFormat("id-ID");
const calendar = new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", timeZone: "UTC" });
const timestamp = new Intl.DateTimeFormat("id-ID", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Jakarta",
});
const dateLabel = (day: string) => calendar.format(new Date(day));
const percent = new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 1 });
const percentagePoints = new Intl.NumberFormat("id-ID", { signDisplay: "exceptZero", maximumFractionDigits: 1 });
const clock = new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" });
const rosterLabels: Record<keyof Coverage, string> = {
  scheduled: "Terjadwal", present: "Hadir", pending_review: "Perlu tinjauan",
  not_started: "Belum mulai", not_checked_in: "Sudah mulai, belum absen",
  absent: "Tidak hadir", on_leave: "Cuti",
};
const leaveLabels: Record<string, string> = { annual: "Cuti tahunan", sick: "Sakit", permission: "Izin" };

function coverageRatio(coverage: Coverage) {
  const required = coverage.scheduled - coverage.on_leave;
  return required > 0 ? coverage.present / required : null;
}

function coverageRate(coverage: Coverage) {
  if (!coverage.scheduled) return "Tidak ada shift terjadwal";
  const ratio = coverageRatio(coverage);
  return ratio == null ? "Tidak ada shift wajib hadir" : percent.format(ratio);
}

const statuses = [
  { key: "present", label: "Tepat waktu", color: "bg-emerald-600" },
  { key: "late", label: "Terlambat", color: "bg-amber-600" },
  { key: "pending_review", label: "Perlu ditinjau", color: "bg-sky-600" },
] as const;

const rosterBadge: Partial<Record<keyof Coverage, BadgeProps["variant"]>> = {
  present: "success", not_checked_in: "warning", absent: "danger",
};

const employmentLabels: Record<string, string> = {
  active: "Aktif",
  onboarding: "Orientasi",
  on_leave: "Cuti",
  terminated: "Hubungan kerja berakhir",
};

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

function ActivityList({ items }: { items: DashboardRecentActivity[] }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">Tidak ada aktivitas pada periode ini.</p>;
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
                {timestamp.format(new Date(item.occurred_at))}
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
  const [office, setOffice] = useState("");
  const [organization, setOrganization] = useState("");
  const [service, setService] = useState("");
  const [rosterStatus, setRosterStatus] = useState<keyof Coverage>("scheduled");
  const rosterDetails = useRef<HTMLDetailsElement>(null);
  const [days, setDays] = useState("7");
  const [activityPage, setActivityPage] = useState<number | null>(null);
  const permissions = session?.permissions;
  const allowed = can("dashboard.read");
  const scopeKey = [permissions?.user_id, permissions?.organization_ids, permissions?.office_ids, permissions?.roles, office, organization, service, days];
  const parameters = { office_id: office || undefined, organization_id: organization || undefined, service_line: service || undefined, days };
  const query = useQuery({
    queryKey: ["dashboard-summary", ...scopeKey],
    queryFn: ({ signal }) => api.get<Summary>(endpoints.dashboard.summary, {
      params: { office_id: office || undefined, ...(organization && { organization_id: organization }),
        ...(service && { service_line: service }), days }, signal,
    }),
    enabled: allowed,
    refetchInterval: 60_000,
    retry: false,
  });
  const activityQuery = useQuery({
    queryKey: ["dashboard-summary", "activity", ...scopeKey, activityPage],
    queryFn: ({ signal }) => api.get<Summary>(endpoints.dashboard.summary, {
      params: { ...parameters, activity_page: activityPage }, signal,
    }),
    enabled: allowed && activityPage != null,
    retry: false,
  });
  const data = query.data;
  const today = data?.attendance.find((day) => day.date === data.snapshot_date);
  const attendanceHref = (status?: string, site = office) => `/attendance/live${toQueryString({
    date: data?.snapshot_date, status, office_id: site,
    organization_id: organization, all_organizations: !organization && !site ? true : undefined, service_line: service,
  })}`;
  const rosterRows = data?.roster_rows.filter((row) => rosterStatus === "scheduled" || row.status === rosterStatus) ?? [];
  const visibleSiteCount = data?.site_attendance.length;
  const startedWithoutCheckIn = data?.roster.not_checked_in ?? 0;
  const requiredShifts = data ? data.roster.scheduled - data.roster.on_leave : 0;
  const hasUnfinishedShifts = data?.roster_rows.some((row) =>
    row.status !== "on_leave" && Date.parse(row.ends_at) > Date.parse(data.generated_at),
  );
  const canReview = can("employees.read");
  const pendingLeave = data?.leave_pending;
  const visibleLeaveQueue = data?.leave_queue ?? [];
  const visibleActivity = data ? (activityPage == null ? data.recent_activity.slice(0, 5) : activityQuery.data?.recent_activity ?? []) : [];
  const rejectedActivity = visibleActivity.filter((item) => item.status === "rejected").length;
  const coverageShare = requiredShifts > 0 && data ? Math.min(1, data.roster.present / requiredShifts) : null;
  const currentRatio = data ? coverageRatio(data.comparison.current) : null;
  const previousRatio = data ? coverageRatio(data.comparison.previous) : null;
  const coverageDelta = currentRatio != null && previousRatio != null ? (currentRatio - previousRatio) * 100 : null;
  const kpis = [
    { label: "Karyawan aktif", value: data?.active_employees, icon: Users, detail: "Status kepegawaian saat ini", tone: metricTones.blue, status: null },
    { label: "Hadir tercatat", value: today ? today.present + today.late : undefined, icon: UserCheck, detail: "Tepat waktu dan terlambat", tone: metricTones.green, status: "confirmed" },
    { label: "Terlambat", value: today?.late, icon: Clock3, detail: "Termasuk dalam hadir tercatat", tone: metricTones.violet, status: "late" },
    { label: "Perlu tinjauan", value: today?.pending_review, icon: ClipboardCheck, detail: "Absensi masuk menunggu tinjauan", tone: metricTones.orange, status: "pending_review" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader compact title="Ringkasan" description="Kehadiran, status personel, dan pengajuan yang menunggu persetujuan Anda."
        actions={allowed ? (
            <div className="flex flex-wrap items-center gap-2">
              {data && <p className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600" role="status">
                <Clock3 aria-hidden="true" className="size-3 text-emerald-700" />
                { `Diperbarui ${timestamp.format(new Date(data.generated_at))} WIB` }
              </p>}
              <Button type="button" variant="outline" onClick={() => {
                void query.refetch();
                if (activityPage != null) void activityQuery.refetch();
              }} disabled={query.isFetching || activityQuery.isFetching}>
                <RefreshCw aria-hidden="true" className={cn("size-4", query.isFetching && "animate-spin")} /> Perbarui
              </Button>
            </div>
        ) : undefined} />
      {!allowed ? <p className="text-sm text-muted-foreground">{session ? "Ringkasan tidak tersedia untuk akun ini." : "Memuat sesi…"}</p> : <>
        <Card aria-label="Filter ringkasan" role="region" className="border-slate-200 bg-white shadow-sm">
          <CardContent className="p-4">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 [&>div]:min-w-0">
              <div>
                <label htmlFor="summary-organization" className="mb-1 block text-sm font-medium">Organisasi</label>
                <Select id="summary-organization" value={organization} onChange={(event) => { setOrganization(event.target.value); setOffice(""); setActivityPage(null); }}>
                  <option value="">Semua organisasi</option>
                  {organization && !data && <option value={organization}>Organisasi terpilih</option>}
                  {data?.organizations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-service" className="mb-1 block text-sm font-medium">Lini layanan</label>
                <Select id="summary-service" value={service} onChange={(event) => { setService(event.target.value); setActivityPage(null); }}>
                  <option value="">Semua layanan</option>
                  <option value="security">Sekuriti</option>
                  <option value="cleaning">Cleaning</option>
                  <option value="manpower">Manpower</option>
                </Select>
              </div>
              <div>
                <label htmlFor="summary-site" className="mb-1 block text-sm font-medium">Lokasi</label>
                <Select id="summary-site" value={office} onChange={(event) => { setOffice(event.target.value); setActivityPage(null); }}>
                  <option value="">Semua lokasi</option>
                  {office && !data && <option value={office}>Lokasi terpilih</option>}
                  {data?.sites.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </Select>
              </div>
              <div>
                <label htmlFor="summary-period" className="mb-1 block text-sm font-medium">Periode tren</label>
                <Select id="summary-period" value={days} onChange={(event) => { setDays(event.target.value); setActivityPage(null); }}>
                  <option value="7">7 hari</option>
                  <option value="30">30 hari</option>
                </Select>
              </div>
            </div>
          </CardContent>
        </Card>
        {query.isError && <Alert variant={data ? "warning" : "destructive"}>
          <p>{data ? "Pembaruan gagal. Data terakhir masih ditampilkan." : "Ringkasan gagal dimuat."}</p>
          {office && !data && <Button variant="link" className="px-0" onClick={() => setOffice("")}>Kembali ke semua lokasi</Button>}
        </Alert>}
        {query.isPending && <LoadingBlock label="Memuat ringkasan…" />}
        {data && <>
          <section aria-labelledby="summary-today" className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="summary-today" className="text-lg font-semibold text-slate-900">Hari ini · {dateLabel(data.snapshot_date)}</h2>
              <Badge variant="default" className="gap-1.5"><MapPin aria-hidden="true" className="size-3.5" />
                {visibleSiteCount === 0 ? "Tidak ada lokasi dalam cakupan" : `${number.format(visibleSiteCount ?? 0)} lokasi dalam cakupan Ringkasan`}
                {office && data.site_attendance[0] ? ` · ${data.site_attendance[0].name}` : ""}
              </Badge>
            </div>
            {startedWithoutCheckIn > 0 && (
              <button type="button" className="flex w-full items-center justify-between gap-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-left text-amber-950 hover:bg-amber-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-700"
                aria-controls="summary-roster-list" onClick={() => {
                  setRosterStatus("not_checked_in");
                  const details = rosterDetails.current;
                  if (details) {
                    details.open = true;
                    details.querySelector("summary")?.focus();
                  }
                }}>
                <span className="flex items-center gap-3">
                  <Clock3 aria-hidden="true" className="size-5 shrink-0 text-amber-800" />
                  <span>
                    <span className="block text-base font-semibold tabular-nums">{number.format(startedWithoutCheckIn)} shift sudah mulai, belum absen</span>
                    <span className="text-sm">Lihat petugas, lokasi, dan jam mulai</span>
                  </span>
                </span>
                <ArrowRight aria-hidden="true" className="size-5 shrink-0" />
              </button>
            )}
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {kpis.map(({ label, value, icon, detail, tone, status }) => (
                <MetricCard stacked key={label} label={label} icon={icon} detail={detail} tone={tone}
                  value={value == null ? "—" : number.format(value)}
                  valueNote={status === "confirmed" && value != null && data.active_employees > 0
                    ? <Badge variant="success" title="Hadir tercatat dibanding jumlah karyawan aktif">{percent.format(value / data.active_employees)}</Badge>
                    : undefined}
                  href={canReview ? (status ? attendanceHref(status) : "/employees") : undefined}
                  linkLabel={status ? `Lihat absensi ${label.toLowerCase()}` : "Lihat karyawan aktif"} />
              ))}
            </div>
          </section>
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle>Cakupan shift hari ini · {dateLabel(data.snapshot_date)}</CardTitle>
                  {coverageShare != null && <Badge>{percent.format(coverageShare)} terisi</Badge>}
                </div>
                <CardDescription>{number.format(data.roster.scheduled)} terjadwal · {requiredShifts > 0
                  ? `${number.format(data.roster.present)} dari ${number.format(requiredShifts)} shift wajib hadir sudah hadir`
                  : coverageRate(data.roster)}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {coverageShare != null && <div role="progressbar" aria-label="Cakupan kehadiran shift" aria-valuenow={Math.round(coverageShare * 100)}
                  className="flex h-2 overflow-hidden rounded-full bg-slate-100">
                  <div className="bg-emerald-700" style={{ width: `${coverageShare * 100}%` }} />
                  <div className="bg-rose-200" style={{ width: `${Math.min(1 - coverageShare, data.roster.absent / requiredShifts) * 100}%` }} />
                </div>}
                <div className="flex flex-wrap gap-2" role="group" aria-label="Filter status roster">
                  {(Object.keys(rosterLabels) as Array<keyof Coverage>).map((key) => (
                    <Button type="button" size="sm" className={cn("h-7 rounded-full px-2.5 text-xs shadow-none", rosterStatus !== key && (
                    rosterBadge[key] === "success" ? "border-emerald-100 bg-emerald-50 text-emerald-800"
                      : rosterBadge[key] === "warning" ? "border-amber-100 bg-amber-50 text-amber-900"
                        : rosterBadge[key] === "danger" ? "border-rose-100 bg-rose-50 text-rose-800" : "bg-slate-50"
                  ))} variant={rosterStatus === key ? "default" : "outline"} key={key}
                      aria-pressed={rosterStatus === key} onClick={() => {
                        setRosterStatus(key);
                        if (rosterDetails.current) rosterDetails.current.open = true;
                      }}>
                      {rosterLabels[key]} · {number.format(data.roster[key])}
                    </Button>
                  ))}
                </div>
                <details className="text-xs text-muted-foreground">
                  <summary className="cursor-pointer font-medium">Cara dihitung</summary>
                  <p className="mt-2">Persentase adalah shift hadir dibagi shift terjadwal setelah cuti dikeluarkan. Shift tanpa absensi berstatus tidak hadir setelah jam shift berakhir.</p>
                </details>
                <details id="summary-roster-list" ref={rosterDetails} className="text-sm">
                  <summary className="cursor-pointer font-medium text-blue-700">Lihat shift · {rosterLabels[rosterStatus]}</summary>
                  {rosterRows.length ? <div className="mt-3 max-h-72 overflow-auto">
                    <table className="w-full text-left">
                      <thead><tr className="border-b"><th scope="col" className="py-2">Petugas</th><th scope="col">Lokasi</th><th scope="col">Shift WIB</th><th scope="col">Status</th></tr></thead>
                      <tbody className="divide-y">{rosterRows.map((row, index) => <tr key={index}>
                        <th scope="row" className="py-2 pr-2 font-normal">{row.employee_name}</th>
                        <td className="pr-2">{data.sites.find((site) => site.id === row.office_id)?.name ?? "—"}</td>
                        <td className="pr-2">{clock.format(new Date(row.starts_at))}–{clock.format(new Date(row.ends_at))}</td>
                        <td>{rosterLabels[row.status]}</td>
                      </tr>)}</tbody>
                    </table>
                  </div> : <p className="mt-2 text-muted-foreground">Tidak ada shift dengan status ini.</p>}
                </details>
              </CardContent>
            </Card>
            <Card className="border-slate-200 bg-white shadow-sm">
              <CardHeader className="flex-row items-start justify-between gap-3">
                <div className="space-y-1.5">
                  <CardTitle>Persetujuan cuti, izin, dan sakit</CardTitle>
                  {pendingLeave != null && pendingLeave > 0 && (
                    <CardDescription>{number.format(pendingLeave)} pengajuan siap ditinjau</CardDescription>
                  )}
                </div>
                {pendingLeave === 0 && <CircleCheck aria-hidden="true" className="size-5 shrink-0 text-emerald-700" />}
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {visibleLeaveQueue.length > 0 && (
                  <ul aria-label="Pengajuan menunggu persetujuan" className="divide-y divide-slate-100">
                    {visibleLeaveQueue.map((item) => (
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
                            {item.stage === "hr" ? "Menunggu HRD" : "Menunggu Atasan"} · {timestamp.format(new Date(item.queued_at))} WIB
                          </p>
                        </div>
                        <Link className="shrink-0 font-medium text-blue-700 hover:underline"
                          aria-label={`Tinjau pengajuan ${item.employee_name}`}
                          href={`/leave${toQueryString({ stage: item.stage, request: item.id })}`}>Tinjau</Link>
                      </li>
                    ))}
                  </ul>
                )}
                {pendingLeave != null && pendingLeave > 0 && (
                  <Link href="/leave" className="inline-flex items-center gap-2 font-medium text-blue-700 hover:underline">
                    Lihat semua pengajuan menunggu <ArrowRight aria-hidden="true" className="size-4" />
                  </Link>
                )}
                {pendingLeave === 0 && (
                  <div className="rounded-md bg-indigo-50 px-4 py-5 text-indigo-950">
                    <p className="font-semibold">Antrean persetujuan kosong</p>
                    <p className="mt-1 text-xs">Tidak ada pengajuan cuti, izin, atau sakit yang menunggu tinjauan Anda.</p>
                  </div>
                )}
                {pendingLeave == null && <p className="text-muted-foreground">Antrean persetujuan tidak tersedia untuk cakupan ini.</p>}
              </CardContent>
            </Card>
          </div>
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div className="contents xl:flex xl:min-w-0 xl:flex-col xl:gap-4">
              <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
                <CardHeader>
                  <CardTitle>Kehadiran per lokasi</CardTitle>
                  <CardDescription>Absen masuk pada {dateLabel(data.snapshot_date)}. Perbandingan mengikuti periode tren.</CardDescription>
                </CardHeader>
                <CardContent className="overflow-x-auto">
                  {data.site_attendance.length ? (
                    <Table className="min-w-[32rem]" containerClassName="rounded-md border border-slate-200">
                      <TableHeader className="bg-slate-50">
                        <TableRow className="hover:bg-slate-50">
                          <TableHead scope="col">Lokasi</TableHead>
                          {statuses.map(({ key, label }) => <TableHead key={key} scope="col" className="text-right">{label}</TableHead>)}
                          <TableHead scope="col" className="text-right">Periode ini</TableHead>
                          <TableHead scope="col" className="text-right">Sebelumnya</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {data.site_attendance.map((site) => (
                          <TableRow key={site.id} className="border-slate-100 hover:bg-slate-50">
                            <th scope="row" className="px-4 py-3 text-left font-medium">
                              <button type="button" className="text-left text-blue-700 hover:underline" onClick={() => {
                                setOffice(site.id);
                                setActivityPage(null);
                              }}>{site.name}</button>
                              {site.scheduled_today === 0 && <span className="block text-xs font-normal text-muted-foreground">Tanpa shift terjadwal hari ini</span>}
                            </th>
                            {statuses.map(({ key }) => <TableCell key={key} className="text-right tabular-nums">{number.format(site[key])}</TableCell>)}
                            <TableCell className="text-right text-xs tabular-nums">{coverageRate(site.comparison.current)}</TableCell>
                            <TableCell className="text-right text-xs tabular-nums">{coverageRate(site.comparison.previous)}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  ) : <p className="text-sm text-muted-foreground">Belum ada lokasi dalam cakupan ini.</p>}
                </CardContent>
              </Card>
              {data.employment.length > 1 && <Card className="border-slate-200 bg-white shadow-sm">
                <CardHeader><CardTitle>Status kepegawaian</CardTitle></CardHeader>
                <CardContent>
                  <dl className="divide-y text-sm">
                    {data.employment.map(({ status, count }) => <div key={status} className="flex justify-between gap-3 py-2">
                      <dt>{employmentLabels[status] ?? status}</dt><dd className="font-semibold tabular-nums">{number.format(count)}</dd>
                    </div>)}
                  </dl>
                </CardContent>
              </Card>}
            </div>
            <div className="contents xl:flex xl:min-w-0 xl:flex-col xl:gap-4">
              <Card className="min-w-0 border-slate-200 bg-white shadow-sm">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle>Aktivitas terbaru</CardTitle>
                    {rejectedActivity > 0 && <Badge variant="danger" title="Jumlah penolakan pada aktivitas yang ditampilkan">{number.format(rejectedActivity)} ditolak</Badge>}
                  </div>
                  <CardDescription>{dateLabel(data.period_start)}–{dateLabel(data.snapshot_date)} · WIB</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {activityPage != null && activityQuery.isPending ? <LoadingBlock label="Memuat aktivitas…" /> :
                    activityPage != null && activityQuery.isError ? <Alert variant="warning"><Button variant="link" onClick={() => void activityQuery.refetch()}>Aktivitas gagal dimuat. Coba lagi</Button></Alert> :
                    <ActivityList items={visibleActivity} />}
                  {activityPage == null ? (
                    <Button variant="link" className="h-auto px-0 text-blue-700" onClick={() => setActivityPage(1)}>Lihat semua aktivitas <ArrowRight aria-hidden="true" className="size-4" /></Button>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2">
                      <Button size="sm" variant="outline" disabled={activityPage === 1} onClick={() => setActivityPage(activityPage - 1)}>Sebelumnya</Button>
                      <Button size="sm" variant="outline" disabled={activityPage >= (activityQuery.data?.activity_pages ?? 0)} onClick={() => setActivityPage(activityPage + 1)}>Berikutnya</Button>
                      <Button size="sm" variant="link" onClick={() => setActivityPage(null)}>Ringkas</Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <AttendanceTrend days={data.attendance} />
            <Card>
              <CardHeader>
                <CardTitle>Perbandingan cakupan shift</CardTitle>
                <CardDescription>{hasUnfinishedShifts
                  ? "Periode berjalan masih mencakup shift hari ini yang belum selesai."
                  : "Bandingkan dua periode dengan jumlah hari yang sama."}</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
                <div className="flex min-h-36 flex-col justify-between gap-3 rounded-md bg-indigo-100 p-3 text-indigo-950">
                  <p className="text-xs font-medium">{dateLabel(data.period_start)}–{dateLabel(data.snapshot_date)} · Berjalan</p>
                  <div className="space-y-1">
                    <p className="text-lg font-semibold tabular-nums">{coverageRate(data.comparison.current)}</p>
                    {coverageDelta != null && <Badge variant={coverageDelta > 0 ? "success" : coverageDelta < 0 ? "danger" : "secondary"}>
                      {percentagePoints.format(coverageDelta)} poin persentase
                    </Badge>}
                  </div>
                </div>
                <div className="flex min-h-36 flex-col justify-between gap-3 rounded-md bg-slate-100 p-3">
                  <p className="text-xs font-medium text-slate-600">{dateLabel(data.previous_start)}–{dateLabel(new Date(Date.parse(data.period_start) - 86400000).toISOString().slice(0, 10))} · Sebelumnya</p>
                  <p className="text-lg font-semibold tabular-nums">{coverageRate(data.comparison.previous)}</p>
                </div>
              </CardContent>
            </Card>
          </div>
        </>}
      </>}
    </div>
  );
}
