"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { apiRequest, ApiError } from "@/lib/api/client";

const path = "admin/dashboard/notifications";
const channels = { whatsapp: "WhatsApp", email: "Email", deputy: "Pejabat pengganti" };
const labels = { ...channels, dashboard: "Dashboard", push: "Push" };
const states = { sent: "Terkirim", queued: "Dalam antrean", failed: "Gagal", blocked: "Ditahan", cancelled: "Dibatalkan" };
const reasons = { no_device: "Perangkat tidak tersedia", provider: "Layanan gagal", retrying: "Menunggu percobaan ulang", not_configured: "Pengiriman belum dikonfigurasi", expired_or_revoked: "Kedaluwarsa atau akses dicabut" };
type Notice = {
  id: string; reference: string; kind: "case" | "digest"; channel: keyof typeof labels;
  state: keyof typeof states; reason?: keyof typeof reasons; attempts: number;
  created_at: string; retry: boolean; urgent: boolean;
};
type Feed = { can_configure: boolean; more: boolean; items: Notice[] };
type Rule = { version: number; recipients: string[]; enabled: boolean };
type Channel = keyof typeof channels;
type Settings = { rules: Partial<Record<Channel, Rule>>; people: { id: string; name: string; digest: boolean }[] };
type Scope = { scopeKey?: readonly unknown[]; officeId?: string | null; organizationId?: string | null };

function ChannelForm({ channel, settings, office, refresh }: {
  channel: Channel; settings: Settings; office: string; refresh: () => Promise<unknown>;
}) {
  const rule = settings.rules[channel];
  const [enabled, setEnabled] = useState(rule?.enabled ?? false);
  const [selected, setSelected] = useState(rule?.recipients ?? []);
  const candidates = settings.people.filter(person => channel !== "email" || person.digest);
  const save = useMutation({
    mutationFn: () => apiRequest(path + "/channels/" + channel, {
      method: "PUT", params: { office_id: office },
      json: { version: rule?.version ?? 0, enabled, recipients: enabled ? selected : [] },
    }),
    onSuccess: async () => { await refresh(); },
  });
  return <fieldset disabled={save.isPending} className="space-y-2 rounded-md border p-3">
    <legend className="px-1 font-medium">{channels[channel]}</legend>
    <label className="flex items-center gap-2">
      <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} />
      {channel === "deputy" ? "Alihkan saat push mendesak gagal" : channel === "email" ? "Izinkan rekap shift" : "Izinkan eskalasi penting"}
    </label>
    {enabled && <>
      <div className="max-h-36 overflow-auto">
        {!candidates.length && <p>Tidak ada penerima yang memenuhi syarat.</p>}
        {candidates.map(person => <label key={person.id} className="flex items-center gap-2 py-1">
          <input type={channel === "deputy" ? "radio" : "checkbox"} name={channel}
            checked={selected.includes(person.id)}
            onChange={e => setSelected(channel === "deputy" ? [person.id] :
              e.target.checked ? [...selected, person.id] : selected.filter(id => id !== person.id))} />
          {person.name}
        </label>)}
      </div>
      {selected.some(id => !candidates.some(p => p.id === id)) &&
        <Button variant="link" size="sm" onClick={() => setSelected(selected.filter(id => candidates.some(p => p.id === id)))}>Hapus penerima tanpa akses</Button>}
    </>}
    <Button size="sm" variant="outline" disabled={enabled && (!selected.length || selected.length > 50)}
      onClick={() => save.mutate()}>{save.isPending ? "Menyimpan…" : "Simpan " + channels[channel]}</Button>
    {save.isError && <p role="alert">Gagal menyimpan. Periksa akses dan muat ulang.</p>}
  </fieldset>;
}

function Rules({ office, scopeKey }: { office: string; scopeKey?: readonly unknown[] }) {
  const [saved, setSaved] = useState(false);
  const query = useQuery({
    queryKey: ["operations-channels", scopeKey, office], retry: false, gcTime: 0,
    queryFn: ({ signal }) => apiRequest<Settings>(path + "/channels", { params: { office_id: office }, signal }),
  });
  if (query.isError) return <p role="alert">Pengaturan tidak tersedia. <Button variant="link" onClick={() => query.refetch()}>Muat ulang</Button></p>;
  if (!query.data) return <p>Memuat pengaturan…</p>;
  const settings = query.data;
  const refresh = async () => { const result = await query.refetch(); if (result.isSuccess) setSaved(true); };
  return <div className="space-y-3">
    {saved && <p role="status">Pengaturan tersimpan.</p>}
    <p>Pengiriman WhatsApp dan email memerlukan layanan pengiriman aktif. Menonaktifkan izin mengosongkan daftar penerima.</p>
    <div className="grid gap-3 lg:grid-cols-3">
      {(Object.keys(channels) as Channel[]).map(channel => <ChannelForm key={channel + settings.rules[channel]?.version}
        channel={channel} settings={settings} office={office} refresh={refresh} />)}
    </div>
  </div>;
}

function Inbox({ office, org, scopeKey }: { office: string; org?: string | null; scopeKey?: readonly unknown[] }) {
  const [page, setPage] = useState(1);
  const [failed, setFailed] = useState(false);
  const [configure, setConfigure] = useState(false);
  const query = useQuery({
    queryKey: ["operations-notifications", scopeKey, office, org, page, failed],
    retry: false, refetchInterval: 30000, gcTime: 0,
    queryFn: ({ signal }) => apiRequest<Feed>(path, {
      signal, params: { office_id: office, organization_id: org || undefined, page, failed },
    }),
  });
  const retry = useMutation({
    mutationFn: (id: string) => apiRequest(path + "/" + id + "/retry", { method: "POST", params: { office_id: office } }),
    onSuccess: async () => { await query.refetch(); },
  });
  return <Card className="space-y-3 p-4 text-sm">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="flex items-center gap-2 font-semibold"><Bell size={16} aria-hidden />Notifikasi operasional</h3>
      <label className="flex items-center gap-2"><input type="checkbox" checked={failed}
        onChange={e => { setFailed(e.target.checked); setPage(1); }} />Gagal dan ditahan</label>
    </div>
    {query.isError ? <p role="alert">{query.error instanceof ApiError && query.error.status === 403 ? "Akses notifikasi ditolak." : "Notifikasi gagal dimuat."}
      <Button variant="link" onClick={() => query.refetch()}>Coba lagi</Button></p> :
      !query.data ? <p role="status">Memuat notifikasi…</p> : <>
        {!query.data.items.length && <p>{failed ? "Tidak ada pengiriman yang gagal atau ditahan." : "Belum ada notifikasi."}</p>}
        <ul className="divide-y">
          {query.data.items.map(item => <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <div><p className="font-medium">{item.kind === "case" ? "Masalah operasional" : "Ringkasan shift"} #{item.reference} · {labels[item.channel]}</p>
              <p className="text-xs text-muted-foreground">{new Date(item.created_at).toLocaleString("id-ID", { timeZoneName: "short" })}{item.channel !== "dashboard" && " · " + item.attempts + " percobaan"}</p>
            </div>
            <div className="flex items-center gap-2">
              <span className={["failed","blocked"].includes(item.state) ? "text-destructive" : ""}>
                {states[item.state]}{item.reason && " · " + reasons[item.reason]}
              </span>
              {item.retry && <Button variant="outline" size="sm" disabled={retry.isPending} onClick={() => retry.mutate(item.id)}>Ulangi pengiriman</Button>}
            </div>
          </li>)}
        </ul>
        {retry.isError && <p role="alert">Tidak dapat mengulang. Periksa status terbaru.</p>}
        {retry.isSuccess && <p role="status">Permintaan pengulangan tercatat.</p>}
        <div className="flex flex-wrap items-center gap-2">
          {query.data.can_configure && <Button variant="outline" size="sm" aria-expanded={configure} onClick={() => setConfigure(!configure)}>Atur kanal</Button>}
          {(page > 1 || query.data.more) && <>
            <Button variant="ghost" size="sm" disabled={page === 1} onClick={() => setPage(page-1)}>Sebelumnya</Button>
            <span>{page}</span>
            <Button variant="ghost" size="sm" disabled={!query.data.more} onClick={() => setPage(page+1)}>Berikutnya</Button>
          </>}
        </div>
        {configure && query.data.can_configure && <Rules scopeKey={scopeKey} office={office} />}
      </>}
  </Card>;
}

export function OperationsNotifications({ officeId, organizationId, scopeKey }: Scope) {
  if (!officeId) return <p className="text-sm text-muted-foreground">Pilih lokasi untuk melihat notifikasi operasional.</p>;
  return <Inbox key={JSON.stringify([scopeKey,organizationId,officeId])} scopeKey={scopeKey} office={officeId} org={organizationId} />;
}
