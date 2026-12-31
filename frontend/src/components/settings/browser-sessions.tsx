"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { api } from "@/lib/api/client";
import { DeviceManagement } from "./device-management";
import { CriticalReviews } from "./critical-reviews";
import { SecurityReview } from "./security-center";
import { stepUp } from "@/lib/auth/passkeys";

type Browser = {
  id: string; label: string | null; current: boolean; last_login: string; trusted_until: string | null;
  sessions: { id: string; current: boolean; expires_at: string }[];
};
const time = (value: string) => new Date(value).toLocaleString("id-ID", {dateStyle: "medium", timeStyle: "short"});

export function BrowserSessions({ actor, close, logout, canMonitor, supervisor }: { supervisor?: boolean; canMonitor?: boolean; actor: string; close: () => void; logout: () => void }) {
  const [tab, setTab] = useState("sessions");
  const review = tab === "security";
  const [label, setLabel] = useState("");
  const cache = useQueryClient();
  const browsers = useQuery({
    queryKey: ["web-sessions", actor], retry: false,
    queryFn: () => api.get<Browser[]>("auth/web/sessions"),
  });
  const action = useMutation({
    mutationFn: async ({ path }: { path: string; current?: boolean }) => {
      if (path === "monitor" || path === "logout-all") {
        await api.post("auth/web/" + path, {});
        notifyTabs();
        if (path === "monitor") window.location.replace("/dashboard");
      } else if (path === "trust") {
        await stepUp();
        await api.post("auth/web/trust", { label: label.trim() });
      } else {
        await api.delete("auth/web/" + path);
      }
    },
    onSuccess: async (_, variables) => {
      if (variables.path === "monitor") return;
      if (variables.current) { close(); logout(); return; }
      setLabel("");
      await cache.invalidateQueries({ queryKey: ["device-management"] });
      await browsers.refetch();
    },
  });
  return <Dialog open onOpenChange={value => { if (!value) close(); }}>
    <DialogContent className="max-h-[85vh] overflow-auto">
      <DialogHeader>
        <DialogTitle>Pusat keamanan</DialogTitle>
        <DialogDescription>Peramban tepercaya tetap memerlukan kunci akses saat masuk. Menghapus peramban mengakhiri semua sesinya.</DialogDescription>
      </DialogHeader>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant={tab === "sessions" ? "default" : "outline"} aria-pressed={tab === "sessions"}
          onClick={() => setTab("sessions")}>Peramban dan sesi</Button>
        <Button size="sm" variant={review ? "default" : "outline"} aria-pressed={review}
          onClick={() => setTab("security")}>Akses dan peringatan</Button>
        <Button size="sm" variant={tab === "reviews" ? "default" : "outline"} aria-pressed={tab === "reviews"}
          onClick={() => setTab("reviews")}>Persetujuan</Button>
      </div>
      {tab === "reviews" ? <CriticalReviews actor={actor} /> : review ? <SecurityReview actor={actor} close={close} /> : <>
      {supervisor && <DeviceManagement key={actor} actor={actor} supervisor />}
      {browsers.isPending && <p role="status">Memuat sesi…</p>}
      {browsers.isError && <p role="alert">Masuk dengan kunci akses untuk mengelola sesi web.</p>}
      {browsers.data && <div className="flex flex-wrap gap-2">
        {canMonitor && <Button disabled={action.isPending} onClick={() => action.mutate({ path: "monitor" })}>
          Buka mode monitor
        </Button>}
        <Button variant="outline" disabled={action.isPending} onClick={() => {
          if (window.confirm("Akhiri semua sesi web dan seluler, termasuk sesi ini?"))
            action.mutate({ path: "logout-all", current: true });
        }}>Keluar dari semua perangkat</Button>
      </div>}
      {browsers.data?.map(browser => <section className="space-y-2 border-t pt-3 text-sm" key={browser.id}>
        <strong>{browser.label || "Peramban"}{browser.current && " (saat ini)"}</strong>
        <p>Terakhir masuk {time(browser.last_login)}</p>
        {browser.trusted_until && <p>Dipercaya hingga {time(browser.trusted_until)}</p>}
        {browser.sessions.map(session => <div key={session.id} className="flex flex-wrap items-center justify-between gap-2">
          <span>{session.current ? "Sesi ini" : "Sesi lain"} · hingga {time(session.expires_at)}</span>
          <Button variant="outline" size="sm" disabled={action.isPending}
            onClick={() => action.mutate({ path: "sessions/" + session.id, current: session.current })}>Akhiri sesi</Button>
        </div>)}
        {browser.current && <div className="flex flex-wrap gap-2">
          <Input className="min-w-36 flex-1" placeholder="Nama peramban" aria-label="Nama peramban" maxLength={64}
            value={label} onChange={e => setLabel(e.target.value)} />
          <Button disabled={!label.trim() || action.isPending} onClick={() => action.mutate({ path: "trust" })}>Percayai 30 hari</Button>
        </div>}
        <Button variant="ghost" size="sm" disabled={action.isPending}
          onClick={() => action.mutate({ path: "browsers/" + browser.id, current: browser.current })}>Hapus peramban</Button>
      </section>)}
      {action.isError && <p role="alert">Tindakan gagal. Periksa kunci akses dan coba lagi.</p>}
      </>}
    </DialogContent>
  </Dialog>;
}

function notifyTabs() {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel("session-mode");
  channel.postMessage("reload");
  channel.close();
}

type MonitorData = {
  generated_at: string;
  hadir_tercatat: number;
  belum_check_in: number;
  kekurangan_personel: number;
};

export function MonitorScreen({ actor, logout }: { actor: string; logout: () => void }) {
  const monitor = useQuery({
    queryKey: ["monitor", actor],
    queryFn: () => api.get<MonitorData>("auth/web/monitor"),
    refetchInterval: 60_000,
    retry: false,
  });
  const unlock = useMutation({
    mutationFn: () => stepUp(),
    onSuccess: () => {
      notifyTabs();
      window.location.replace("/dashboard");
    },
  });
  return <main className="mx-auto max-w-6xl space-y-8 p-8">
    <h1 className="text-3xl font-semibold">Monitor kehadiran</h1>
    {monitor.isPending && <p role="status">Memuat ringkasan…</p>}
    {monitor.isError && <p role="alert">Ringkasan tidak tersedia. Mencoba lagi dalam satu menit.</p>}
    {monitor.isSuccess && <>
      <p>Diperbarui {time(monitor.data.generated_at)}</p>
      <dl className="grid gap-6 sm:grid-cols-3">
        {([["Hadir hari ini", monitor.data.hadir_tercatat],
           ["Belum masuk shift", monitor.data.belum_check_in],
           ["Kekurangan personel", monitor.data.kekurangan_personel]] as const).map(([label, count]) =>
          <div key={label} className="space-y-4 rounded-xl border border-line p-6">
            <dt>{label}</dt><dd className="text-6xl font-semibold tabular-nums">{count}</dd>
          </div>)}
      </dl>
    </>}
    <Button disabled={unlock.isPending} onClick={() => unlock.mutate()}>Verifikasi untuk kembali ke administrasi</Button>
    <Button variant="ghost" onClick={logout}>Keluar</Button>
    {unlock.isError && <p role="alert">Verifikasi gagal. Mode monitor tetap aktif.</p>}
  </main>;
}
