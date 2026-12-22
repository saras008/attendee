"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { WeeklyPatrol } from "./weekly-patrol";
import { RoundPattern } from "./round-pattern";
import type { PatrolRoute, PatrolRouteAssignment, SecurityScheduleOption } from "@/lib/api/types";

type Duty = { id: string; shift_id: string; employee_name: string; status: string; post_name: string; planned_start: string; planned_end: string };
type Operations = {
  timezone: string;
  schedule: SecurityScheduleOption[];
  posts: { id: string; name: string }[];
  post_duties: Duty[];
  rounds: PatrolRouteAssignment[];
  attention?: Record<string, Attention[]>;
  patrol_draft_published_at?: string | null;
};
const attentionLabels = { needs_worker: "Butuh petugas", roster_changed: "Roster berubah", post_conflict: "Bentrok jaga pos" };
type Attention = keyof typeof attentionLabels;
type Mode = "round" | "post" | "replace";
const statuses = { vacant: "Belum ditugaskan", upcoming: "Terjadwal", active: "Berlangsung", ended: "Perlu ditinjau", completed: "Selesai" };
type Status = keyof typeof statuses;

export function roundStatus(round: PatrolRouteAssignment, now: number): Status {
  if (round.finalized_at) return "completed";
  if (!round.employee_id) return "vacant";
  if (round.planned_start && Date.parse(round.planned_start) > now) return "upcoming";
  if (round.planned_end && Date.parse(round.planned_end) <= now) return "ended";
  return "active";
}

function nextDay(day: string) {
  const value = new Date(day + "T00:00:00Z");
  value.setUTCDate(value.getUTCDate() + 1);
  return value.toISOString().slice(0, 10);
}

export function ShiftOperations({ officeId, date, setDate, routes, onReview, requestedRoute }: {
  officeId: string; date: string; setDate: (day: string) => void; routes: PatrolRoute[];
  onReview: (round: PatrolRouteAssignment) => void; requestedRoute?: string;
}) {
  const client = useQueryClient();
  const [shiftId, setShiftId] = useState("");
  const [filter, setFilter] = useState<Status | "post" | "attention" | "">("");
  const [mode, setMode] = useState<Mode | null>(requestedRoute ? "round" : null);
  const [target, setTarget] = useState<PatrolRouteAssignment>();
  const [worker, setWorker] = useState("");
  const [route, setRoute] = useState(requestedRoute ?? "");
  const [post, setPost] = useState("");
  const [startOverride, setStart] = useState<string>();
  const [endOverride, setEnd] = useState<string>();
  const [reason, setReason] = useState("");
  const ops = useQuery({
    queryKey: ["guard", "shift-operations", officeId, date],
    queryFn: () => api.get<Operations>(endpoints.guard.shiftOperations, { params: { office_id: officeId, duty_date: date } }),
    enabled: Boolean(officeId && date),
    refetchInterval: 30_000,
  });
  const data = ops.data;
  const shifts = [...new Map(data?.schedule.map((entry) => [entry.shift_id, entry])).values()];
  const selected = shifts.find((entry) => entry.shift_id === shiftId) ?? shifts[0];
  const effectiveShiftId = selected?.shift_id;
  const overnight = selected && (selected.crosses_midnight || selected.end_time <= selected.start_time);
  const start = startOverride ?? (selected ? `${date}T${selected.start_time.slice(0, 5)}` : "");
  const end = endOverride ?? (selected ? `${overnight ? nextDay(date) : date}T${selected.end_time.slice(0, 5)}` : "");
  const rounds = (data?.rounds ?? []).filter((row) => !effectiveShiftId || row.shift_id === effectiveShiftId || !row.shift_id);
  const duties = (data?.post_duties ?? []).filter((row) => !effectiveShiftId || row.shift_id === effectiveShiftId);
  const workers = (data?.schedule ?? []).filter((row) => row.shift_id === (target?.shift_id ?? effectiveShiftId)
    && row.employee_id !== target?.employee_id);
  const now = ops.dataUpdatedAt;
  const attentionRounds = (data?.rounds ?? []).filter((row) => data?.attention?.[row.id]?.length);
  const visibleRounds = filter === "attention" ? attentionRounds
    : rounds.filter((row) => !filter || roundStatus(row, now) === filter);
  const format = new Intl.DateTimeFormat("id-ID", { timeZone: data?.timezone, hour: "2-digit", minute: "2-digit" });
  const interval = (from: string | null, to: string | null) => from && to
    ? `${format.format(new Date(from))}–${format.format(new Date(to))}` : "—";

  const save = useMutation({
    mutationFn: async () => {
      if (mode === "replace" && target) return api.patch(endpoints.guard.routeAssignee(target.id), {
        employee_id: worker, expected_employee_id: target.employee_id, reason: reason.trim(),
      });
      const offset = new Intl.DateTimeFormat("en", { timeZone: data?.timezone, timeZoneName: "longOffset" })
        .formatToParts(new Date(`${date}T12:00:00Z`)).find((part) => part.type === "timeZoneName")?.value.slice(3) || "+00:00";
      const payload = { shift_id: effectiveShiftId, duty_date: date, planned_start: start + offset, planned_end: end + offset };
      return mode === "post"
        ? api.post(endpoints.guard.postDuties, { ...payload, office_id: officeId, post_id: post, employee_id: worker })
        : api.post(endpoints.guard.routeAssignments, { ...payload, route_id: route, employee_id: worker || null });
    },
    onSuccess: async () => {
      setMode(null);
      await Promise.all(["shift-operations", "route-assignments", "assignment-progress"].map(
        (key) => client.invalidateQueries({ queryKey: ["guard", key] }),
      ));
    },
  });

  const chooseMode = (next: Mode, round?: PatrolRouteAssignment) => {
    save.reset();
    setMode(next);
    setTarget(round);
    setWorker("");
    setReason("");
    setStart(undefined);
    setEnd(undefined);
  };

  const siteRoutes = routes.filter((row) => row.office_id === officeId);
  const canSave = mode === "replace" ? Boolean(worker && reason.trim().length >= 3)
    : Boolean(effectiveShiftId && start && end && start < end && (mode === "round" ? route : worker && post));

  return <div className="space-y-4">
    <div className="flex flex-wrap items-end gap-3">
      <label className="grid gap-1 text-sm">Tanggal tugas<Input type="date" value={date} onChange={(event) => {
        setDate(event.target.value); setMode(null); setShiftId("");
      }} /></label>
      <label className="grid gap-1 text-sm">Shift<Select value={effectiveShiftId ?? ""} onChange={(event) => {
        setShiftId(event.target.value); setMode(null);
      }}>
        {!shifts.length && <option value="">Belum ada shift sekuriti yang diterbitkan</option>}
        {shifts.map((row) => <option key={row.shift_id} value={row.shift_id}>{row.shift_name}</option>)}
      </Select></label>
      <Button disabled={!selected || !siteRoutes.length} onClick={() => chooseMode("round")}>Jadwalkan Putaran Patroli</Button>
      <Button variant="outline" disabled={!selected || !data?.posts.length} onClick={() => chooseMode("post")}>Tugaskan Jaga Pos</Button>
      {officeId && date && <WeeklyPatrol key={`${date}:${effectiveShiftId}`} officeId={officeId} date={date}
        shiftId={effectiveShiftId} shiftName={selected?.shift_name} routes={siteRoutes}
        hasPublishedDraft={Boolean(data?.patrol_draft_published_at)} />}
      {effectiveShiftId && data && date && <RoundPattern key={`${date}:${effectiveShiftId}`} officeId={officeId}
        date={date} shiftId={effectiveShiftId} timeZone={data.timezone} />}
    </div>
    {!officeId && <p className="text-sm text-muted-foreground">Pilih lokasi untuk melihat putaran dan penugasan pos.</p>}
    {officeId && date && ops.isPending && <p className="text-sm">Memuat jadwal patroli dan jaga pos…</p>}
    {ops.isError && <p role="alert" className="text-sm text-destructive">{ops.error.message}</p>}
    {data && <>
      {data.patrol_draft_published_at && <p className="text-sm text-muted-foreground">
        Roster terbit. Buka Rencana Patroli Mingguan untuk meninjau draf putaran dari jadwal terbaru.
      </p>}
      <div className="flex flex-wrap gap-2">
        <Button variant={filter === "" ? "default" : "outline"} onClick={() => setFilter("")}>Semua tugas</Button>
        <Button variant={filter === "attention" ? "default" : "outline"} onClick={() => setFilter("attention")}>
          Perlu Tindakan · {attentionRounds.length}
        </Button>
        {(Object.keys(statuses) as Status[]).map((status) =>
          <Button key={status} variant={filter === status ? "default" : "outline"} onClick={() => setFilter(status)}>
            {statuses[status]} · {rounds.filter((row) => roundStatus(row, now) === status).length}
          </Button>)}
        <Button variant={filter === "post" ? "default" : "outline"} onClick={() => setFilter("post")}>Jaga Pos · {duties.length}</Button>
      </div>
      {mode && <Card><CardContent>
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
          <h3 className="font-semibold sm:col-span-2">{mode === "replace" ? `Ubah petugas · ${target?.route_name}` : mode === "round" ? "Jadwalkan Putaran Patroli" : "Tugaskan Jaga Pos"}</h3>
          {mode === "round" && <label className="grid gap-1 text-sm">Rute<Select value={route} onChange={(event) => setRoute(event.target.value)}>
            <option value="">Pilih rute</option>{siteRoutes.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
          </Select></label>}
          {mode === "post" && <label className="grid gap-1 text-sm">Pos keamanan<Select value={post} onChange={(event) => setPost(event.target.value)}>
            <option value="">Pilih pos</option>{data.posts.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
          </Select></label>}
          <label className="grid gap-1 text-sm">Petugas<Select value={worker} onChange={(event) => setWorker(event.target.value)}>
            <option value="">{mode === "round" ? "Belum ditugaskan" : "Pilih petugas"}</option>
            {workers.map((row) => <option key={row.employee_id} value={row.employee_id}>{row.full_name}</option>)}
          </Select></label>
          {mode === "replace" ? <label className="grid gap-1 text-sm">Alasan perubahan<Input required maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /></label>
            : <>
              <label className="grid gap-1 text-sm">Waktu mulai tugas<Input required type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)} /></label>
              <label className="grid gap-1 text-sm">Waktu selesai tugas<Input required type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)} /></label>
              <p className="text-sm text-muted-foreground sm:col-span-2">Jam mengikuti zona waktu lokasi ({data.timezone}).</p>
            </>}
          {save.isError && <p role="alert" className="text-sm text-destructive sm:col-span-2">{save.error.message}</p>}
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={!canSave || save.isPending}>Simpan</Button>
            <Button type="button" variant="outline" disabled={save.isPending} onClick={() => setMode(null)}>Batal</Button>
          </div>
        </form>
      </CardContent></Card>}
      <Card><CardContent className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead><tr className="border-b"><th>Tugas</th><th>Jam</th><th>Petugas</th><th>Progres atau status</th><th>Aksi</th></tr></thead>
          <tbody className="divide-y">
            {visibleRounds.map((row) => <tr key={row.id}>
              <td className="py-3 font-medium">{row.route_name}</td><td>{interval(row.planned_start, row.planned_end)}</td>
              <td>{row.employee_name ?? "Belum ditugaskan"}</td>
              <td>
                {statuses[roundStatus(row, now)]} · {row.scanned_count}/{row.checkpoint_total} dipindai
                {data.attention?.[row.id]?.map((flag) => <div key={flag} className="font-medium text-amber-800">
                  {attentionLabels[flag]}
                </div>)}
              </td>
              <td><div className="flex flex-wrap gap-2">
                <Button variant="outline" size="sm" onClick={() => onReview(row)}>Tinjau</Button>
                {!row.finalized_at && row.shift_id && <Button variant="ghost" size="sm" onClick={() => chooseMode("replace", row)}>
                  {row.employee_id ? "Ganti petugas" : "Pilih petugas"}
                </Button>}
              </div></td>
            </tr>)}
            {(!filter || filter === "post") && duties.map((row) => <tr key={row.id}>
              <td className="py-3 font-medium">Jaga Pos · {row.post_name}</td><td>{interval(row.planned_start, row.planned_end)}</td><td>{row.employee_name}</td>
              <td>{({ assigned: "Ditugaskan", checked_in: "Hadir", checked_out: "Sudah pulang", completed: "Selesai" } as Record<string, string>)[row.status] ?? row.status}</td><td>—</td>
            </tr>)}
          </tbody>
        </table>
        {!visibleRounds.length && !((!filter || filter === "post") && duties.length) &&
          <p className="py-4 text-sm text-muted-foreground">Belum ada tugas pada pilihan ini.</p>}
      </CardContent></Card>
    </>}
  </div>;
}
