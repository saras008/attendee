"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { PatrolRoute } from "@/lib/api/types";

type Rule = { route_id: string; offset_minutes: number; duration_minutes: number };
type Round = {
  id: string; route_name: string; shift_name: string; duty_date: string; planned_start: string; planned_end: string;
  already_exists: boolean; blocked_reason: string | null; employee_id: string | null;
  workers: { id: string; name: string }[];
  conflicts?: string[];
};
type Week = { rounds: Round[]; days_without_shift: string[]; timezone: string; preview_token: string; draft_published_at?: string | null };
type Result = { created: unknown[]; skipped: { id: string; route_name?: string; reason: string }[] };
type Revision = { id: number; effective_from: string | null; created_at: string | null; round_count: number; author: string | null; rounds: Rule[] };
type Summary = { office_name: string; shifts: { shift_id: string | null; shift_name: string; assigned: number;
  vacant: number; reassigned: number; missed: number }[] };
type Choice = { include: boolean; worker: string };

function mondayFor(date: string) {
  const day = new Date(date + "T00:00:00Z");
  day.setUTCDate(day.getUTCDate() - (day.getUTCDay() + 6) % 7);
  return day.toISOString().slice(0, 10);
}

export function WeeklyPatrol({ officeId, date, shiftId, shiftName, routes, hasPublishedDraft }: {
  officeId: string; date: string; shiftId?: string; shiftName?: string; routes: PatrolRoute[]; hasPublishedDraft?: boolean;
}) {
  const [open, setOpen] = useState(false);
  return <>
    <Button variant="outline" onClick={() => setOpen(true)}>Rencana Patroli Mingguan</Button>
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="max-h-[90vh] max-w-4xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Rencana Patroli Mingguan</DialogTitle>
          <DialogDescription>Atur pola untuk shift yang dipilih, lalu tinjau putaran dari semua pola di lokasi ini untuk satu minggu.</DialogDescription>
        </DialogHeader>
        {open && <WeeklyForm officeId={officeId} date={date} shiftId={shiftId} shiftName={shiftName} routes={routes} hasPublishedDraft={hasPublishedDraft} />}
      </DialogContent>
    </Dialog>
  </>;
}

function WeeklyForm({ officeId, date, shiftId, shiftName, routes, hasPublishedDraft }: {
  officeId: string; date: string; shiftId?: string; shiftName?: string; routes: PatrolRoute[]; hasPublishedDraft?: boolean;
}) {
  const client = useQueryClient();
  const [effectiveFrom, setEffectiveFrom] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const params = { office_id: officeId, shift_id: shiftId };
  const patternKey = ["guard", "weekly-pattern", officeId, shiftId, effectiveFrom];
  const history = useQuery({
    queryKey: ["guard", "weekly-pattern-history", officeId, shiftId],
    queryFn: () => api.get<Revision[]>(endpoints.guard.weeklyPatternHistory, { params }),
    enabled: Boolean(shiftId && showHistory),
  });
  const pattern = useQuery({
    queryKey: patternKey,
    queryFn: () => api.get<{ rounds: Rule[] }>(endpoints.guard.weeklyPattern, {
      params: { ...params, as_of: effectiveFrom || undefined },
    }),
    enabled: Boolean(shiftId),
  });
  const [draft, setDraft] = useState<Rule[]>();
  const [weekStart, setWeekStart] = useState(mondayFor(date));
  const [choices, setChoices] = useState<Record<string, Choice>>({});
  const rules = draft ?? pattern.data?.rounds ?? [];
  const payload = { office_id: officeId, week_start: weekStart };
  const summary = useQuery({
    queryKey: ["guard", "weekly-patrol-summary", officeId, weekStart],
    queryFn: () => api.get<Summary>(endpoints.guard.weeklyPatrolSummary, { params: payload }),
    enabled: Boolean(weekStart && mondayFor(weekStart) === weekStart),
  });
  const preview = useMutation({
    mutationFn: () => api.post<Week>(endpoints.guard.weeklyPatrolPreview, payload),
    onSuccess: (data) => setChoices(Object.fromEntries(data.rounds.map((row) => [
      row.id, { include: !row.already_exists && !row.blocked_reason, worker: row.employee_id ?? "" },
    ]))),
  });
  const loadedDraft = useRef(false);
  const { mutate: loadPreview } = preview;
  useEffect(() => {
    if (hasPublishedDraft && !loadedDraft.current) {
      loadedDraft.current = true;
      loadPreview();
    }
  }, [hasPublishedDraft, loadPreview]);

  const apply = useMutation({
    mutationFn: () => api.post<Result>(endpoints.guard.weeklyPatrolApply, {
      ...payload, preview_token: preview.data?.preview_token,
      workers: Object.fromEntries(Object.entries(choices).filter(([, row]) => row.include)
        .map(([id, row]) => [id, row.worker || null])),
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["guard"] }),
  });
  const savePattern = useMutation({
    mutationFn: () => api.put<{ rounds: Rule[] }>(endpoints.guard.weeklyPattern, { rounds: rules, effective_from: effectiveFrom || null }, { params }),
    onSuccess: (data) => {
      client.setQueryData(patternKey, data);
      void client.invalidateQueries({ queryKey: ["guard", "weekly-pattern-history", officeId, shiftId] });
      setDraft(undefined);
      preview.reset();
      apply.reset();
    },
  });
  const busy = savePattern.isPending || preview.isPending || apply.isPending;
  const format = new Intl.DateTimeFormat("id-ID", {
    timeZone: preview.data?.timezone, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  });
  function changeRule(index: number, patch: Partial<Rule>) {
    setDraft(rules.map((rule, position) => position === index ? { ...rule, ...patch } : rule));
  }
  return <div className="space-y-5">
    {shiftId ? <section className="space-y-3" aria-label="Pola putaran">
      <h3 className="font-semibold">Pola putaran · {shiftName}</h3>
      <p className="text-sm text-muted-foreground">Tambahkan satu baris untuk setiap putaran. Jika shift mulai pukul 22.00, isi 180 menit untuk putaran pukul 01.00.</p>
      <label className="block max-w-xs text-sm">Berlaku mulai tanggal
        <Input type="date" value={effectiveFrom} disabled={busy} onChange={(event) => setEffectiveFrom(event.target.value)} />
      </label>
      <p className="text-sm text-muted-foreground">Kosongkan untuk mulai hari ini. Putaran yang sudah tersimpan tetap mengikuti jadwalnya.</p>
      {pattern.isPending && <p className="text-sm">Memuat pola putaran…</p>}
      {rules.map((rule, index) => <div key={index} className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]">
        <label className="text-sm">Rute putaran {index + 1}
          <Select value={rule.route_id} disabled={busy} onChange={(event) => changeRule(index, { route_id: event.target.value })}>
            <option value="">Pilih rute</option>
            {rule.route_id && !routes.some((route) => route.id === rule.route_id) && <option value={rule.route_id}>Rute perlu diganti</option>}
            {routes.map((route) => <option key={route.id} value={route.id}>{route.name}</option>)}
          </Select>
        </label>
        <label className="text-sm">Menit sejak shift mulai
          <Input type="number" min={0} max={1439} value={Number.isNaN(rule.offset_minutes) ? "" : rule.offset_minutes} disabled={busy}
            onChange={(event) => changeRule(index, { offset_minutes: event.target.value === "" ? NaN : Number(event.target.value) })} />
        </label>
        <label className="text-sm">Durasi (menit)
          <Input type="number" min={1} max={1440} value={Number.isNaN(rule.duration_minutes) ? "" : rule.duration_minutes} disabled={busy}
            onChange={(event) => changeRule(index, { duration_minutes: event.target.value === "" ? NaN : Number(event.target.value) })} />
        </label>
        <Button variant="outline" aria-label={`Hapus aturan putaran ${index + 1}`} disabled={busy}
          onClick={() => setDraft(rules.filter((_, position) => position !== index))}>Hapus</Button>
      </div>)}
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" disabled={busy || !pattern.data || !routes.length || rules.length >= 12}
          onClick={() => setDraft([...rules, { route_id: "", offset_minutes: 0, duration_minutes: 30 }])}>Tambah Aturan Putaran</Button>
        <Button disabled={busy || !draft || rules.some((rule) => !rule.route_id || !Number.isInteger(rule.offset_minutes)
          || rule.offset_minutes < 0 || rule.offset_minutes >= 1440 || !Number.isInteger(rule.duration_minutes)
          || rule.duration_minutes < 1 || rule.duration_minutes > 1440)} onClick={() => savePattern.mutate()}>Simpan Revisi Pola</Button>
        <Button variant="ghost" onClick={() => setShowHistory(!showHistory)}
          aria-expanded={showHistory}>{showHistory ? "Tutup Riwayat Revisi" : "Riwayat Revisi"}</Button>
      </div>
      {showHistory && <div className="text-sm">
        {history.isPending ? <p>Memuat riwayat…</p> : history.isError ? <p role="alert">{history.error.message}</p>
          : history.data?.length ? <ul className="divide-y">
            {history.data.map((row) => <li key={row.id} className="py-2">
              <details>
                <summary className="cursor-pointer">
                  {row.effective_from ? `Berlaku ${row.effective_from}` : "Pola awal"} · {row.round_count} aturan putaran
                  {row.author && ` · ${row.author}`}
                  {row.created_at && ` · Disimpan ${format.format(new Date(row.created_at))}`}
                </summary>
                {row.rounds.length ? <ul className="list-inside list-disc pl-3">
                  {row.rounds.map((rule) => <li key={`${rule.route_id}:${rule.offset_minutes}:${rule.duration_minutes}`}>
                    {routes.find((route) => route.id === rule.route_id)?.name ?? "Rute lama"} ·
                    menit ke-{rule.offset_minutes} · durasi {rule.duration_minutes} menit
                  </li>)}
                </ul> : <p>Pola ini tidak menambahkan putaran baru untuk shift tersebut.</p>}
              </details>
            </li>)}
          </ul> : <p>Belum ada revisi pola.</p>}
      </div>}
      {savePattern.isSuccess && !draft && <p role="status" className="text-sm">Pola tersimpan.</p>}
    </section> : <p className="text-sm text-muted-foreground">Pilih tanggal dengan shift terbit di Shift Ini untuk mengatur pola shift tersebut.</p>}
    <section className="space-y-3 border-t pt-4" aria-label="Pratinjau mingguan">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm">Awal minggu (Senin)
          <Input type="date" value={weekStart} disabled={busy} onChange={(event) => {
            setWeekStart(event.target.value); preview.reset(); apply.reset();
          }} />
        </label>
        <Button variant="outline" disabled={busy || Boolean(draft) || !weekStart || mondayFor(weekStart) !== weekStart}
          onClick={() => { apply.reset(); preview.mutate(); }}>Pratinjau Minggu</Button>
      </div>
      {(pattern.error || savePattern.error || preview.error || apply.error) && <p role="alert" className="text-sm text-destructive">
        {(pattern.error || savePattern.error || preview.error || apply.error)?.message}
      </p>}
      {preview.data && !apply.data && <>
        {preview.data.draft_published_at && <p className="text-sm font-medium">Draf berdasarkan jadwal shift terbit.</p>}
        {!preview.data.rounds.length && <p className="text-sm">Belum ada putaran dari pola dan shift terbit pada minggu ini.</p>}
        {preview.data.days_without_shift.length > 0 && <p className="text-sm text-muted-foreground">
          Tanpa jadwal sekuriti terbit {preview.data.days_without_shift.join(", ")}.
        </p>}
        <ul className="max-h-80 divide-y overflow-y-auto">
          {preview.data.rounds.map((row) => {
            const choice = choices[row.id];
            const blocked = busy || Boolean(draft) || Boolean(row.blocked_reason) || row.already_exists;
            return <li key={row.id} className="grid gap-2 py-2 sm:grid-cols-2">
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={choice?.include ?? false} disabled={blocked} onChange={(event) =>
                  setChoices({ ...choices, [row.id]: { ...choice, include: event.target.checked } })} />
                <span><strong>{row.route_name} · {row.shift_name}</strong><br />
                  {format.format(new Date(row.planned_start))} – {format.format(new Date(row.planned_end))}</span>
              </label>
              {row.already_exists || row.blocked_reason ? <p className="text-sm">{row.already_exists ? "Putaran sudah ada" : row.blocked_reason}</p>
                : <div><Select aria-label={`Petugas ${row.route_name} ${format.format(new Date(row.planned_start))}`}
                  disabled={blocked} value={choice?.worker ?? ""} onChange={(event) =>
                    setChoices({ ...choices, [row.id]: { ...choice, worker: event.target.value } })}>
                  <option value="">Butuh petugas</option>
                  {row.workers.map((worker) => <option value={worker.id} key={worker.id}>{worker.name}</option>)}
                </Select>
                  {row.conflicts?.map((reason) => <p key={reason} className="mt-1 text-xs text-muted-foreground">{reason}</p>)}
                </div>}
            </li>;
          })}
        </ul>
        <Button disabled={busy || Boolean(draft) || !Object.values(choices).some((choice) => choice.include)}
          onClick={() => apply.mutate()}>Simpan Putaran Terpilih</Button>
      </>}
      {apply.data && <div role="status" className="text-sm">
        <p>{apply.data.created.length} putaran disimpan · {apply.data.skipped.length} dilewati</p>
        {apply.data.skipped.length > 0 && <ul className="list-inside list-disc">
          {apply.data.skipped.map((row) => <li key={row.id}>{row.route_name ? `${row.route_name} · ` : ""}{row.reason}</li>)}
        </ul>}
      </div>}
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">Ringkasan Putaran Tersimpan</summary>
        {summary.isPending && summary.fetchStatus !== "idle" ? <p className="mt-2">Memuat ringkasan…</p>
          : summary.isError ? <p className="mt-2" role="alert">{summary.error.message}</p>
          : summary.data?.shifts?.length ? <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left">
              <caption className="pb-2 text-left">{summary.data.office_name} · Minggu mulai {weekStart}</caption>
              <thead><tr><th>Shift</th><th>Terisi</th><th>Kosong</th><th>Petugas diganti</th><th>Terlewat</th></tr></thead>
              <tbody className="divide-y">{summary.data.shifts.map((row) => <tr key={row.shift_id ?? "no-shift"}>
                <th scope="row" className="py-2">{row.shift_name}</th><td>{row.assigned}</td><td>{row.vacant}</td>
                <td>{row.reassigned}</td><td>{row.missed}</td>
              </tr>)}</tbody>
            </table>
            <p className="mt-2 text-muted-foreground">Terlewat berarti jam putaran sudah berakhir tanpa checkpoint yang dipindai.</p>
          </div> : <p className="mt-2">Belum ada putaran tersimpan pada minggu ini.</p>}
      </details>
    </section>
  </div>;
}
