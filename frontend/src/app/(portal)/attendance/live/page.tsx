"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock, ClipboardCheck, Search, UserX } from "lucide-react";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { AttendanceOverview, AttendanceRecord, Office, Paginated } from "@/lib/api/types";

const JAKARTA = "Asia/Jakarta";
const detailTime = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short", timeZone: JAKARTA });

function duration(minutes?: number | null) {
  if (minutes == null) return "—";
  if (minutes < 60) return `${minutes} menit`;
  const remainder = minutes % 60;
  return `${Math.floor(minutes / 60)} jam${remainder ? ` ${remainder} menit` : ""}`;
}

const STATUS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "Semua Status" },
  { value: "present", label: "Tepat Waktu" },
  { value: "late", label: "Terlambat" },
  { value: "absent", label: "Tidak Hadir" },
  { value: "pending_review", label: "Perlu Review" },
  { value: "rejected", label: "Ditolak" },
];

const STATUS_STYLES: Record<string, { label: string; className: string }> = {
  present: { label: "Tepat Waktu", className: "bg-emerald-100 text-emerald-800" },
  late: { label: "Terlambat", className: "bg-amber-100 text-amber-800" },
  absent: { label: "Tidak Hadir", className: "bg-red-100 text-red-700" },
  pending_review: { label: "Perlu Review", className: "bg-sky-100 text-sky-800" },
  rejected: { label: "Ditolak", className: "bg-slate-200 text-slate-700" },
  corrected: { label: "Dikoreksi", className: "bg-violet-100 text-violet-800" },
};


const REASON_LABELS: Record<string, string> = {
  outside_geofence: "Absen di luar radius site",
  poor_gps_accuracy: "Akurasi GPS terlalu rendah",
  invalid_gps_evidence: "Bukti lokasi tidak valid",
  no_schedule_assignment: "Tidak ada penugasan karyawan di site",
  schedule_mismatch: "Jadwal tidak sesuai penugasan",
  failed_face_verification: "Verifikasi wajah gagal",
  failed_liveness: "Liveness gagal",
  uncalibrated_biometric_threshold: "Ambang biometrik belum terkalibrasi",
  approved_leave: "Sedang cuti tersetujui",
  rest_day: "Hari istirahat",
};

const SERVICE_LINE_LABELS: Record<string, string> = {
  security: "Security",
  cleaning: "Cleaning",
  manpower: "Manpower",
};

function jakartaDate(date: Date): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: JAKARTA,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

function formatJakartaTime(value: string | number | Date): string {
  const time = new Intl.DateTimeFormat("en-GB", {
    timeZone: JAKARTA,
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(value));
  return `${time} WIB`;
}

function initials(name: string | null): string {
  if (!name) return "?";
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

export default function AttendanceLivePage() {
  return <Suspense fallback={<p className="text-sm text-muted-foreground">Memuat absensi…</p>}><AttendanceFilters /></Suspense>;
}

function AttendanceFilters() {
  const params = useSearchParams();
  return <AttendanceLive key={params.toString()} params={params} />;
}

function AttendanceLive({ params }: { params: URLSearchParams }) {
  const date = params.get("date") ?? "";
  const initialDate = /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    !Number.isNaN(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date
    ? date : jakartaDate(new Date());
  const [selectedDate, setSelectedDate] = useState(initialDate);
  const today = selectedDate || initialDate;
  const organizationId = params.get("organization_id") ?? "";
  const allOrganizations = params.get("all_organizations") === "true";
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState(() => {
    const value = params.get("status") ?? "";
    return value === "confirmed" || STATUS_OPTIONS.some((option) => option.value === value) ? value : "";
  });
  const [durationFilter, setDurationFilter] = useState("");
  const [exceptionFilter, setExceptionFilter] = useState("");
  const [reviewComments, setReviewComments] = useState("");
  const [detail, setDetail] = useState<AttendanceRecord | null>(null);
  const [shiftFilter, setShiftFilter] = useState("");
  const [officeFilter, setOfficeFilter] = useState(params.get("office_id") ?? "");
  const [serviceLine, setServiceLine] = useState(() => {
    const value = params.get("service_line") ?? "";
    return Object.hasOwn(SERVICE_LINE_LABELS, value) ? value : "";
  });
  const [search, setSearch] = useState("");
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 15_000);
    return () => window.clearInterval(timer);
  }, []);
  const queryClient = useQueryClient();
  const showOverview = !organizationId && !allOrganizations && !officeFilter && !serviceLine;
  const { toast } = useToast();

  const reviewMutation = useMutation({
    mutationFn: ({ id, decision, comments }: { id: string; decision: "approve" | "reject"; comments?: string }) =>
      api.post<AttendanceRecord>(endpoints.attendance.review(id), { decision, comments }),
    onSuccess: async (record, { decision }) => {
      setDetail(record);
      setReviewComments("");
      toast({
        title: decision === "approve" ? "Absensi disetujui" : "Absensi ditolak",
        variant: "success",
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["attendance-records"] }),
        queryClient.invalidateQueries({ queryKey: ["attendance-overview"] }),
        queryClient.invalidateQueries({ queryKey: ["attendance-location-audit"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] }),
      ]);
    },
    onError: (error) => {
      toast({
        title: "Review absensi gagal",
        description: error instanceof ApiError ? error.message : "Coba lagi beberapa saat.",
        variant: "error",
      });
    },
  });

  const overviewQuery = useQuery({
    queryKey: ["attendance-overview", today],
    enabled: showOverview,
    queryFn: () =>
      api.get<AttendanceOverview>(endpoints.attendance.overview, {
        params: { date_from: today, date_to: today },
      }),
    refetchInterval: 30_000,
  });

  const recordsQuery = useQuery({
    queryKey: ["attendance-records", organizationId, allOrganizations, today, page, statusFilter, officeFilter, serviceLine, durationFilter, exceptionFilter, search, shiftFilter],
    queryFn: () =>
      api.get<Paginated<AttendanceRecord>>(endpoints.attendance.records, {
        params: {
          page,
          page_size: 20,
          date_from: today,
          date_to: today,
          attendance_status: statusFilter || undefined,
          duration_exception: durationFilter || undefined,
          exception_code: exceptionFilter || undefined,
          primary_only: true,
          search: search.trim() || undefined,
          shift_search: shiftFilter.trim() || undefined,
          office_id: officeFilter || undefined,
          organization_id: organizationId || undefined,
          all_organizations: allOrganizations || undefined,
          service_line: serviceLine || undefined,
        },
      }),
    refetchInterval: 30_000,
  });

  const officesQuery = useQuery({
    queryKey: ["offices-lookup"],
    queryFn: () => api.get<Paginated<Office>>(endpoints.offices.list, { params: { page_size: 100 } }),
  });

  const officeNames = useMemo(
    () => new Map((officesQuery.data?.items ?? []).map((office) => [office.id, office.name])),
    [officesQuery.data],
  );

  const rows = (recordsQuery.data?.items ?? []).map((record) => ({
    record,
    site: record.office_name ?? officeNames.get(record.office_id) ?? "—",
    shift: record.shift_name ?? "—",
  }));

  const attempts = useQuery({
    queryKey: ["attendance-attempts", detail?.id],
    enabled: Boolean(detail),
    queryFn: () => api.get<AttendanceRecord[]>(`${endpoints.attendance.records}/${detail!.id}/attempts`),
  });

  const locationAudit = useQuery({
    queryKey: ["attendance-location-audit", detail?.id],
    enabled: Boolean(detail),
    queryFn: () => api.get<{
      attempts: NonNullable<AttendanceRecord["location_review"]>[];
      decisions: { id: string; decision: string; comments: string | null; approval_level: string; approver_name?: string | null; created_at: string }[];
    }>(`${endpoints.attendance.records}/${detail!.id}/location-audit`),
  });

  const overview = overviewQuery.data;
  const scheduled = overview?.records ?? 0;
  const share = (value?: number) =>
    value === undefined || scheduled === 0 ? "—" : `${value} dari ${scheduled} catatan absensi`;
  const kpis = [
    { label: "Hadir Tepat Waktu", icon: CheckCircle2, value: overview?.present, note: share(overview?.present), iconClass: "bg-emerald-600 text-white", noteClass: "text-emerald-700" },
    { label: "Terlambat", icon: Clock, value: overview?.late, note: share(overview?.late), iconClass: "bg-amber-500 text-white", noteClass: "text-amber-700" },
    { label: "Tidak Hadir", icon: UserX, value: overview?.absent, note: share(overview?.absent), iconClass: "bg-red-600 text-white", noteClass: "text-red-700" },
    { label: "Perlu Review", icon: ClipboardCheck, value: overview?.pending_review, note: share(overview?.pending_review), iconClass: "bg-sky-600 text-white", noteClass: "text-sky-700" },
  ];

  const updatedAt = recordsQuery.dataUpdatedAt ? formatJakartaTime(recordsQuery.dataUpdatedAt) : null;
  const headerDate = new Intl.DateTimeFormat("id-ID", {
    timeZone: JAKARTA,
    weekday: "long",
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date(`${today}T12:00:00+07:00`));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Live Attendance"
        description={`Pantau absensi masuk, keterlambatan, dan lokasi check-in secara real-time · ${headerDate}`}
      />

      {showOverview && <section aria-label="Ringkasan Kehadiran" className="grid grid-cols-1 items-stretch gap-5 sm:grid-cols-2 xl:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          const hasValue = !overviewQuery.isError && kpi.value !== undefined;
          return (
            <article key={kpi.label} className="flex h-full items-start gap-3 rounded-md border border-slate-200 bg-white p-5 shadow-sm">
              <div className={`flex size-10 shrink-0 items-center justify-center rounded-full ${kpi.iconClass}`}>
                <Icon className="size-5" aria-hidden="true" />
              </div>
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="text-sm text-slate-500">{kpi.label}</span>
                <span className="text-3xl font-bold tabular-nums text-slate-900">
                  {hasValue ? kpi.value?.toLocaleString("id-ID") : "—"}
                </span>
                <span className={`text-xs tabular-nums ${kpi.noteClass}`}>{hasValue ? kpi.note : "—"}</span>
              </div>
            </article>
          );
        })}
      </section>}
      {showOverview && overview?.published_scheduled != null && (
        <p className="text-sm text-slate-700">
          {overview.published_scheduled} terjadwal pada matriks terbit di lokasi utama
          {overview.shift_not_started != null && ` · ${overview.shift_not_started} shift belum mulai`}
        </p>
      )}

      <section aria-label="Daftar Absensi Real-Time" className="overflow-hidden rounded-md border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-col gap-3 border-b border-slate-200 p-4 md:flex-row md:items-center md:justify-between">
          <div className="relative w-full md:max-w-sm">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
            <input
              type="search"
              value={search}
              maxLength={120}
              onChange={(event) => { setSearch(event.target.value); setPage(1); }}
              placeholder="Cari nama karyawan, nomor, atau site..."
              aria-label="Cari absensi karyawan"
              className="w-full rounded-md border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Filter site"
              value={officeFilter}
              onChange={(event) => {
                setOfficeFilter(event.target.value);
                setPage(1);
              }}
              className="rounded-md border border-slate-300 bg-white py-2 pl-3 pr-8 text-sm text-slate-900"
            >
              <option value="">Semua Site</option>
              {(officesQuery.data?.items ?? []).map((office) => (
                <option key={office.id} value={office.id}>{office.name}</option>
              ))}
            </select>
            <select
              aria-label="Filter jenis jasa"
              value={serviceLine}
              onChange={(event) => {
                setServiceLine(event.target.value);
                setPage(1);
              }}
              className="rounded-md border border-slate-300 bg-white py-2 pl-3 pr-8 text-sm text-slate-900"
            >
              <option value="">Semua Jenis Jasa</option>
              {Object.entries(SERVICE_LINE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
            <input
              type="search"
              aria-label="Filter shift"
              placeholder="Cari nama atau kode shift"
              value={shiftFilter}
              maxLength={120}
              onChange={(event) => { setShiftFilter(event.target.value); setPage(1); }}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            />
            <select
              aria-label="Filter status kehadiran"
              value={statusFilter}
              onChange={(event) => {
                setStatusFilter(event.target.value);
                setPage(1);
              }}
              className="rounded-md border border-slate-300 bg-white py-2 pl-3 pr-8 text-sm text-slate-900"
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
              <option value="confirmed">Hadir tercatat</option>
            </select>
            <input type="date" aria-label="Tanggal absensi" value={selectedDate}
              onChange={(event) => { setSelectedDate(event.target.value); setPage(1); }}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900" />
            <select aria-label="Filter pengecualian lokasi" value={exceptionFilter}
              onChange={(event) => { setExceptionFilter(event.target.value); setPage(1); }}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900">
              <option value="">Semua lokasi GPS</option>
              <option value="outside_geofence">Di luar radius</option>
              <option value="poor_gps_accuracy">Akurasi GPS rendah</option>
              <option value="invalid_gps_evidence">Bukti GPS tidak valid</option>
            </select>
            <select
              aria-label="Filter pengecualian durasi"
              value={durationFilter}
              onChange={(event) => { setDurationFilter(event.target.value); setPage(1); }}
              className="rounded-md border border-slate-300 bg-white py-2 pl-3 pr-8 text-sm text-slate-900"
            >
              <option value="">Semua Durasi</option>
              <option value="early_departure">Pulang Lebih Awal</option>
              <option value="work_shortfall">Kurang Durasi</option>
            </select>
            <Button
              size="sm"
              variant={statusFilter === "pending_review" ? "default" : "outline"}
              onClick={() => {
                setStatusFilter(statusFilter === "pending_review" ? "" : "pending_review");
                setPage(1);
              }}
            >
              Perlu Review ({overview?.pending_review ?? 0})
            </Button>
          </div>
          <span role="status" className="inline-flex shrink-0 items-center rounded bg-slate-100 px-4 py-2 text-xs text-slate-800">
            {recordsQuery.isError ? "Gagal memperbarui data" : recordsQuery.isFetching ? "Memperbarui data…" :
              !updatedAt ? "Belum dimuat" : now - recordsQuery.dataUpdatedAt > 90_000 ? "Data terakhir mungkin usang" : "Data terbaru"}
            {updatedAt ? ` · ${updatedAt}` : ""}
          </span>
        </div>

        {recordsQuery.isLoading ? (
          <LoadingBlock label="Memuat data kehadiran…" />
        ) : recordsQuery.isError && !recordsQuery.data ? (
          <p className="p-6 text-sm text-red-600">Data kehadiran tidak dapat dimuat. Coba muat ulang halaman.</p>
        ) : rows.length === 0 ? (
          <EmptyState title="Belum ada data kehadiran" description="Tidak ada absensi yang cocok untuk hari ini." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1000px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th scope="col" className="px-4 py-3 font-semibold">Karyawan</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Site / Lokasi</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Shift</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Jam Masuk</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Jam Pulang</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Durasi Kerja</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Verifikasi</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Status</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Aksi</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ record, site, shift }) => {
                  const status = STATUS_STYLES[record.attendance_status] ?? {
                    label: record.attendance_status,
                    className: "bg-slate-100 text-slate-700",
                  };
                  const needsReview = record.attendance_status === "pending_review" || record.approval_status === "pending";
                  const excluded = ["rejected", "cancelled"].includes(record.attendance_status);
                  const hasCheckout = Boolean(record.actual_check_out && record.actual_check_in);
                  const completed = hasCheckout && !excluded;
                  const active = !excluded && Boolean(record.actual_check_in) && !record.actual_check_out;
                  return (
                    <tr key={record.id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <span className="flex size-9 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-slate-700">
                            {initials(record.employee_name)}
                          </span>
                          <div className="min-w-0">
                            <p className="truncate font-medium text-slate-900">{record.employee_name ?? "—"}</p>
                            <p className="truncate text-xs text-slate-500">{record.employee_number ?? "—"}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{site}</td>
                      <td className="px-4 py-3">
                        {shift === "—" ? (
                          <span className="text-slate-400">—</span>
                        ) : (
                          <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                            {shift}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono tabular-nums text-slate-800">
                        {record.actual_check_in ? formatJakartaTime(record.actual_check_in) : "—"}
                        {record.attendance_status === "late" && record.late_minutes > 0 ? (
                          <span className="ml-1 text-amber-700">(+{record.late_minutes}m)</span>
                        ) : null}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono tabular-nums text-slate-800">
                        {record.actual_check_out ? formatJakartaTime(record.actual_check_out) : "—"}
                        {record.scheduled_check_out && (
                          <p className="font-sans text-xs text-slate-500">Jadwal {formatJakartaTime(record.scheduled_check_out)}</p>
                        )}
                        {completed && record.early_departure_minutes > 0 && (
                          <p className="font-sans text-xs font-medium text-amber-800">
                            Pulang lebih awal {duration(record.early_departure_minutes)}
                          </p>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-800">
                        {completed ? duration(record.actual_work_minutes) : !excluded && record.actual_check_in && !hasCheckout ? "Berlangsung" : "—"}
                        {completed && record.target_work_minutes != null && (
                          <span className="text-slate-500"> / {duration(record.target_work_minutes)}</span>
                        )}
                        {completed && (record.work_shortfall_minutes ?? 0) > 0 && (
                          <p className="text-xs font-medium text-amber-800">Kurang {duration(record.work_shortfall_minutes)}</p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-slate-400">—</td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${status.className}`}>
                          {needsReview || excluded ? status.label : completed ? "Sudah pulang" : active ? "Sedang bekerja" : status.label}
                        </span>
                        {(completed || active) && ["present", "late"].includes(record.attendance_status) && (
                          <p className="mt-1 text-xs text-slate-600">Masuk {status.label.toLowerCase()}</p>
                        )}
                        {needsReview ? (
                          <p className="mt-1 max-w-[220px] text-xs text-sky-800">
                            {record.exception_codes?.length
                              ? record.exception_codes
                                  .map((code) => REASON_LABELS[code] ?? code)
                                  .join(" · ")
                              : "Bukti perlu diperiksa tim HR"}
                          </p>
                        ) : null}
                      </td>
                      <td className="px-4 py-3">
                        <Button size="sm" variant={needsReview ? "outline" : "ghost"} onClick={() => {
                          setReviewComments(""); setDetail(record);
                        }}>{needsReview ? "Tinjau" : "Detail"}</Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <Pagination result={recordsQuery.data} page={page} onPageChange={setPage} />
      </section>
      <Dialog open={detail !== null} onOpenChange={(open) => { if (!open) setDetail(null); }}>
        {detail && (
          <DialogContent className="max-h-[85vh] overflow-y-auto">
            <DialogHeader>
              <DialogTitle>Detail absensi</DialogTitle>
              <DialogDescription>{detail.employee_name ?? "Karyawan"} · {detail.attendance_date ?? "—"}</DialogDescription>
            </DialogHeader>
            <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm">
              {[
                ["Jadwal masuk", detail.scheduled_check_in],
                ["Jadwal pulang", detail.scheduled_check_out],
                ["Masuk aktual", detail.actual_check_in],
                ["Pulang aktual", detail.actual_check_out],
              ].map(([label, time]) => (
                <div key={label} className="contents"><dt>{label}</dt><dd>{time ? detailTime.format(new Date(time)) : "—"}</dd></div>
              ))}
              {[
                ["Toleransi jam pulang", detail.applied_grace_minutes],
                ["Istirahat yang diperhitungkan", detail.applied_break_minutes],
                ["Target kerja", detail.target_work_minutes],
                ["Durasi kerja bersih", detail.actual_check_out && !["rejected", "cancelled"].includes(detail.attendance_status) ? detail.actual_work_minutes : null],
                ["Pulang lebih awal", detail.actual_check_out && detail.attendance_status !== "rejected" ? detail.early_departure_minutes : null],
                ["Kurang durasi", detail.work_shortfall_minutes],
              ].map(([label, minutes]) => (
                <div key={label} className="contents"><dt>{label}</dt><dd>{duration(minutes as number | null | undefined)}</dd></div>
              ))}
            </dl>
            {detail.location_review && <section className="space-y-1 rounded border p-3 text-sm">
              <h3 className="font-semibold">Percobaan lokasi terakhir</h3>
              <p>{detail.location_review.event_type === "check_out" ? "Absen pulang" : "Absen masuk"}
                {" · "}{detailTime.format(new Date(detail.location_review.attempted_at))}</p>
              <p>{detail.office_name ?? officeNames.get(detail.office_id)}{detail.shift_name && ` · ${detail.shift_name}`}</p>
              <p>Jarak {detail.location_review.distance_meters != null ? `${Math.round(detail.location_review.distance_meters)} m` : "—"}
                {" · "}Radius {detail.location_review.allowed_radius_meters ?? "—"} m
                {" · "}Akurasi GPS {detail.location_review.gps_accuracy_meters ?? "—"} m</p>
              {detail.location_review.employee_reason && <p>Alasan staf · {detail.location_review.employee_reason}</p>}
              {detail.location_review.decision === "rejected" && <p>Percobaan lokasi ditolak.</p>}
            </section>}
            {detail.latest_review_decision && <p className="text-sm">
              Keputusan terakhir · {detail.latest_review_decision === "approved" ? "Disetujui" : "Ditolak"}
              {detail.latest_review_comments && ` · ${detail.latest_review_comments}`}
            </p>}
            {(detail.approval_status === "pending" || detail.attendance_status === "pending_review") && <section className="space-y-2">
              <label className="grid gap-1 text-sm">Catatan review (wajib jika menolak)
                <textarea value={reviewComments} maxLength={1000} onChange={(event) => setReviewComments(event.target.value)}
                  className="rounded border p-2" rows={3} />
              </label>
              <div className="flex gap-2">
                <Button disabled={reviewMutation.isPending} onClick={() => reviewMutation.mutate({
                  id: detail.id, decision: "approve", comments: reviewComments.trim() || undefined,
                })}>Setujui</Button>
                <Button variant="outline" disabled={reviewMutation.isPending || !reviewComments.trim()} onClick={() => reviewMutation.mutate({
                  id: detail.id, decision: "reject", comments: reviewComments.trim(),
                })}>Tolak</Button>
              </div>
            </section>}
            {(locationAudit.data?.attempts.length || locationAudit.data?.decisions.length) ? <details className="rounded border p-2 text-sm">
              <summary className="cursor-pointer font-medium">Riwayat pengecualian dan review</summary>
              <ul className="mt-2 space-y-2">
                {locationAudit.data.attempts.map((item, index) => <li key={`${item.attempted_at}-${index}`}>
                  {detailTime.format(new Date(item.attempted_at))} · {item.event_type === "check_out" ? "Pulang" : "Masuk"}
                  {item.policy_action && ` · Kebijakan ${item.policy_action === "reject" ? "Tolak langsung" : "Ajukan review"}`}
                  {item.decision && ` · ${item.decision === "approved" ? "Disetujui" : "Ditolak"}`}
                  {item.employee_reason && ` · ${item.employee_reason}`}
                </li>)}
                {locationAudit.data.decisions.map((item) => <li key={item.id}>
                  {detailTime.format(new Date(item.created_at))} · {item.decision === "approved" ? "Disetujui" : "Ditolak"}
                  {item.approver_name && ` · ${item.approver_name}`}
                  {item.comments && ` · ${item.comments}`}
                </li>)}
              </ul>
            </details> : null}
            {locationAudit.isError && <p className="text-sm text-muted-foreground">Riwayat pengecualian gagal dimuat.</p>}
            <section className="space-y-2">
              <h3 className="text-sm font-semibold">Percobaan ditolak</h3>
              {attempts.isPending ? <p className="text-sm">Memuat riwayat…</p> :
                attempts.isError ? <p className="text-sm">Riwayat gagal dimuat.</p> :
                attempts.data?.length ? (
                  <ul className="max-h-40 space-y-2 overflow-y-auto text-sm">
                    {attempts.data.map((record) => (
                      <li key={record.id}>{detailTime.format(new Date(record.occurred_at))}
                        {record.exception_codes?.length ? ` · ${record.exception_codes.map((code) => REASON_LABELS[code] ?? code).join(", ")}` : ""}
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-sm text-slate-500">Tidak ada percobaan ditolak lainnya.</p>}
            </section>
          </DialogContent>
        )}
      </Dialog>
    </div>
  );
}
