"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api/client";
import { dateLabel } from "@/lib/timezone";

const labels = { start: "Awal shift", middle: "Tengah shift", end: "Akhir shift" };
const services = { security: "Sekuriti", cleaning: "Kebersihan", driver: "Pengemudi", manpower: "Tenaga kerja" };
type Digest = {
  id: string; office_name: string; service_line: keyof typeof services;
  duty_date: string; due_at: string; timezone: string; phase: keyof typeof labels;
  starts_at: string; ends_at: string; generated_at: string;
  metrics: {
    need: number; filled: number; basis: string; shortfall: number; present: number;
    active_cases: number; sos: number; handovers: number; pending_handovers: number;
    pending_review: number; activities?: number; scans?: number; incidents?: number;
  };
};

function DigestItem({ digest: d }: { digest: Digest }) {
  const m = d.metrics;
  const time = new Intl.DateTimeFormat("id-ID", { timeZone: d.timezone, hour: "2-digit", minute: "2-digit" });
  const local = (stamp: string) => time.format(new Date(stamp));
  return (
    <li className="space-y-1 py-3 text-xs leading-5 text-ops-muted">
      <div className="flex flex-wrap justify-between gap-1 font-semibold text-ink">
        <span>{labels[d.phase]} · {d.office_name} · {services[d.service_line]}</span>
        <time dateTime={d.due_at}>{new Intl.DateTimeFormat("id-ID", { timeZone: d.timezone, day: "numeric", month: "short" }).format(new Date(d.due_at))} · {local(d.due_at)} ({d.timezone})</time>
      </div>
      <p>Tanggal bertugas {dateLabel(d.duty_date)} · {local(d.starts_at)}–{local(d.ends_at)}</p>
      <p>{m.filled}/{m.need} terisi{m.basis === "scheduled_shift" && " (perkiraan)"} · {m.shortfall} kurang · {m.pending_review} perlu tinjauan</p>
      {d.phase !== "start" && <p>{m.present} hadir · {m.active_cases} masalah aktif · {m.sos} SOS
        {m.scans != null && ` · ${m.scans} pemindaian patroli · ${m.incidents} insiden`}
        {m.activities != null && ` · ${m.activities} aktivitas kebersihan`}</p>}
      {d.phase === "end" && <p>{m.handovers} serah terima selesai · {m.pending_handovers} serah terima tertunda</p>}
      {Date.parse(d.generated_at) - Date.parse(d.due_at) > 120000 &&
        <p>Disusun terlambat dari data yang tersedia saat pemrosesan.</p>}
    </li>
  );
}

export function DigestPanel({ scopeKey, organization, selectedId, service, day }: {
  scopeKey: unknown[]; organization?: string; selectedId: string; service?: string; day?: string;
}) {
  const [open, setOpen] = useState(false);
  const query = useQuery({
    queryKey: ["dashboard-digests", ...scopeKey, organization, selectedId, service, day],
    enabled: open, retry: false, refetchInterval: open && !day ? 60000 : false,
    queryFn: ({ signal }) => api.get<Digest[]>("admin/dashboard/shift-digests", {
      params: { organization_id: organization || undefined, office_id: selectedId || undefined,
        service_line: service || undefined, duty_date: day }, signal,
    }),
  });
  return (
    <details className="ops-panel rounded border border-line bg-white p-4 xl:col-span-2"
      onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer text-sm font-semibold text-ink">Ringkasan per shift</summary>
      {open && <div className="mt-3">
        <p className="text-xs text-ops-muted">Hingga 30 ringkasan terbaru menurut waktu lokasi. Akses seluruh lokasi diperlukan.</p>
        {query.isError || query.isPaused ? (
          <p role="alert" className="mt-3 text-sm text-red-800">Ringkasan shift tidak tersedia.{" "}
            <button type="button" onClick={() => void query.refetch()} className="underline">Coba lagi</button>
          </p>
        ) : query.isPending ? <p role="status">Memuat ringkasan shift…</p>
          : !query.data.length ? <p className="mt-3 text-sm">Belum ada ringkasan shift dalam cakupan ini.</p>
          : <ul className="max-h-96 divide-y divide-line-soft overflow-y-auto">
            {query.data.map((d) => <DigestItem digest={d} key={d.id} />)}
          </ul>}
      </div>}
    </details>
  );
}
