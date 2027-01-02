"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { api } from "@/lib/api/client";

type Stamp = { checked_at: string; reported_at: string | null };
const errorLabels = { timeout: "Batas waktu", storage: "Penyimpanan foto", receipt: "Konfirmasi belum diterima", other: "Lainnya" };
type Queue = { last_attempt_at?: string | null; error_category?: keyof typeof errorLabels | null; ticket: string; state: "observed" | "empty" | "attempted" | "requested"; retry_id?: string; contact: string; oldest_at: string | null; pending: number };
type Sources = {
  incidents: { pilot_available: boolean; groups: { site: string | null; service: string | null; alerts: { title: string; severity: number }[]; queues: Queue[] }[] };
  devices: { active: number; versions: Record<string, number>; crash_free_percent: number | null;
    diagnostics?: { start: string; end: string; reported_at: string; measured: number; sessions: number } | null;
  };
  attendance: {
    total: number; accepted: number; unclassified: number; success_percent: number | null;
    sites: Array<{ site: string | null; review: number; rejected: number }>;
  };
  sync: { failed: number; partial: number; manual_pending: number; oldest_at: string | null; local_queue: number | null };
};

function time(value: string | null) {
  return value ? new Date(value).toLocaleString("id-ID") : "Belum ada laporan";
}

function percentage(value: number | null) {
  return value == null ? "Tidak tersedia" : value.toLocaleString("id-ID") + "%";
}

function Source<K extends keyof Sources>({ actor, org, name, title, children }: {
  actor: string; org: string; name: K; title: string;
  children: (data: Stamp & Sources[K]) => ReactNode;
}) {
  const query = useQuery({
    queryKey: ["mobile-health", actor, org, name],
    queryFn: ({ signal }) => api.get<Stamp & Sources[K]>(
      `/admin/mobile-config/health/${org}/${name}`, { signal, cache: "no-store" },
    ),
    refetchInterval: name === "sync" || name === "incidents" ? 30_000 : 300_000,
    gcTime: 0,
    retry: false,
  });
  return <section className="space-y-2 rounded-lg border p-4">
    <h3 className="font-medium">{title}</h3>
    {query.isError ? <div role="alert">
      Sumber tidak tersedia.{" "}
      <button type="button" onClick={() => void query.refetch()} className="underline">Coba lagi</button>
    </div> : query.data ? <>
      {children(query.data)}
      <p className="border-t pt-2 text-xs text-muted-foreground">
        Laporan terakhir · {time(query.data.reported_at)}<br />
        Diperiksa · {time(query.data.checked_at)}
      </p>
    </> : <p>Memuat…</p>}
  </section>;
}

function QueueReport({ row, actor, org }: { row: Queue; actor: string; org: string }) {
  const cache = useQueryClient();
  const retry = useMutation({
    mutationFn: () => api.post<{retry_id:string}>(`/admin/mobile-config/health/${org}/retry/${row.ticket}`, {}),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["mobile-health", actor, org, "incidents"] }),
    retry: false,
  });
  const status = { observed: "Belum diminta", requested: "Menunggu perangkat", attempted: "Dicoba perangkat", empty: "Perangkat melaporkan antrean kosong" };
  return <div className="space-y-1 border-t py-2">
    <p>{row.pending} absensi tertunda · Kontak terakhir {time(row.contact)}</p>
    {row.oldest_at && <p>Tertua sejak {time(row.oldest_at)}</p>}
    {row.last_attempt_at && <p>Percobaan terakhir menurut perangkat · {time(row.last_attempt_at)}</p>}
    {row.error_category && <p>Kendala · {errorLabels[row.error_category]}</p>}
    <p>{status[row.state]} {row.retry_id}</p>
    {row.pending > 0 && row.state !== "requested" && <button type="button" className="underline" disabled={retry.isPending} onClick={() => retry.mutate()}>Minta sinkronisasi ulang</button>}
    {retry.isError && <p role="alert">Permintaan belum dikonfirmasi. Periksa verifikasi akun dan muat ulang.</p>}
  </div>;
}

export function MobileHealth({ actor, scopes }: { actor: string; scopes: Record<string, string> }) {
  const [selection, select] = useState("");
  const organizations = Object.keys(scopes).filter(key => key.startsWith("organization:"));
  const selected = organizations.includes(selection) ? selection : organizations[0];
  if (!selected) return null;
  const context = { actor, org: selected.slice("organization:".length) };
  return <section className="space-y-3 text-sm">
    <h2 className="text-lg font-semibold">Monitoring Aplikasi Mobile</h2>
    <label className="block">Organisasi yang dipantau
      <select className="mt-1 block w-full rounded-md border bg-background p-2" value={selected} onChange={e => select(e.target.value)}>
        {organizations.map(key => <option key={key} value={key}>{scopes[key]}</option>)}
      </select>
    </label>
    <p>Statistik 24 jam terakhir diperbarui tiap 5 menit. Sesi pilot mengikuti periode laporan. Sinkronisasi diperiksa tiap 30 detik saat halaman aktif.</p>
    <Source {...context} name="incidents" title="Insiden dan antrean perangkat">
      {data => <>
        <p>Permintaan dijalankan saat aplikasi aktif dan terhubung. Laporan perangkat tidak membuktikan penerimaan server.</p>
        {!data.pilot_available && <p>Sinyal pilot belum tersedia atau kedaluwarsa. Periksa sumber secara manual.</p>}
        {!data.groups.length && <p>Belum ada laporan antrean yang perlu ditampilkan.</p>}
        {data.groups.map((group, index) => <section key={index}>
          <h4 className="font-semibold">{group.site ?? "Lokasi tidak diketahui"} · {group.service ?? "Layanan lain"}</h4>
          {group.alerts.map(a => <p key={a.title} className="font-medium text-destructive">SEV-{a.severity} · {a.title} · Respons {a.severity === 1 ? "15 menit" : a.severity === 2 ? "1 jam" : "3 hari kerja"}</p>)}
          {group.queues.map(row => <QueueReport key={row.ticket} row={row} {...context} />)}
        </section>)}
      </>}
    </Source>
    <div className="grid gap-3 lg:grid-cols-3">
      <Source {...context} name="devices" title="Perangkat terikat">
        {data => <>
          <p className="text-xl font-semibold">{data.active} aktif</p>
          <p>Kontak terakhir melalui autentikasi perangkat.</p>
          <ul>{Object.entries(data.versions).map(([version, count]) =>
            <li key={version}>{version === "unknown" ? "Versi tidak dikenal" : version} · {count} perangkat</li>)}</ul>
          <p>Sesi bebas crash · {percentage(data.crash_free_percent)}</p>
          {data.diagnostics && <div>
            <p>Cakupan pilot · {data.diagnostics.measured} dari {data.diagnostics.sessions} sesi terukur</p>
            <p>Periode · {time(data.diagnostics.start)} – {time(data.diagnostics.end)}</p>
            <p>Kontak diagnostik terlama · {time(data.diagnostics.reported_at)}</p>
          </div>}
        </>}
      </Source>
      <Source {...context} name="attendance" title="Keberhasilan absensi">
        {data => <>
          <p className="text-xl font-semibold">{percentage(data.success_percent)}</p>
          <p>{data.accepted} dari {data.total} peristiwa masuk dan pulang langsung diterima server.</p>
          {data.unclassified > 0 && <p>{data.unclassified} hasil belum terklasifikasi.</p>}
          <ul>{data.sites.map((row,index) => <li key={index}>
            {row.site ?? "Lokasi tidak diketahui"} · {row.review} perlu ditinjau, {row.rejected} ditolak
          </li>)}</ul>
        </>}
      </Source>
      <Source {...context} name="sync" title="Sinkronisasi absensi">
        {data => <>
          <p className="text-xl font-semibold">{data.failed} batch gagal</p>
          <p>{data.partial} batch ditolak sebagian. Penolakan dapat berasal dari aturan bisnis.</p>
          <p>{data.manual_pending} laporan terlambat masih menunggu pemeriksaan manual, termasuk sebelum 24 jam terakhir.</p>
          {data.oldest_at && <p>Tertua · {Math.floor((Date.parse(data.checked_at)-Date.parse(data.oldest_at))/60000)} menit</p>}
          <p>Antrean lokal perangkat · {data.local_queue ?? "Tidak tersedia"}</p>
        </>}
      </Source>
    </div>
  </section>;
}
