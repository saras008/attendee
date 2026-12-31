"use client";

import { stepUp } from "@/lib/auth/passkeys";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api, apiDownload } from "@/lib/api/client";

type Choices = Record<string, string>;
type Report = {
  title: string;
  columns: string[];
  rows: (string | number)[][];
  totals: Record<string, number>;
  reports: Choices;
  options: Record<string, Choices>;
  client: boolean;
  can_export: boolean;
};

const labels: Choices = {
  office_id: "Lokasi", employee_id: "Driver", category: "Kategori operasional",
  client_id: "Klien", vehicle_id: "Kendaraan",
};

function initialPeriod() {
  const now = new Date();
  const end = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  return {start: end.slice(0, 8) + "01", end};
}

export default function DriverReports() {
  const [period, setPeriod] = useState(initialPeriod);
  const [kind, setKind] = useState("attendance");
  const [filters, setFilters] = useState<Choices>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(0);
  const path = "driver/reports/" + kind;
  const params = {...period, ...filters};
  const valid = !!period.start && !!period.end && period.start <= period.end;
  const query = useQuery({
    queryKey: [path, params],
    queryFn: () => api.get<Report>(path, {params}),
    enabled: valid,
    retry: false,
  });
  const data = query.data;
  function reset() {
    setFilters({});
    setPage(0);
    setError("");
  }
  async function download(fmt: string) {
    setBusy(true);
    setError("");
    try {
      if (data?.client) await stepUp(true);
      await apiDownload(path, {...params, fmt}, `driver-${kind}-${period.start}-${period.end}.${fmt}`);
    } catch {
      setError("Ekspor gagal. Silakan coba lagi.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="space-y-5">
    <PageHeader title="Laporan Driver" description="Tanggal mengikuti awal tugas. Waktu ditampilkan sesuai zona lokasi."
      actions={data?.can_export && !query.isError && <>
        <Button disabled={busy} variant="outline" onClick={() => download("xlsx")}>Excel</Button>
        <Button disabled={busy} onClick={() => download("pdf")}>PDF</Button>
      </>} />
    <section className="grid gap-3 rounded-xl border bg-white p-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
      <label>Dari tanggal<Input type="date" value={period.start} onChange={e => {
        reset(); setPeriod({...period, start:e.target.value});
      }}/></label>
      <label>Sampai tanggal<Input type="date" value={period.end} onChange={e => {
        reset(); setPeriod({...period, end:e.target.value});
      }}/></label>
      {data && <label>Jenis laporan<Select value={kind} onChange={e => {
        reset(); setKind(e.target.value);
      }}>{Object.entries(data.reports).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</Select></label>}
      {Object.entries(data?.options ?? {}).map(([key, choices]) =>
        <label key={key}>{labels[key]}<Select value={filters[key] ?? ""} onChange={e => {
          const next = {...filters, [key]:e.target.value};
          if (!next[key]) delete next[key];
          setFilters(next); setPage(0); setError("");
        }}>
          <option value="">Semua</option>
          {Object.entries(choices).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </Select></label>)}
      <Button variant="outline" className="self-end" onClick={reset}>Hapus filter</Button>
    </section>
    {error && <p role="alert">{error}</p>}
    {!valid ? <p>Lengkapi tanggal dan periksa urutannya.</p> : query.isError ?
      <div role="alert">{query.error.message} <Button variant="outline" onClick={() => query.refetch()}>Coba lagi</Button></div>
      : !data ? <p role="status" aria-busy="true">Memuat laporan…</p> : <>
      {data.client && <p className="text-sm text-slate-600">Kehadiran dihitung per pengemudi, lokasi, dan tanggal, termasuk standby tanpa perjalanan pada kontrak Anda.</p>}
      <div className="flex flex-wrap gap-3">{Object.entries(data.totals).map(([label, value]) =>
        <div key={label} className="min-w-32 rounded-lg border bg-white px-4 py-3">
          <div className="text-xs text-slate-600">{label}</div>
          <strong className="text-xl tabular-nums">{value.toLocaleString("id-ID")}</strong>
        </div>)}</div>
      <div className="overflow-x-auto rounded-xl border bg-white">
        <table className="w-full text-left text-sm">
          <caption className="p-4 text-left font-semibold">{data.title}</caption>
          <thead className="bg-slate-100"><tr>{data.columns.map(name => <th className="whitespace-nowrap p-3" key={name}>{name}</th>)}</tr></thead>
          <tbody>{data.rows.slice(page*50, page*50+50).map((row, i) =>
            <tr className="border-t" key={i}>{row.map((value, j) =>
              <td className="max-w-xs break-words p-3 tabular-nums" key={j}>{value}</td>)}</tr>)}</tbody>
        </table>
        {!data.rows.length && <p className="p-5 text-center">Tidak ada data untuk filter ini.</p>}
      </div>
      {data.rows.length > 50 && <div className="flex items-center justify-end gap-3">
        <Button variant="outline" disabled={!page} onClick={() => setPage(page-1)}>Sebelumnya</Button>
        {page+1} / {Math.ceil(data.rows.length/50)}
        <Button variant="outline" disabled={(page+1)*50 >= data.rows.length} onClick={() => setPage(page+1)}>Berikutnya</Button>
      </div>}
    </>}
  </div>;
}
