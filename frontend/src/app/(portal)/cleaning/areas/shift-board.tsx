"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { Alert } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { CleaningArea, Office } from "@/lib/api/types";
import type { BoardFocus } from "./hr-oversight";
import { RunSettings, RubricSettings } from "./run-settings";
import { AssignmentHistoryDialog } from "./assignment-history-dialog";
import { InspectionDialog, inspectionLabels, type InspectionTask } from "./inspection-dialog";
import { CleaningSiteFilter } from "./site-filter";
import { DEFAULT_TIMEZONE, formatWindow, localInput, resolveTimeZone, SITE_TIMES } from "@/lib/timezone";

interface Worker {
  id: string;
  name: string;
  shift_id: string;
  shift_name: string;
  planned_start: string;
  planned_end: string;
  on_leave: boolean;
}

interface Assignment extends InspectionTask {
  id: string;
  members?: { employee_id: string; name: string; is_lead: boolean }[];
  workers_required?: number;
  parent_area_name?: string | null;
  area_id: string;
  employee_name: string;
  employee_id: string;
  shift_id: string | null;
  planned_start: string;
  planned_end: string;
  work_status: "not_started" | "in_progress" | "completed";
  completed_required: number;
  required: number;
  sequence: number;
  run_group?: string | null; occurrence?: number;
  roster_assignment_id: string;
  replaced_at: string | null;
  replaces_assignment_id: string | null;
  on_leave: boolean;
}

interface Board {
  timezone: string;
  published: boolean;
  areas: CleaningArea[];
  workers: Worker[];
  assignments: Assignment[];
  pending_packages?: { area_id: string; shift_id: string; reason: string }[];
  floors?: { floor_id: string; name: string; shift_id: string; total: number; completed: number; status: string }[];
}

interface CopyPreview {
  plan: string;
  count: number;
  skipped: number;
  items: { area: string; employee: string; planned_start: string; planned_end: string }[];
}

function progress(item: Assignment) {
  if (item.inspection_status === "rework") return "Sedang dikerjakan";
  if (item.inspection_status === "awaiting_hr" ||
      (item.work_status === "completed" && item.inspection_required && item.inspection_status !== "accepted")) {
    return "Menunggu inspeksi";
  }
  return workLabels[item.work_status];
}

const workLabels = { not_started: "Belum dikerjakan", in_progress: "Sedang dikerjakan", completed: "Selesai" };
const todayAt = (instant: Date, timeZone: string) => new Intl.DateTimeFormat("sv-SE", {
  timeZone, year: "numeric", month: "2-digit", day: "2-digit",
}).format(instant);

export function CleaningShiftBoard({ initialOffice, focus, canApprove, monitoring = false }: {
  monitoring?: boolean;
  initialOffice: string; focus: BoardFocus | null; canApprove: boolean;
}) {
  const cache = useQueryClient();
  const { toast } = useToast();
  const [office, setOffice] = useState(initialOffice);
  const [openedAt] = useState(() => new Date());
  const [client, setClient] = useState("");
  const [floor, setFloor] = useState("");
  const [members, setMembers] = useState<string[]>([]);
  const [date, setDate] = useState(focus?.day ?? "");
  const [shift, setShift] = useState(focus?.shift ?? "");
  const [focusArea, setFocusArea] = useState(focus?.area ?? "");
  const [inspectionOnly, setInspectionOnly] = useState(false);
  const [historyId, setHistoryId] = useState("");
  const [inspection, setInspection] = useState<Assignment | null>(null);
  const [edited, setEdited] = useState<Assignment | null>(null);
  const [newWorker, setNewWorker] = useState("");
  const [sequence, setSequence] = useState("");
  const [reason, setReason] = useState("");
  const [showCopy, setShowCopy] = useState(false);
  const [sourceDate, setSourceDate] = useState("");
  const [copyPreview, setCopyPreview] = useState<CopyPreview | null>(null);
  const [area, setArea] = useState<CleaningArea | null>(null);
  const [workerId, setWorkerId] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const offices = useQuery({
    queryKey: ["shift-matrix-offices"],
    queryFn: () => api.get<Office[]>(endpoints.shiftMatrix.offices),
  });
  const site = offices.data?.find((item) => item.id === office) ?? (!client.trim() ? offices.data?.[0] : undefined);
  const configuredTimezone = site?.timezone ?? "";
  const day = date || todayAt(openedAt, resolveTimeZone(configuredTimezone));
  const boardQuery = useQuery({
    queryKey: ["cleaning", "shift-board", site?.id, day],
    enabled: Boolean(site),
    queryFn: () => api.get<Board>(endpoints.cleaning.shiftBoard, { params: { office_id: site?.id, duty_date: day } }),
    refetchInterval: 30_000,
  });
  const board = boardQuery.data;
  const timezone = resolveTimeZone(board?.timezone ?? DEFAULT_TIMEZONE);
  const offset = SITE_TIMES[timezone]?.offset ?? SITE_TIMES[DEFAULT_TIMEZONE].offset;
  const shifts = new Map(board?.workers.map((worker) => [worker.shift_id, worker.shift_name]));
  for (const assignment of board?.assignments ?? []) {
    if (assignment.shift_id && !shifts.has(assignment.shift_id)) shifts.set(assignment.shift_id, "Shift roster");
  }
  const now = boardQuery.dataUpdatedAt;
  const runningShift = board?.workers.find((entry) =>
    Date.parse(entry.planned_start) <= now && now < Date.parse(entry.planned_end))?.shift_id;
  const currentShift = shifts.has(shift) ? shift : runningShift ?? shifts.keys().next().value ?? "";
  const workers = board?.workers.filter((worker) => worker.shift_id === currentShift && !worker.on_leave) ?? [];
  const worker = workers.find((entry) => entry.id === workerId);
  const assignments = board?.assignments.filter((item) => item.shift_id === currentShift) ?? [];
  const dueInspection = assignments.filter((item) => !item.replaced_at && (item.inspection_required || item.inspection_status === "awaiting_hr") && ["pending", "awaiting_hr"].includes(item.inspection_status));
  const floorName = (area: CleaningArea) => board?.areas.find(row => row.id === area.parent_area_id)?.name || area.floor_label || "";
  const floors = Array.from(new Set(board?.areas.map(row => row.is_floor ? row.name : floorName(row)).filter(Boolean))).sort();
  const visibleAreas = board?.areas.filter((item) => !item.is_floor && (!floor || floorName(item) === floor) && (!focusArea || item.id === focusArea)
    && (!inspectionOnly || dueInspection.some((task) => task.area_id === item.id))) ?? [];
  const areasAssigned = new Set(assignments.filter((item) => !item.replaced_at).map((item) => item.area_id));
  const assign = useMutation({
    mutationFn: (payload: {
      cleaning_area_id: string; employee_id: string; shift_id: string; duty_date: string;
      planned_start: string; planned_end: string; coworker_ids?: string[];
    }) => api.post(endpoints.cleaning.publishedAssignment, payload),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ["cleaning"] });
      setArea(null);
      toast({ title: "Area ditugaskan", description: "Tugas tersedia pada checklist petugas.", variant: "success" });
    },
  });

  const updateAssignment = useMutation({
    mutationFn: (item: Assignment) => item.members?.length || members.length
      ? api.patch(`${endpoints.cleaning.publishedAssignment}/${item.id}/members`, {
        lead_employee_id: newWorker || item.employee_id,
        coworker_ids: members.filter((id) => id !== (newWorker || item.employee_id)),
        expected_employee_ids: item.members?.length ? item.members.map((entry) => entry.employee_id) : [item.employee_id],
        reason: reason.trim(),
      }) : api.patch(`${endpoints.cleaning.publishedAssignment}/${item.id}`, {
      expected_sequence: item.sequence, expected_roster_assignment_id: item.roster_assignment_id,
      sequence: Number(sequence), employee_id: newWorker || undefined,
      shift_id: newWorker ? currentShift : undefined, reason: reason.trim(),
    }),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ["cleaning"] });
      setEdited(null);
      toast({ title: "Perubahan penugasan tersimpan", variant: "success" });
    },
  });
  const copy = useMutation({
    mutationFn: (preview: boolean) => api.post<CopyPreview>(endpoints.cleaning.copyAssignments, {
      office_id: site?.id, source_date: sourceDate, target_date: day, shift_id: currentShift, preview,
      expected_plan: preview ? undefined : copyPreview?.plan,
    }),
    onSuccess: async (result, preview) => {
      if (preview) {
        setCopyPreview(result);
      } else {
        await cache.invalidateQueries({ queryKey: ["cleaning"] });
        setShowCopy(false);
        toast({ title: `${result.count} penugasan disalin`, description: `${result.skipped} dilewati.`, variant: "success" });
      }
    },
    onError: () => setCopyPreview(null),
  });
  function openEdit(item: Assignment) {
    setMembers(item.members?.map((entry) => entry.employee_id) ?? []);
    setEdited(item);
    setNewWorker("");
    setSequence(String(item.sequence));
    setReason("");
    updateAssignment.reset();
  }

  function pickWorker(id: string) {
    const entry = workers.find((item) => item.id === id);
    setWorkerId(id);
    setMembers(current => current.filter(member => member !== id));
    setStart(entry ? localInput(entry.planned_start, timezone) : "");
    setEnd(entry ? localInput(entry.planned_end, timezone) : "");
  }

  function openAssignment(row: CleaningArea) {
    assign.reset();
    setMembers([]);
    pickWorker("");
    setArea(row);
  }

  const from = worker && start === localInput(worker.planned_start, timezone) ? worker.planned_start : start + offset;
  const until = worker && end === localInput(worker.planned_end, timezone) ? worker.planned_end : end + offset;
  const validWindow = worker && new Date(from) >= new Date(worker.planned_start)
    && new Date(until) <= new Date(worker.planned_end) && new Date(from) < new Date(until);

  return (
    <Card className="gap-4 p-4">
      <div className="flex flex-wrap items-end gap-3">
        <CleaningSiteFilter client={client} setClient={setClient} site={office}
          setSite={(value) => { setOffice(value); setShift(""); setFocusArea(""); setFloor(""); }} />
        {!client.trim() && <label className="grid gap-1 text-sm font-medium">Lokasi
          <Select value={site?.id ?? ""} onChange={(event) => { setOffice(event.target.value); setFloor(""); setShift(""); setFocusArea(""); }}>
            <option value="" disabled>Pilih lokasi</option>
            {offices.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </Select>
        </label>}
        {!!floors.length && <label className="grid gap-1 text-sm">Lantai
          <Select value={floor} onChange={(event) => setFloor(event.target.value)}>
            <option value="">Semua lantai</option>
            {floors.map(name => <option key={name}>{name}</option>)}
          </Select>
        </label>}
        <label className="grid gap-1 text-sm font-medium">Tanggal tugas
          <Input type="date" value={day} onChange={(event) => { setDate(event.target.value); setShift(""); setFocusArea(""); }} />
        </label>
        <label className="grid gap-1 text-sm font-medium">Shift
          <Select value={currentShift} onChange={(event) => setShift(event.target.value)} disabled={!shifts.size}>
            <option value="" disabled>Belum ada shift</option>
            {[...shifts].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </Select>
        </label>
        {!monitoring && [1, 7].map(days => (
          <Button key={days} variant="outline" disabled={!currentShift} onClick={() => {
            const previous = new Date(`${day}T00:00:00Z`);
            previous.setUTCDate(previous.getUTCDate() - days);
            setSourceDate(previous.toISOString().slice(0, 10));
            setCopyPreview(null);
            copy.reset();
            setShowCopy(true);
          }}>{days === 1 ? "Salin dari kemarin" : "Salin dari minggu lalu"}</Button>
        ))}
        <Button variant="outline" onClick={() => boardQuery.refetch()} disabled={!site || boardQuery.isFetching}>Perbarui progres</Button>
      </div>
      {offices.isError && <Alert variant="destructive">{offices.error.message}</Alert>}
      {offices.isSuccess && !site && <Alert variant="info">{client.trim() ? "Pilih site klien untuk melihat shift." : "Belum ada lokasi penjadwalan dalam cakupan akun."}</Alert>}
      {site && boardQuery.isPending && <p className="text-sm">Memuat jadwal kebersihan…</p>}
      {boardQuery.isError && <Alert variant="destructive">{boardQuery.error.message}</Alert>}
      {board?.pending_packages?.some((item) => !currentShift || item.shift_id === currentShift) && <Alert variant="warning">
        <div className="space-y-1">
          <strong>Perlu penugasan dari pola mingguan</strong>
          <ul className="list-inside list-disc">{board.pending_packages.filter((item) => !currentShift || item.shift_id === currentShift)
            .map((item) => <li key={`${item.area_id}:${item.shift_id}`}>{board.areas.find((area) => area.id === item.area_id)?.name} · {item.reason}</li>)}</ul>
        </div>
      </Alert>}
      {board && !board.published && <Alert variant="warning">Terbitkan jadwal kebersihan pada tanggal ini melalui Penjadwalan Shift.</Alert>}
      {board?.published && !currentShift && <Alert variant="info">Belum ada petugas kebersihan terjadwal dalam cakupan tim pada tanggal ini.</Alert>}
      {board && currentShift && (
        <>
          <p className="text-sm text-muted-foreground">
            {workers.length} petugas tersedia · {areasAssigned.size} area ditugaskan · {board.areas.filter((item) => !item.is_floor).length - areasAssigned.size} area tanpa penugasan dalam cakupan
          </p>
          {!!board.floors?.length && <div className="flex flex-wrap gap-2">
            {board.floors.filter((item) => item.shift_id === currentShift && (!floor || item.name === floor)).map((item) =>
              <Badge key={item.floor_id} variant={item.status === "completed" ? "success" : "outline"}>
                {item.name} · {item.completed}/{item.total} area selesai{item.status === "pending" ? " · Menunggu inspeksi" : ""}
              </Badge>)}
          </div>}
          <div className="flex flex-wrap gap-2">
            {monitoring && <Button variant={inspectionOnly ? "default" : "outline"} aria-pressed={inspectionOnly}
              onClick={() => { setInspectionOnly(!inspectionOnly); setFocusArea(""); }}>
              Perlu diperiksa · {dueInspection.length}
            </Button>}
            {focusArea && <Button variant="outline" onClick={() => setFocusArea("")}>Tampilkan semua area</Button>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[42rem] text-left text-sm">
              <caption className="sr-only">Penugasan area pada shift terbit</caption>
              <thead className="border-b text-muted-foreground">
                <tr><th className="p-2">Area</th><th className="p-2">Penugasan</th><th className="p-2">Progres checklist</th>{!monitoring && <th className="p-2">Aksi</th>}</tr>
              </thead>
              <tbody className="divide-y">
                {visibleAreas.map((row) => {
                  const duties = assignments.filter((item) => item.area_id === row.id);
                  const active = duties.filter((item) => !item.replaced_at);
                  return (
                    <tr key={row.id} className="align-top">
                      <th scope="row" className="p-2 text-left font-medium">{row.name}<span className="block text-xs text-muted-foreground">{floorName(row) || "—"}</span></th>
                      <td className="p-2">
                        {!active.length && <Badge variant="warning">Belum ditugaskan</Badge>}
                        {duties.map((item) => <div key={item.id} className="mb-2">
                          <p>{item.employee_name}{item.members?.length ? " · Penanggung jawab" : ""}{item.on_leave && " · Berhalangan"}
                            {item.replaced_at ? " · Dialihkan" : item.replaces_assignment_id ? " · Petugas pengganti" : ""}</p>
                          {item.members?.some((member) => !member.is_lead) && <p className="text-xs">{item.members.filter((member) => !member.is_lead).map((member) => member.name).join(", ")}</p>}
                          {!!item.members?.length && item.members.length < (item.workers_required ?? 1) &&
                            <Badge variant="warning">Kurang {item.workers_required! - item.members.length} petugas</Badge>}
                          <p className="text-xs text-muted-foreground">Urutan {item.sequence}{item.run_group && " · Pelaksanaan " + ((item.occurrence ?? 0)+1)}</p>
                          <p className="text-xs text-muted-foreground">{formatWindow(item.planned_start, item.planned_end, timezone)}</p>
                        </div>)}
                      </td>
                      <td className="p-2">
                        {!duties.length && <span className="text-muted-foreground">—</span>}
                        {duties.map((item) => <div key={item.id} className="mb-2">
                          <Badge variant={progress(item) === "Selesai" ? "success" : "secondary"}>{progress(item)}</Badge>
                          {!item.replaced_at && progress(item) !== "Selesai" && Date.parse(item.planned_end) < now && <Badge variant="warning">Terlambat</Badge>}
                          {item.inspection_status === "rework" && <Badge variant="warning">Perlu perbaikan</Badge>}
                          <p className="text-xs text-muted-foreground">{item.completed_required}/{item.required} wajib</p>
                          {item.inspection_status === "awaiting_hr" && <p className="text-xs">{inspectionLabels.awaiting_hr}</p>}
                          <Button variant="ghost" size="sm" onClick={() => setHistoryId(item.id)}>Riwayat</Button>
                          {monitoring && !!item.checklist_activity_id && <Button variant="ghost" size="sm" onClick={() => setInspection(item)}>
                            {(item.inspection_required && item.inspection_status === "pending") || (item.inspection_status === "awaiting_hr" && canApprove)
                              ? "Periksa hasil" : "Lihat hasil"}
                          </Button>}
                        </div>)}
                      </td>
                      {!monitoring && <td className="p-2">
                        {active.map((item) => <Button key={item.id} size="sm" variant="ghost" onClick={() => openEdit(item)}>
                          {item.members?.length ? "Kelola petugas" : `Ubah tugas ${item.employee_name}`}
                        </Button>)}
                        {active.filter(item=>!item.run_group && item.work_status==="not_started").map(item=><RunSettings key={item.id} task={item} />)}
                        {active.filter(item=>item.work_status==="not_started" && item.checklist_items?.length).map(item=><RubricSettings key={item.id+":"+item.rubric?.version} task={item} />)}
                        {!active.length && <Button size="sm" disabled={!workers.length} onClick={() => openAssignment(row)}>
                          Tugaskan
                        </Button>}</td>}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {!visibleAreas.length && <p className="text-sm text-muted-foreground">Tidak ada area pada pilihan ini.</p>}
        </>
      )}
      {historyId && <AssignmentHistoryDialog key={historyId} id={historyId} close={() => setHistoryId("")} />}
      {inspection && <InspectionDialog key={inspection.id} task={inspection}
        area={board?.areas.find((item) => item.id === inspection.area_id)?.name ?? "area"}
        canApprove={canApprove} close={() => setInspection(null)} />}
      <Dialog open={Boolean(edited)} onOpenChange={(open) => { if (!open && !updateAssignment.isPending) setEdited(null); }}>
        <DialogContent>
          <DialogTitle>Ubah penugasan area</DialogTitle>
          <DialogDescription>{edited?.employee_name} · {day}. Riwayat checklist tetap tercatat pada petugas yang mengerjakannya.</DialogDescription>
          {(!members.length || !!edited?.members?.length) && <label className="grid gap-1 text-sm font-medium">Petugas pengganti
            <Select value={newWorker} onChange={(event) => setNewWorker(event.target.value)}>
              <option value="">Pertahankan petugas saat ini</option>
              {workers.filter((item) => item.id !== edited?.employee_id).map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </Select>
          </label>}
          {edited && (!newWorker || !!edited.members?.length) && <WorkerChecks workers={workers} previous={edited.members}
            excluded={newWorker || edited.employee_id} selected={members} onChange={setMembers} />}
          {!edited?.members?.length && !members.length && <label className="grid gap-1 text-sm font-medium">Urutan tugas
            <Input type="number" min={0} max={1000} value={sequence} onChange={(event) => setSequence(event.target.value)} />
          </label>}
          <label className="grid gap-1 text-sm font-medium">Alasan
            <Textarea value={reason} maxLength={500} onChange={(event) => setReason(event.target.value)} />
          </label>
          {updateAssignment.isError && <Alert variant="destructive">{updateAssignment.error.message}</Alert>}
          <DialogFooter>
            <Button disabled={!edited || updateAssignment.isPending || reason.trim().length < 3 || !sequence ||
              !Number.isInteger(Number(sequence)) || Number(sequence) < 0 || Number(sequence) > 1000}
              onClick={() => { if (edited) updateAssignment.mutate(edited); }}>Simpan perubahan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={showCopy} onOpenChange={(open) => { if (!open && !copy.isPending) setShowCopy(false); }}>
        <DialogContent>
          <DialogTitle>Salin penugasan area</DialogTitle>
          <DialogDescription>{site?.name} · {shifts.get(currentShift)} · Tujuan {day}. Penugasan yang sudah ada dipertahankan.</DialogDescription>
          <label className="grid gap-1 text-sm font-medium">Tanggal sumber
            <Input type="date" value={sourceDate} disabled={copy.isPending}
              onChange={(event) => { setSourceDate(event.target.value); setCopyPreview(null); copy.reset(); }} />
          </label>
          {copy.isError && <Alert variant="destructive">{copy.error.message}</Alert>}
          {copyPreview && <div className="space-y-2 text-sm">
            <p>{copyPreview.count} siap disalin · {copyPreview.skipped} dilewati</p>
            <ul className="max-h-56 list-disc overflow-auto pl-5">
              {copyPreview.items.map((item) => <li key={`${item.area}-${item.employee}-${item.planned_start}`}>
                {item.area} · {item.employee} · {formatWindow(item.planned_start, item.planned_end, timezone)}
              </li>)}
            </ul>
          </div>}
          <DialogFooter>
            <Button variant="outline" disabled={!sourceDate || sourceDate >= day || copy.isPending}
              onClick={() => copy.mutate(true)}>Lihat pratinjau</Button>
            <Button disabled={!copyPreview?.count || copy.isPending} onClick={() => copy.mutate(false)}>Salin penugasan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={Boolean(area)} onOpenChange={(open) => { if (!open && !assign.isPending) setArea(null); }}>
        <DialogContent>
          <DialogTitle>Tugaskan {area?.name}</DialogTitle>
          <DialogDescription>{site?.name} · {day} · {shifts.get(currentShift)}</DialogDescription>
          <label className="grid gap-1 text-sm font-medium">Petugas
            <Select value={workerId} onChange={(event) => pickWorker(event.target.value)} disabled={assign.isPending}>
              <option value="">Pilih petugas</option>
              {workers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </label>
          {worker && <WorkerChecks workers={workers} excluded={worker.id} selected={members} onChange={setMembers} />}
          {worker && <div className="grid gap-2 sm:grid-cols-2">
            <label className="grid gap-1 text-sm font-medium">Mulai ({SITE_TIMES[timezone]?.label ?? "waktu lokasi"})
              <Input type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)} />
            </label>
            <label className="grid gap-1 text-sm font-medium">Selesai ({SITE_TIMES[timezone]?.label ?? "waktu lokasi"})
              <Input type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)} />
            </label>
          </div>}
          {worker && !validWindow && <Alert variant="warning">Gunakan rentang waktu di dalam jam shift petugas.</Alert>}
          {assign.isError && <Alert variant="destructive">{assign.error.message}</Alert>}
          <DialogFooter>
            <Button disabled={!area || !worker || !validWindow || assign.isPending} onClick={() => {
              if (area && worker && validWindow) assign.mutate({
                cleaning_area_id: area.id, employee_id: worker.id, shift_id: worker.shift_id,
                duty_date: day, planned_start: from, planned_end: until,
                ...(members.some((id) => id !== worker.id) ? { coworker_ids: members.filter((id) => id !== worker.id) } : {}),
              });
            }}>{assign.isPending ? "Menyimpan…" : "Simpan penugasan"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}


function WorkerChecks({ workers, previous = [], excluded, selected, onChange }: {
  previous?: Assignment["members"]; workers: Worker[]; excluded: string; selected: string[]; onChange: (ids: string[]) => void;
}) {
  const choices = [
    ...workers.map((worker) => ({ id: worker.id, name: worker.name, available: true })),
    ...previous.filter((person) => !workers.some((worker) => worker.id === person.employee_id))
      .map((person) => ({ id: person.employee_id, name: person.name, available: false })),
  ];
  return <fieldset className="max-h-44 space-y-1 overflow-auto rounded border p-2">
    <legend className="text-sm font-medium">Petugas lain di area ini</legend>
    {choices.filter((item) => item.id !== excluded).map((item) => <label key={item.id} className="flex gap-2 text-sm">
      <input type="checkbox" disabled={!item.available && !selected.includes(item.id)} checked={selected.includes(item.id)}
        onChange={(event) => onChange(event.target.checked ? [...selected, item.id] : selected.filter((id) => id !== item.id))} />
      {item.name}{!item.available && " · Tidak tersedia"}
    </label>)}
  </fieldset>;
}
