"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ClipboardCheck, Clock, Search, UserCheck, Users } from "lucide-react";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { AttendanceRecord, DashboardSummaryData, Office, Paginated } from "@/lib/api/types";
import {
  dateLabel, DEFAULT_TIMEZONE, formatTimeWithZone, localDateIn,
  resolveTimeZone, timestampIn, zoneLabel,
} from "@/lib/timezone";

import { AttendanceDetailDialog } from "./attendance-detail-dialog";
import { AttendanceTable } from "./attendance-table";
import { KpiBlock } from "./kpi-block";
import { kpiCard, number, SERVICE_LINE_LABELS, STATUS_OPTIONS, type AttendanceRow, type KpiCard } from "./model";

const percent = new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 1 });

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
    ? date : localDateIn(DEFAULT_TIMEZONE);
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

  const rows: AttendanceRow[] = (recordsQuery.data?.items ?? []).map((record) => ({
    record,
    site: record.office_name ?? officeNames.get(record.office_id) ?? "—",
    shift: record.shift_name ?? "—",
  }));

  const summary = summaryQuery.data;
  const kpis = summary?.kpis;
  const running = summary?.running_shift;
  const finalDay = summary?.final_day;
  const isHistorical = Boolean(summary?.is_historical);
  const zone = resolveTimeZone(summary?.snapshot_timezone ?? DEFAULT_TIMEZONE);
  const zoneText = zoneLabel(zone);
  const freshnessFormatter = timestampIn(zone);
  const snapshotLabel = dateLabel(summary?.snapshot_date ?? today, { day: "numeric", month: "short", year: "numeric" });
  const updatedAt = recordsQuery.dataUpdatedAt ? formatTimeWithZone(recordsQuery.dataUpdatedAt, DEFAULT_TIMEZONE) : null;
  const headerDate = dateLabel(today, { weekday: "long", day: "2-digit", month: "short", year: "numeric" });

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
          <div className="hidden sm:block">
            <KpiBlock title="Angka pendukung shift berjalan" cards={supportingKpis} />
          </div>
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
          <AttendanceTable rows={rows} onDetail={setDetail} />
        )}

        <Pagination result={recordsQuery.data} page={page} onPageChange={setPage} />
      </section>
      <AttendanceDetailDialog detail={detail} onClose={() => setDetail(null)} officeNames={officeNames} />
    </div>
  );
}
