"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Paginated, PatrolAssignmentProgress, SecurityScheduleOption } from "@/lib/api/types";
import { siteTime, statuses, type Round, type Scan } from "./models";

const pointStatus = { scanned: "Dipindai", skipped: "Terlewat", missing: "Belum dikunjungi" };
const skipReasons: Record<string, string> = { not_scanned: "Tidak dipindai", access_blocked: "Akses tertutup", technical: "Kendala teknis atau QR rusak", safety: "Keselamatan", other: "Lainnya" };

export function RoundDetail({ round, onClose }: { round: Round; onClose: () => void }) {
  const client = useQueryClient();
  const [action, setAction] = useState<"assign" | "finalize">();
  const [worker, setWorker] = useState("");
  const [reason, setReason] = useState("");
  const [page, setPage] = useState(1);
  const progress = useQuery({
    queryKey: ["patrol-monitoring", "detail", round.id],
    queryFn: () => api.get<PatrolAssignmentProgress>(endpoints.guard.routeProgress(round.id)),
  });
  const history = useQuery({
    queryKey: ["patrol-monitoring", "scan-detail", round.id, page],
    queryFn: () => api.get<Paginated<Scan>>(endpoints.guard.scans, { params: { assignment_id: round.id, office_id: round.office_id, page, page_size: 10 } }),
  });
  const workers = useQuery({
    queryKey: ["patrol-monitoring", "eligible", round.office_id, round.duty_date],
    queryFn: () => api.get<SecurityScheduleOption[]>(endpoints.guard.securitySchedule, { params: { office_id: round.office_id, duty_date: round.duty_date } }),
    enabled: action === "assign",
  });
  const save = useMutation({
    mutationFn: () => action === "assign"
      ? api.patch(endpoints.guard.routeAssignee(round.id), { employee_id: worker, expected_employee_id: round.employee_id, reason: reason.trim() })
      : api.post(endpoints.guard.finalizeRoute(round.id), { preview_token: progress.data?.preview_token }),
    onSuccess: async () => {
      setAction(undefined); setWorker(""); setReason("");
      await Promise.all([client.invalidateQueries({ queryKey: ["patrol-monitoring"] }), client.invalidateQueries({ queryKey: ["guard"] })]);
    },
    onError: () => { if (action === "finalize") void progress.refetch(); },
  });
  const eligible = workers.data?.filter((item) => item.shift_id === round.shift_id && item.employee_id !== round.employee_id) ?? [];
  const finalized = Boolean(round.finalized_at || progress.data?.finalized_at);
  return <Dialog open onOpenChange={(open) => { if (!open && !save.isPending) onClose(); }}>
    <DialogContent className="max-w-2xl">
      <DialogHeader><DialogTitle>{round.route_name}</DialogTitle><DialogDescription>
        {round.office_name} · {round.shift_name ?? "Shift belum tercatat"} · {statuses[round.status]}
      </DialogDescription></DialogHeader>
      <p className="text-sm">{round.employee_name ?? "Belum ditugaskan"} · {siteTime(round.planned_start, round.timezone)} – {siteTime(round.planned_end, round.timezone)}</p>
      {finalized && <p className="text-sm">Difinalisasi {siteTime(progress.data?.finalized_at ?? round.finalized_at, round.timezone)}{round.finalized_by_name && ` oleh ${round.finalized_by_name}`}</p>}
      {progress.isPending && <p className="text-sm">Memuat progres…</p>}
      {progress.error && <p role="alert" className="text-sm text-destructive">{progress.error.message}</p>}
      {progress.data && <section className="space-y-1 text-sm"><h3 className="font-semibold">Progres checkpoint</h3>
        <ol className="list-inside list-decimal">{progress.data.checkpoints.map((point) => <li key={point.id}>
          {point.name} · {pointStatus[point.status]}{point.reason && ` · ${skipReasons[point.reason] ?? point.reason}`}{point.note && ` · ${point.note}`}
        </li>)}</ol>
      </section>}
      {!finalized && <div className="flex flex-wrap gap-2">
        {round.shift_id && <Button variant="outline" disabled={save.isPending} onClick={() => { save.reset(); setAction("assign"); }}>{round.employee_id ? "Ganti petugas" : "Pilih petugas"}</Button>}
        {round.employee_id && progress.data && <Button variant="outline" disabled={save.isPending} onClick={() => { save.reset(); setAction("finalize"); }}>Tinjau finalisasi</Button>}
      </div>}
      {action === "assign" && <div className="space-y-2 rounded-md border p-3">
        <label className="grid gap-1 text-sm">Petugas shift
          <Select value={worker} onChange={(event) => setWorker(event.target.value)} disabled={save.isPending}>
            <option value="">Pilih petugas</option>{eligible.map((item) => <option key={item.employee_id} value={item.employee_id}>{item.full_name}</option>)}
          </Select>
        </label>
        {workers.isPending && <p className="text-sm">Memuat jadwal petugas…</p>}
        {workers.data && !eligible.length && <p className="text-sm">Belum ada petugas lain yang terjadwal pada shift ini.</p>}
        {workers.error && <p role="alert" className="text-sm text-destructive">{workers.error.message}</p>}
        <label className="grid gap-1 text-sm">Alasan<Textarea maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        <Button disabled={!worker || reason.trim().length < 3 || save.isPending} onClick={() => save.mutate()}>Simpan perubahan</Button>
      </div>}
      {action === "finalize" && progress.data && !finalized && <div className="space-y-2 rounded-md border p-3 text-sm">
        <p>{progress.data.checkpoints.filter((point) => point.status === "missing").length} checkpoint belum dikunjungi akan dicatat sebagai terlewat.</p>
        <Button disabled={progress.isFetching || save.isPending} onClick={() => save.mutate()}>Konfirmasi finalisasi</Button>
      </div>}
      {save.error && <p role="alert" className="text-sm text-destructive">{save.error.message}</p>}
      {!!round.reassignment_history.length && <section className="space-y-1 text-sm"><h3 className="font-semibold">Riwayat petugas</h3>
        <ul>{round.reassignment_history.map((item) => <li key={item.changed_at}>
          {item.previous_employee_name ?? "Belum ditugaskan"} → {item.employee_name} · {siteTime(item.changed_at, round.timezone)} · {item.reason}{item.actor_name && ` · dicatat ${item.actor_name}`}
        </li>)}</ul></section>}
      <section className="space-y-1 text-sm"><h3 className="font-semibold">Riwayat pemindai</h3>
        {history.isPending && <p>Memuat scan…</p>}
        {history.error && <p role="alert" className="text-destructive">{history.error.message}</p>}
        {history.data && !history.data.items.length && <p>Belum ada scan yang tertaut.</p>}
        <ul>{history.data?.items.map((item) => <li key={item.id}>{item.checkpoint_name} · {item.employee_name} · {siteTime(item.scanned_at, item.timezone)}</li>)}</ul>
        {history.data && history.data.pages > 1 && <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Sebelumnya</Button>
          <span>{page}/{history.data.pages}</span>
          <Button size="sm" variant="outline" disabled={page >= history.data.pages} onClick={() => setPage(page + 1)}>Berikutnya</Button>
        </div>}
      </section>
    </DialogContent>
  </Dialog>;
}

export function IncidentDetail({ incident, onClose }: { incident: Scan; onClose: () => void }) {
  const client = useQueryClient();
  const [status, setStatus] = useState(incident.incident_status ?? "open");
  const [priority, setPriority] = useState(incident.incident_priority ?? "normal");
  const save = useMutation({
    mutationFn: () => api.patch(endpoints.guard.incidentTriage(incident.id), { status, priority }),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: ["patrol-monitoring"] }); onClose(); },
  });
  return <Dialog open onOpenChange={(open) => { if (!open && !save.isPending) onClose(); }}><DialogContent>
    <DialogHeader><DialogTitle>Insiden · {incident.checkpoint_name}</DialogTitle>
      <DialogDescription>{incident.office_name} · {incident.employee_name} · {siteTime(incident.scanned_at, incident.timezone)}</DialogDescription></DialogHeader>
    <p className="whitespace-pre-wrap break-words text-sm">{incident.note || "Tidak ada catatan."}</p>
    {incident.photo_url && <a className="text-sm text-primary underline" href={incident.photo_url} target="_blank" rel="noreferrer">Lihat foto bukti</a>}
    <label className="grid gap-1 text-sm">Status tindak lanjut<Select value={status} onChange={(event) => setStatus(event.target.value as typeof status)}>
      <option value="open">Terbuka</option><option value="in_progress">Ditangani</option><option value="resolved">Selesai</option>
    </Select></label>
    <label className="grid gap-1 text-sm">Prioritas<Select value={priority} onChange={(event) => setPriority(event.target.value as typeof priority)}>
      <option value="normal">Normal</option><option value="urgent">Mendesak</option>
    </Select></label>
    {save.error && <p role="alert" className="text-sm text-destructive">{save.error.message}</p>}
    <Button disabled={save.isPending} onClick={() => save.mutate()}>Simpan tindak lanjut</Button>
  </DialogContent></Dialog>;
}
