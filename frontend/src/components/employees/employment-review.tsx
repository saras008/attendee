"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EmployeePicker } from "@/components/shared/entity-pickers";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api/client";
import type { Employee } from "@/lib/api/types";

export type Grant = { id: string; role: string; office: string | null; site?: string | null };
export function grants(items: Grant[]) {
  return items.map(item => item.role + " · " + (item.site ?? (item.office ? "Lokasi tidak tersedia" : "Organisasi"))).join(", ") || "Tidak ada";
}
type Summary = {
  acting?: {id:string;name:string;start:string;end:string} | null;
  ended: boolean; period: number; timezone: string; checks: Record<string, boolean | null>;
  version: object; verified: boolean; roles: Grant[]; findings: string[] | null;
  tasks: { id: string; post: string; start: string; end: string; available: boolean }[];
  work: { pending: number; jadwal: string[]; tugas: string[]; bawahan: string[]; bko: string[] };
  exits: { id: string; state: string; effective_on: string }[];
};
type Report = { day: string; findings: { user_id: string; name: string; issues: string[] }[] | null };

export function EmploymentReview({ employee, scope }: { employee: Employee; scope: string }) {
  const path = "employees/" + employee.id + "/employment";
  const [date, setDate] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [acting, setActing] = useState("");
  const [replacement, select] = useState("");
  const cache = useQueryClient();
  const summary = useQuery({
    queryKey: ["employment", employee.id, scope], queryFn: () => api.get<Summary>(path),
    retry: false, refetchInterval: q => q.state.data?.exits.some(e => e.state === "scheduled") ? 30000 : false,
  });
  const previous = useRef<boolean | undefined>(undefined);
  const cutoff = summary.data?.ended;
  useEffect(() => {
    if (cutoff && previous.current === false) {
      for (const key of ["employee", "employee-account", "placements"]) {
        void cache.invalidateQueries({queryKey:[key, employee.id]});
      }
      void cache.invalidateQueries({queryKey:["employees"]});
    }
    previous.current = cutoff;
  }, [cache, cutoff, employee.id]);
  const report = useQuery({
    queryKey: ["access-report", employee.organization_id, scope], queryFn: () => api.get<Report>(path + "/report"),
    enabled: expanded, retry: false,
  });
  const change = useMutation({
    mutationFn: async ({ route, body }: { route: string; body?: object }) => {
      if (body) await api.post(path + route, body);
      else await api.delete(path + route);
    },
    onSuccess: () => {
      setConfirm(false); setDate(""); select(""); setActing("");
      for (const key of ["employee", "employment", "employee-account", "placements"]) {
        void cache.invalidateQueries({ queryKey: [key, employee.id] });
      }
      void cache.invalidateQueries({ queryKey: ["employees"] });
    },
    onError: () => { setConfirm(false); void summary.refetch(); },
  });
  if (summary.isError) return <p role="alert">Pemeriksaan gagal dimuat. <Button onClick={() => void summary.refetch()}>Coba lagi</Button></p>;
  if (!summary.data) return <p>Memuat pemeriksaan…</p>;
  const data = summary.data;
  const pending = data.exits.find(e => e.state === "scheduled");
  const handover = data.exits.find(e => e.state === "handover");
  const ended = data.ended;
  const busy = change.isPending;
  const transfer = (assignment_id?: string) => change.mutate({route: "/handover/" + handover?.id, body: {replacement_id: replacement, assignment_id}});
  return <Card className="mb-4">
    <CardHeader><CardTitle>Masa kerja {data.period} · Kesiapan dan akses</CardTitle></CardHeader>
    <CardContent className="space-y-4 text-sm">
      <ul className="grid gap-x-6 gap-y-1 sm:grid-cols-2">
        {Object.entries(data.checks).map(([label, value]) => <li key={label} className="flex justify-between gap-2 border-b py-1">
          <span>{label}</span><span className={value ? "text-emerald-700" : "font-medium"}>{value === null ? "Tinjau" : value ? "Terpenuhi" : "Belum"}</span>
        </li>)}
      </ul>
      {!ended && <details><summary className="cursor-pointer font-medium">Verifikasi HR</summary>
        <p className="my-2">Pastikan identitas, kontrak, dokumen, kompetensi layanan {employee.service_line} dan penempatan sudah diperiksa untuk periode ini. Verifikasi tidak memberikan akses.</p>
        <Button disabled={busy} variant="outline" onClick={() => change.mutate({route: "/verify", body:{version:data.version, verified:!data.verified}})}>
          {data.verified ? "Batalkan verifikasi" : "Saya sudah memeriksa kelimanya"}
        </Button>
      </details>}
      {!ended && <details open={Boolean(data.acting)}>
        <summary className="cursor-pointer font-medium">Atasan pengganti sementara</summary>
        {data.acting ? <div className="my-2 flex flex-wrap items-center justify-between gap-2">
          <p>{data.acting.name} · {data.acting.start} – {data.acting.end} ({data.timezone})</p>
          <Button disabled={busy} variant="outline" onClick={()=>change.mutate({route:"/acting-manager/"+data.acting?.id})}>Akhiri penggantian</Button>
        </div> : <form className="mt-3 grid gap-3 sm:grid-cols-2" onSubmit={event=>{
          event.preventDefault();
          const input = new FormData(event.currentTarget);
          change.mutate({route:"/acting-manager",body:{manager_id:acting,start:input.get("start"),end:input.get("end")}});
        }}>
          <p className="sm:col-span-2">Pengganti harus memiliki peran pengawas. Tinjauan kembali ke atasan tetap setelah tanggal akhir ({data.timezone}).</p>
          <EmployeePicker value={acting} onChange={setActing} params={{organization_id:employee.organization_id,status:"active"}} ariaLabel="Atasan pengganti" placeholder="Pilih pengawas aktif" />
          <label>Mulai <input className="rounded-md border p-2" required type="date" name="start" /></label>
          <label>Sampai <input className="rounded-md border p-2" required type="date" name="end" /></label>
          <Button type="submit" disabled={busy || !acting}>Tetapkan pengganti</Button>
        </form>}
      </details>}
      <p>Peran saat ini · {grants(data.roles)}</p>
      <p>Tinjauan harian · {data.findings?.join(", ") || (data.findings ? "Tidak ada temuan" : "Belum tersedia")}</p>
      <Button variant="outline" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>Laporan akses organisasi</Button>
      {expanded && <div className="max-h-64 overflow-auto rounded-md border p-3">
        {report.isError ? <p role="alert">Laporan gagal dimuat.</p> : !report.data ? "Memuat…" : <>
          <p>{report.data.day} · {report.data.findings ? report.data.findings.length + " akun perlu ditinjau" : "Belum tersedia"}</p>
          {report.data.findings?.map(row => <p key={row.user_id} className="border-t py-2">{row.name} · {row.issues.join(", ")}</p>)}
        </>}
      </div>}
      <section className="space-y-3 border-t pt-4">
        <h3 className="font-semibold">Akhir masa kerja dan serah terima</h3>
        <p>Jadwal {data.work.jadwal.length} · Tugas {data.work.tugas.length} · BKO {data.work.bko.length} · Bawahan {data.work.bawahan.length} · Menunggu tinjauan {data.work.pending}</p>
        {(ended || pending) && data.work.jadwal.length > 0 && <details className="rounded-md border p-3">
          <summary className="cursor-pointer font-medium">Tinjau jadwal untuk penggantian</summary>
          <ul className="my-2 max-h-44 overflow-auto">{data.work.jadwal.map((item,index) => <li key={index}>{item}</li>)}</ul>
          <Link className="underline" href="/schedules">Buka penjadwalan shift</Link>
        </details>}
        {pending ? <div>Berhenti {pending.effective_on} pukul 00.00 ({data.timezone}) <Button disabled={busy} variant="outline" onClick={() => change.mutate({route:"/exit/"+pending.id})}>Batalkan jadwal</Button></div>
          : !ended ? <>
            <label>Tanggal berhenti <input className="rounded-md border p-2" type="date" value={date} disabled={busy} onChange={e => {setDate(e.target.value);setConfirm(false);}} /></label>
            <p>Akun, sesi, perangkat dan peran akan dicabut mulai pukul 00.00 ({data.timezone}). Serah terima diproses terpisah.</p>
            <Button disabled={!date || busy} onClick={() => confirm ? change.mutate({route:"/exit",body:{effective_on:date}}) : setConfirm(true)}>
              {confirm ? "Konfirmasi penghentian " + date : "Tinjau penghentian"}
            </Button>
          </> : handover && <>
            <p>Berhenti {handover.effective_on}. Tinjau jadwal dan BKO tersisa di modul operasional. Akses tetap dicabut bila pengalihan gagal.</p>
            {(data.work.bawahan.length > 0 || data.work.tugas.length > 0) && <EmployeePicker value={replacement} onChange={select} params={{organization_id:employee.organization_id}} ariaLabel="Pengganti" placeholder="Pilih pengganti aktif" />}
            {data.work.bawahan.length > 0 && <Button disabled={!replacement || busy} onClick={() => transfer()}>Alihkan bawahan dan tinjauan atasan</Button>}
            {data.tasks.map(task => <div key={task.id} className="flex flex-wrap items-center justify-between gap-2 border-t py-2">
              <span>{task.post} · {task.start} – {task.end} ({data.timezone})</span>
              {task.available ? <Button variant="outline" disabled={!replacement || busy} onClick={() => transfer(task.id)}>Alihkan melalui BKO</Button> : <span>Tinjau tugas yang sudah dimulai</span>}
            </div>)}
          </>}
      </section>
      {change.isError && <p role="alert">Perubahan gagal. Periksa kembali data, kewenangan dan persetujuan di Pusat Keamanan.</p>}
      {change.isSuccess && <p role="status">Perubahan tersimpan.</p>}
    </CardContent>
  </Card>;
}
