"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Alert } from "@/components/ui/feedback";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import { Shortages } from "./shortages";
import type { MatrixCoverage, ShiftMatrixRow, ShiftMatrixShift } from "@/lib/api/types";

interface Target {
  critical?: boolean;
  service_line: string;
  shift_id: string;
  minimum_people: number;
  destination_id?: string | null;
}
const windows = [
  ["minimum_rest_minutes","Istirahat minimum antartanggal",0,0],
  ["travel_minutes","Perjalanan minimum antarlokasi",0,0],
  ["max_daily_minutes","Batas menit kerja per tanggal bertugas",1,1440],
] as const;
interface Policy {
  reserve_employee_ids?: string[];
  minimum_rest_minutes?: number;
  travel_minutes?: number;
  max_daily_minutes?: number;
  require_weekly_limit_approval: boolean;
  staffing_targets: Target[];
}
interface Exception {
  shortages?: MatrixCoverage[];
  follow_up_status?: "open" | "superseded" | null;
  id: string;
  week_start: string;
  status: string;
  reason: string;
  requested_by: string | null;
  decision_reason: string | null;
  affected: number;
  stale: boolean;
  can_decide: boolean;
  submitted_by_me: boolean;
}
const services = { security: "Sekuriti", cleaning: "Kebersihan", manpower: "Tenaga kerja", driver: "Driver" };
const statusLabels: Record<string, string> = { pending: "Menunggu", approved: "Disetujui", rejected: "Ditolak" };

export function SchedulingAdmin({ office, shifts, scope, members }: { members?: ShiftMatrixRow[]; scope: string; office: string; shifts: ShiftMatrixShift[] }) {
  const cache = useQueryClient();
  const [draft, setDraft] = useState<Policy | null>(null);
  const [decision, setDecision] = useState<{ id: string; approved: boolean } | null>(null);
  const [note, setNote] = useState("");
  const policyUrl = `shift-matrix/policy/${office}`;
  const exceptionsUrl = `shift-matrix/exceptions/${office}`;
  const policy = useQuery({ queryKey: [policyUrl, scope], queryFn: () => api.get<Policy>(policyUrl) });
  const exceptions = useQuery({ queryKey: [exceptionsUrl, scope], queryFn: () => api.get<Exception[]>(exceptionsUrl) });
  const destinationsUrl = `shift-matrix/destinations/${office}`;
  const destinations = useQuery({
    queryKey: [destinationsUrl, scope],
    queryFn: () => api.get<{ id: string; name: string; service_line: string }[]>(destinationsUrl),
  });
  const values = draft ?? policy.data;
  const save = useMutation({
    mutationFn: (value: Policy) => api.put<Policy>(policyUrl, value),
    onSuccess: (saved) => {
      cache.setQueryData([policyUrl, scope], saved);
      setDraft(null);
      return Promise.all([
        cache.invalidateQueries({ queryKey: ["shift-matrix"] }),
        cache.invalidateQueries({ queryKey: ["bko"] }),
        cache.invalidateQueries({ queryKey: [exceptionsUrl, scope] }),
      ]);
    },
  });
  const decide = useMutation({
    mutationFn: ({ id, approved }: { id: string; approved: boolean }) =>
      api.post(`${exceptionsUrl}/${id}`, { approved, reason: note.trim() }),
    onSettled: async () => {
      setDecision(null);
      setNote("");
      await Promise.all([
        cache.invalidateQueries({ queryKey: [exceptionsUrl, scope] }),
        cache.invalidateQueries({ queryKey: ["shift-matrix"] }),
        cache.invalidateQueries({ queryKey: ["bko"] }),
      ]);
    },
  });
  const canDecide = (item: Exception) => exceptions.isSuccess && item.status === "pending" && item.can_decide && !item.submitted_by_me && !item.stale;
  function editTarget(index: number, patch: Partial<Target>) {
    if (!values) return;
    setDraft({
      ...values,
      staffing_targets: values.staffing_targets.map((target, i) => i === index ? { ...target, ...patch } : target),
    });
  }
  return (
    <Card className="gap-4 p-4 shadow-none">
      <details open>
        <summary className="cursor-pointer font-semibold">Kebijakan penjadwalan HR</summary>
        {policy.isError && <Alert variant="destructive">{policy.error.message}</Alert>}
        {values && <div className="mt-3 space-y-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={values.require_weekly_limit_approval}
              onChange={(event) => setDraft({ ...values, require_weekly_limit_approval: event.target.checked })} />
            Wajibkan persetujuan HR jika jadwal melebihi batas jam mingguan lokasi
          </label>
          <fieldset className="grid gap-3 sm:grid-cols-3">
            <legend className="text-sm font-semibold">Batas penugasan dalam menit</legend>
            {windows.map(([key, label, min, fallback]) => <label className="grid gap-1 text-sm" key={key}>
              {label}
              <input type="number" min={min} max={1440} step={1} required className="rounded border p-2"
                value={Number.isNaN(values[key]) ? "" : values[key] ?? fallback}
                onChange={event => setDraft({...values, [key]:event.currentTarget.valueAsNumber})}/>
            </label>)}
          </fieldset>
          {members && <details>
            <summary className="cursor-pointer text-sm font-medium">Cadangan BKO · {values.reserve_employee_ids?.length ?? 0} personel</summary>
            <p className="mt-2 text-sm">Pilih anggota pada halaman kalender ini. Pilihan tetap ada saat berpindah halaman. Simpan kebijakan untuk menerapkannya.</p>
            <div className="grid gap-2 py-2 text-sm md:grid-cols-2">
              {members.map(person => {
                const ids = values.reserve_employee_ids ?? [];
                return <label key={person.employee_id} className="flex items-center gap-2">
                  <input type="checkbox" checked={ids.includes(person.employee_id)} disabled={ids.length >= 500 && !ids.includes(person.employee_id)}
                    onChange={event => setDraft({ ...values, reserve_employee_ids: event.target.checked
                      ? [...ids, person.employee_id] : ids.filter(id => id !== person.employee_id) })} />
                  {person.full_name} · {person.employee_number}
                </label>;
              })}
            </div>
          </details>}
          {values.staffing_targets.map((target, index) => (
            <div key={index} className="flex flex-wrap items-center gap-2">
              <Select aria-label="Layanan target" value={target.service_line}
                onChange={(event) => editTarget(index, { service_line: event.target.value, destination_id: null })}>
                {Object.entries(services).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </Select>
              <Select aria-label="Template target" value={target.shift_id}
                onChange={(event) => editTarget(index, { shift_id: event.target.value })}>
                {!shifts.some((shift) => shift.id === target.shift_id) &&
                  <option value={target.shift_id}>Template tidak aktif</option>}
                {shifts.map((shift) => <option key={shift.id} value={shift.id}>{shift.name}</option>)}
              </Select>
              <Select aria-label="Pos atau area target" value={target.destination_id ?? ""}
                onChange={(event) => editTarget(index, { destination_id: event.target.value || null })}>
                <option value="">Seluruh lokasi</option>
                {destinations.data?.filter((entry) => entry.service_line === target.service_line)
                  .map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}
              </Select>
              <input className="w-24 rounded border p-2 text-sm" aria-label="Petugas minimum"
                type="number" min={1} max={1000} value={target.minimum_people}
                onChange={(event) => editTarget(index, { minimum_people: Number(event.target.value) })} />
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={!!target.critical}
                  onChange={event => editTarget(index, { critical: event.target.checked })} />
                Target kritis · Blokir penerbitan jika kurang
              </label>
              <Button variant="outline" onClick={() => setDraft({ ...values,
                staffing_targets: values.staffing_targets.filter((_, i) => i !== index) })}>Hapus</Button>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" disabled={!shifts.length} onClick={() => setDraft({
              ...values, staffing_targets: [...values.staffing_targets,
                { service_line: "security", shift_id: shifts[0].id, minimum_people: 1 }],
            })}>Tambah target minimum</Button>
            <Button disabled={!draft || save.isPending || windows.some(([key,,min,fallback]) => {
              const value = values[key] ?? fallback;
              return !Number.isInteger(value) || value < min || value > 1440;
            })} onClick={() => save.mutate(values)}>Simpan kebijakan</Button>
          </div>
          {save.isError && <Alert variant="destructive">{save.error.message}</Alert>}
        </div>}
      </details>
      <details>
        <summary className="cursor-pointer font-semibold">Antrean pengecualian HR</summary>
        {decide.isError && <Alert variant="destructive">{decide.error.message}</Alert>}
        {exceptions.isError && <Alert variant="destructive">{exceptions.error.message}</Alert>}
        {exceptions.data?.length === 0 && <p className="mt-3 text-sm text-slate-600">Belum ada pengajuan.</p>}
        <ul className="mt-3 space-y-2">
          {exceptions.data?.map((item) => (
            <li key={item.id} className="space-y-2 rounded-md border p-3 text-sm">
              <p className="font-medium">{item.requested_by ?? "Pengaju"} · {item.week_start} · {statusLabels[item.status]}</p>
              <p>{item.affected} karyawan · {item.reason}</p>
              {!!item.shortages?.length && <Shortages items={item.shortages} shifts={shifts} />}
              {item.follow_up_status === "open" && <p className="font-medium text-amber-800">Tindak lanjut terbuka · Cari pengganti.</p>}
              {item.follow_up_status === "superseded" && <p>Digantikan oleh penerbitan berikutnya.</p>}
              {item.decision_reason && <p>{item.decision_reason}</p>}
              {item.status === "pending" && item.submitted_by_me && <p>Perlu keputusan HR lain.</p>}
              {canDecide(item) && (
                <div className="flex gap-2">
                  <Button size="sm" disabled={item.shortages?.some(s => s.critical) || decide.isPending || exceptions.isFetching} onClick={() => {
                    setNote(""); setDecision({ id: item.id, approved: true });
                  }}>Setujui dan terbitkan</Button>
                  <Button size="sm" variant="outline" disabled={decide.isPending} onClick={() => {
                    setNote(""); setDecision({ id: item.id, approved: false });
                  }}>Tolak</Button>
                </div>
              )}
              {item.status === "pending" && item.stale && <p>Draf berubah. Pengajuan perlu dikirim ulang.</p>}
              {decision?.id === item.id && canDecide(item) && (
                <div className="space-y-2">
                  <Textarea maxLength={500} value={note} aria-label="Alasan keputusan" placeholder="Alasan keputusan"
                    onChange={(event) => setNote(event.target.value)} />
                  <Button size="sm" disabled={note.trim().length < 3 || decide.isPending || exceptions.isFetching || (decision.approved && item.shortages?.some(s => s.critical))}
                    onClick={() => decide.mutate(decision)}>Konfirmasi {decision.approved ? "persetujuan" : "penolakan"}</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </details>
    </Card>
  );
}
