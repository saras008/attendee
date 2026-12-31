"use client";

import { Download, ListChecks } from "lucide-react";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import { cn } from "@/lib/utils";
import { endpoints } from "@/lib/api/endpoints";

type Counts = { rounds: number; closed_rounds: number; scanned: number; planned: number; late: number; vacant: number; skipped: number; reassigned: number; needs_review: number };
type Summary = { trend: (Counts & { duty_date: string })[]; sites: (Counts & { office_id: string; name: string })[] };
const ratio = ({ scanned, planned }: Counts) => planned ? `${Math.round(100 * scanned / planned)}%` : "—";

export function PatrolSummary({ day, client, office, shift, canExport }: { client: string; day: string; office: string; shift: string; canExport: boolean }) {
  const [from, setFrom] = useState(() => new Date(Date.parse(day + "T00:00:00Z") - 6 * 86_400_000).toISOString().slice(0, 10));
  const [to, setTo] = useState(day);
  const days = (Date.parse(to) - Date.parse(from)) / 86_400_000;
  const valid = days >= 0 && days < 31;
  const params = { client_id: client || undefined, date_from: from, date_to: to, office_id: office || undefined, shift_id: shift || undefined };
  const summary = useQuery({
    queryKey: ["patrol-monitoring", "summary", from, to, client, office, shift],
    queryFn: () => api.get<Summary>(endpoints.guard.monitoringSummary, { params }),
    enabled: valid,
  });
  const download = useMutation({
    mutationFn: async (kind: "rounds" | "scans") => {
      const csv = await api.get<string>(endpoints.guard.monitoringExport, { params: { ...params, kind } });
      const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `patroli-${kind}-${from}-${to}.csv`;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  });
  const trend = summary.data?.trend ?? [];
  return <Card className="min-w-0 border-slate-200 bg-white"><CardHeader>
    <div className="flex items-center gap-2">
      <span className="rounded-lg bg-amber-100 p-2 text-amber-900"><ListChecks aria-hidden="true" className="size-4" /></span>
      <CardTitle>Kepatuhan per periode</CardTitle>
    </div>
    <p className="text-sm text-muted-foreground">Persentase memakai checkpoint unik yang dipindai dibagi target checkpoint pada putaran yang sudah berakhir atau difinalisasi. Kolom pengecualian menghitung putaran.</p>
  </CardHeader><CardContent className="space-y-4">
    <div className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-slate-100 p-3">
      <label className="grid gap-1 text-sm">Dari<Input type="date" className="bg-white" value={from} onChange={(event) => setFrom(event.target.value)} /></label>
      <label className="grid gap-1 text-sm">Sampai<Input type="date" className="bg-white" value={to} onChange={(event) => setTo(event.target.value)} /></label>
      {canExport && <div className="flex flex-wrap gap-2 sm:ml-auto">
        <Button variant="outline" disabled={!valid || download.isPending} onClick={() => download.mutate("rounds")}><Download aria-hidden="true" className="size-4 text-blue-700" />Ekspor audit putaran</Button>
        <Button variant="outline" disabled={!valid || download.isPending} onClick={() => download.mutate("scans")}><Download aria-hidden="true" className="size-4 text-blue-700" />Ekspor audit scan</Button>
      </div>}
    </div>
    {!valid && <p className="text-sm text-destructive">Pilih periode 1–31 hari.</p>}
    {(summary.error || download.error) && <p role="alert" className="text-sm text-destructive">{(summary.error || download.error)?.message}</p>}
    {valid && summary.isPending && <p className="text-sm">Memuat rekap…</p>}
    {!!trend.length && <details open={trend.length <= 7}>
      <summary className="cursor-pointer text-sm font-semibold">Tren kepatuhan harian</summary>
      <ul className="mt-3 max-h-56 space-y-2 overflow-auto rounded-lg border border-slate-200 p-3">{trend.map((row) => <li key={row.duty_date} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 text-xs">
        <span>{row.duty_date}</span>
        <progress className={cn("h-2 w-full appearance-none overflow-hidden rounded-full [&::-webkit-progress-bar]:bg-transparent [&::-webkit-progress-value]:bg-emerald-700 [&::-moz-progress-bar]:bg-emerald-700",
          row.planned ? "bg-rose-100" : "bg-slate-100")} aria-label={`Kepatuhan ${row.duty_date}`} value={row.scanned} max={row.planned || 1} />
        <span className={cn("min-w-20 text-right tabular-nums", row.planned && !row.scanned && "text-rose-800")}>{ratio(row)} · {row.scanned}/{row.planned}</span>
      </li>)}</ul>
    </details>}
    {summary.data && !summary.data.sites.length && <p className="text-sm text-muted-foreground">Tidak ada putaran pada periode ini.</p>}
    {!!summary.data?.sites.length && <section aria-labelledby="patrol-site-recap">
      <h3 id="patrol-site-recap" className="mb-2 text-sm font-semibold">Rekap lokasi</h3>
      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table aria-labelledby="patrol-site-recap" className="w-full min-w-[700px] text-right text-sm tabular-nums">
          <thead className="border-b bg-slate-100 text-xs uppercase text-slate-600 [&_th]:px-3 [&_th]:py-3">
            <tr><th scope="col" className="text-left">Lokasi</th><th scope="col">Kepatuhan</th><th scope="col">Difinalisasi</th><th scope="col">Belum ditugaskan</th><th scope="col">Terlambat</th><th scope="col">Terlewat</th><th scope="col">Pergantian</th><th scope="col">Perlu finalisasi</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">{summary.data.sites.map((row) => (
            <tr key={row.office_id} className="hover:bg-slate-50 [&>td]:px-3 [&>td]:py-3">
              <th scope="row" className="px-3 py-3 text-left font-semibold text-blue-800">{row.name}</th>
              <td><Badge variant={!row.planned ? "secondary" : row.scanned >= row.planned ? "success" : "danger"}>{ratio(row)} · {row.scanned}/{row.planned}</Badge></td>
              <td>{row.closed_rounds}/{row.rounds}</td>
              <td>{row.vacant}</td><td><Count value={row.late} tone="warning" /></td>
              <td><Count value={row.skipped} tone="danger" /></td><td>{row.reassigned}</td>
              <td><Count value={row.needs_review} tone="default" /></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>}
  </CardContent></Card>;
}

function Count({ value, tone }: { value: number; tone: BadgeProps["variant"] }) {
  return value > 0 ? <Badge variant={tone}>{value}</Badge> : 0;
}
