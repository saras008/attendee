"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock3, Info, RefreshCw, Route, ScanLine, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { OfficePicker } from "@/components/shared/entity-pickers";
import { MonitoringClientFilter, type MonitoringClient } from "@/components/shared/monitoring-client-filter";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { cn } from "@/lib/utils";
import { hasAnyRole } from "@/lib/auth/permissions";
import { DEFAULT_TIMEZONE, localDateIn, zoneLabel } from "@/lib/timezone";
import type { Paginated } from "@/lib/api/types";
import { RoundDetail, IncidentDetail } from "./details";
import { PatrolSummary } from "./summary";
import { flags, statuses, siteTime, type Flag, type Round, type Scan } from "./models";

const refreshInterval = 30_000;
const key = ["patrol-monitoring"];
const findingLabels: Record<string, string> = { normal: "Normal", anomaly: "Anomali", incident: "Insiden" };
const flagTones: Record<Flag, string> = {
  vacant: "bg-slate-100 text-slate-800",
  late: "bg-amber-100 text-amber-900",
  skipped: "bg-rose-100 text-rose-900",
  reassigned: "bg-slate-100 text-slate-800",
  needs_review: "bg-teal-100 text-teal-900",
};
const panel = "min-w-0 border-slate-200 bg-white";
const emptyPanel = "flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-100 px-3 py-3 text-sm text-slate-600";
const verificationLabels: Record<string, string> = {
  gps_verified: "Terverifikasi dengan GPS", qr_verified: "Terverifikasi melalui QR",
  pending_review: "Perlu tinjauan", approved: "Disetujui setelah tinjauan", rejected: "Ditolak setelah tinjauan",
};
const geoLabels: Record<string, string> = { inside: "Di dalam radius", outside: "Di luar radius", poor_accuracy: "Akurasi GPS rendah", gps_unavailable: "GPS tidak tersedia", no_reference: "Tanpa koordinat acuan" };

export default function PatrolMonitoringPage() {
  const queryClient = useQueryClient();
  const { session } = useSession();
  const canAct = hasAnyRole(session?.permissions, ["super_admin", "hr_admin", "office_admin", "bujp_admin", "squad_leader", "korlap"]);
  const canExport = hasAnyRole(session?.permissions, ["super_admin", "hr_admin", "bujp_admin", "korlap"]);
  const [day, setDay] = useState(() => localDateIn(DEFAULT_TIMEZONE));
  const [client, setClient] = useState("");
  const [office, setOffice] = useState("");
  const [shift, setShift] = useState("");
  const [finding, setFinding] = useState("");
  const [flag, setFlag] = useState<Flag | "">("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string>();
  const [incident, setIncident] = useState<Scan>();
  const [reviewScan, setReviewScan] = useState<Scan>();
  const [reason, setReason] = useState("");
  const review = useMutation({
    mutationFn: (decision: "approve" | "reject") =>
      api.patch(`${endpoints.guard.scans}/${reviewScan!.id}/verification`, { decision, reason: reason.trim() }),
    onSuccess: async () => {
      setReviewScan(undefined);
      await queryClient.invalidateQueries({ queryKey: key });
    },
  });
  const params = { client_id: client || undefined, office_id: office || undefined, shift_id: shift || undefined };
  const scanParams = { ...params, date_from: day, date_to: day, duty_basis: true };
  const board = useQuery({
    queryKey: [...key, "rounds", day, client, office, shift],
    queryFn: () => api.get<{ clients?: (MonitoringClient & { offices: MonitoringClient[] })[]; rounds: Round[]; shifts: { id: string; name: string | null }[] }>(endpoints.guard.monitoringRounds, { params: { ...params, duty_date: day } }),
    enabled: !!day && canAct,
    refetchInterval: refreshInterval,
  });
  const scans = useQuery({
    queryKey: [...key, "scans", day, client, office, shift, finding, page],
    queryFn: () => api.get<Paginated<Scan>>(endpoints.guard.scans, { params: { ...scanParams, finding_status: finding || undefined, page, page_size: 20 } }),
    enabled: !!day && canAct,
    refetchInterval: refreshInterval,
  });
  const incidents = useQuery({
    queryKey: [...key, "incidents", day, client, office, shift],
    queryFn: () => api.get<Paginated<Scan>>(endpoints.guard.scans, { params: { ...scanParams, finding_status: "incident", page: 1, page_size: 5 } }),
    enabled: !!day && canAct,
    refetchInterval: refreshInterval,
  });
  const rows = board.data?.rounds ?? [];
  const activeIncidents = incidents.data?.items.filter((item) => item.incident_status !== "resolved") ?? [];
  const priorities: Flag[] = ["vacant", "needs_review", "late", "skipped", "reassigned"];
  const queue = rows.filter((row) => !row.finalized_at && row.exceptions.some((item) => item === "vacant" || item === "needs_review" || item === "late" || item === "skipped"))
    .sort((a, b) => priorities.findIndex((item) => a.exceptions.includes(item)) - priorities.findIndex((item) => b.exceptions.includes(item)));
  const visible = rows.filter((row) => !flag || row.exceptions.includes(flag));
  const refreshed = board.dataUpdatedAt && scans.dataUpdatedAt && incidents.dataUpdatedAt
    ? Math.min(board.dataUpdatedAt, scans.dataUpdatedAt, incidents.dataUpdatedAt) : 0;
  const busy = board.isFetching || scans.isFetching || incidents.isFetching;
  const error = board.error || scans.error || incidents.error;
  const sites = board.data?.clients?.find((item) => item.id === client)?.offices;
  const round = rows.find((item) => item.id === selected);
  function resetScope() {
    setPage(1); setFlag(""); setSelected(undefined); setIncident(undefined); setReviewScan(undefined); setReason("");
  }

  return <div className="space-y-5">
    <PageHeader compact title="Monitoring Patroli" description="Pantau putaran, tangani pengecualian, dan telusuri hasil scan."
      actions={canAct && <>
        {office && <a href={`/patrol/security?office_id=${encodeURIComponent(office)}`} className="text-sm font-semibold text-primary underline">Pos dan buku mutasi</a>}
        {(busy || refreshed > 0) && <p aria-live="polite" className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">
          <Clock3 aria-hidden="true" className="size-3.5 text-emerald-700" />
          {busy ? "Memperbarui…" : `Terakhir diperbarui ${siteTime(new Date(refreshed).toISOString(), DEFAULT_TIMEZONE)} ${zoneLabel(DEFAULT_TIMEZONE)}`}
        </p>}
        <Button variant="outline" disabled={!day || busy} onClick={() => { void board.refetch(); void scans.refetch(); void incidents.refetch(); }}>
          <RefreshCw aria-hidden="true" className={cn("size-4", busy && "animate-spin")} /> Perbarui
        </Button>
      </>} />
    {!canAct ? <p className="text-sm text-muted-foreground">Monitoring tersedia untuk pengelola operasional dalam cakupan lokasi mereka.</p> : <>
      <Card className={panel}><CardContent className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="grid gap-1 text-sm">Tanggal tugas<Input type="date" value={day} onChange={(event) => {
          setDay(event.target.value); setShift(""); resetScope();
        }} /></label>
        <MonitoringClientFilter clients={board.data?.clients} value={client} onChange={(value) => {
          setClient(value); setOffice(""); setShift(""); resetScope();
        }} />
        <div className="grid min-w-0 gap-1 text-sm"><span>Lokasi</span>{client ? (
          <Select aria-label="Lokasi Monitoring" value={office} onChange={(event) => {
            setOffice(event.target.value); setShift(""); resetScope();
          }}>
            <option value="">Semua lokasi</option>
            {sites?.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
          </Select>
        ) : <OfficePicker ariaLabel="Lokasi Monitoring" placeholder="Semua lokasi" className="w-full"
          value={office} onChange={(value) => { setOffice(value); setShift(""); resetScope(); }} />}</div>
        <label className="grid gap-1 text-sm">Shift<Select value={shift} onChange={(event) => { setShift(event.target.value); resetScope(); }}>
          <option value="">Semua shift</option>
          {board.data?.shifts.map((item) => <option key={item.id} value={item.id}>{item.name ?? "Shift lama"}</option>)}
        </Select></label>
      </CardContent></Card>
      {error && <p role="alert" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
        Pembaruan sebagian data gagal. Data yang masih tersedia berasal dari pembaruan terakhir masing-masing bagian.
      </p>}
      {!day && <p className="text-sm text-muted-foreground">Pilih tanggal tugas.</p>}
      {day && <>
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <Card className={cn(panel, "flex flex-col")}><CardHeader className="flex-row flex-wrap items-center gap-2">
          <span className="rounded-lg bg-emerald-100 p-2 text-emerald-800"><ShieldCheck aria-hidden="true" className="size-4" /></span>
          <CardTitle className="flex-1">Perlu tindakan</CardTitle>
          {board.data && <Badge variant={queue.length ? "warning" : "success"}>{queue.length} putaran</Badge>}
        </CardHeader><CardContent className="flex flex-1 flex-col gap-2">
          {(board.isPending || incidents.isPending) && <p className="text-sm">Memuat antrean…</p>}
          {!board.isPending && !incidents.isPending && !queue.length && !activeIncidents.length && !board.isError && !incidents.isError &&
            <div className="mt-auto rounded-lg bg-indigo-100 p-4 text-sm text-indigo-950">
              <p className="font-semibold">0 putaran perlu perhatian</p>
              <p className="mt-1 text-xs">Tidak ada tindakan pada filter ini.</p>
            </div>}
          {activeIncidents.map((item) => <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b py-2 text-sm">
            <div><strong>{item.incident_priority === "urgent" ? "Insiden mendesak" : "Insiden"}</strong> · {item.checkpoint_name} · {item.office_name}</div>
            <Button variant="outline" size="sm" onClick={() => setIncident(item)}>Tindak lanjuti</Button>
          </div>)}
          {incidents.data && incidents.data.total > 5 && <Button variant="ghost" size="sm" onClick={() => {
            setFinding("incident"); setPage(1); document.getElementById("scan-history")?.scrollIntoView({ block: "start" });
          }}>Lihat semua insiden</Button>}
          {queue.length > 0 && <p className="text-sm font-medium">{queue.length} putaran perlu perhatian</p>}
          {queue.slice(0, 8).map((row) => <div key={row.id} className="flex flex-wrap items-center justify-between gap-2 border-b py-2 text-sm">
            <div><strong>{row.route_name}</strong> · {row.office_name} · {row.exceptions.map((item) => flags[item]).join(", ")}</div>
            <Button variant="outline" size="sm" onClick={() => setSelected(row.id)}>
              {row.status === "vacant" ? "Pilih petugas" : row.status === "needs_review" ? "Tinjau finalisasi" : "Tinjau putaran"}
            </Button>
          </div>)}
          {queue.length > 8 && <a href="#round-list" className="text-sm text-primary underline">Lihat daftar putaran</a>}
        </CardContent></Card>

        <Card id="round-list" className={panel}><CardHeader className="flex-row items-center gap-2">
          <span className="rounded-lg bg-indigo-100 p-2 text-indigo-800"><Route aria-hidden="true" className="size-4" /></span><CardTitle>Putaran</CardTitle>
        </CardHeader><CardContent>
          <div className="mb-3 flex flex-wrap gap-2">
            <Button size="sm" className="h-7 rounded-full text-xs" aria-pressed={!flag} variant={!flag ? "default" : "outline"} onClick={() => setFlag("")}>Semua · {rows.length}</Button>
            {(Object.keys(flags) as Flag[]).map((item) => <Button key={item} size="sm" className={cn("h-7 rounded-full text-xs", flag !== item && flagTones[item])} aria-pressed={flag === item}
              variant={flag === item ? "default" : "outline"} onClick={() => setFlag(item)}>{flags[item]} · {rows.filter((row) => row.exceptions.includes(item)).length}</Button>)}
          </div>
          {board.isPending ? <p className="text-sm">Memuat putaran…</p>
            : board.data && !visible.length && <p className={emptyPanel}><Info className="size-4 shrink-0" aria-hidden="true" />Tidak ada putaran pada filter ini.</p>}
          {!!visible.length && <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b bg-slate-100 text-xs text-slate-600 [&_th]:px-3 [&_th]:py-2"><tr><th>Rute dan lokasi</th><th>Petugas dan jadwal</th><th>Progres checkpoint</th><th>Status</th><th>Aksi</th></tr></thead>
            <tbody className="divide-y">{visible.map((row) => <tr key={row.id} className="hover:bg-slate-50 [&>td]:px-3">
              <td className="py-3"><strong>{row.route_name}</strong><br />{row.office_name} · {row.shift_name ?? "—"}</td>
              <td>{row.employee_name ?? "Belum ditugaskan"}<br /><span className="text-xs text-muted-foreground">{siteTime(row.planned_start, row.timezone)} – {siteTime(row.planned_end, row.timezone)}</span></td>
              <td>{row.scanned_count}/{row.checkpoint_total} dipindai<br /><span className="text-xs text-muted-foreground">{row.skipped_count} terlewat · {row.checkpoint_total - row.scanned_count - row.skipped_count} belum dikunjungi</span></td>
              <td><Badge variant={row.finalized_at ? "success" : "secondary"}>{statuses[row.status]}</Badge></td>
              <td><Button variant="ghost" size="sm" onClick={() => setSelected(row.id)}>Detail</Button></td>
            </tr>)}</tbody>
          </table></div>}
        </CardContent></Card>

        </div>
        <Card id="scan-history" className={panel}><CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="rounded-lg bg-teal-100 p-2 text-teal-900"><ScanLine aria-hidden="true" className="size-4" /></span><CardTitle>Riwayat Scan</CardTitle>
          </div>
          <Select aria-label="Filter temuan scan" className="w-full bg-slate-50 sm:w-56" value={finding} onChange={(event) => { setFinding(event.target.value); setPage(1); }}>
            <option value="">Semua temuan</option>{Object.entries(findingLabels).map(([id, label]) => <option value={id} key={id}>{label}</option>)}
          </Select>
        </CardHeader><CardContent>
          {scans.isPending ? <p className="text-sm">Memuat riwayat…</p>
            : scans.data && !scans.data.items.length && <p className={emptyPanel}><ScanLine className="size-4 shrink-0" aria-hidden="true" />Tidak ada scan pada filter ini.</p>}
          {!!scans.data?.items.length && <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[690px] text-left text-sm">
            <thead className="border-b bg-slate-100 text-xs text-slate-600 [&_th]:px-3 [&_th]:py-2"><tr><th>Waktu lokasi</th><th>Checkpoint</th><th>Pemindai</th><th>Geofence</th><th>Temuan</th></tr></thead>
            <tbody className="divide-y">{scans.data.items.map((item) => <tr key={item.id} className="hover:bg-slate-50 [&>td]:px-3">
              <td className="py-3">{siteTime(item.scanned_at, item.timezone)}{item.after_duty_date && <span className="block text-xs text-muted-foreground">Hari berikutnya</span>}</td>
              <td>{item.checkpoint_name}<br /><span className="text-xs text-muted-foreground">{item.checkpoint_code} · {item.office_name}</span></td>
              <td>{item.employee_name}</td>
              <td>
                <Badge variant={item.verification_status === "pending_review" ? "warning" : "secondary"}>
                  {verificationLabels[item.verification_status ?? "gps_verified"]}
                </Badge>
                <div className="text-xs text-muted-foreground">{geoLabels[item.geofence_status] ?? item.geofence_status}{item.distance_meters != null && ` · ${Math.round(item.distance_meters)} m`}</div>
                {item.has_photo && <a className="mt-1 block text-xs text-blue-700 underline" target="_blank" rel="noreferrer"
                  href={`/api/backend/${endpoints.guard.scans}/${item.id}/photo`}>Lihat foto scan</a>}
                {item.verification_status === "pending_review" && <Button variant="link" size="sm" className="px-0"
                  onClick={() => { review.reset(); setReason(""); setReviewScan(item); }}>Tinjau scan</Button>}
              </td>
              <td>{item.finding_status === "incident" ? <Button variant="ghost" size="sm" onClick={() => setIncident(item)}>Detail insiden</Button>
                : <>{findingLabels[item.finding_status] ?? item.finding_status}{item.note && <p className="max-w-xs break-words text-xs text-muted-foreground">{item.note}</p>}</>}</td>
            </tr>)}</tbody>
          </table></div>}
          <Pagination result={scans.data} page={page} onPageChange={setPage} />
        </CardContent></Card>
        <PatrolSummary client={client} key={day} day={day} office={office} shift={shift} canExport={canExport} />
      </>}
      <Dialog open={Boolean(reviewScan)} onOpenChange={(open) => { if (!open && !review.isPending) setReviewScan(undefined); }}>
        <DialogContent>
          <DialogHeader><DialogTitle>Tinjau scan checkpoint</DialogTitle>
            <DialogDescription>{reviewScan?.checkpoint_name} · {reviewScan?.employee_name}</DialogDescription>
          </DialogHeader>
          {reviewScan?.has_photo && <a className="text-sm text-blue-700 underline" target="_blank" rel="noreferrer"
            href={`/api/backend/${endpoints.guard.scans}/${reviewScan.id}/photo`}>Buka foto bukti</a>}
          <label className="grid gap-1 text-sm">Alasan keputusan
            <Textarea maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} />
          </label>
          {review.isError && <p role="alert" className="text-sm text-destructive">{review.error.message}</p>}
          <DialogFooter>
            <Button variant="outline" disabled={review.isPending || reason.trim().length < 3} onClick={() => review.mutate("reject")}>Tolak scan</Button>
            <Button disabled={review.isPending || reason.trim().length < 3} onClick={() => review.mutate("approve")}>Setujui scan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {round && <RoundDetail key={round.id} round={round} onClose={() => setSelected(undefined)} />}
      {incident && <IncidentDetail key={incident.id} incident={incident} onClose={() => setIncident(undefined)} />}
    </>}
  </div>;
}
