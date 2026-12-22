"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Alert } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { CleaningSiteFilter } from "./site-filter";

type Choice = { id: string; name: string };
type Rule = { area_id: string; shift_id: string; weekday: number; supervisor_id: string | null; start_offset_minutes: number; duration_minutes: number | null };
type RowStatus = "ready" | "pending" | "skip" | "created";
type Run = { week_start: string; preview_token: string; applied?: boolean; rows: {
  area_id: string; area_name: string; shift_id: string; duty_date: string; status: RowStatus;
  reason: string | null; planned_start?: string; planned_end?: string; workers: Choice[];
}[] };
type Pattern = { id: string; name: string; version: number; rules: Rule[]; last_run: Run | null };
type Config = { timezone?: string; areas: (Choice & { workers_required: number })[]; shifts: Choice[]; teams: Choice[]; patterns: Pattern[] };
const days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"];
const statuses = { ready: "Siap dibuat", pending: "Perlu penugasan", skip: "Penugasan sudah ada", created: "Berhasil dibuat" };
const blankRule: Rule = { area_id: "", shift_id: "", weekday: 0, supervisor_id: null, start_offset_minutes: 0, duration_minutes: null };

function currentMonday() {
  const day = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Jakarta", dateStyle: "short" }).format(new Date());
  const utc = new Date(`${day}T00:00:00Z`);
  utc.setUTCDate(utc.getUTCDate() - (utc.getUTCDay() + 6) % 7);
  return utc.toISOString().slice(0, 10);
}

export function WeekPatterns({ initialOffice }: { initialOffice: string }) {
  const [office, setOffice] = useState(initialOffice);
  const [client, setClient] = useState("");
  return <Card><CardHeader><CardTitle>Pola penugasan mingguan</CardTitle>
    <p className="text-sm text-muted-foreground">Atur paket per hari, tim, dan shift. Setelah roster terbit, tinjau calon petugas dan terapkan pola untuk minggu pilihan.</p>
  </CardHeader><CardContent className="space-y-4">
    <CleaningSiteFilter client={client} setClient={setClient} site={office} setSite={setOffice} />
    {office ? <PatternEditor key={office} office={office} /> : <p className="text-sm text-muted-foreground">Pilih site untuk mengelola pola.</p>}
  </CardContent></Card>;
}

function PatternEditor({ office }: { office: string }) {
  const cache = useQueryClient();
  const [pattern, setPattern] = useState<Pattern>();
  const [name, setName] = useState("");
  const [rules, setRules] = useState<{ key: number; rule: Rule }[]>([{ key: 0, rule: blankRule }]);
  const [nextKey, setNextKey] = useState(1);
  const [week, setWeek] = useState(currentMonday);
  const [run, setRun] = useState<Run>();
  const [dirty, setDirty] = useState(false);
  const config = useQuery({
    queryKey: ["cleaning", "week-patterns", office],
    queryFn: () => api.get<Config>(endpoints.cleaning.weekPatterns, { params: { office_id: office } }),
  });
  const save = useMutation({
    mutationFn: () => {
      const body = { name: name.trim(), rules: rules.map((entry) => entry.rule), expected_version: pattern?.version };
      const options = { params: { office_id: office } };
      return pattern ? api.patch<Pattern>(endpoints.cleaning.weekPattern(pattern.id), body, options)
        : api.post<Pattern>(endpoints.cleaning.weekPatterns, body, options);
    },
    onSuccess: async (result) => {
      selectPattern(result);
      await cache.invalidateQueries({ queryKey: ["cleaning", "week-patterns", office] });
    },
  });
  const execute = useMutation({
    mutationFn: (token?: string) => api.post<Run>(endpoints.cleaning.runWeekPattern(pattern!.id), {
      week_start: week, preview_token: token,
    }),
    onSuccess: async (result) => {
      setRun(result);
      if (result.applied) await cache.invalidateQueries({ queryKey: ["cleaning"] });
    },
  });
  const busy = save.isPending || execute.isPending;
  const ruleKeys = rules.map(({ rule }) => `${rule.weekday}:${rule.shift_id}:${rule.area_id}`);
  const duplicate = new Set(ruleKeys).size !== ruleKeys.length;
  const error = config.error || save.error || execute.error;
  const monday = Boolean(week) && new Date(week + "T00:00:00Z").getUTCDay() === 1;

  function selectPattern(item?: Pattern) {
    setPattern(item);
    setName(item?.name ?? "");
    const entries = item?.rules ?? [blankRule];
    setRules(entries.map((rule, key) => ({ key, rule })));
    setNextKey(entries.length);
    setRun(item?.last_run ?? undefined);
    if (item?.last_run) setWeek(item.last_run.week_start);
    setDirty(false);
    execute.reset();
  }
  function changeRule(key: number, update: Partial<Rule>) {
    setRules((old) => old.map((entry) => entry.key === key ? { key, rule: { ...entry.rule, ...update } } : entry));
    setDirty(true);
    setRun(undefined);
  }
  if (config.isPending) return <p className="text-sm">Memuat paket dan shift…</p>;
  if (!config.data) return <Alert variant="destructive">{config.error?.message}</Alert>;
  const options = config.data;
  const time = new Intl.DateTimeFormat("id-ID", { timeZone: options.timezone ?? "Asia/Jakarta", hour: "2-digit", minute: "2-digit" });
  return <div className="space-y-4">
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="grid gap-1 text-sm">Pola tersimpan<Select value={pattern?.id ?? ""} disabled={busy} onChange={(event) => {
        save.reset(); selectPattern(options.patterns.find((item) => item.id === event.target.value));
      }}>
        <option value="">Buat pola baru</option>{options.patterns.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </Select></label>
      <label className="grid gap-1 text-sm">Nama pola<Input value={name} maxLength={150} disabled={busy} onChange={(event) => {
        setName(event.target.value); setDirty(true); setRun(undefined);
      }} /></label>
    </div>
    {!options.areas.length && <Alert variant="info">Buat paket aktif pada site ini untuk menyusun pola.</Alert>}
    {rules.map(({ key, rule }, index) => <fieldset key={key} className="grid gap-2 rounded border p-3 sm:grid-cols-3" disabled={busy}>
      <legend className="text-sm font-medium">Aturan {index + 1}</legend>
      <label className="grid gap-1 text-sm">Hari<Select value={rule.weekday} onChange={(event) => changeRule(key, { weekday: Number(event.target.value) })}>
        {days.map((day, i) => <option key={day} value={i}>{day}</option>)}
      </Select></label>
      <label className="grid gap-1 text-sm">Paket<Select value={rule.area_id} onChange={(event) => changeRule(key, { area_id: event.target.value })}>
        <option value="">Pilih paket</option>{options.areas.map((area) => <option key={area.id} value={area.id}>{area.name} · {area.workers_required} petugas</option>)}
      </Select></label>
      <label className="grid gap-1 text-sm">Shift<Select value={rule.shift_id} onChange={(event) => changeRule(key, { shift_id: event.target.value })}>
        <option value="">Pilih shift</option>{options.shifts.map((shift) => <option key={shift.id} value={shift.id}>{shift.name}</option>)}
      </Select></label>
      {options.teams.length > 0 && <label className="grid gap-1 text-sm">Tim Supervisor
        <Select value={rule.supervisor_id ?? ""} onChange={(event) => changeRule(key, { supervisor_id: event.target.value || null })}>
          <option value="">Tim Cleaning dalam cakupan</option>{options.teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
        </Select>
      </label>}
      <label className="grid gap-1 text-sm">Mulai setelah shift (menit)
        <Input type="number" value={rule.start_offset_minutes} min={0} max={1439} onChange={(event) => changeRule(key, { start_offset_minutes: Number(event.target.value) })} />
      </label>
      <label className="grid gap-1 text-sm">Durasi (menit)
        <Input type="number" placeholder="Sampai shift selesai" value={rule.duration_minutes ?? ""} min={1} max={1440}
          onChange={(event) => changeRule(key, { duration_minutes: event.target.value ? Number(event.target.value) : null })} />
      </label>
      <Button variant="ghost" className="justify-self-start" disabled={rules.length === 1}
        onClick={() => { setRules(rules.filter((entry) => entry.key !== key)); setDirty(true); setRun(undefined); }}>Hapus aturan</Button>
    </fieldset>)}
    {duplicate && <p className="text-sm text-destructive">Paket, hari, dan shift yang sama hanya boleh muncul sekali.</p>}
    <div className="flex gap-2">
      <Button variant="outline" disabled={busy || rules.length >= 100} onClick={() => {
        setRules([...rules, { key: nextKey, rule: blankRule }]); setNextKey(nextKey + 1); setDirty(true); setRun(undefined);
      }}>Tambah aturan</Button>
      <Button disabled={busy || duplicate || !name.trim() || !dirty || rules.some(({ rule }) => !rule.area_id || !rule.shift_id)}
        onClick={() => save.mutate()}>Simpan pola</Button>
    </div>
    {error && <Alert variant="destructive">{error.message}</Alert>}
    {pattern && !dirty && <section className="space-y-3 border-t pt-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="grid gap-1 text-sm">Awal minggu (Senin)
          <Input type="date" value={week} disabled={busy} onChange={(event) => { setWeek(event.target.value); setRun(undefined); execute.reset(); }} />
        </label>
        <Button variant="outline" disabled={busy || !monday} onClick={() => execute.mutate(undefined)}>Tinjau penugasan</Button>
        <Button disabled={busy || !monday || !run || run.applied || run.week_start !== week}
          onClick={() => execute.mutate(run?.preview_token)}>Terapkan minggu ini</Button>
      </div>
      {!monday && <p className="text-sm text-destructive">Pilih hari Senin sebagai awal minggu.</p>}
      {run && <div className="overflow-x-auto">
        <p className="mb-2 text-sm font-medium" role="status">{run.rows.filter((row) => row.status === (run.applied ? "created" : "ready")).length} {run.applied ? "dibuat" : "siap"} · {run.rows.filter((row) => row.status === "pending").length} perlu penugasan</p>
        <table className="min-w-[44rem] text-left text-sm">
          <thead className="border-b"><tr><th>Tanggal</th><th>Paket</th><th>Shift</th><th>Petugas</th><th>Status</th></tr></thead>
          <tbody className="divide-y">{run.rows.map((row) => <tr key={`${row.duty_date}:${row.shift_id}:${row.area_id}`}>
            <td className="py-2">{row.duty_date}</td><td>{row.area_name}</td>
            <td>{options.shifts.find((item) => item.id === row.shift_id)?.name ?? "—"}
              {row.planned_start && row.planned_end && <p className="text-xs text-muted-foreground">
                {time.format(new Date(row.planned_start))}–{time.format(new Date(row.planned_end))}
              </p>}
            </td>
            <td>{row.workers.map((worker) => worker.name).join(", ") || "—"}</td>
            <td><strong>{statuses[row.status]}</strong>{row.reason && <p className="text-muted-foreground">{row.reason}</p>}</td>
          </tr>)}</tbody>
        </table>
      </div>}
    </section>}
  </div>;
}
