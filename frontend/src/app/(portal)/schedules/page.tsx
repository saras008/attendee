"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarMinus, CalendarRange, ChevronLeft, ChevronRight, ClipboardCheck, Clock3, RotateCw, Search, Send, Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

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
import { SchedulingAdmin } from "./scheduling-admin";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { formatNumber } from "@/lib/utils";
import type { Office, ShiftMatrixResponse, ShiftMatrixRow, ShiftMatrixShift } from "@/lib/api/types";

const DAYS = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"];
const SERVICES: Record<string, string> = { security: "Sekuriti", cleaning: "Kebersihan", manpower: "Tenaga kerja" };
const SHIFT_COLORS = [
  "bg-sky-50 text-sky-900 hover:bg-sky-100",
  "bg-amber-50 text-amber-900 hover:bg-amber-100",
  "bg-violet-50 text-violet-900 hover:bg-violet-100",
  "bg-teal-50 text-teal-900 hover:bg-teal-100",
];

function addDays(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function currentWeek() {
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Jakarta", dateStyle: "short" })
    .format(new Date());
  const weekday = new Date(`${today}T00:00:00Z`).getUTCDay();
  return addDays(today, -((weekday + 6) % 7));
}

const periodFormatter = new Intl.DateTimeFormat("id-ID", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
});

function weekLabel(start: string) {
  return periodFormatter.formatRange(new Date(start), new Date(addDays(start, 6)));
}

function minutesLabel(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? `${hours}j ${rest}m` : `${hours}j`;
}

function shiftHours(shift: ShiftMatrixShift) {
  const overnight = shift.crosses_midnight || shift.end_time <= shift.start_time;
  return `${shift.start_time.slice(0, 5)}–${shift.end_time.slice(0, 5)}${overnight ? " +1" : ""}`;
}

function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : "Terjadi kesalahan. Coba lagi.";
}

export default function SchedulesPage() {
  const { toast } = useToast();
  const { session } = useSession();
  const canManagePolicy = session?.permissions.roles.some((role) => role === "hr_admin" || role === "super_admin");
  const queryClient = useQueryClient();
  const [officeId, setOfficeId] = useState("");
  const [weekStart, setWeekStart] = useState(currentWeek);
  const [selectedEmployees, setSelectedEmployees] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [serviceLine, setServiceLine] = useState("");
  const [cell, setCell] = useState<{ row: ShiftMatrixRow; date: string } | null>(null);
  const [selectedShift, setSelectedShift] = useState("");
  const [showGenerate, setShowGenerate] = useState(false);
  const [copyPrevious, setCopyPrevious] = useState(false);
  const [generationShift, setGenerationShift] = useState("");
  const [workdays, setWorkdays] = useState([0, 1, 2, 3, 4]);
  const [exceptionReason, setExceptionReason] = useState("");
  const [showReview, setShowReview] = useState(false);
  const [reviewPage, setReviewPage] = useState(1);

  const offices = useQuery({
    queryKey: ["shift-matrix-offices"],
    queryFn: () => api.get<Office[]>(endpoints.shiftMatrix.offices),
  });
  const activeOfficeId = officeId || offices.data?.[0]?.id || "";
  const week = { office_id: activeOfficeId, week_start: weekStart };
  const filter = { search: search || undefined, service_line: serviceLine || undefined };
  const matrix = useQuery({
    queryKey: ["shift-matrix", activeOfficeId, weekStart, search, serviceLine, page],
    enabled: Boolean(activeOfficeId),
    queryFn: () => api.get<ShiftMatrixResponse>(endpoints.shiftMatrix.matrix, {
      params: { ...week, ...filter, page, page_size: 10 },
    }),
  });
  const data = matrix.data;
  const activeShifts = data?.shifts.filter((shift) => shift.active) ?? [];
  const dates = DAYS.map((_, day) => addDays(weekStart, day));
  const shiftById = new Map(data?.shifts.map((shift, index) => [shift.id, { shift, index }]));
  const invalidateMatrix = () => queryClient.invalidateQueries({ queryKey: ["shift-matrix"] });
  const mutationError = (error: unknown) => toast({
    title: "Perubahan gagal", description: errorMessage(error), variant: "error",
  });

  const cellMutation = useMutation({
    mutationFn: (body: { employee_id: string; work_date: string; shift_id: string | null }) =>
      api.put(endpoints.shiftMatrix.cell, { office_id: activeOfficeId, ...body }),
    onSuccess: async () => {
      await invalidateMatrix();
      setCell(null);
    },
    onError: mutationError,
  });

  const generation = { ...week, ...filter, shift_id: copyPrevious ? undefined : generationShift, workdays, copy_previous: copyPrevious,
    employee_ids: selectedEmployees.length ? selectedEmployees : undefined };
  const preview = useQuery({
    queryKey: ["shift-matrix", "generate-preview", generation],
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
    queryKey: ["shift-matrix", "publish-review", activeOfficeId, weekStart, reviewPage],
    enabled: showReview,
    staleTime: 0,
    queryFn: () => api.get<ShiftMatrixResponse>(endpoints.shiftMatrix.matrix, {
      params: { ...week, page: reviewPage, page_size: 10 },
    }),
  });
  const publishMutation = useMutation({
    mutationFn: () => api.post<{ status: string }>(endpoints.shiftMatrix.publish, {
      ...week, expected_updated_at: review.data?.updated_at, reason: exceptionReason.trim() || undefined,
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
      await invalidateMatrix();
    },
  });

  const busy = cellMutation.isPending || generateMutation.isPending || publishMutation.isPending;
  const published = data?.status === "published";
  const reviewData = review.data;
  const reviewRows = reviewData?.rows.filter((row) => Object.keys(row.warnings).length > 0) ?? [];
  const statistics = data ? [
    { label: "Karyawan", value: formatNumber(data.kpi.total_employees), icon: Users, tone: metricTones.blue },
    { label: "Jam kerja terjadwal", value: minutesLabel(data.kpi.total_minutes), icon: Clock3, tone: metricTones.green },
    { label: "Jadwal belum lengkap", value: formatNumber(data.kpi.incomplete_employees), icon: CalendarMinus, tone: metricTones.violet },
    { label: "Karyawan perlu diperiksa", value: formatNumber(data.kpi.review_employees), icon: ClipboardCheck, tone: metricTones.orange },
  ] : [];

  function moveWeek(delta: number) {
    setWeekStart(addDays(weekStart, delta * 7));
    setSelectedEmployees([]);
    setPage(1);
  }

  function openCell(row: ShiftMatrixRow, date: string) {
    setSelectedShift(row.cells[date] ?? (Object.hasOwn(row.cells, date) ? "off" : ""));
    setCell({ row, date });
  }

  return (
    <div className="flex min-w-0 flex-col gap-5">
      <PageHeader title="Penjadwalan Shift" description="Susun jadwal mingguan dan terbitkan ke Shift Saya." />

      <section aria-label="Filter jadwal" className="flex flex-wrap items-center gap-2">
        <Select aria-label="Lokasi" value={activeOfficeId} disabled={busy} className="w-auto max-w-full"
          onChange={(event) => { setOfficeId(event.target.value); setPage(1); setSelectedEmployees([]); }}>
          {offices.data?.map((office) => <option key={office.id} value={office.id}>{office.name}</option>)}
        </Select>
        <Select aria-label="Jenis jasa" value={serviceLine} disabled={busy} className="w-auto"
          onChange={(event) => { setServiceLine(event.target.value); setPage(1); setSelectedEmployees([]); }}>
          <option value="">Semua jenis jasa</option>
          {Object.entries(SERVICES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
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

      <section aria-label="Minggu dan penerbitan" className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center rounded-lg border border-slate-200 bg-white">
            <Button variant="ghost" size="icon" aria-label="Minggu sebelumnya" disabled={busy} onClick={() => moveWeek(-1)}>
              <ChevronLeft />
            </Button>
            <span className="flex items-center gap-2 px-2 text-sm font-medium tabular-nums">
              <CalendarRange className="size-4 text-slate-500" aria-hidden="true" />{weekLabel(weekStart)}
            </span>
            <Button variant="ghost" size="icon" aria-label="Minggu berikutnya" disabled={busy} onClick={() => moveWeek(1)}>
              <ChevronRight />
            </Button>
          </div>
          {data && <Badge variant={published ? "success" : "warning"}>
            {published ? "Terbit" : data.published_at ? "Draf revisi" : "Draf"}
          </Badge>}
        </div>
        <div className="flex flex-wrap gap-2">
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
            onClick={() => { setReviewPage(1); setExceptionReason(""); setShowReview(true); }}>
            <Send /> Periksa dan terbitkan
          </Button>
        </div>
      </section>

      {offices.isError && <Alert variant="destructive">Daftar lokasi gagal dimuat.</Alert>}
      {offices.isSuccess && !activeOfficeId && <Alert variant="info">Tambahkan lokasi untuk menyusun jadwal.</Alert>}
      {matrix.isError && <Alert variant="destructive">{errorMessage(matrix.error)}</Alert>}
      {matrix.isLoading && <LoadingBlock label="Memuat jadwal…" />}

      {data && (
        <>
          {data.published_at && (
            <p className="text-sm text-slate-600">
              Terakhir terbit {new Intl.DateTimeFormat("id-ID", {
                timeZone: "Asia/Jakarta", dateStyle: "medium", timeStyle: "short",
              }).format(new Date(data.published_at))} WIB.
              {!published && " Karyawan masih melihat versi terbit selama revisi disusun."}
            </p>
          )}
          <section aria-label="Ringkasan jadwal" className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {statistics.map((statistic) => (
              <MetricCard stacked key={statistic.label} {...statistic} />
            ))}
          </section>

          <Card className="gap-0 overflow-hidden border-slate-200 p-0 shadow-none">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-semibold">Jadwal mingguan</h2>
                {selectedEmployees.length > 0 && <Button variant="ghost" size="sm"
                  onClick={() => setSelectedEmployees([])}>{selectedEmployees.length} dipilih · Hapus pilihan</Button>}
              </div>
              <p className="text-sm text-slate-600">
                {data.kpi.attendance_rate === null
                  ? "Belum ada shift terbit yang sudah mulai"
                  : `${Math.round(data.kpi.attendance_rate * 100)}% hadir · ${data.kpi.attended_past} dari ${data.kpi.scheduled_past} shift terbit yang sudah mulai`}
              </p>
            </div>
            {!activeShifts.length && (
              <div className="p-4">
                <Alert variant="warning">
                  Belum ada template aktif. <Link className="underline" href="/shift-templates">Buka template shift</Link>
                </Alert>
              </div>
            )}
            {!data.rows.length ? (
              <p className="p-8 text-center text-sm text-slate-600">Tidak ada karyawan dalam pilihan ini.</p>
            ) : (
              <div role="region" aria-label="Tabel jadwal mingguan" tabIndex={0}
                className="max-h-[65vh] overflow-auto focus-visible:outline focus-visible:outline-blue-500">
                <table className="w-full min-w-[63rem] table-fixed border-separate border-spacing-0 text-sm">
                  <caption className="sr-only">Jadwal {data.office_name}, {weekLabel(weekStart)}</caption>
                  <thead className="sticky top-0 z-20">
                    <tr className="text-slate-700">
                      <th scope="col" className="sticky left-0 z-10 w-48 border-b border-r bg-slate-50 px-4 py-3 text-left">
                        Karyawan
                      </th>
                      {dates.map((date, index) => (
                        <th key={date} scope="col" aria-current={date === data.today ? "date" : undefined}
                          className={`border-b py-2 ${date === data.today ? "bg-blue-100 text-blue-900" : index > 4 ? "bg-slate-100" : "bg-slate-50"}`}>
                          {DAYS[index]} <span className="block tabular-nums">{date.slice(8)}</span>
                        </th>
                      ))}
                      <th scope="col" className="w-24 border-b bg-slate-50 px-4 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.rows.map((row) => (
                      <tr key={row.employee_id}>
                        <th scope="row" className="sticky left-0 z-10 border-b border-r bg-white px-4 py-3 text-left font-medium">
                          <label className="flex items-center gap-2">
                            <input type="checkbox" aria-label={`Pilih ${row.full_name} untuk pengisian`}
                              checked={selectedEmployees.includes(row.employee_id)}
                              disabled={busy || (selectedEmployees.length >= 500 && !selectedEmployees.includes(row.employee_id))}
                              onChange={(event) => setSelectedEmployees((current) => event.target.checked
                                ? [...current, row.employee_id] : current.filter((id) => id !== row.employee_id))} />
                            {row.full_name}
                          </label>
                          <span className="block text-xs font-normal text-slate-600">
                            {row.employee_number}{row.position_name && ` · ${row.position_name}`}
                          </span>
                        </th>
                        {dates.map((date, index) => {
                          const entry = shiftById.get(row.cells[date] ?? "");
                          const onLeave = row.leave_dates.includes(date);
                          const label = onLeave ? "Cuti disetujui" : entry?.shift.code ||
                            (Object.hasOwn(row.cells, date) ? "Libur" : "Belum diisi");
                          const issues = row.warnings[date] ?? [];
                          const color = onLeave ? "bg-emerald-50 text-emerald-900 hover:bg-emerald-100"
                            : entry ? SHIFT_COLORS[entry.index % SHIFT_COLORS.length]
                              : "bg-slate-100 text-slate-700 hover:bg-slate-200";
                          return (
                            <td key={date} className={`border-b p-1.5 ${index > 4 ? "bg-slate-50/80" : ""}`}>
                              <button type="button" disabled={busy} onClick={() => openCell(row, date)}
                                aria-label={`${row.full_name}, ${periodFormatter.format(new Date(date))}, ${label}${issues.length ? `, ${issues.join(", ")}` : ""}`}
                                className={`flex min-h-11 w-full flex-col items-center justify-center rounded-md px-1 text-xs font-medium focus-visible:outline focus-visible:outline-blue-600 ${color}`}>
                                {label}
                                {entry && <span className="font-normal tabular-nums">{shiftHours(entry.shift)}</span>}
                                {issues.some((issue) => issue !== "Jadwal belum diisi") && (
                                  <span className="text-[10px] underline decoration-dotted">Periksa</span>
                                )}
                              </button>
                            </td>
                          );
                        })}
                        <td className="border-b px-4 text-right font-medium tabular-nums">{minutesLabel(row.total_minutes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {data.pages > 1 && (
              <div className="flex items-center justify-between gap-2 p-3 text-sm text-slate-600">
                <span>Halaman {page} dari {data.pages} · {data.total} karyawan</span>
                <div className="flex gap-1">
                  <Button variant="outline" size="icon" aria-label="Halaman sebelumnya" disabled={busy || page <= 1}
                    onClick={() => setPage(page - 1)}><ChevronLeft /></Button>
                  <Button variant="outline" size="icon" aria-label="Halaman berikutnya" disabled={busy || page >= data.pages}
                    onClick={() => setPage(page + 1)}><ChevronRight /></Button>
                </div>
              </div>
            )}
          </Card>
        </>
      )}

      {canManagePolicy && activeOfficeId && data && <SchedulingAdmin key={activeOfficeId} office={activeOfficeId} shifts={activeShifts} />}

      <Dialog open={Boolean(cell)} onOpenChange={(open) => { if (!open && !busy) setCell(null); }}>
        <DialogContent>
          {cell && (
            <>
              <DialogTitle>Pilih shift</DialogTitle>
              <DialogDescription>{cell.row.full_name} · {periodFormatter.format(new Date(cell.date))}</DialogDescription>
              {cell.row.leave_dates.includes(cell.date) && <Alert variant="info">Cuti disetujui pada tanggal ini.</Alert>}
              {cell.row.warnings[cell.date]?.map((issue) => <p key={issue} className="text-sm text-amber-800">{issue}</p>)}
              <Select aria-label="Shift atau libur" disabled={busy} value={selectedShift}
                onChange={(event) => setSelectedShift(event.target.value)}>
                <option value="" disabled>Pilih shift atau libur</option>
                {shiftById.get(selectedShift)?.shift.active === false && (
                  <option value={selectedShift} disabled>{shiftById.get(selectedShift)?.shift.name} · Tidak aktif</option>
                )}
                <option value="off">Libur</option>
                {activeShifts.map((shift) => (
                  <option key={shift.id} value={shift.id}>{shift.name} · {shiftHours(shift)}</option>
                ))}
              </Select>
              <DialogFooter>
                <Button disabled={busy || (selectedShift !== "off" && !activeShifts.some((s) => s.id === selectedShift))}
                  onClick={() => cellMutation.mutate({
                    employee_id: cell.row.employee_id,
                    work_date: cell.date,
                    shift_id: selectedShift === "off" ? null : selectedShift,
                  })}>
                  Simpan ke draf
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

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
            Hanya sel kosong yang diisi. Cuti disetujui dilewati. {!copyPrevious && "Hari yang tidak dipilih diisi sebagai libur."}
          </p>
          {preview.isError && <Alert variant="destructive">{errorMessage(preview.error)}</Alert>}
          <p aria-live="polite" className="text-sm font-medium">
            {!workdays.length ? "Pilih setidaknya satu hari kerja."
              : preview.isFetching ? "Menghitung sel kosong…" : preview.data && `${preview.data.filled} sel akan diisi.`}
          </p>
          <DialogFooter>
            <Button disabled={busy || preview.isFetching || preview.isError || !preview.data?.filled}
              onClick={() => generateMutation.mutate()}>Isi ke draf</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={showReview} onOpenChange={(open) => { if (!busy) setShowReview(open); }}>
        <DialogContent>
          <DialogTitle>Periksa sebelum terbit</DialogTitle>
          <DialogDescription>
            {data?.office_name} · {weekLabel(weekStart)}. Penerbitan berlaku untuk jadwal dalam cakupan akses Anda pada minggu ini.
          </DialogDescription>
          {review.isFetching && <LoadingBlock label="Memeriksa jadwal…" />}
          {review.isError && <Alert variant="destructive">{errorMessage(review.error)}</Alert>}
          {reviewData && (
            <>
              <p className="text-sm">
                {reviewData.affected_employees} karyawan terdampak · {reviewData.kpi.incomplete_employees} belum lengkap · {reviewData.kpi.review_employees} perlu diperiksa
              </p>
              {reviewData.coverage_warnings.length > 0 && (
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
                            <button type="button" className="text-left text-blue-700 hover:underline" disabled={busy}
                              onClick={() => { setShowReview(false); openCell(row, date); }}>
                              {periodFormatter.format(new Date(date))} · {issues.join(" · ")}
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
          {!canManagePolicy && <Textarea aria-label="Alasan pengecualian" placeholder="Alasan jika perlu persetujuan HR"
            value={exceptionReason} onChange={(event) => setExceptionReason(event.target.value)} />}
          <DialogFooter>
            <Button disabled={busy || review.isFetching || review.isError || !reviewData?.updated_at || reviewData.status === "published"}
              onClick={() => publishMutation.mutate()}>Terbitkan jadwal</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
