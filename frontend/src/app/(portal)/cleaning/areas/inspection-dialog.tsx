"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { Alert } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import type { Rubric } from "./run-settings";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { CleaningChecklistItem } from "@/lib/api/types";

export const inspectionLabels = {
  not_ready: "Belum siap inspeksi",
  pending: "Perlu diperiksa",
  awaiting_hr: "Menunggu HR",
  accepted: "Diterima",
  rework: "Perlu perbaikan",
};

export interface InspectionTask {
  id: string;
  employee_name: string;
  checklist_activity_id: string | null;
  inspection_required?: boolean;
  rubric?: Rubric | null;
  inspection_status: keyof typeof inspectionLabels;
  inspection_notes: string | null;
  rework_item_codes: string[];
  checklist_items: CleaningChecklistItem[];
  completed_item_codes: string[];
  submitted_note: string | null;
}

export function InspectionDialog({ task, area, canApprove, close }: {
  task: InspectionTask; area: string; canApprove: boolean; close: () => void;
}) {
  const [decision, setDecision] = useState<"accepted" | "rework">("accepted");
  const [failed,setFailed] = useState<string[]>([]);
  const [score, setScore] = useState("100");
  const [notes, setNotes] = useState("");
  const [phases, setPhases] = useState<string[]>([]);
  const [codes, setCodes] = useState<string[]>([]);
  const [idempotencyKey] = useState(() => crypto.randomUUID());
  const cache = useQueryClient();
  const { toast } = useToast();
  const evidence = useQuery({
    queryKey: ["cleaning", "inspection-evidence", task.id],
    queryFn: () => api.get<{ id: string; created_at: string; photo_url: string | null; has_photo: boolean;
      actor_name: string | null; payload: { photo_phase?: string } }[]>(`${endpoints.cleaning.areaAssignments}/${task.id}/activities`),
  });
  const calculated = 100 - failed.reduce((sum,code)=>sum+(task.rubric?.weights[code] ?? 0),0);
  const automaticRework = task.rubric && (calculated<task.rubric.minimum || failed.some(code=>task.rubric?.critical.includes(code)));
  const hrApproval = task.inspection_status === "awaiting_hr";
  const automatic = task.inspection_status === "pending" && !task.inspection_required;
  const canDecide = !automatic && Boolean(task.checklist_activity_id) && (task.inspection_status === "pending" || (hrApproval && canApprove));
  const save = useMutation({
    mutationFn: () => api.post<{ payload?: { decision?: string } }>(endpoints.cleaning.inspections, {
      area_assignment_id: task.id, checklist_activity_id: task.checklist_activity_id, decision,
      ...(task.rubric && {failed_codes:failed,rubric_version:task.rubric.version}),
      score: Number(score), notes: notes.trim() || null, hr_approval: hrApproval,
      rework_photo_phases: decision === "rework" ? phases : [],
      rework_item_codes: decision === "rework" ? codes : [], idempotency_key: idempotencyKey,
    }),
    onSuccess: async (result) => {
      await cache.invalidateQueries({ queryKey: ["cleaning"] });
      toast({ title: result.payload?.decision === "awaiting_hr" ? "Diajukan ke HR" : "Keputusan inspeksi tersimpan", variant: "success" });
      close();
    },
  });
  const valid = score !== "" && Number.isInteger(Number(score)) && Number(score) >= 0 && Number(score) <= 100
    && (decision === "accepted" || (notes.trim().length > 0 && (codes.length > 0 || phases.length > 0 || !task.checklist_items.length)));
  return (
    <Dialog open onOpenChange={(open) => { if (!open && !save.isPending) close(); }}>
      <DialogContent className="max-h-[85vh] overflow-y-auto">
        <DialogTitle>{automatic ? "Hasil" : "Inspeksi"} {area}</DialogTitle>
        <DialogDescription>{task.employee_name} · {automatic ? "Selesai" : inspectionLabels[task.inspection_status]}</DialogDescription>
        {task.submitted_note && <p className="text-sm">Catatan petugas · {task.submitted_note}</p>}
        {task.inspection_notes && <p className="text-sm">Catatan inspeksi · {task.inspection_notes}</p>}
        {evidence.isError && <Alert variant="destructive">Bukti foto gagal dimuat.</Alert>}
        {evidence.isPending && <p role="status">Memuat bukti foto…</p>}
        <div className="grid grid-cols-2 gap-2">
          {(["before", "after"] as const).map((phase) => {
            const label = phase === "before" ? "Sebelum" : "Sesudah";
            const photos = evidence.data?.filter((item) => item.has_photo && item.payload.photo_phase === phase) ?? [];
            const url = (item: typeof photos[number]) => item.photo_url || `/api/backend/cleaning/activities/${item.id}/photo`;
            return <section key={phase} className="rounded border p-2 text-sm">
              <h3 className="font-medium">Foto {label}</h3>
              {photos.length ? <>
                <a href={url(photos[0])} target="_blank" rel="noreferrer">
                  {/* Evidence can be served by private, deployment-specific hosts. */}
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={url(photos[0])} alt={`Bukti ${label}`} className="mt-1 h-24 w-full rounded object-cover" />
                </a>
                <details className="mt-1"><summary>Riwayat foto</summary>
                  {photos.map((item) => <a key={item.id} className="block underline" href={url(item)}
                    target="_blank" rel="noreferrer">{item.actor_name || "Petugas"} · {new Date(item.created_at).toLocaleString("id-ID")}</a>)}
                </details>
              </> : evidence.isSuccess && <p>Belum ada foto.</p>}
              {canDecide && decision === "rework" && <label className="mt-2 flex gap-2">
                <input type="checkbox" checked={phases.includes(phase)} disabled={save.isPending}
                  onChange={(event) => setPhases((current) => event.target.checked
                    ? [...current, phase] : current.filter((value) => value !== phase))} /> Ambil ulang
              </label>}
            </section>;
          })}
        </div>
        {canDecide && <label className="grid gap-1 text-sm font-medium">Keputusan
          <Select value={decision} onChange={(event) => setDecision(event.target.value === "rework" ? "rework" : "accepted")} disabled={save.isPending}>
            <option value="accepted">Terima hasil</option>
            <option value="rework">Minta perbaikan</option>
          </Select>
        </label>}
        <ul className="space-y-2 rounded-md border p-3 text-sm">
          {!task.checklist_items.length && <li>Checklist ini tidak memiliki langkah.</li>}
          {task.checklist_items.map((item) => <li key={item.code}>
            {canDecide && task.rubric && <label className="flex items-center gap-2">
              <input type="checkbox" checked={failed.includes(item.code)} disabled={save.isPending}
                onChange={event=>setFailed(event.target.checked?[...failed,item.code]:failed.filter(c=>c!==item.code))} />
              Gagal · {item.label} ({task.rubric.weights[item.code]} poin{task.rubric.critical.includes(item.code) && ", kritis"})
            </label>}
            <label className="flex items-center gap-2">
              {canDecide && decision === "rework" && <input type="checkbox" checked={codes.includes(item.code)}
                disabled={save.isPending} onChange={(event) => setCodes((current) => event.target.checked
                  ? [...current, item.code] : current.filter((code) => code !== item.code))} />}
              <span>{item.label} · {task.completed_item_codes.includes(item.code) ? "Dikerjakan" : "Belum dikerjakan"}
                {task.rework_item_codes.includes(item.code) ? " · Diminta perbaikan" : ""}</span>
            </label>
          </li>)}
        </ul>
        {canDecide && <>
          {task.rubric ? <p>Skor {calculated}/100 · Batas {task.rubric.minimum} · v{task.rubric.version}
            {automaticRework && <strong> · Perbaikan wajib</strong>}</p> : <label className="grid gap-1 text-sm font-medium">Skor inspeksi
            <Input type="number" min={0} max={100} value={score} onChange={(event) => setScore(event.target.value)} disabled={save.isPending} />
          </label>}
          <label className="grid gap-1 text-sm font-medium">{decision === "rework" ? "Alasan perbaikan" : "Catatan inspeksi"}
            <Textarea value={notes} maxLength={3000} onChange={(event) => setNotes(event.target.value)} disabled={save.isPending} />
          </label>
          {save.isError && <Alert variant="destructive">{save.error.message}</Alert>}
          <DialogFooter>
            <Button disabled={!valid || save.isPending} onClick={() => save.mutate()}>{automaticRework ? "Kirim untuk perbaikan" : "Simpan keputusan"}</Button>
          </DialogFooter>
        </>}
      </DialogContent>
    </Dialog>
  );
}
