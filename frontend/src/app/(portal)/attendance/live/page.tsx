"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ClipboardCheck, Clock, Search, UserCheck, Users } from "lucide-react";
import Link from "next/link";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { AttendanceRecord, DashboardSummaryData, Office, Paginated } from "@/lib/api/types";

const JAKARTA = "Asia/Jakarta";
const detailTime = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short", timeZone: JAKARTA });
const number = new Intl.NumberFormat("id-ID");
const percent = new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 1 });
const zoneLabel = (zone: string) => ({
  "Asia/Jakarta": "WIB", "Asia/Makassar": "WITA", "Asia/Jayapura": "WIT",
}[zone] ?? zone);
const timestampIn = (zone: string) => new Intl.DateTimeFormat("id-ID", {
  dateStyle: "medium", timeStyle: "short", timeZone: zone,
});
const dateLabel = (day: string) => new Intl.DateTimeFormat("id-ID", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
}).format(new Date(`${day}T12:00:00Z`));

function duration(minutes?: number | null) {
  if (minutes == null) return "—";
  if (minutes < 60) return `${minutes} menit`;
  const remainder = minutes % 60;
  return `${Math.floor(minutes / 60)} jam${remainder ? ` ${remainder} menit` : ""}`;
}

const STATUS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "Semua Status" },
  { value: "present", label: "Hadir" },
  { value: "late", label: "Terlambat" },
  { value: "absent", label: "Tidak hadir" },
  { value: "pending_review", label: "Perlu tinjauan" },
  { value: "rejected", label: "Ditolak" },
  { value: "confirmed", label: "Hadir tercatat" },
];

const STATUS_STYLES: Record<string, { label: string; className: string }> = {
  present: { label: "Hadir", className: "bg-emerald-100 text-emerald-800" },
  late: { label: "Terlambat", className: "bg-amber-100 text-amber-800" },
  absent: { label: "Tidak hadir", className: "bg-red-100 text-red-700" },
  pending_review: { label: "Perlu tinjauan", className: "bg-sky-100 text-sky-800" },
  rejected: { label: "Ditolak", className: "bg-slate-200 text-slate-700" },
  corrected: { label: "Dikoreksi", className: "bg-violet-100 text-violet-800" },
  cancelled: { label: "Dibatalkan", className: "bg-slate-100 text-slate-600" },
};

const VERIFICATION_STYLES: Record<string, { label: string; className: string }> = {
  terverifikasi: { label: "Terverifikasi", className: "bg-emerald-100 text-emerald-800" },
  perlu_tinjauan: { label: "Perlu tinjauan", className: "bg-sky-100 text-sky-800" },
  ditolak: { label: "Ditolak", className: "bg-red-100 text-red-700" },
  bukti_tidak_lengkap: { label: "Bukti tidak lengkap", className: "bg-amber-100 text-amber-800" },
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

type KpiCard = { label: string; value: number | string | undefined; detail: string; icon: typeof Clock; iconClass: string };

function kpiCard(label: string, value: number | string | undefined, detail: string, icon: typeof Clock, iconClass: string): KpiCard {
  return { label, value, detail, icon, iconClass };
}

function KpiBlock({ cards, title, description }: { cards: KpiCard[]; title: string; description?: string }) {
  return (
    <section aria-label={title} className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
        {description && <p className="text-xs text-slate-500">{description}</p>}
      </div>
      <div className="grid grid-cols-1 items-stretch gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <article key={card.label} className="flex h-full items-start gap-3 rounded-md border border-slate-200 bg-white p-5 shadow-sm">
              <div className={`flex size-10 shrink-0 items-center justify-center rounded-full ${card.iconClass}`}>
                <Icon className="size-5" aria-hidden="true" />
              </div>
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="text-sm text-slate-500">{card.label}</span>
                <span className="text-3xl font-bold tabular-nums text-slate-900">
                  {card.value == null ? "—" : typeof card.value === "number" ? number.format(card.value) : card.value}
                </span>
                <span className="text-xs text-slate-600">{card.detail}</span>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}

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

function verificationStyle(value?: string | null): { label: string; className: string } {
  if (!value) return { label: "—", className: "text-slate-400" };
  return VERIFICATION_STYLES[value] ?? { label: value, className: "bg-slate-100 text-slate-700" };
}

export default function AttendanceLivePage() {
  return <Suspense fallback={<p className="text-sm text-muted-foreground">Memuat kehadiran…</p>}><AttendanceFilters /></Suspense>;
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
    return STATUS_OPTIONS.some((option) => option.value === value) ? value : "";
  });
  const [durationFilter, setDurationFilter] = useState("");
  const [exceptionFilter, setExceptionFilter] = useState("");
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

  // Satu-satunya sumber KPI: Ringkasan (/admin/dashboard/summary).
  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary", "attendance-live", organizationId, today, officeFilter, serviceLine],
    queryFn: () =>
      api.get<DashboardSummaryData>(endpoints.dashboard.summary, {
        params: {
          office_id: officeFilter || undefined,
          organization_id: organizationId || undefined,
          service_line: serviceLine || undefined,
          target_date: today,
          days: 7,
          sections: "live",
        },
      }),
    refetchInterval: 30_000,
    placeholderData: keepPreviousData,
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
    placeholderData: keepPreviousData,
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

  const summary = summaryQuery.data;
  const kpis = summary?.kpis;
  const running = summary?.running_shift;
  const finalDay = summary?.final_day;
  const isHistorical = Boolean(summary?.is_historical);
  const zone = summary?.snapshot_timezone ?? JAKARTA;
  const zoneText = zoneLabel(zone);
  const freshnessFormatter = timestampIn(zone);
  const snapshotLabel = dateLabel(summary?.snapshot_date ?? today);
  const updatedAt = recordsQuery.dataUpdatedAt ? formatJakartaTime(recordsQuery.dataUpdatedAt) : null;
  const headerDate = new Intl.DateTimeFormat("id-ID", {
    timeZone: JAKARTA,
    weekday: "long",
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date(`${today}T12:00:00+07:00`));

  const primaryKpis: KpiCard[] = [
    kpiCard(
      "Pemenuhan shift berjalan",
      kpis?.pemenuhan_shift_berjalan == null ? undefined : percent.format(kpis.pemenuhan_shift_berjalan / 100),
      running?.basis === "staffing_target"
        ? "Dibanding kebutuhan personel yang dikonfigurasi"
        : "Perkiraan dari shift berjalan yang terjadwal",
      CheckCircle2, "bg-emerald-600 text-white",
    ),
    kpiCard(
      "Kekurangan personel",
      kpis?.kekurangan_personel,
      [
        running?.pending_review ? `${running.pending_review} menunggu tinjauan, belum terisi (bukan alpa)` : "",
        running?.on_leave ? `${running.on_leave} berizin tidak mengurangi kebutuhan` : "",
      ].filter(Boolean).join(" · ") || "Kebutuhan shift berjalan yang belum terisi",
      AlertTriangle, "bg-amber-500 text-white",
    ),
    kpiCard("Hadir tercatat", kpis?.hadir_tercatat, "Tepat waktu dan terlambat", UserCheck, "bg-emerald-600 text-white"),
    kpiCard(
      "Belum check-in",
      kpis?.belum_check_in,
      kpis?.belum_check_in_melewati_toleransi != null
        ? `${kpis.belum_check_in_melewati_toleransi} melewati toleransi · bukan alpa`
        : "Seluruh petugas shift berjalan tanpa catatan masuk; bukan alpa",
      Clock, "bg-violet-600 text-white",
    ),
  ];
  const supportingKpis: KpiCard[] = [
    kpiCard("Terlambat", kpis?.terlambat, "Termasuk dalam hadir tercatat", Clock, "bg-amber-500 text-white"),
    kpiCard("Izin/sakit/cuti", kpis?.izin_sakit_cuti, "Shift terjadwal dengan izin disetujui", Users, "bg-slate-600 text-white"),
  ];
  const finalKpis: KpiCard[] = finalDay ? [
    kpiCard("Pemenuhan akhir hari", finalDay.coverage_pct == null ? undefined : percent.format(finalDay.coverage_pct / 100),
      `${number.format(finalDay.filled)} dari ${number.format(finalDay.scheduled)} shift terjadwal terisi`, CheckCircle2, "bg-emerald-600 text-white"),
    kpiCard("Shift terjadwal", finalDay.scheduled, "Jumlah shift terjadwal pada tanggal ini", ClipboardCheck, "bg-slate-600 text-white"),
    kpiCard("Hadir tercatat", finalDay.filled, "Tepat waktu dan terlambat", UserCheck, "bg-emerald-600 text-white"),
    kpiCard("Kekurangan", finalDay.shortfall, "Kebutuhan yang belum terisi pada akhir hari", AlertTriangle, "bg-amber-500 text-white"),
    kpiCard("Perlu tinjauan", finalDay.pending_review, "Catatan absensi menunggu keputusan final", ClipboardCheck, "bg-sky-600 text-white"),
    kpiCard("Izin/sakit/cuti", finalDay.on_leave, "Shift terjadwal dengan izin disetujui", Users, "bg-slate-600 text-white"),
    kpiCard("Tidak hadir", finalDay.absent, "Status akhir hari", AlertTriangle, "bg-red-600 text-white"),
  ] : [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Shift berjalan & Catatan absensi"
        description={`Pantau kehadiran dan catatan absensi menurut tanggal bertugas setempat · ${headerDate}`}
      />

      {summary && <p role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
        <span>
          Sumber KPI Ringkasan · Diperbarui {freshnessFormatter.format(new Date(summary.generated_at))}
          {" · "}{zoneText} ({zone})
        </span>
        {summary.sites_with_different_local_date > 0 && (
          <span>{number.format(summary.sites_with_different_local_date)} lokasi memiliki tanggal bertugas berbeda menurut waktu setempat</span>
        )}
      </p>}

      {!isHistorical && (
        <>
          <KpiBlock
            title={`Shift berjalan · ${snapshotLabel}`}
            description={`Satu-satunya sumber KPI: Ringkasan (${zoneText})`}
            cards={primaryKpis}
          />
          <KpiBlock title="Angka pendukung shift berjalan" cards={supportingKpis} />
        </>
      )}
      {isHistorical && finalDay && (
        <KpiBlock
          title={`Status akhir hari · ${snapshotLabel}`}
          description={`Angka final pada tanggal bertugas setempat (${zoneText})`}
          cards={finalKpis}
        />
      )}
      {isHistorical && !finalDay && !summaryQuery.isPending && (
        <p className="rounded-md border border-slate-200 bg-white p-4 text-sm text-slate-600">
          Status akhir hari belum tersedia untuk tanggal ini.
        </p>
      )}

      <section aria-label="Catatan absensi" className="overflow-hidden rounded-md border border-slate-200 bg-white shadow-sm">
        <div className="space-y-3 border-b border-slate-200 p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-lg font-semibold text-slate-900">Daftar catatan absensi</h2>
            <span className="text-xs text-slate-500">Tampilan pemantauan hanya-baca; keputusan persetujuan dicatat di alur terpisah.</span>
          </div>
          <div role="group" aria-label="Cakupan bersama KPI dan tabel" className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-slate-600">Cakupan bersama (KPI &amp; tabel):</span>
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
            <input type="date" aria-label="Tanggal bertugas" value={selectedDate}
              onChange={(event) => { setSelectedDate(event.target.value); setPage(1); }}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900" />
          </div>
          <p className="text-xs text-slate-600">
            Filter cakupan di atas memengaruhi blok KPI dan tabel. Filter di bawah hanya mempersempit tabel Catatan absensi, bukan angka KPI.
          </p>
          <div role="group" aria-label="Filter khusus tabel Catatan absensi" className="flex flex-wrap items-center gap-2">
            <div className="relative w-full md:max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
              <input
                type="search"
                value={search}
                maxLength={120}
                onChange={(event) => { setSearch(event.target.value); setPage(1); }}
                placeholder="Cari nama karyawan, nomor, atau site..."
                aria-label="Cari catatan absensi karyawan"
                className="w-full rounded-md border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600"
              />
            </div>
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
            </select>
            <select aria-label="Filter pengecualian lokasi" value={exceptionFilter}
              onChange={(event) => { setExceptionFilter(event.target.value); setPage(1); }}
              className="rounded-md border border-slate-300 bg-white py-2 pl-3 pr-8 text-sm text-slate-900">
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
              Perlu tinjauan
            </Button>
          </div>
          <span role="status" className="inline-flex shrink-0 items-center rounded bg-slate-100 px-4 py-2 text-xs text-slate-800">
            {recordsQuery.isError ? "Gagal memperbarui data" : recordsQuery.isFetching ? "Memperbarui data…" :
              !updatedAt ? "Belum dimuat" : now - recordsQuery.dataUpdatedAt > 90_000 ? "Data terakhir mungkin usang" : "Data terbaru"}
            {updatedAt ? ` · ${updatedAt}` : ""}
          </span>
        </div>

        {recordsQuery.isLoading ? (
          <LoadingBlock label="Memuat catatan absensi…" />
        ) : recordsQuery.isError && !recordsQuery.data ? (
          <p className="p-6 text-sm text-red-600">Catatan absensi tidak dapat dimuat. Coba muat ulang halaman.</p>
        ) : rows.length === 0 ? (
          <EmptyState title="Belum ada catatan absensi" description="Tidak ada catatan absensi yang cocok untuk tanggal bertugas ini." />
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
                  <th scope="col" className="px-4 py-3 font-semibold">Rincian</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ record, site, shift }) => {
                  const status = STATUS_STYLES[record.attendance_status] ?? {
                    label: record.attendance_status,
                    className: "bg-slate-100 text-slate-700",
                  };
                  const verification = verificationStyle(record.verification_status);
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
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${verification.className}`}>
                          {verification.label}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${status.className}`}>
                          {status.label}
                        </span>
                        {completed && (
                          <p className="mt-1 text-xs text-slate-600">Sudah pulang</p>
                        )}
                        {active && (
                          <p className="mt-1 text-xs text-slate-600">Sedang bekerja</p>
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
                        <Button size="sm" variant="outline" onClick={() => setDetail(record)}>Detail</Button>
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
              <DialogTitle>Detail catatan absensi</DialogTitle>
              <DialogDescription>{detail.employee_name ?? "Karyawan"} · {detail.attendance_date ?? "—"}</DialogDescription>
            </DialogHeader>
            <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm">
              <div className="contents"><dt>Status</dt><dd>{STATUS_STYLES[detail.attendance_status]?.label ?? detail.attendance_status}</dd></div>
              <div className="contents"><dt>Verifikasi</dt><dd>{verificationStyle(detail.verification_status).label}</dd></div>
              {[
                ["Jadwal masuk", detail.scheduled_check_in],
                ["Jadwal pulang", detail.scheduled_check_out],
                ["Masuk aktual", detail.actual_check_in],
                ["Pulang aktual", detail.actual_check_out],
              ].map(([label, time]) => (
                <div key={label} className="contents"><dt>{label}</dt><dd>{time ? detailTime.format(new Date(time)) : "—"}</dd></div>
              ))}
            </dl>
            <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm">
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
            {(detail.approval_status === "pending" || detail.attendance_status === "pending_review") && <section className="rounded border border-slate-200 bg-slate-50 p-3 text-sm">
              <p>Catatan ini hanya dipantau di sini; persetujuan dan koreksi dicatat pada alur terpisah yang berwenang.</p>
              <Link className="mt-2 inline-flex font-medium text-blue-700 hover:underline" href="/leave">Buka alur persetujuan</Link>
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
