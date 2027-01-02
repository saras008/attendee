"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiRequest } from "@/lib/api/client";

const endpoint = "/admin/dashboard/cases";
const labels = {
  accept: "Terima", start: "Mulai tangani", submit: "Ajukan verifikasi",
  verify: "Verifikasi dan tutup", return: "Minta perbaikan", reopen: "Buka kembali",
  takeover: "Ambil alih",
};
const statuses = {
  new: "Baru", accepted: "Diterima", working: "Sedang ditangani",
  verification: "Menunggu verifikasi", closed: "Selesai",
};
const events = { ...labels, open: "Dibuat", update: "Jumlah diperbarui", escalate: "Eskalasi", import: "Dari jadwal terbit" };
const priorities = { critical: "Kritis", high: "Tinggi", medium: "Sedang", info: "Informasi" };
type Scope = { scopeKey?: readonly unknown[]; officeId?: string | null; organizationId?: string | null; serviceLine?: string | null };
type Case = {
  id: string; revision: number; site: string; date: string; service_line: string;
  shortage: number; owner: string | null; level: number; status: keyof typeof statuses;
  actions: (keyof typeof labels)[]; due_at: string | null; responded_at: string | null;
  priority: keyof typeof priorities;
  history: { action: keyof typeof events; at: string; actor?: string; note?: string; evidence?: string }[];
};
type Policy = { revision: number; settings: { high: number; critical: number; route: string[] } };
type Queue = { items: Case[]; more: boolean; policy?: Policy | null };

const roles = new Map([
  ["supervisor", "Supervisor lokasi"], ["korlap", "Koordinator lapangan"],
  ["office_admin", "Admin lokasi"], ["hr_admin", "Admin HR"],
]);

function CasePolicy({ officeId, policy }: { officeId: string; policy: Policy }) {
  const [settings, setSettings] = useState(policy.settings);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () => apiRequest(endpoint + "/policy/" + officeId, {
      method: "PUT", json: { revision: policy.revision, settings },
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["operations-cases"] }),
  });
  return <details className="mb-3 rounded-lg bg-muted/40 p-3 text-sm">
    <summary className="cursor-pointer font-medium">Atur eskalasi lokasi · Versi {policy.revision}</summary>
    <p className="my-2 text-muted-foreground">Berlaku untuk masalah baru di lokasi ini. Jika penerima tidak tersedia, pemberitahuan diteruskan ke peran berikutnya.</p>
    <form className="grid gap-3 sm:grid-cols-2" onSubmit={event => { event.preventDefault(); save.mutate(); }}>
      {(["critical", "high"] as const).map(priority => <label key={priority}>
        Batas respons · {priorities[priority]} (menit)
        <Input type="number" min={priority === "critical" ? 1 : settings.critical}
          max={priority === "critical" ? 5 : 1440} required value={settings[priority]}
          onChange={event => setSettings({ ...settings, [priority]: Number(event.target.value) })} />
      </label>)}
      {settings.route.map((role, index) => <label key={index}>
        {index === 0 ? "Penerima awal" : "Eskalasi tingkat " + index}
        <select className="mt-1 block w-full rounded-md border bg-background p-2" value={role}
          onChange={event => {
            const route = [...settings.route];
            const swap = route.indexOf(event.target.value);
            route[swap] = role;
            route[index] = event.target.value;
            setSettings({ ...settings, route });
          }}>
          {Array.from(roles, ([value, name]) => <option key={value} value={value}>{name}</option>)}
        </select>
      </label>)}
      <Button size="sm" disabled={save.isPending}>Simpan pengaturan</Button>
      {save.isError && <p role="alert">{save.error.message}</p>}
    </form>
  </details>;
}

function stamp(value: string) {
  return new Date(value).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
}

function CaseRow({ item }: { item: Case }) {
  const client = useQueryClient();
  const [note, setNote] = useState("");
  const [evidence, setEvidence] = useState("");
  const change = useMutation({
    mutationFn: (action: keyof typeof labels) => apiRequest(endpoint + "/" + item.id, {
      method: "POST", json: { revision: item.revision, action, note, evidence: evidence || undefined },
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["operations-cases"] }),
  });
  return <details className="border-t py-3 text-sm">
    <summary className="cursor-pointer space-y-1">
      <span className="font-medium">{item.site} · {item.service_line} · {item.date}</span>
      <span className="ml-2 text-xs text-muted-foreground">#{item.id.slice(0, 8)}</span>
      <span className="flex flex-wrap items-center gap-2">
        <strong className={item.priority === "critical" ? "text-red-700" : "text-amber-700"}>
          {priorities[item.priority]} · Kurang {item.shortage} orang
        </strong>
        <span>{statuses[item.status]}</span>
        <span>{item.owner ?? "Belum diambil"}</span>
        {item.level > 0 && <span>Eskalasi tingkat {item.level}</span>}
      </span>
      <span className="block text-xs text-muted-foreground">
        {item.responded_at ? "Diterima " + stamp(item.responded_at) :
          item.due_at ? "Batas respons " + stamp(item.due_at) : "Eskalasi terakhir"}
      </span>
    </summary>
    <ol className="my-3 space-y-2 border-l pl-3 text-xs">
      {item.history.map((event, index) => <li className="break-words" key={index}>
        <strong>{events[event.action]}</strong> · {stamp(event.at)} · {event.actor ?? "Sistem"}
        {event.note && <p>{event.note}</p>}
        {event.evidence && <p>Referensi bukti {event.evidence}</p>}
      </li>)}
    </ol>
    {item.actions.length > 0 && <div className="grid gap-2">
      <label>Catatan tindakan
        <Input value={note} maxLength={500} placeholder="Jelaskan langkah yang diambil tanpa data pribadi"
          onChange={e => setNote(e.target.value)} />
      </label>
      <label>Referensi bukti (opsional)
        <Input value={evidence} maxLength={120} placeholder="Nomor dokumen internal"
          onChange={e => setEvidence(e.target.value)} />
      </label>
      <div className="flex flex-wrap gap-2">{item.actions.map(action =>
        <Button key={action} size="sm" disabled={note.trim().length < 3 || change.isPending}
          onClick={() => change.mutate(action)}>{labels[action]}</Button>)}</div>
      {change.isError && <p role="alert">{change.error.message}</p>}
    </div>}
  </details>;
}

function QueuePanel({ scopeKey, officeId, organizationId, serviceLine }: Scope) {
  const [closed, setClosed] = useState(false);
  const [page, setPage] = useState(1);
  const client = useQueryClient();
  const scope = { office_id: officeId || undefined, organization_id: organizationId || undefined,
    service_line: serviceLine || undefined };
  const query = useQuery({
    queryKey: ["operations-cases", scopeKey, scope, closed, page],
    queryFn: ({ signal }) => apiRequest<Queue>(endpoint, { params: { ...scope, closed, page }, signal }),
    retry: false, refetchInterval: 60000,
  });
  const detect = useMutation({
    mutationFn: () => apiRequest<{ count: number }>(endpoint, {
      method: "POST", json: { office_id: officeId, service_line: scope.service_line },
    }),
    onSuccess: () => {
      setClosed(false);
      setPage(1);
      return client.invalidateQueries({ queryKey: ["operations-cases"] });
    },
  });
  return <section aria-label="Masalah operasional" className="rounded-xl border bg-card p-4 shadow-sm">
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold">Masalah operasional</h2>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={() => { setPage(1); setClosed(!closed); }}>
          {closed ? "Lihat yang aktif" : "Lihat yang selesai"}
        </Button>
        {officeId && <Button size="sm" disabled={detect.isPending} onClick={() => detect.mutate()}>
          Catat kekurangan shift berjalan
        </Button>}
      </div>
    </div>
    {officeId && query.isSuccess && query.data.policy &&
      <CasePolicy key={query.data.policy.revision} officeId={officeId} policy={query.data.policy} />}
    {!officeId && <p className="mb-2 text-sm text-muted-foreground">Pilih satu lokasi untuk mencatat kekurangan shift berjalan.</p>}
    {detect.isSuccess && <p role="status" className="text-sm">Terdeteksi {detect.data.count} kelompok shift dengan kekurangan.</p>}
    {detect.isError && <p role="alert">{detect.error.message}</p>}
    {query.isPending ? <p role="status">Memuat tindak lanjut…</p> : query.isError ?
      <div role="alert">Masalah operasional gagal dimuat. <Button variant="outline" size="sm" onClick={() => query.refetch()}>Coba lagi</Button></div> :
      query.data.items.length === 0 ? <p className="text-sm">Tidak ada masalah {closed ? "selesai" : "aktif"} di halaman ini.</p> :
        query.data.items.map(item => <CaseRow key={item.id + "-" + item.revision} item={item} />)}
    {(page > 1 || query.data?.more) && <div className="flex items-center justify-between gap-2 text-sm">
      <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Sebelumnya</Button>
      Halaman {page}
      <Button variant="outline" size="sm" disabled={!query.data?.more} onClick={() => setPage(page + 1)}>Berikutnya</Button>
    </div>}
  </section>;
}

export function OperationsCases(scope: Scope) {
  return <QueuePanel key={JSON.stringify(scope)} {...scope} />;
}
