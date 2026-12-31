import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import type { ShiftMatrixResponse } from "@/lib/api/types";
import { localInput, siteInstant, timestampIn, zoneLabel } from "@/lib/timezone";
import { monday } from "./calendar-period";

type Relief = {
  status: string;
  intervals: { employee_id: string; employee_name: string; actual_start: string | null; actual_end: string | null }[];
  gap_minutes: number;
  overlap_minutes: number;
  covered_minutes: number;
};
type Props = {
  duty: { id: string; employee_id: string; planned_start: string; planned_end: string };
  scope: string; office: string; day: string; zone: string; line: string;
};
const labels: Record<string, string> = {
  pending: "Menunggu penerima", submitted: "Menunggu penerima", requested: "Menunggu penerima",
  accepted: "Diterima", received: "Diterima", completed: "Selesai", cancelled: "Perlu koreksi", rejected: "Ditolak",
};

export function ReliefEditor({ duty, scope, office, day, zone, line }: Props) {
  const cache = useQueryClient();
  const [page, setPage] = useState(1);
  const [replacement, setReplacement] = useState("");
  const [reason, setReason] = useState("");
  const [start, setStart] = useState("");
  const url = `roster/assignments/${duty.id}/relief`;
  const record = useQuery({
    queryKey: ["bko", scope, office, url],
    queryFn: () => api.get<Relief | null>(url),
    retry: false, gcTime: 0, staleTime: 0,
  });
  const active = Date.parse(duty.planned_start) <= record.dataUpdatedAt && record.dataUpdatedAt < Date.parse(duty.planned_end);
  const canEdit = record.isSuccess && !record.data && active;
  const params = { office_id: office, week_start: monday(day), page, page_size: 20, service_line: line };
  const team = useQuery({
    queryKey: ["shift-matrix", scope, "relief", params],
    enabled: canEdit,
    queryFn: () => api.get<ShiftMatrixResponse>("shift-matrix", { params }),
  });
  const members = team.isSuccess ? team.data.rows.filter(row => row.employee_id !== duty.employee_id) : [];
  const instant = siteInstant(start, zone);
  const valid = instant !== null && instant > Date.parse(duty.planned_start) && instant < Date.parse(duty.planned_end);
  const submit = useMutation({
    mutationFn: (time: number) => api.post<Relief>(url, {
      replacement_employee_id: replacement, planned_start: new Date(time).toISOString(), reason: reason.trim(),
    }),
    onSuccess: saved => cache.setQueryData(["bko", scope, office, url], saved),
    onSettled: async () => {
      await Promise.all(["bko", "shift-matrix", "reports"].map(key => cache.invalidateQueries({ queryKey: [key] })));
    },
  });
  const formatter = timestampIn(zone);
  return <div className="space-y-2 rounded-lg border p-3">
    <p className="font-medium">Satu kebutuhan · {formatter.format(new Date(duty.planned_start))} – {formatter.format(new Date(duty.planned_end))} {zoneLabel(zone)}</p>
    <p>Interval kedua petugas dicatat terpisah. Penerima perlu mencatat kehadiran dan menerima serah terima.</p>
    <Button size="sm" variant="outline" disabled={record.isFetching || submit.isPending}
      onClick={() => record.refetch()}>Perbarui serah terima</Button>
    {record.isError && <Alert variant="destructive">{record.error.message}</Alert>}
    {record.isSuccess && record.data && <>
      <p>Status · {labels[record.data.status] ?? record.data.status}</p>
      {record.data.intervals.map((entry, index) => <p key={index}>
        {entry.employee_name} · {entry.actual_start ? formatter.format(new Date(entry.actual_start)) : "Belum masuk"}
        {entry.actual_start && " – " + (entry.actual_end ? formatter.format(new Date(entry.actual_end)) : "Belum selesai")}
      </p>)}
      <p>Terisi {record.data.covered_minutes} menit · Kosong {record.data.gap_minutes} menit · Tumpang tindih {record.data.overlap_minutes} menit</p>
    </>}
    {record.isSuccess && !record.data && !active && <p>Pergantian hanya tersedia saat shift berjalan.</p>}
    {submit.isError && <Alert variant="destructive">{submit.error.message}</Alert>}
    {canEdit && <fieldset disabled={submit.isPending || team.isFetching || record.isFetching} className="space-y-2">
      <p>Pilih petugas satu tim di lokasi ini. Lintas lokasi dan lembur memerlukan persetujuan terpisah.</p>
      {team.isError && <Alert variant="destructive">Daftar tim gagal dimuat.</Alert>}
      <Select aria-label="Penerima serah terima" value={replacement} onChange={event => setReplacement(event.target.value)}>
        <option value="">Pilih penerima</option>
        {members.map(member => <option key={member.employee_id} value={member.employee_id}>
          {member.full_name} · {member.employee_number}
        </option>)}
      </Select>
      {team.data && team.data.pages > 1 && <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" disabled={page === 1} onClick={() => { setPage(page - 1); setReplacement(""); }}>Sebelumnya</Button>
        <span>{page} / {team.data.pages}</span>
        <Button variant="outline" size="sm" disabled={page >= team.data.pages} onClick={() => { setPage(page + 1); setReplacement(""); }}>Berikutnya</Button>
      </div>}
      <label className="block">Rencana mulai penerima ({zoneLabel(zone)})
        <input className="ml-2 rounded-md border p-2" type="datetime-local" value={start}
          min={localInput(duty.planned_start, zone)} max={localInput(duty.planned_end, zone)}
          onChange={event => setStart(event.target.value)} />
      </label>
      {start && !valid && <p role="alert">Pilih waktu di dalam shift sebelum jam selesai.</p>}
      <Textarea aria-label="Alasan pergantian" maxLength={300} placeholder="Alasan pergantian (3–300 karakter)"
        value={reason} onChange={event => setReason(event.target.value)} />
      <Button disabled={!valid || !members.some(row => row.employee_id === replacement) || reason.trim().length < 3}
        onClick={() => { if (valid) submit.mutate(instant); }}>Ajukan serah terima</Button>
    </fieldset>}
  </div>;
}
