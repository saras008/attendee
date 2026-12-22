"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { PatrolRouteAssignment, SecurityScheduleOption } from "@/lib/api/types";

type PreviewRow = {
  source_id: string; route_name: string; planned_start: string; planned_end: string;
  employee_id: string | null; already_exists: boolean; blocked_reason: string | null;
};
type Preview = { rounds: PreviewRow[]; workers: SecurityScheduleOption[]; preview_token: string };
type CopyResult = { copied: { assignment_id: string }[]; skipped: { source_id: string; route_name: string; reason: string }[] };

export function RoundPattern({ officeId, date, shiftId, timeZone }: {
  officeId: string; date: string; shiftId: string; timeZone: string;
}) {
  const [open, setOpen] = useState(false);
  return <>
    <Button variant="outline" onClick={() => setOpen(true)}>Salin pola putaran</Button>
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="max-w-2xl">
        <DialogHeader><DialogTitle>Salin pola putaran</DialogTitle>
          <DialogDescription>Salin jadwal putaran dari tanggal dan shift lain ke tanggal {date}. Tinjau jam dan petugas sebelum menyimpan. Putaran yang sudah ada tetap tersimpan.</DialogDescription>
        </DialogHeader>
        {open && <PatternForm officeId={officeId} date={date} shiftId={shiftId} timeZone={timeZone} />}
      </DialogContent>
    </Dialog>
  </>;
}

function PatternForm({ officeId, date, shiftId, timeZone }: {
  officeId: string; date: string; shiftId: string; timeZone: string;
}) {
  const client = useQueryClient();
  const [sourceDate, setSourceDate] = useState("");
  const [sourceShift, setSourceShift] = useState("");
  const [choices, setChoices] = useState<Record<string, { included: boolean; worker: string }>>({});
  const source = useQuery({
    queryKey: ["guard", "pattern-source", officeId, sourceDate],
    queryFn: async () => {
      const params = { office_id: officeId, duty_date: sourceDate };
      const [schedule, assignments] = await Promise.all([
        api.get<SecurityScheduleOption[]>(endpoints.guard.securitySchedule, { params }),
        api.get<PatrolRouteAssignment[]>(endpoints.guard.routeAssignments, { params }),
      ]);
      const names = new Map(schedule.map((row) => [row.shift_id, row.shift_name]));
      return [...new Set(assignments.flatMap((row) => row.shift_id ? [row.shift_id] : []))]
        .map((id) => ({ id, name: names.get(id) ?? "Shift lama" }));
    },
    enabled: Boolean(sourceDate),
  });
  const sourceShiftId = source.data?.some((row) => row.id === sourceShift) ? sourceShift : source.data?.[0]?.id;
  const payload = { office_id: officeId, source_date: sourceDate, source_shift_id: sourceShiftId, target_date: date, target_shift_id: shiftId };
  const preview = useMutation({
    mutationFn: () => api.post<Preview>(endpoints.guard.roundPatternPreview, payload),
    onSuccess: (data) => setChoices(Object.fromEntries(data.rounds.map((row) => [
      row.source_id, { included: !row.already_exists && !row.blocked_reason, worker: row.employee_id ?? "" },
    ]))),
  });
  const copy = useMutation({
    mutationFn: () => api.post<CopyResult>(endpoints.guard.roundPatternCopy, {
      ...payload, preview_token: preview.data?.preview_token,
      workers: Object.fromEntries(Object.entries(choices).filter(([, choice]) => choice.included)
        .map(([id, choice]) => [id, choice.worker || null])),
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["guard"] }),
  });
  const format = new Intl.DateTimeFormat("id-ID", { timeZone, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  function resetPreview() {
    preview.reset();
    copy.reset();
  }
  return <div className="space-y-4">
    <div className="flex flex-wrap items-end gap-3">
      <label className="grid gap-1 text-sm">Tanggal yang akan disalin
        <Input type="date" value={sourceDate} disabled={preview.isPending || copy.isPending} onChange={(event) => {
          setSourceDate(event.target.value); setSourceShift(""); resetPreview();
        }} />
      </label>
      <label className="grid gap-1 text-sm">Shift yang akan disalin
        <Select value={sourceShiftId ?? ""} disabled={!source.data?.length || preview.isPending || copy.isPending}
          onChange={(event) => { setSourceShift(event.target.value); resetPreview(); }}>
          {!source.data?.length && <option value="">Belum ada putaran pada tanggal ini</option>}
          {source.data?.map((row) => <option value={row.id} key={row.id}>{row.name}</option>)}
        </Select>
      </label>
      <Button variant="outline" disabled={!sourceShiftId || (date === sourceDate && shiftId === sourceShiftId) || preview.isPending || copy.isPending}
        onClick={() => { copy.reset(); preview.mutate(); }}>Pratinjau</Button>
    </div>
    {(source.error || preview.error || copy.error) && <p role="alert" className="text-sm text-destructive">
      {(source.error || preview.error || copy.error)?.message}
    </p>}
    {preview.data && !copy.data && <ul className="max-h-64 divide-y overflow-auto">
      {preview.data.rounds.map((row) => {
        const choice = choices[row.source_id];
        return <li key={row.source_id} className="grid gap-2 py-2 sm:grid-cols-2">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={choice?.included ?? false} disabled={Boolean(row.blocked_reason) || copy.isPending}
              onChange={(event) => setChoices((old) => ({ ...old, [row.source_id]: { ...choice, included: event.target.checked } }))} />
            <span><strong>{row.route_name}</strong><br />{format.format(new Date(row.planned_start))} – {format.format(new Date(row.planned_end))}</span>
          </label>
          <div><Select aria-label={`Petugas tujuan ${row.route_name}`} value={choice?.worker ?? ""} disabled={Boolean(row.blocked_reason) || copy.isPending}
            onChange={(event) => setChoices((old) => ({ ...old, [row.source_id]: { ...choice, worker: event.target.value } }))}>
            <option value="">Belum ditugaskan</option>
            {preview.data?.workers.map((worker) => <option key={worker.employee_id} value={worker.employee_id}>{worker.full_name}</option>)}
          </Select>
          {(row.blocked_reason || row.already_exists) && <p className="text-xs text-muted-foreground">{row.blocked_reason || "Pilihan awal sudah ada di tujuan."}</p>}</div>
        </li>;
      })}
    </ul>}
    {copy.data && <div role="status" className="space-y-2 text-sm">
      <p>{copy.data.copied.length} putaran disalin · {copy.data.skipped.length} dilewati</p>
      <ul className="list-inside list-disc">{copy.data.skipped.map((item) => <li key={item.source_id}>{item.route_name} · {item.reason}</li>)}</ul>
    </div>}
    <DialogFooter>
      <Button disabled={!preview.data || preview.isPending || copy.isPending || Boolean(copy.data)
        || !Object.values(choices).some((choice) => choice.included)} onClick={() => copy.mutate()}>Salin putaran terpilih</Button>
    </DialogFooter>
  </div>;
}
