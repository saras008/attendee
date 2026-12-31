"use client";
import { canAccessNavHref } from "@/lib/auth/permissions";
import { DriverRoster } from "../driver/scheduling/roster";
import { usePathname } from "next/navigation";

import { useIsMutating, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarMinus, CalendarRange, ChevronLeft, ChevronRight, ClipboardCheck, Clock3, RotateCw, Search, Send, Users } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { MetricCard, metricTones } from "@/components/shared/metric-card";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useSession } from "@/hooks/use-session";
import { CalendarGrid, type GridActions } from "./calendar-grid";
import { shiftHours } from "./shift-cell";
import { addDays, calendarDates, minutesLabel, monday, shiftPeriod, type Period } from "./calendar-period";
import { SwapReview } from "./swap-review";
import { BkoOfficeSelector, BkoPanel } from "./bko-panel";
import { SimulationPanel } from "./simulation-panel";
import { RotationPlanner } from "./rotation-planner";
import { PublicationResponses } from "./publication-responses";
import { Shortages } from "./shortages";
import { SchedulingAdmin } from "./scheduling-admin";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { formatNumber } from "@/lib/utils";
import { DEFAULT_TIMEZONE, localDateIn, timestampIn, zoneLabel } from "@/lib/timezone";
import type { Office, ShiftMatrixResponse } from "@/lib/api/types";

const DAYS = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"];
const SERVICES: Record<string, string> = { security: "Sekuriti", cleaning: "Kebersihan", manpower: "Tenaga kerja", driver: "Driver" };
const periodFormatter = new Intl.DateTimeFormat("id-ID", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});

function weekLabel(start: string) {
  return periodFormatter.formatRange(new Date(start), new Date(addDays(start, 6)));
}

function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : "Terjadi kesalahan. Coba lagi.";
}

export default function SchedulesPage() {
  const { session } = useSession();
  if (!session) return <LoadingBlock label="Memuat hak akses…" />;
  const { user_id, organization_id, roles, office_ids, organization_ids } = session.permissions;
  const scope = JSON.stringify([user_id, organization_id, roles, office_ids, organization_ids]);
  return <ScheduleWorkspace key={scope} scope={scope} />;
}

function ScheduleWorkspace({ scope }: { scope: string }) {
  const { toast } = useToast();
  const { session } = useSession();
  const canManagePolicy = session?.permissions.roles.some((role) => role === "hr_admin" || role === "super_admin");
  const rosterEnabled = session?.permissions.release_features?.roster === true;
  const independentBko = rosterEnabled && session?.permissions.roles.some(role => ["korlap", "bujp_admin"].includes(role));
  const canRequestBko = rosterEnabled && !!session?.permissions.roles.some(role =>
    ["super_admin", "hr_admin", "office_admin", "bujp_admin", "squad_leader", "supervisor"].includes(role));
  const queryClient = useQueryClient();
  const [officeId, setOfficeId] = useState("");
  const [anchorDate, setAnchorDate] = useState<string>();
  const [period, setPeriod] = useState<Period>("week");
  const [destination, setDestination] = useState("");
  const [employeeSelection, setEmployeeSelection] = useState<{ key: string; ids: string[] }>();
  const grid = useRef<GridActions>(null);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const path = usePathname();
  const [serviceLine, setServiceLine] = useState(path === "/driver/scheduling" ? "driver" : "");
  const [reviewVersion, setReviewVersion] = useState<string | null>(null);
  const [showGenerate, setShowGenerate] = useState(false);
  const [copyPrevious, setCopyPrevious] = useState(false);
  const [generationShift, setGenerationShift] = useState("");
  const [workdays, setWorkdays] = useState([0, 1, 2, 3, 4]);
  const [exceptionReason, setExceptionReason] = useState("");
  const [showReview, setShowReview] = useState(false);
  const [reviewPage, setReviewPage] = useState(1);

  const offices = useQuery({
    queryKey: ["shift-matrix-offices", scope],
    queryFn: () => api.get<Office[]>(endpoints.shiftMatrix.offices),
  });
  const activeOfficeId = officeId || offices.data?.[0]?.id || "";
  const currentOffice = offices.data?.find(office => office.id === activeOfficeId);
  const zone = currentOffice?.timezone ?? DEFAULT_TIMEZONE;
  const anchor = anchorDate ?? localDateIn(zone);
  const dates = calendarDates(anchor, period);
  const weeks = [...new Set(dates.map(monday))];
  const weekStart = monday(anchor);
  const week = { office_id: activeOfficeId, week_start: weekStart };
  const filter = { search: search || undefined, service_line: serviceLine || undefined };
  const queryWeek = (start: string) => ({
    queryKey: ["shift-matrix", scope, activeOfficeId, start, search, serviceLine, page, destination],
    enabled: Boolean(activeOfficeId),
    queryFn: () => api.get<ShiftMatrixResponse>(endpoints.shiftMatrix.matrix, {
      params: { ...week, week_start: start, ...filter, destination_id: destination || undefined, page, page_size: 10 },
    }),
  });
  const matrix = useQuery(queryWeek(weekStart));
  const otherWeeks = useQueries({ queries: weeks.filter(start => start !== weekStart).map(queryWeek) });
  const allWeeks = [matrix, ...otherWeeks];
  const calendars = allWeeks.flatMap(result => result.isSuccess ? [result.data] : [])
    .sort((a, b) => a.week_start.localeCompare(b.week_start));
  const data = matrix.isError || offices.isError ? undefined : matrix.data;
  const selectionKey = JSON.stringify([activeOfficeId, weekStart, destination, search, serviceLine, data?.updated_at]);
  const selectedEmployees = employeeSelection?.key === selectionKey ? employeeSelection.ids : [];
  const setSelectedEmployees = (ids: string[]) => setEmployeeSelection({ key: selectionKey, ids });
  const activeShifts = data?.shifts.filter((shift) => shift.active) ?? [];
  const invalidateMatrix = () => Promise.all([
    queryClient.invalidateQueries({ queryKey: ["shift-matrix"] }),
    queryClient.invalidateQueries({ queryKey: [`shift-matrix/exceptions/${activeOfficeId}`] }),
  ]);
  const mutationError = (error: unknown) => toast({
    title: "Perubahan gagal", description: errorMessage(error), variant: "error",
  });

  const generation = { ...week, ...filter, expected_updated_at: data?.updated_at, shift_id: copyPrevious ? undefined : generationShift, workdays, copy_previous: copyPrevious,
    employee_ids: selectedEmployees.length ? selectedEmployees : undefined };
  const preview = useQuery({
    queryKey: ["shift-matrix", scope, "generate-preview", generation],
    enabled: showGenerate && (copyPrevious || Boolean(generationShift)) && workdays.length > 0,
    staleTime: 0,
    queryFn: () => api.post<{ filled: number }>(endpoints.shiftMatrix.generate, { ...generation, preview: true }),
  });
  const generateMutation = useMutation({
    mutationFn: () => api.post<{ filled: number }>(endpoints.shiftMatrix.generate, {
      ...generation, expected_filled: preview.data?.filled,
    }),
    onSuccess: async ({ filled }) => {
      await invalidateMatrix();
      setShowGenerate(false);
      toast({ title: `${filled} sel diisi`, variant: "success" });
    },
    onError: async (error) => {
      mutationError(error);
      await invalidateMatrix();
    },
  });

  const review = useQuery({
    queryKey: ["shift-matrix", scope, "publish-review", activeOfficeId, weekStart, reviewPage],
    enabled: showReview,
    staleTime: 0,
    queryFn: () => api.get<ShiftMatrixResponse>(endpoints.shiftMatrix.matrix, {
      params: { ...week, page: reviewPage, page_size: 10 },
    }),
  });
  const publishMutation = useMutation({
    mutationFn: () => api.post<{ status: string }>(endpoints.shiftMatrix.publish, {
      ...week, expected_updated_at: reviewVersion, reason: exceptionReason.trim() || undefined,
    }),
    onSuccess: async ({ status }) => {
      await invalidateMatrix();
      setShowReview(false);
      if (status === "pending_approval") {
        toast({ title: "Pengajuan dikirim ke HR", description: "Perubahan masih berupa draf.", variant: "success" });
        return;
      }
      toast({ title: "Jadwal terbit", description: "Karyawan dapat melihatnya di Shift Saya.", variant: "success" });
    },
    onError: async (error) => {
      mutationError(error);
      if (error instanceof ApiError && error.status === 409) setShowReview(false);
      await invalidateMatrix();
    },
  });

  const editing = useIsMutating({ mutationKey: ["calendar-edit", activeOfficeId] }) > 0;
  const pages = Math.max(1, ...calendars.map(item => item.pages));
  const rotating = useIsMutating({ mutationKey: ["rotation-edit", activeOfficeId] }) > 0;
  const busy = editing || rotating || generateMutation.isPending || publishMutation.isPending;
  const published = data?.status === "published";
  const reviewData = review.isError ? undefined : review.data;
  const reviewChanged = reviewVersion !== data?.updated_at || (reviewData && reviewVersion !== reviewData.updated_at);
  const shortages = reviewData?.coverage?.filter(target => target.shortage > 0) ?? [];
  const blocked = shortages.some(item => item.critical);
  const reviewRows = reviewData?.rows.filter((row) => Object.keys(row.warnings).length > 0) ?? [];
  const statistics = data ? [
    { label: "Karyawan", value: formatNumber(data.kpi.total_employees), icon: Users, tone: metricTones.blue },
    { label: "Jam kerja terjadwal", value: minutesLabel(data.kpi.total_minutes), icon: Clock3, tone: metricTones.green },
    { label: "Jadwal belum lengkap", value: formatNumber(data.kpi.incomplete_employees), icon: CalendarMinus, tone: metricTones.violet },
    { label: "Karyawan perlu diperiksa", value: formatNumber(data.kpi.review_employees), icon: ClipboardCheck, tone: metricTones.orange },
  ] : [];

  function navigate(date: string) {
    setAnchorDate(date);
    setSelectedEmployees([]);
    setPage(1);
  }
  const periodName = period === "week" ? "Minggu" : period === "day" ? "Hari" : "Bulan";

  return (
    <div className="flex min-w-0 flex-col gap-5">
      <PageHeader title="Penjadwalan Shift" description="Susun jadwal mingguan dan terbitkan ke Shift Saya." />

      <section aria-label="Filter jadwal" className="flex flex-wrap items-center gap-2">
        <Select aria-label="Lokasi" value={activeOfficeId} disabled={busy} className="w-auto max-w-full"
          onChange={(event) => { setOfficeId(event.target.value); setDestination(""); setPage(1); setSelectedEmployees([]); }}>
          {offices.data?.map((office) => <option key={office.id} value={office.id}>{office.name}</option>)}
        </Select>
        <Select aria-label="Jenis jasa" value={serviceLine} disabled={busy} className="w-auto"
          onChange={(event) => { setServiceLine(event.target.value); setDestination(""); setPage(1); setSelectedEmployees([]); }}>
          <option value="">Semua jenis jasa</option>
          {Object.entries(SERVICES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </Select>
        <Select aria-label="Pos atau area" value={destination} disabled={busy} className="w-auto"
          onChange={event => { setDestination(event.target.value); setPage(1); setSelectedEmployees([]); }}>
          <option value="">Semua pos dan area</option>
          {data?.destinations?.filter(item => !serviceLine || item.service_line === serviceLine).map(item =>
            <option key={item.id} value={item.id}>{item.name}</option>)}
        </Select>
        <form className="flex min-w-0 items-center gap-1" onSubmit={(event) => {
          event.preventDefault(); setSearch(searchInput.trim()); setPage(1); setSelectedEmployees([]);
        }}>
          <input aria-label="Cari karyawan" placeholder="Cari karyawan" value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            className="h-9 min-w-0 rounded-md border border-slate-200 bg-white px-3 text-sm" />
          <Button type="submit" variant="outline" size="icon" aria-label="Cari" disabled={busy}><Search /></Button>
        </form>
      </section>

      {rosterEnabled && serviceLine === "driver" && currentOffice && canAccessNavHref("/driver/scheduling", session?.permissions) && (
        <DriverRoster key={activeOfficeId + weekStart} office={currentOffice} week={weekStart} />
      )}

      <section aria-label="Minggu dan penerbitan" className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Select aria-label="Tampilan kalender" value={period} disabled={busy} className="w-auto"
            onChange={event => { setPeriod(event.target.value as Period); navigate(anchor); }}>
            <option value="day">Harian</option><option value="week">Mingguan</option><option value="month">Bulanan</option>
          </Select>
          <input className="rounded-md border p-1.5 text-sm" aria-label="Tanggal kalender" type="date"
            min="1901-01-01" max="9998-12-31" value={anchor} disabled={busy}
            onChange={event => { if (event.target.value && event.target.validity.valid) navigate(event.target.value); }} />
          <div className="flex items-center rounded-lg border border-slate-200 bg-white">
            <Button variant="ghost" size="icon" aria-label={periodName + " sebelumnya"} disabled={busy} onClick={() => navigate(shiftPeriod(anchor, period, -1))}>
              <ChevronLeft />
            </Button>
            <span className="flex items-center gap-2 px-2 text-sm font-medium tabular-nums">
              <CalendarRange className="size-4 text-slate-500" aria-hidden="true" />{periodFormatter.formatRange(new Date(dates[0]), new Date(dates.at(-1)!))}
            </span>
            <Button variant="ghost" size="icon" aria-label={periodName + " berikutnya"} disabled={busy} onClick={() => navigate(shiftPeriod(anchor, period, 1))}>
              <ChevronRight />
            </Button>
          </div>
          {data && period === "week" && <Badge variant={published ? "success" : "warning"}>
            {published ? "Terbit" : data.published_at ? "Draf revisi" : "Draf"}
          </Badge>}
        </div>
        {period === "week" && !destination ? <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={busy || !data?.total || !activeShifts.length}
            onClick={() => {
              setCopyPrevious(false);
              setGenerationShift(activeShifts[0].id);
              setWorkdays([0, 1, 2, 3, 4]);
              setShowGenerate(true);
            }}>
            <RotateCw /> Isi otomatis
          </Button>
          <Button disabled={busy || !data?.updated_at || published}
            onClick={() => { setReviewVersion(data?.updated_at ?? null); setReviewPage(1); setExceptionReason(""); setShowReview(true); }}>
            <Send /> Periksa dan terbitkan
          </Button>
        </div> : <p className="text-sm text-slate-600">Untuk mengisi otomatis atau menerbitkan, buka tampilan mingguan dengan semua pos dan area.</p>}
      </section>

      {offices.isError && <Alert variant="destructive">Daftar lokasi gagal dimuat.</Alert>}
      {offices.isSuccess && !activeOfficeId && !independentBko && <Alert variant="info">Tambahkan lokasi untuk menyusun jadwal.</Alert>}
      {matrix.isError && <Alert variant="destructive">{errorMessage(matrix.error)}</Alert>}
      {matrix.isLoading && <LoadingBlock label="Memuat jadwal…" />}

      {data && (
        <>
          {period === "week" && data.published_at && (
            <p className="text-sm text-slate-600">
              Terakhir terbit {timestampIn(zone).format(new Date(data.published_at))} {zoneLabel(zone)}.
              {!published && " Karyawan masih melihat versi terbit selama revisi disusun."}
            </p>
          )}
          {period === "week" && !!data.follow_up?.length &&
            <section aria-label="Tindak lanjut jadwal terbit" className="space-y-2 rounded-md border border-amber-300 bg-amber-50 p-4">
              <h2 className="font-medium">Cari pengganti untuk jadwal terbit</h2>
              <p className="text-sm">Tindak lanjut tetap terbuka selama revisi masih berupa draf.</p>
              <Shortages items={data.follow_up} shifts={data.shifts} />
            </section>}
          {period === "week" && <section aria-label="Ringkasan jadwal" className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {statistics.map((statistic) => (
              <MetricCard stacked key={statistic.label} {...statistic} />
            ))}
          </section>}

          <Card className="gap-0 overflow-hidden border-slate-200 p-0 shadow-none">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-semibold">Jadwal {period === "week" ? "mingguan" : period === "day" ? "harian" : "bulanan"}</h2>
                {selectedEmployees.length > 0 && <Button variant="ghost" size="sm"
                  onClick={() => setSelectedEmployees([])}>{selectedEmployees.length} dipilih · Hapus pilihan</Button>}
              </div>
              {period === "week" && <p className="text-sm text-slate-600">
                {data.kpi.attendance_rate === null
                  ? "Belum ada shift terbit yang sudah mulai"
                  : `${Math.round(data.kpi.attendance_rate * 100)}% hadir · ${data.kpi.attended_past} dari ${data.kpi.scheduled_past} shift terbit yang sudah mulai`}
              </p>}
            </div>
            {!activeShifts.length && (
              <div className="p-4">
                <Alert variant="warning">
                  Lokasi ini belum memiliki template shift aktif. {canManagePolicy && <Link className="underline" href={`/shift-templates?office_id=${activeOfficeId}`}>Buka template shift</Link>}
                </Alert>
              </div>
            )}
            {otherWeeks.some(item => item.isError) ? <Alert variant="destructive">Sebagian minggu gagal dimuat. Coba kembali.</Alert>
              : calendars.length !== weeks.length ? <LoadingBlock label="Memuat kalender…" />
                : <CalendarGrid ref={grid} key={JSON.stringify([activeOfficeId, dates, search, serviceLine, destination, page])}
                  calendars={calendars} dates={dates} period={period} enabled={!busy && !allWeeks.some(item => item.isFetching)}
                  selected={selectedEmployees} setSelected={setSelectedEmployees} invalidate={invalidateMatrix} />}
            {pages > 1 && (
              <div className="flex items-center justify-between gap-2 p-3 text-sm text-slate-600">
                <span>Halaman {page} dari {pages}{period !== "month" && ` · ${data.total} karyawan`}</span>
                <div className="flex gap-1">
                  <Button variant="outline" size="icon" aria-label="Halaman sebelumnya" disabled={busy || page <= 1}
                    onClick={() => setPage(page - 1)}><ChevronLeft /></Button>
                  <Button variant="outline" size="icon" aria-label="Halaman berikutnya" disabled={busy || page >= pages}
                    onClick={() => setPage(page + 1)}><ChevronRight /></Button>
                </div>
              </div>
            )}
          </Card>
        </>
      )}

      {period === "week" && data?.published_at &&
        <PublicationResponses key={JSON.stringify([activeOfficeId, weekStart, data.published_at])}
          office={activeOfficeId} week={weekStart} scope={scope} zone={zone} published={data.published_at} />}

      {period === "week" && data && <SwapReview key={"swap:" + activeOfficeId + weekStart}
        scope={scope} office={activeOfficeId} week={weekStart} />}
      {independentBko ? <BkoOfficeSelector scope={scope} canRequest={canRequestBko} />
        : data && serviceLine !== "driver" && canRequestBko &&
          <BkoPanel key={"bko:" + activeOfficeId + anchor} canRequest canRelieve scope={scope}
            office={activeOfficeId} date={anchor} zone={zone} />}

      {canManagePolicy && activeOfficeId && <SchedulingAdmin key={activeOfficeId} scope={scope}
        office={activeOfficeId} members={rosterEnabled ? data?.rows : undefined} shifts={activeShifts} />}

      {data && period === "week" && !destination && <fieldset disabled={busy || matrix.isFetching}><RotationPlanner
        key={JSON.stringify([activeOfficeId, weekStart, serviceLine, search])}
        office={activeOfficeId} week={weekStart} matrix={data} selected={selectedEmployees} scope={scope} /></fieldset>}

      {data && period === "week" && <SimulationPanel matrix={data} scope={scope}
        busy={busy || matrix.isFetching} canSeeCost={!!canManagePolicy} />}

      <Dialog open={showGenerate} onOpenChange={(open) => { if (!busy) setShowGenerate(open); }}>
        <DialogContent>
          <DialogTitle>Isi jadwal otomatis</DialogTitle>
          <DialogDescription>
            {data?.office_name} · {weekLabel(weekStart)} · {SERVICES[serviceLine] ?? "Semua jenis jasa"}
            {search && ` · “${search}”`} · {selectedEmployees.length || data?.total || 0} karyawan dalam pilihan.
          </DialogDescription>
          <Select aria-label="Cara mengisi" disabled={busy} value={copyPrevious ? "copy" : "template"}
            onChange={(event) => {
              const copy = event.target.value === "copy";
              setCopyPrevious(copy);
              setWorkdays(copy ? [0, 1, 2, 3, 4, 5, 6] : [0, 1, 2, 3, 4]);
            }}>
            <option value="template">Pilih satu template shift</option>
            <option value="copy">Salin jadwal terbit minggu sebelumnya</option>
          </Select>
          {!copyPrevious && <Select aria-label="Template pengisian" disabled={busy} value={generationShift}
            onChange={(event) => setGenerationShift(event.target.value)}>
            {activeShifts.map((shift) => <option key={shift.id} value={shift.id}>{shift.name} · {shiftHours(shift)}</option>)}
          </Select>}
          <fieldset className="flex flex-wrap gap-2">
            <legend className="mb-2 text-sm font-medium">{copyPrevious ? "Hari yang disalin" : "Hari kerja"}</legend>
            {DAYS.map((day, index) => (
              <label key={day} className="flex items-center gap-1 rounded-md border px-2 py-1.5 text-sm">
                <input type="checkbox" checked={workdays.includes(index)} disabled={busy}
                  onChange={(event) => setWorkdays(event.target.checked
                    ? [...workdays, index].sort((a, b) => a - b)
                    : workdays.filter((value) => value !== index))} />
                {day}
              </label>
            ))}
          </fieldset>
          <p className="text-sm text-slate-600">
            Hanya sel kosong yang diisi. OFF, cuti, sakit dan izin disetujui dilewati. {!copyPrevious && "Hari yang tidak dipilih diisi sebagai libur."}
          </p>
          {preview.isError && <Alert variant="destructive">{errorMessage(preview.error)}</Alert>}
          <p aria-live="polite" className="text-sm font-medium">
            {!workdays.length ? "Pilih setidaknya satu hari kerja."
              : preview.isFetching ? "Menghitung sel kosong…" : preview.data && `${preview.data.filled} sel akan diisi.`}
          </p>
          <DialogFooter>
            <Button disabled={busy || !data || matrix.isFetching || preview.isFetching || preview.isError || !preview.data?.filled}
              onClick={() => generateMutation.mutate()}>Isi ke draf</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={showReview} onOpenChange={(open) => {
        if (busy) return;
        setShowReview(open);
        if (!open && reviewChanged) void invalidateMatrix();
      }}>
        <DialogContent className="max-h-[85vh] overflow-auto">
          <DialogTitle>Periksa sebelum terbit</DialogTitle>
          <DialogDescription>
            {data?.office_name} · {weekLabel(weekStart)}. Penerbitan mencakup seluruh perubahan dalam kewenangan Anda minggu ini, termasuk yang tersembunyi oleh filter.
          </DialogDescription>
          {reviewChanged && <Alert variant="warning">Draf berubah. Tutup dan periksa ulang versi terbaru sebelum menerbitkan.</Alert>}
          {review.isFetching && <LoadingBlock label="Memeriksa jadwal…" />}
          {review.isError && <Alert variant="destructive">{errorMessage(review.error)}</Alert>}
          {reviewData && (
            <>
              <p className="text-sm">
                {reviewData.affected_employees} karyawan terdampak · {reviewData.kpi.incomplete_employees} belum lengkap · {reviewData.kpi.review_employees} perlu diperiksa
              </p>
              {!!shortages.length && <>
                <Alert variant={blocked ? "destructive" : "warning"}>
                  {blocked ? "Target kritis belum terpenuhi. Lengkapi jadwal sebelum menerbitkan."
                    : "Kekurangan memerlukan alasan dan persetujuan HR lain. Setelah terbit, cari pengganti untuk posisi yang masih kosong."}
                </Alert>
                <Shortages items={shortages} shifts={reviewData.shifts} />
              </>}
              {!shortages.length && reviewData.coverage_warnings.length > 0 && (
                <details className="rounded-md border p-2 text-sm">
                  <summary>Kekurangan personel · {reviewData.coverage_warnings.length} shift</summary>
                  <ul className="ml-4 list-disc">
                    {reviewData.coverage_warnings.map((warning) => <li key={warning}>{warning}</li>)}
                  </ul>
                </details>
              )}
              {reviewData.kpi.review_employees > 0 && (
                <div className="max-h-60 space-y-2 overflow-auto text-sm">
                  {!reviewRows.length && <p>Halaman ini bersih dari peringatan.</p>}
                  {reviewRows.map((row) => (
                    <details key={row.employee_id} className="rounded-md border p-2">
                      <summary className="cursor-pointer font-medium">{row.full_name} · {minutesLabel(row.total_minutes)}</summary>
                      <ul className="ml-4 mt-1 list-disc">
                        {Object.entries(row.warnings).map(([date, issues]) => (
                          <li key={date}>
                            <button type="button" className="text-left text-blue-700 hover:underline" disabled={busy || reviewChanged || matrix.isFetching || review.isFetching}
                              onClick={() => { setShowReview(false); grid.current?.open(row, date); }}>
                              {periodFormatter.format(new Date(date))} · {issues.join(" · ")} · Sunting
                            </button>
                          </li>
                        ))}
                      </ul>
                    </details>
                  ))}
                </div>
              )}
              {reviewData.kpi.review_employees > 0 && reviewData.pages > 1 && (
                <div className="flex items-center justify-between gap-2 text-xs">
                  <Button variant="outline" size="sm" disabled={busy || reviewPage <= 1}
                    onClick={() => setReviewPage(reviewPage - 1)}>Sebelumnya</Button>
                  <span>{reviewPage} dari {reviewData.pages}</span>
                  <Button variant="outline" size="sm" disabled={busy || reviewPage >= reviewData.pages}
                    onClick={() => setReviewPage(reviewPage + 1)}>Berikutnya</Button>
                </div>
              )}
            </>
          )}
          {!blocked && (!canManagePolicy || shortages.length > 0) && <Textarea maxLength={500} required={!!shortages.length}
            aria-label="Alasan pengecualian" placeholder={shortages.length ? "Alasan kekurangan personel (3–500 karakter)" : "Alasan jika perlu persetujuan HR"}
            value={exceptionReason} onChange={(event) => setExceptionReason(event.target.value)} />}
          <DialogFooter>
            <Button disabled={busy || blocked || (!!shortages.length && exceptionReason.trim().length < 3) || reviewChanged || matrix.isFetching || review.isFetching || review.isError || !reviewData?.updated_at || reviewData.status === "published"}
              onClick={() => publishMutation.mutate()}>{shortages.length && !blocked ? "Ajukan persetujuan HR" : "Terbitkan jadwal"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
