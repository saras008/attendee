"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Alert } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { api, ApiError } from "@/lib/api/client";
import type { ShiftMatrixResponse } from "@/lib/api/types";
import { dateLabel } from "@/lib/timezone";
import { minutesLabel } from "./calendar-period";
import { shiftHours } from "./shift-cell";

type Preference = { employee_id: string; shift_id: string | null; off_weekday: number | null };
type Scenario = {
  name: string;
  required: number;
  filled: number;
  shortage: number;
  overtime_minutes: number | null;
  estimated_cost: number | null;
  bko: number;
  conflicts: number;
  rows: {
    work_date: string;
    shift_id: string;
    shift_name: string;
    destination_name: string | null;
    required: number;
    filled: number;
    shortage: number;
    reasons: string[];
    picks: { employee_id: string; employee_name: string; reason: string; alternative: string | null }[];
  }[];
};
type Props = { matrix: ShiftMatrixResponse; scope: string; canSeeCost: boolean; busy: boolean };
const days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"];
const rupiah = new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 });

export function SimulationPanel(props: Props) {
  const { scope, matrix, canSeeCost } = props;
  return <details className="rounded-lg border bg-white p-4">
    <summary className="cursor-pointer font-semibold">Simulasi penjadwalan otomatis</summary>
    <Simulation key={JSON.stringify([scope, matrix.office_id, matrix.week_start, matrix.updated_at, canSeeCost])} {...props} />
  </details>;
}

function Simulation({ matrix, scope, canSeeCost, busy }: Props) {
  const { office_id, week_start, updated_at } = matrix;
  const [rate, setRate] = useState("");
  const [choices, setChoices] = useState<Record<string, Preference>>({});
  const [page, setPage] = useState(1);
  const [showPreferences, setShowPreferences] = useState(false);
  const client = useQueryClient();
  const people = useQuery({
    queryKey: ["shift-matrix", scope, "preferences", office_id, week_start, updated_at, page],
    enabled: showPreferences,
    queryFn: () => api.get<ShiftMatrixResponse>("shift-matrix", { params: { office_id, week_start, page, page_size: 10 } }),
  });
  const preferences = Object.values(choices).filter(item => item.shift_id || item.off_weekday !== null);
  const simulation = useMutation({
    gcTime: 0,
    retry: false,
    mutationFn: () => api.post<{ scenarios: Scenario[] }>("shift-matrix/simulate", {
      office_id, week_start, expected_updated_at: updated_at, preferences,
      ...(canSeeCost && rate ? { overtime_rate: Number(rate) } : {}),
    }),
    onError: async error => {
      if (error instanceof ApiError && error.status === 409) {
        await client.invalidateQueries({ queryKey: ["shift-matrix"] });
      }
    },
  });

  function change(employee_id: string, patch: Partial<Preference>) {
    simulation.reset();
    const previous = choices[employee_id] ?? { employee_id, shift_id: null, off_weekday: null };
    setChoices({ ...choices, [employee_id]: { ...previous, ...patch } });
  }
  const validRate = !rate || (Number.isInteger(Number(rate)) && Number(rate) >= 1 && Number(rate) <= 100000000);
  const stale = showPreferences && people.isSuccess && people.data.updated_at !== updated_at;

  return <div className="mt-3 space-y-3 text-sm">
    <p>{matrix.office_name} · Minggu mulai {dateLabel(week_start)}. Simulasi mencakup seluruh tim sesuai hak akses, terlepas dari filter dan pilihan kalender. Draf dan jadwal terbit tetap sama.</p>
    <fieldset disabled={busy || simulation.isPending} className="space-y-3">
      <Button variant="outline" size="sm" aria-expanded={showPreferences}
        onClick={() => setShowPreferences(!showPreferences)}>Preferensi personel ({preferences.length})</Button>
      {showPreferences && <div className="space-y-2">
        <p>Pilihan bersifat sementara. Kosongkan kedua kolom untuk menghapus preferensi.</p>
        {people.isLoading && <p>Memuat anggota tim…</p>}
        {people.isError && <Alert variant="destructive">Daftar personel gagal dimuat.</Alert>}
        {stale && <Alert variant="warning">Draf berubah. <Button variant="outline" size="sm"
          onClick={() => client.invalidateQueries({ queryKey: ["shift-matrix"] })}>Muat ulang</Button></Alert>}
        {people.isSuccess && !stale && <>
          {people.data.rows.map(person => {
            const id = person.employee_id;
            const preference = choices[id];
            const label = person.full_name + " · " + person.employee_number;
            return <div key={id} className="grid gap-2 border-t py-2 md:grid-cols-3 md:items-center">
              <span>{label}</span>
              <Select aria-label={"Preferensi shift " + label} value={preference?.shift_id ?? ""}
                onChange={event => change(id, { shift_id: event.target.value || null })}>
                <option value="">Semua shift</option>
                {matrix.shifts.filter(shift => shift.active).map(shift =>
                  <option key={shift.id} value={shift.id}>{shift.name} · {shiftHours(shift)}</option>)}
              </Select>
              <Select aria-label={"Preferensi libur " + label} value={preference?.off_weekday ?? ""}
                onChange={event => change(id, { off_weekday: event.target.value ? Number(event.target.value) : null })}>
                <option value="">Tanpa pilihan libur</option>
                {days.map((day, index) => <option key={day} value={index}>{day}</option>)}
              </Select>
            </div>;
          })}
          {people.data.pages > 1 && <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Tim sebelumnya</Button>
            <span>{page} / {people.data.pages}</span>
            <Button variant="outline" size="sm" disabled={page >= people.data.pages} onClick={() => setPage(page + 1)}>Tim berikutnya</Button>
          </div>}
        </>}
      </div>}
      {canSeeCost && <label className="block">Tarif lembur per jam (Rp, opsional)
        <input className="ml-2 rounded-md border px-2 py-1" type="number" min={1} max={100000000} step={1}
          value={rate} onChange={event => { setRate(event.target.value); simulation.reset(); }} />
      </label>}
      {!validRate && <p role="alert">Masukkan tarif bulat Rp1 hingga Rp100.000.000.</p>}
      {preferences.length > 500 && <p role="alert">Pilih preferensi untuk maksimal 500 personel.</p>}
      <Button disabled={preferences.length > 500 || !validRate || stale || people.isFetching || busy || simulation.isPending}
        onClick={() => simulation.mutate()}>{simulation.isPending ? "Menghitung…" : "Bandingkan skenario"}</Button>
    </fieldset>
    {simulation.isError && <Alert variant="destructive">{simulation.error instanceof ApiError ? simulation.error.message : "Simulasi gagal. Periksa kembali draf."}</Alert>}
    {simulation.data && !stale && <Comparison scenarios={simulation.data.scenarios} canSeeCost={canSeeCost} />}
  </div>;
}

function Comparison({ scenarios, canSeeCost }: { scenarios: Scenario[]; canSeeCost: boolean }) {
  if (!scenarios.some(s => s.required > 0)) return <p>Belum ada target kebutuhan personel untuk minggu ini.</p>;
  return <>
    <p className="text-xs text-slate-600">Konflik menghitung pemeriksaan kandidat yang ditolak. BKO menghitung penugasan BKO yang sudah ada di roster.</p>
    <div className="overflow-auto">
      <table className="w-full whitespace-nowrap text-right tabular-nums [&_td]:p-2 [&_th]:p-2">
        <caption className="sr-only">Perbandingan skenario mingguan</caption>
        <thead><tr><th className="text-left">Skenario</th><th>Butuh</th><th>Terisi</th><th>Kosong</th>
          <th>Potensi lembur</th>{canSeeCost && <th>Estimasi biaya lembur</th>}<th>BKO</th><th>Konflik</th></tr></thead>
        <tbody>{scenarios.map(s => <tr key={s.name} className="border-t">
          <th scope="row" className="text-left">{s.name}</th><td>{s.required}</td><td>{s.filled}</td>
          <td className={s.shortage ? "font-medium text-red-700" : ""}>{s.shortage}</td>
          <td>{s.overtime_minutes === null ? "—" : minutesLabel(s.overtime_minutes)}</td>
          {canSeeCost && <td>{s.estimated_cost === null ? "—" : rupiah.format(s.estimated_cost)}</td>}
          <td>{s.bko}</td><td>{s.conflicts}</td>
        </tr>)}</tbody>
      </table>
    </div>
    {scenarios.map(s => <details key={s.name} className="rounded-md border p-3">
      <summary className="cursor-pointer font-medium">{s.name} · {s.shortage} posisi kosong</summary>
      <ul className="mt-2 max-h-96 space-y-2 overflow-auto">{s.rows.map((row, i) =>
        <li key={i} className="border-t py-2">
          <p className="font-medium">{dateLabel(row.work_date)} · {row.shift_name} · {row.destination_name ?? "Seluruh lokasi"} · {row.filled}/{row.required} terisi</p>
          {row.shortage > 0 && <p className="text-red-700">{row.shortage} posisi kosong</p>}
          {row.reasons.map((reason, index) => <p key={index}>{reason}</p>)}
          {row.picks.map(person => <p key={person.employee_id}>{person.employee_name} · {person.reason}
            {person.alternative && <span className="block text-slate-600">Alternatif · {person.alternative}</span>}</p>)}
        </li>)}</ul>
    </details>)}
  </>;
}
