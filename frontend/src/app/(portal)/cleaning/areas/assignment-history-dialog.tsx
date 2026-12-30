"use client";

import { useQuery } from "@tanstack/react-query";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Alert } from "@/components/ui/feedback";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { timestampIn } from "@/lib/timezone";

type Event = {
  id: string; at: string; action: string; actor?: string; reason?: string; decision?: string;
  photo_phase?: string; rework_photo_phases?: string[];
  before?: string[]; after?: string[]; items?: string[];
};
type History = {
  area_name: string; timezone: string | null; standard_version: number | null; checklist_version: number;
  checklist_items: { code: string; label: string }[]; events: Event[];
};
const actions: Record<string, string> = {
  "cleaning.area_assignment_created": "Penugasan dibuat",
  "cleaning.area_assignment_replaced": "Penugasan dialihkan",
  "cleaning.area_assignment_reordered": "Urutan tugas diubah",
  "cleaning.package_members_changed": "Susunan petugas diubah",
  checklist: "Checklist dikerjakan", photo: "Foto dikirim", inspection: "Inspeksi",
};
const decisions: Record<string, string> = { accepted: "Diterima", accept: "Diterima", rework: "Minta perbaikan", awaiting_hr: "Menunggu HR" };

export function AssignmentHistoryDialog({ id, close }: { id: string; close: () => void }) {
  const history = useQuery({
    queryKey: ["cleaning", "assignment-history", id],
    queryFn: () => api.get<History>(`${endpoints.cleaning.areaAssignments}/${id}/history`),
  });
  const data = history.data;
  return <Dialog open onOpenChange={(open) => { if (!open) close(); }}>
    <DialogContent className="max-h-[85vh] overflow-y-auto">
      <DialogTitle>Riwayat penugasan dan inspeksi</DialogTitle>
      <DialogDescription>{data?.area_name ?? "Lihat perubahan petugas dan hasil inspeksi."}</DialogDescription>
      {history.isPending && <p role="status">Memuat riwayat…</p>}
      {history.isError && <Alert variant="destructive">{history.error.message}</Alert>}
      {data && <>
        <details className="rounded border p-3 text-sm"><summary className="cursor-pointer font-medium">
          Checklist versi {data.checklist_version}{data.standard_version != null ? ` · Standar versi ${data.standard_version}` : " · Checklist lokal"}
        </summary><ul className="mt-2 space-y-1">{data.checklist_items.map((item) => <li key={item.code}>{item.label}</li>)}</ul></details>
        {!data.events.length && <p className="text-sm text-muted-foreground">Belum ada aktivitas yang tercatat.</p>}
        <ol className="space-y-3">{data.events.map((event) => <li key={event.id} className="border-b pb-2 text-sm">
          <p className="font-medium">{actions[event.action] ?? event.action}{event.decision && ` · ${decisions[event.decision] ?? event.decision}`}</p>
          <p className="text-muted-foreground">{event.actor ?? "Sistem"} · {timestampIn(data.timezone).format(new Date(event.at))}</p>
          {!!event.before?.length && <p>Petugas sebelumnya · {event.before.join(", ")}</p>}
          {!!event.after?.length && <p>Petugas sesudahnya · {event.after.join(", ")}</p>}
          {!!event.items?.length && <p>{event.items.map((code) => data.checklist_items.find((item) => item.code === code)?.label ?? code).join(", ")}</p>}
          {event.photo_phase && <p>Foto {event.photo_phase === "before" ? "Sebelum" : "Sesudah"}</p>}
          {!!event.rework_photo_phases?.length && <p>Foto ulang · {event.rework_photo_phases.map((phase) => phase === "before" ? "Sebelum" : "Sesudah").join(", ")}</p>}
          {event.reason && <p>{event.reason}</p>}
        </li>)}</ol>
      </>}
    </DialogContent>
  </Dialog>;
}
