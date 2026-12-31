"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { DatabaseBackup, Download, LoaderCircle, RotateCcw, Trash2, Upload } from "lucide-react";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { api, saveBlob } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";

type Archive = { name: string; kind: string; at: number; size: number };
type Event = { at: number; actor: string; action: string; name: string; result: string; ip: string | null };
type Status = {
  files: Archive[]; events: Event[]; free: number; schedule: string;
  progress: string | null; ready: boolean; result: string | null;
};
const base = "admin/database-backups";
const date = (at: number) => new Date(at * 1000).toLocaleString("id-ID", {
  timeZone: "Asia/Jakarta", dateStyle: "medium", timeStyle: "medium",
});
const size = (bytes: number) => (bytes / 1048576).toLocaleString("id-ID", { maximumFractionDigits: 2 }) + " MB";

export default function DatabaseBackups() {
  const [pending, setPending] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Archive | null>(null);
  const [ticket, setTicket] = useState("");
  const query = useQuery({
    queryKey: ["database-backups"],
    queryFn: () => api.get<Status>(base),
    refetchInterval: (q) => q.state.data?.progress ? 2000 : 15000,
    retry: false,
  });
  const data = query.data;
  const busy = Boolean(pending || data?.progress || !data?.ready);
  async function run(label: string, task: () => Promise<void>) {
    setPending(label);
    setError("");
    setNotice("");
    try {
      await task();
      await query.refetch();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Proses gagal.");
    } finally {
      setPending("");
    }
  }
  async function upload(file: File) {
    if (!file.size || !file.name.endsWith(".dump")) throw new Error("Pilih arsip .dump terenkripsi.");
    const id = crypto.randomUUID();
    const chunk = 4 * 1024 * 1024;
    for (let offset = 0; offset < file.size; offset += chunk) {
      setPending("Mengunggah " + Math.floor(100 * offset / file.size) + "%");
      const final = offset + chunk >= file.size;
      await api.post(base + "/upload/" + id, undefined, {
        params: { offset, final }, binary: file.slice(offset, offset + chunk, "application/octet-stream"),
      });
    }
    setNotice("Arsip terverifikasi. Pilih Restore di riwayat untuk melanjutkan.");
  }
  if (!data) return query.error ? <Alert variant="destructive">{query.error.message}</Alert> : <LoadingBlock />;
  const last = data.files.find((f) => f.kind !== "Upload");
  const metrics = [
    ["Backup terakhir (WIB)", last ? date(last.at) : "Belum ada"],
    ["Total arsip", data.files.length + " file"],
    ["Penyimpanan terpakai", size(data.files.reduce((sum, f) => sum + f.size, 0))],
    ["Ruang tersedia", size(data.free)],
  ];
  return <div className="space-y-6">
    <PageHeader title="Backup & Restore" description="Database seluruh organisasi · Arsip terenkripsi · Foto dan dokumen eksternal dicadangkan terpisah." />
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {metrics.map(([label,value]) => <div key={label} className="rounded-lg border bg-card p-4">
        <p className="text-sm text-muted-foreground">{label}</p>
        <p className="mt-2 text-lg font-semibold tabular-nums">{value}</p>
      </div>)}
    </div>
    {!data.ready && <Alert variant="warning">Worker pencadangan belum aktif. Periksa layanan database-backup.</Alert>}
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border bg-card p-4">
      <form key={data.schedule} className="flex flex-wrap items-center gap-2" onSubmit={(e) => {
        e.preventDefault();
        const at = new FormData(e.currentTarget).get("at");
        void run("Menyimpan jadwal", async () => {
          await api.post(base + "/schedule", { at });
          setNotice("Jadwal disimpan.");
        });
      }}>
        <label htmlFor="at" className="text-sm">Setiap hari pukul</label>
        <Input className="w-32" type="time" id="at" name="at" defaultValue={data.schedule} required />
        <span className="text-sm">WIB · Retensi 14 hari</span>
        <Button disabled={busy} variant="outline">Simpan jadwal</Button>
      </form>
      <div className="flex flex-wrap gap-2">
        <input id="upload" type="file" accept=".dump" hidden disabled={busy} onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void run("Mengunggah", () => upload(file));
        }} />
        <Button disabled={busy} variant="outline" onClick={() => document.getElementById("upload")?.click()}><Upload />Upload Backup</Button>
        <Button disabled={busy} onClick={() => run("Meminta backup", async () => {
          await api.post(base + "/manual");
        })}><DatabaseBackup />Backup Sekarang</Button>
      </div>
    </div>
    {(pending || data.progress) ? <Alert><LoaderCircle className="size-4 animate-spin" />{pending || data.progress}</Alert>
      : (notice || data.result) && <Alert>{notice || data.result}</Alert>}
    {(error || query.error) && !selected && <Alert variant="destructive">{error || query.error?.message}</Alert>}
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Riwayat backup</h2>
      {!data.files.length && <p className="text-sm text-muted-foreground">Belum ada cadangan.</p>}
      {data.files.map((file) => <div key={file.name} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4">
        <div><p className="font-medium">{date(file.at)} WIB · {file.kind}</p>
          <p className="text-sm text-muted-foreground">{size(file.size)} · Tersedia · {file.name.slice(-13,-5)}</p></div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" disabled={busy} onClick={() => run("Mengunduh", async () => {
            await stepUp(true);
            saveBlob(await api.post<Blob>(base + "/download", { name: file.name }, { asBlob: true }), file.name);
          })}><Download />Download</Button>
          <Button size="sm" variant="outline" disabled={busy} onClick={() => {
            setError(""); setTicket(""); setSelected(file);
          }}><RotateCcw />Restore</Button>
          <Button size="sm" variant="ghost" className="text-destructive" disabled={busy} onClick={() => {
            if (confirm("Hapus permanen arsip " + file.name + "?")) void run("Menghapus", async () => {
              await stepUp(true);
              await api.post(base + "/delete", { name: file.name });
              setNotice("Arsip dihapus.");
            });
          }}><Trash2 />Hapus</Button>
        </div>
      </div>)}
    </section>
    <section>
      <h2 className="mb-2 text-lg font-semibold">Riwayat aktivitas</h2>
      {data.events.map((event,i) => <div key={i} className="border-b py-3 text-sm">
        <p>{date(event.at)} WIB · {event.action} · {event.result}</p>
        <p className="break-all text-xs text-muted-foreground">{event.actor} {event.ip} · {event.name}</p>
      </div>)}
    </section>
    <Dialog open={!!selected} onOpenChange={(open) => { if (!open && !pending) setSelected(null); }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Restore database · {ticket ? "2" : "1"} dari 2</DialogTitle>
          <DialogDescription>Semua organisasi akan kembali ke kondisi {selected && date(selected.at)} WIB. Perubahan setelah itu akan hilang. Pengguna harus masuk kembali.</DialogDescription>
        </DialogHeader>
        <p className="break-all text-sm">{selected?.name}</p>
        {error && <Alert variant="destructive">{error}</Alert>}
        {selected && <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          const name = selected.name;
          const form = new FormData(e.currentTarget);
          e.currentTarget.reset();
          void run("Memverifikasi", async () => {
            if (!ticket) {
              setTicket((await api.post<{ticket:string}>(base + "/confirm", { name })).ticket);
              return;
            }
            try {
              await stepUp(true);
              await api.post(base + "/restore", { name, ticket, phrase: form.get("phrase"), password: form.get("password") });
              setSelected(null);
              setNotice("Permintaan restore diterima.");
            } finally { setTicket(""); }
          });
        }}>
          {ticket && <>
            <label className="block text-sm">Ketik RESTORE DATABASE<Input name="phrase" required pattern="RESTORE DATABASE" autoComplete="off" /></label>
            <label className="block text-sm">Kata sandi Super Admin<Input type="password" name="password" autoComplete="current-password" required /></label>
          </>}
          <DialogFooter>
            <Button disabled={!!pending} type="button" variant="outline" onClick={() => setSelected(null)}>Batal</Button>
            <Button disabled={busy} variant="destructive">{ticket ? "Restore Sekarang" : "Saya mengerti, lanjutkan"}</Button>
          </DialogFooter>
        </form>}
      </DialogContent>
    </Dialog>
  </div>;
}
