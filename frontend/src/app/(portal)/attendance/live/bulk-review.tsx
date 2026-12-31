"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pagination } from "@/components/shared/pagination";
import { api } from "@/lib/api/client";
import type { Paginated } from "@/lib/api/types";
import { timestampIn, zoneLabel } from "@/lib/timezone";
import { pendingPath } from "./review-decision";
import type { VersionedRecord } from "./time-correction";

type Outcome = {
  preview_id: string;
  owner: string;
  items: { id: string; status: string; message: string }[];
};

function caption(row: VersionedRecord) {
  const time = row.actual_check_in ? timestampIn(row.office_timezone).format(new Date(row.actual_check_in)) : "Belum masuk";
  return [row.employee_name, row.employee_number, row.office_name, row.shift_name, row.attendance_date,
    time, zoneLabel(row.office_timezone)].filter(Boolean).join(" · ");
}

export function BulkReview({ scope, close }: { scope: string; close: () => void }) {
  const cache = useQueryClient();
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<VersionedRecord[]>([]);
  const [decision, setDecision] = useState("");
  const [reason, setReason] = useState("");
  const [evidence, setEvidence] = useState("");
  const [result, setResult] = useState<Outcome>();
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const queue = useQuery({
    queryKey: ["review-queue", scope, "bulk", page],
    enabled: !result, retry: false, gcTime: 0, refetchOnWindowFocus: false,
    queryFn: () => api.get<Paginated<VersionedRecord>>(pendingPath, { params: { page, page_size: 50 } }),
  });
  const site = selected[0]?.office_id;
  const candidates = queue.data?.items ?? [];
  const eligible = result?.items.filter(item => item.status === "eligible").length ?? 0;
  const processed = result?.items.filter(item => ["approved", "rejected"].includes(item.status)).length ?? 0;
  const complete = !!site && !!decision && reason.trim().length >= 5 && evidence.trim().length >= 3;
  const chosen = new Map(selected.map(row => [row.id, row]));
  function selectRows(rows: VersionedRecord[]) {
    const office = site || rows[0]?.office_id;
    setSelected([...selected, ...rows.filter(row => !chosen.has(row.id) && row.office_id === office)].slice(0, 150));
  }
  async function submit() {
    if (!complete || inFlight.current || done) return;
    inFlight.current = true;
    setBusy(true);
    setError("");
    const path = result ? result.preview_id + "/execute" : "preview";
    try {
      const response = await api.post<Outcome>("attendance/approvals/bulk/" + path, {
        office_id: site, decision, reason: reason.trim(), evidence: evidence.trim(),
        items: selected.map(({ id, review_version }) => ({ id, review_version })),
      });
      setResult(response);
      setDone(!!result);
    } catch {
      setError(result ? "Hasil belum terkonfirmasi. Periksa antrean sebelum membuat pratinjau baru." :
        "Pratinjau gagal dimuat. Periksa pilihan dan hak akses Anda.");
      if (result) setResult(undefined);
    } finally {
      if (result) {
        for (const key of ["review-queue", "attendance-records", "attendance-matrix", "dashboard-summary",
          "attendance-patterns", "attendance-timeline", "attendance-location-audit", "attendance-sync", "photo-reviews"]) {
          void cache.invalidateQueries({ queryKey: [key] });
        }
      }
      setBusy(false);
      inFlight.current = false;
    }
  }

  return <section aria-label="Gangguan bersama" className="space-y-4 text-sm">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-xl font-semibold">Gangguan bersama</h2>
      <Button variant="outline" disabled={busy} onClick={close}>Kembali ke antrean</Button>
    </div>
    {error && <p role="alert">{error}</p>}
    {!result ? <fieldset disabled={busy} className="space-y-4">
      <p>Pilih hingga 150 pengajuan dari satu lokasi. Pilihan tersimpan saat pindah halaman. Anda menjadi penanggung jawab keputusan ini.</p>
      <div className="flex flex-wrap items-center gap-3">
        <strong role="status">{selected.length} dipilih {site && "· " + selected[0].office_name}</strong>
        <Button size="sm" variant="outline" disabled={!site || selected.length >= 150}
          onClick={() => selectRows(candidates)}>Pilih lokasi ini di halaman ini</Button>
        <Button size="sm" variant="ghost" disabled={!site} onClick={() => setSelected([])}>Kosongkan pilihan</Button>
      </div>
      {queue.isPending ? <p>Memuat pengajuan…</p> : queue.isError ?
        <p role="alert">Antrean gagal dimuat. Buka kembali antrean.</p> :
        !candidates.length ? <p>Tidak ada pengajuan di halaman ini.</p> :
        <div className="max-h-80 divide-y overflow-y-auto rounded-lg border bg-white">
          {candidates.map(row => <label key={row.id} className="flex items-start gap-3 p-3 has-[:checked]:bg-teal-50">
            <input className="mt-1" type="checkbox" checked={chosen.has(row.id)}
              disabled={!chosen.has(row.id) && (selected.length >= 150 || (!!site && row.office_id !== site))}
              onChange={event => event.target.checked ? selectRows([row]) : setSelected(selected.filter(r => r.id !== row.id))} />
            <span>{caption(row)}</span>
          </label>)}
        </div>}
      <Pagination result={queue.data} page={page} onPageChange={setPage} />
      <div className="grid gap-3 md:grid-cols-2">
        <label>Alasan bersama (minimal 5 karakter)
          <Input maxLength={300} value={reason} onChange={e => setReason(e.target.value)} /></label>
        <label>Referensi bukti bersama (minimal 3 karakter)
          <Input maxLength={200} value={evidence} onChange={e => setEvidence(e.target.value)} /></label>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        {["approve", "reject"].map(value => <label key={value} className="flex items-center gap-2">
          <input type="radio" name="batch-decision" checked={decision === value} onChange={() => setDecision(value)} />
          {value === "approve" ? "Setujui yang memenuhi syarat" : "Tolak yang memenuhi syarat"}
        </label>)}
        <Button disabled={!complete || busy} onClick={submit}>{busy ? "Memeriksa…" : "Pratinjau dampak"}</Button>
      </div>
    </fieldset> : <>
      <h3 role="status" className="text-base font-semibold">
        {done ? "Hasil keputusan" : "Pratinjau dampak"} · {done ? processed : eligible} dari {result.items.length} {done ? "diproses" : "memenuhi syarat"}
      </h3>
      <p className="break-words">Penanggung jawab · {result.owner}<br />Alasan · {reason}<br />Referensi bukti · {evidence}</p>
      <ul className="max-h-96 divide-y overflow-y-auto rounded-lg border bg-white">
        {result.items.map(item => {
          const row = chosen.get(item.id);
          const skipped = !["eligible", "approved", "rejected"].includes(item.status);
          return <li key={item.id} className="grid gap-1 p-3 sm:grid-cols-2">
            <span>{row && caption(row)}</span>
            <span className={skipped ? "text-amber-900" : "text-teal-800"}>{skipped && "Dilewati · "}{item.message}</span>
          </li>;
        })}
      </ul>
      {!done && <div className="flex flex-wrap gap-3">
        <Button disabled={busy} variant="outline" onClick={() => setResult(undefined)}>Ubah pilihan</Button>
        <Button disabled={busy || !eligible} variant={decision === "approve" ? "default" : "destructive"} onClick={submit}>
          {busy ? "Memproses…" : (decision === "approve" ? "Setujui " : "Tolak ") + eligible + " pengajuan"}
        </Button>
      </div>}
    </>}
  </section>;
}
