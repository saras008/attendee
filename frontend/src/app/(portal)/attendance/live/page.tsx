"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ClipboardCheck, Clock, Search, UserCheck, Users } from "lucide-react";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import Link from "next/link";
import { useSession } from "@/hooks/use-session";
import { ListControls } from "@/components/shared/list-controls";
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
import { AttendanceMatrix, monthDays, type MatrixRow } from "./attendance-matrix";
import { AttendanceTable } from "./attendance-table";
import { ExceptionPatterns } from "./exception-patterns";
import { ReviewQueue } from "./review-queue";
import { SyncQueue } from "./sync-queue";
import { ViewSettings, sorts, type ViewOptions } from "./view-options";
import { PhotoReviews } from "./photo-reviews";
import { KpiBlock } from "./kpi-block";
import { accessDenied, kpiCard, number, SERVICE_LINE_LABELS, STATUS_OPTIONS, type AttendanceRow, type KpiCard } from "./model";

const percent = new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 1 });

export default function AttendanceLivePage() {
  return <Suspense fallback={<p className="text-sm text-muted-foreground">Memuat kehadiran…</p>}><AttendanceFilters /></Suspense>;
}

function AttendanceFilters() {
  const params = useSearchParams();
  const { session, isLoading, can } = useSession();
  if (isLoading) return <LoadingBlock label="Memuat hak akses…" />;
  if (!session || !can("employees.read")) return <p role="alert">Akses ke catatan absensi tidak tersedia.</p>;
  const { user_id, organization_id, roles, organization_ids, office_ids, reports_modes } = session.permissions;
  const scope = JSON.stringify([user_id, organization_id, roles, organization_ids, office_ids]);
  return <AttendanceLive key={scope + params.toString()} params={params} scope={scope}
    canExport={Boolean(can("reports.export") && reports_modes?.includes("rekap"))} />;
}

function AttendanceLive({ params, scope, canExport }: { params: URLSearchParams; scope: string; canExport: boolean }) {
  const { session } = useSession();
  const date = params.get("date") ?? "";
  const initialDate = /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    !Number.isNaN(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date
    ? date : localDateIn(DEFAULT_TIMEZONE);
  const [selectedDate, setSelectedDate] = useState(initialDate);
  const today = selectedDate || initialDate;
  const [rejectedActivity, setRejectedActivity] = useState(params.get("rejected_activity") === "true");
  const from = params.get("date_from") ?? "";
  const dateFrom = rejectedActivity && /^\d{4}-\d{2}-\d{2}$/.test(from) && from <= today ? from : today;
  const organizationId = params.get("organization_id") ?? "";
  const allOrganizations = params.get("all_organizations") === "true";
  const [size, setSize] = useState(10);
  const [sort, setSort] = useState("attendance_date:desc");
  const [hidden, setHidden] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState(() => {
    const value = params.get("status") ?? "";
    return STATUS_OPTIONS.some((option) => option.value === value) ? value : "";
  });
  const [durationFilter, setDurationFilter] = useState("");
  const [exceptionFilter, setExceptionFilter] = useState("");
  const [review, setReview] = useState<{ recordId: string | null } | null>(null);
  const sourceId = params.get("record_id") ?? "";
  const [detailId, setDetailId] = useState<string | null>(
    /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(sourceId) ? sourceId : null,
  );
  const [shiftFilter, setShiftFilter] = useState("");
  const [officeFilter, setOfficeFilter] = useState(params.get("office_id") ?? "");
  const [serviceLine, setServiceLine] = useState(() => {
    const value = params.get("service_line") ?? "";
    return Object.hasOwn(SERVICE_LINE_LABELS, value) ? value : "";
  });
  const [search, setSearch] = useState("");
  function applyView(view: ViewOptions) {
    setHidden(view.hidden);
    setStatusFilter(view.status);
    setExceptionFilter(view.exception);
    setDurationFilter(view.duration);
    setServiceLine(view.service);
    setSort(view.sort);
    setSize(view.size);
    setPage(1);
  }
  function reset() {
    applyView({ hidden: [], status: "", exception: "", duration: "", service: "", sort: "attendance_date:desc", size: 10 });
    setSearch("");
    setShiftFilter("");
    setOfficeFilter("");
    setRejectedActivity(false);
  }
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 15_000);
    return () => window.clearInterval(timer);
  }, []);

  // Satu-satunya sumber KPI: Ringkasan (/admin/dashboard/summary).
  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary", "attendance-live", scope, organizationId, today, officeFilter, serviceLine],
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
    retry: false,
  });

  const [matrix, setMatrix] = useState(false);
  const days = monthDays(today);
  const filters = {
    page,
    attendance_status: statusFilter || undefined,
    duration_exception: durationFilter || undefined,
    exception_code: exceptionFilter || undefined,
    search: search.trim() || undefined,
    shift_search: shiftFilter.trim() || undefined,
    office_id: officeFilter || undefined,
    organization_id: organizationId || undefined,
    all_organizations: allOrganizations || undefined,
    service_line: serviceLine || undefined,
  };
  const [sortBy, sortOrder] = sort.split(":");
  const recordParams = {
    ...filters, page_size: size, sort_by: sortBy, sort_order: sortOrder, date_from: dateFrom, date_to: today,
    rejected_activity: rejectedActivity || undefined, primary_only: !rejectedActivity,
  };
  const matrixParams = {
    ...filters, page_size: 10, date_from: days[0], date_to: days[days.length - 1], primary_only: true,
  };
  const recordsQuery = useQuery({
    queryKey: ["attendance-records", scope, recordParams],
    retry: false,
    enabled: !matrix,
    queryFn: () => api.get<Paginated<AttendanceRecord>>(endpoints.attendance.records, { params: recordParams }),
    refetchInterval: 30_000,
  });
  const matrixQuery = useQuery({
    queryKey: ["attendance-matrix", scope, matrixParams],
    retry: false,
    enabled: matrix,
    queryFn: () => api.get<Paginated<MatrixRow>>(endpoints.attendance.matrix, { params: matrixParams }),
    refetchInterval: 30_000,
  });
  const activeQuery = matrix ? matrixQuery : recordsQuery;

  const officesQuery = useQuery({
    queryKey: ["attendance-offices", scope, organizationId],
    retry: false,
    queryFn: async () => {
      const load = (page: number) => api.get<Paginated<Office>>(endpoints.offices.list, {
        params: { page, page_size: 100, organization_id: organizationId || undefined },
      });
      const first = await load(1);
      const items = [...first.items];
      for (let page = 2; page <= first.pages; page++) items.push(...(await load(page)).items);
      return { items };
    },
  });

  const offices = accessDenied(officesQuery.error) ? undefined : officesQuery.data?.items;
  const officeNames = useMemo(
    () => new Map((offices ?? []).map((office) => [office.id, office.name])),
    [offices],
  );

  const rows: AttendanceRow[] = (recordsQuery.data?.items ?? []).map((record) => ({
    record,
    site: record.office_name ?? officeNames.get(record.office_id) ?? "—",
    shift: record.shift_name ?? "—",
  }));

  const denied = accessDenied(activeQuery.error);
  const linked = !!detailId && detailId === sourceId;
  const source = useQuery({
    queryKey: ["attendance-records", scope, "source", sourceId],
    enabled: linked && !denied,
    retry: false,
    queryFn: () => api.get<AttendanceRecord>(endpoints.attendance.records + "/" + sourceId),
  });
  const detail = !detailId || denied ? null : linked
    ? (!source.isError && source.data?.id === sourceId ? source.data : null)
    : (matrix ? matrixQuery.data?.items.flatMap(row => row.records)
        : recordsQuery.data?.items)?.find(record => record.id === detailId) ?? null;
  if (detailId && !detail && !linked) setDetailId(null);
  function showDetail(record: AttendanceRecord) { setDetailId(record.id); }

  const reportParams = new URLSearchParams({
    mode: "rekap", date_from: matrix ? days[0] : dateFrom, date_to: matrix ? days[days.length - 1] : today,
  });
  if (officeFilter) reportParams.set("office_id", officeFilter);
  if (organizationId) reportParams.set("organization_id", organizationId);
  if (["present", "late", "pending_review", "rejected"].includes(statusFilter)) reportParams.set("attendance_status", statusFilter);
  const summary = accessDenied(summaryQuery.error) ? undefined : summaryQuery.data;
  const kpis = summary?.kpis;
  const running = summary?.running_shift;
  const finalDay = summary?.final_day;
  const isHistorical = Boolean(summary?.is_historical);
  const zone = resolveTimeZone(summary?.snapshot_timezone ?? DEFAULT_TIMEZONE);
  const zoneText = zoneLabel(zone);
  const freshnessFormatter = timestampIn(zone);
  const snapshotLabel = dateLabel(summary?.snapshot_date ?? today, { day: "numeric", month: "short", year: "numeric" });
  const updatedAt = activeQuery.dataUpdatedAt ? formatTimeWithZone(activeQuery.dataUpdatedAt, DEFAULT_TIMEZONE) : null;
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

  const permissions = session?.permissions;
  const localOrganization = !allOrganizations && (!organizationId || organizationId === permissions?.organization_id);
  const canReview = localOrganization && permissions?.roles.some(role =>
    ["super_admin", "hr_admin", "office_admin", "supervisor", "squad_leader", "korlap"].includes(role));
  const canCorrect = !!permissions?.roles.some(role => ["super_admin", "hr_admin", "supervisor"].includes(role));
  if (canReview && review) {
    return <ReviewQueue scope={scope} initialRecord={review.recordId} employeeId={permissions?.employee_id}
      canCorrect={canCorrect} close={() => setReview(null)} />;
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Shift berjalan & Catatan absensi"
        description={`Pantau kehadiran dan catatan absensi menurut tanggal bertugas setempat · ${headerDate}`}
      />

      {canReview && <Button variant="outline" onClick={() => setReview({ recordId: null })}>Antrean tinjauan kehadiran</Button>}
      {linked && !denied && !detail && (source.isPending
        ? <p role="status">Memuat catatan sumber…</p>
        : <p role="alert">Catatan sumber tidak tersedia atau di luar cakupan Anda.</p>)}
      <PhotoReviews scope={scope} />
      {summaryQuery.isError && <p role="alert">Ringkasan tidak dapat diperbarui.</p>}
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
          <div role="group" aria-label="Tampilan kehadiran" className="flex flex-wrap gap-2">
            <Button size="sm" variant={matrix ? "outline" : "default"} aria-pressed={!matrix}
              onClick={() => { setMatrix(false); setPage(1); }}>Tabel harian</Button>
            <Button size="sm" variant={matrix ? "default" : "outline"} aria-pressed={matrix}
              disabled={rejectedActivity} onClick={() => { setMatrix(true); setPage(1); }}>Matriks Kehadiran</Button>
          </div>
          {canExport && !denied && !rejectedActivity && <Link className="inline-block text-sm font-medium text-blue-700 underline"
            href={`/reports?${reportParams}`}>Buka Rekap untuk memilih cakupan ekspor</Link>}
          {matrix && <p className="text-sm text-slate-600">
            Pilih kode untuk melihat rincian tiap penugasan. Angka ringkasan tetap mengikuti tanggal bertugas.
          </p>}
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
              {(offices ?? []).map((office) => (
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
              onChange={(event) => { setSelectedDate(event.target.value); setRejectedActivity(false); setPage(1); }}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900" />
          </div>
          {officesQuery.isError && <p role="alert">Filter lokasi tidak dapat dimuat.</p>}
          <p className="text-xs text-slate-600">
            Filter cakupan di atas memengaruhi blok KPI dan tabel. Filter di bawah hanya mempersempit tabel Catatan absensi, bukan angka KPI.
          </p>
          {rejectedActivity && <p>Catatan dengan aktivitas ditolak · {dateFrom} – {today}{" "}
            <Button variant="outline" onClick={() => { setRejectedActivity(false); setPage(1); }}>Hapus filter aktivitas</Button>
          </p>}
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
          {matrix ? <div className="flex flex-wrap items-center gap-3 text-sm">
            <label>Bulan matriks{" "}
              <input type="month" value={today.slice(0, 7)} className="rounded border p-1"
                onChange={event => {
                  const month = event.target.value;
                  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) return;
                  const dates = monthDays(month);
                  setSelectedDate(dates[Math.min(Number(today.slice(-2)), dates.length) - 1]);
                  setPage(1);
                }} />
            </label>
            <Button size="sm" variant="outline" onClick={reset}>Atur ulang</Button>
          </div> :
            <ListControls size={size} sort={sort} choices={sorts} reset={reset}
              onSort={value => { setSort(value); setPage(1); }}
              onSize={value => { setSize(value); setPage(1); }} />}
          <ViewSettings storageKey={`attendance:view:v1:${scope}:${organizationId || allOrganizations}`}
            view={{ hidden, status: statusFilter, exception: exceptionFilter, duration: durationFilter, service: serviceLine, sort, size }}
            apply={applyView} onColumns={setHidden} matrix={matrix} />
          <span role="status" className="inline-flex shrink-0 items-center rounded bg-slate-100 px-4 py-2 text-xs text-slate-800">
            {activeQuery.isError ? "Gagal memperbarui data" : activeQuery.isFetching ? "Memperbarui data…" :
              !updatedAt ? "Belum dimuat" : now - activeQuery.dataUpdatedAt > 90_000 ? "Data terakhir mungkin usang" : "Data terbaru"}
            {updatedAt ? ` · ${updatedAt}` : ""}
          </span>
        </div>

        {denied ? (
          <p className="p-6" role="alert">Akses ke catatan absensi tidak tersedia.</p>
        ) : activeQuery.isLoading ? (
          <LoadingBlock label="Memuat catatan absensi…" />
        ) : activeQuery.isError && !activeQuery.data ? (
          <div role="alert" className="flex items-center gap-3 p-6 text-sm text-red-700">
            Catatan absensi tidak dapat dimuat.
            <Button variant="outline" onClick={() => void activeQuery.refetch()}>Coba lagi</Button>
          </div>
        ) : !activeQuery.data?.items.length ? (
          <EmptyState title={Object.values(filters).some(value => typeof value === "string" && value) ? "Tidak ada hasil untuk filter ini" : "Belum ada catatan absensi"} description={matrix ? "Tidak ada catatan yang cocok untuk bulan ini." : "Tidak ada catatan absensi yang cocok untuk tanggal bertugas ini."} />
        ) : matrix ? (
          <AttendanceMatrix rows={matrixQuery.data?.items ?? []} days={days} onDetail={showDetail} />
        ) : (
          <AttendanceTable hidden={hidden} rows={rows} onDetail={showDetail} />
        )}

        <Pagination result={denied ? undefined : activeQuery.data} page={page} onPageChange={setPage} />
      </section>
      {!allOrganizations && (!organizationId || organizationId === session?.permissions.organization_id) && (
        <ExceptionPatterns filters={{
          date_from: matrix ? days[0] : today, date_to: matrix ? days[days.length - 1] : today,
          office_id: officeFilter || undefined, service_line: serviceLine || undefined,
        }} />
      )}
      {(!organizationId || organizationId === session?.permissions.organization_id) && <SyncQueue officeId={officeFilter} />}
      <AttendanceDetailDialog scope={scope} detail={detail} onClose={() => setDetailId(null)} officeNames={officeNames}
        onReview={canReview && detail && detail.organization_id === permissions?.organization_id &&
          detail.employee_id !== permissions?.employee_id &&
          (canCorrect || detail.approval_status === "pending" || detail.attendance_status === "pending_review")
          ? () => { setDetailId(null); setReview({ recordId: detail.id }); }
          : undefined} />
    </div>
  );
}
