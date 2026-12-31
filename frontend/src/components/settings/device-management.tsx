"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, RefreshCw, Smartphone } from "lucide-react";
import { useState } from "react";
import { stepUp } from "@/lib/auth/passkeys";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const views = {
  referrals: "Laporan Supervisor", decisions: "Riwayat Keputusan",
  pending: "Menunggu Persetujuan", active: "Perangkat Aktif", suspended: "Perangkat Ditangguhkan",
  apk: "Keamanan APK", notices: "Pemberitahuan", shared: "Perangkat Bersama", alerts: "Aktivitas Mencurigakan", history: "Riwayat Perangkat",
};
const actions = { refer: "Laporkan ke HR", suspend: "Tangguhkan", revoke: "Cabut akses", approve: "Setujui", deny: "Tolak" };
type Action = keyof typeof actions;
type View = keyof typeof views;
type Device = {
  id: string; name: string; organization: string; state: string; date: string;
  operation?: string; reasons?: string[]; blocked?: boolean;
  attempts?: number; delivered_at?: string | null; kind?: string; expires_at?: string; independent?: boolean; suspended_at?: string; ended_at?: string;
  office?: string | null; reason?: string | null; identity_verified?: boolean;
  last_sync_at?: string | null; account_apk_risk?: string | null; referred?: boolean; referral_reason?: string | null;
  model?: string; os_version?: string; app_version?: string; last_seen_at?: string;
};
type Result = { fresh_mfa: boolean; items: Device[]; next_cursor: string | null };
const format = (value: string) => new Date(value).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });

const reasonLabels = new Map(Object.entries({
  "Verified first registration": "Pendaftaran pertama terverifikasi",
  "Verified recovery": "Pemulihan terverifikasi",
  "Verified transfer": "Pemindahan terverifikasi",
  "Verified loss report": "Laporan kehilangan terverifikasi",
  "Signed by active installation": "Disetujui dari perangkat aktif",
  employment_end: "Hubungan kerja berakhir",
}));

const findings: Record<string, string> = {
  evidence_missing: "Bukti belum tersedia", invalid_signal_proof: "Bukti tidak valid",
  release_pins_missing: "Referensi rilis belum lengkap", package_mismatch: "Paket berbeda",
  outdated_release: "Versi lama", apk_metadata_missing: "Metadata tidak lengkap",
  signer_mismatch: "Penanda tangan berbeda", attested_signer_mismatch: "Sertifikat aplikasi berbeda",
  artifact_mismatch: "Berkas APK berbeda", unexpected_split: "Paket tambahan", debug_runtime: "Mode debug",
  root_indicators: "Indikasi root", emulator_indicators: "Indikasi emulator",
  multiple_risk_indicators: "Beberapa indikator risiko", attestation_unavailable: "Atestasi tidak tersedia",
  trust_data_unavailable: "Data verifikasi tidak tersedia", version_mismatch: "Versi berbeda",
  revoked_certificate: "Sertifikat dicabut", boot_unverified: "Boot tidak terverifikasi",
  software_attestation: "Atestasi perangkat lunak", challenge_mismatch: "Tantangan berbeda",
  app_identity_unavailable: "Identitas aplikasi tidak tersedia", invalid_attestation: "Atestasi tidak valid",
};
function description(row: Device) {
  if (row.operation) {
    const level = ({ high: "Risiko tinggi", unknown: "Belum terverifikasi", review: "Perlu ditinjau", low: "Risiko rendah" } as Record<string, string>)[row.state];
    const operation = ({ register: "Pendaftaran", login: "Masuk", refresh: "Pembaruan sesi", activate: "Aktivasi",
      transfer: "Pemindahan", "approve-transfer": "Persetujuan pemindahan", recovery: "Pemulihan",
      lost: "Laporan kehilangan", status: "Pemeriksaan status" } as Record<string, string>)[row.operation];
    return [level, operation, row.blocked && "Diblokir", ...new Set(row.reasons?.map(code => findings[code] ?? "Atestasi tidak sesuai"))].filter(Boolean).join(" · ");
  }
  if (row.attempts != null) {
    const event = ({ register: "Pendaftaran dimulai", transfer: "Pemindahan dimulai", recovery: "Pemulihan dimulai",
      lost: "Laporan kehilangan dimulai", activate: "Aktivasi dimulai", registered: "Perangkat terdaftar",
      replaced: "Perangkat diganti", suspended: "Akses ditangguhkan", revoked: "Akses dicabut" } as Record<string, string>)[row.state];
    return [event, row.delivered_at ? "Terkirim " + format(row.delivered_at) : row.attempts ? "Menunggu pengiriman ulang" : "Dalam antrean"].join(" · ");
  }
  if (row.kind) {
    const kind = row.kind === "transfer" ? "Pemindahan" : "Pemulihan";
    if (row.state === "approved" && row.expires_at && Date.parse(row.expires_at) <= Date.now()) {
      return `${kind} · ${row.id.slice(0, 8).toUpperCase()} · Masa aktivasi berakhir`;
    }
    const resolved = ({ denied: "Ditolak", redeemed: "Pengganti aktif", cancelled: "Dibatalkan" } as Record<string, string>)[row.state];
    if (resolved) return `${kind} · ${row.id.slice(0, 8).toUpperCase()} · ${resolved}`;
    return `${kind} · ${row.id.slice(0, 8).toUpperCase()} · ${row.state === "approved" ? "Menunggu aktivasi" : row.kind === "transfer" ? "Menunggu ponsel lama" : "Menunggu HR"}`;
  }
  if (row.state === "device.invalid_signature") return "Tanda tangan perangkat ditolak";
  const status = ({ active: "Aktif", suspended: "Ditangguhkan", revoked: "Dicabut", replaced: "Diganti" } as Record<string, string>)[row.state];
  if (!("model" in row)) return status;
  return [status, row.model || "Model belum tercatat", row.os_version, row.app_version && `Aplikasi ${row.app_version}`].filter(Boolean).join(" · ");
}

export function DeviceManagement({ actor, supervisor = false }: { actor: string; supervisor?: boolean }) {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<View>(supervisor ? "active" : "pending");
  const [pages, setPages] = useState<string[]>([]);
  const [target, setTarget] = useState<{ row: Device; action: Action }>();
  const [reason, setReason] = useState("");
  const client = useQueryClient();
  const cursor = pages.at(-1);
  const query = useQuery({
    queryKey: ["device-management", actor, supervisor, view, cursor], enabled: open && view !== "shared",
    queryFn: ({ signal }) => api.get<Result>("/admin/devices", { params: { view, cursor }, signal }),
  });
  const verify = useMutation({
    mutationFn: stepUp,
    onSuccess: () => client.invalidateQueries({ queryKey: ["device-management"] }),
  });
  const change = useMutation({
    mutationFn: async ({ row, action }: NonNullable<typeof target>) => {
      if (action === "refer") return api.post(`/admin/device-referrals/${row.id}`, { reason: reason.trim() });
      const decision = action === "approve" || action === "deny";
      return api.post(decision ? `/admin/device-requests/${row.id}/decision` : `/admin/devices/${row.id}/${action}`,
        { reason: reason.trim(), ...(decision && { approve: action === "approve" }) });
    },
    onSuccess: async () => {
      setTarget(undefined);
      await Promise.all(["device-management", "admin-user-device", "admin-users"].map(key =>
        client.invalidateQueries({ queryKey: [key] })));
    },
  });
  function button(row: Device, action: Action) {
    return <Button size="sm" variant="outline" onClick={() => {
      change.reset(); setReason(""); setTarget({ row, action });
    }}>{actions[action]}</Button>;
  }
  return <section className="rounded-lg border border-slate-200 bg-white">
    <button className="flex w-full items-center gap-2 p-4 text-sm font-semibold" aria-expanded={open}
      onClick={() => setOpen(!open)}>
      <Smartphone className="size-4 text-indigo-700" />Manajemen Perangkat
      <ChevronDown className={open ? "ml-auto size-4 rotate-180" : "ml-auto size-4"} />
    </button>
    {open && <div className="px-4 pb-4">
      <div className="flex flex-wrap gap-1 border-b pb-3">
        {(Object.keys(views) as View[]).filter(key => !supervisor || key === "active" || key === "suspended").map(key =>
          <Button key={key} size="sm" variant={view === key ? "secondary" : "ghost"} aria-pressed={view === key}
            onClick={() => { setView(key); setPages([]); }}>{views[key]}</Button>)}
        {view !== "shared" && <Button size="sm" variant="ghost" aria-label="Perbarui perangkat"
          disabled={query.isFetching} onClick={() => void query.refetch()}><RefreshCw /></Button>}
      </div>
      {view === "shared" ? <p className="pt-4 text-sm">Mode kios belum diaktifkan.</p>
        : query.isError ? <p role="alert">Gagal memuat perangkat. Coba perbarui daftar.</p>
        : query.isPending ? <p role="status">Memuat perangkat…</p>
        : <div className="divide-y text-sm">
          {!supervisor && !query.data.fresh_mfa && query.data.items.length > 0 && ["pending", "suspended", "active", "referrals"].includes(view) &&
            <div className="flex flex-wrap items-center gap-3 py-3">
              <span>Verifikasi ulang untuk meninjau pemulihan atau mencabut akses.</span>
              <Button size="sm" disabled={verify.isPending} onClick={() => verify.mutate()}>Verifikasi dengan kunci akses</Button>
              {verify.isError && <span role="alert">Verifikasi gagal. Masuk dengan kunci akses dan coba lagi.</span>}
            </div>}
          {!query.data.items.length && <p className="pt-4 text-muted-foreground">Belum ada data untuk kategori ini.</p>}
          {query.data.items.map(row => <article key={row.id} className="flex flex-wrap items-center gap-3 py-3">
            <div className="min-w-44 flex-1"><strong>{row.name}</strong><p className="text-xs text-muted-foreground">{row.organization}</p>
              {row.office !== undefined && <p className="text-xs">{row.office || "Lokasi utama belum ditetapkan"}</p>}</div>
            <div className="min-w-0 flex-[2_1_18rem] break-words">
              <p>{supervisor ? (row.state === "active" ? "Aktif" : "Ditangguhkan") : description(row)}</p>
              {row.identity_verified !== undefined && <p>{row.identity_verified ? "Wajah dan keaktifan terverifikasi" : "Bukti identitas belum terverifikasi"}</p>}
              {row.reason && <p>Alasan · {reasonLabels.get(row.reason) ?? row.reason}</p>}
              {row.referral_reason && <p>Laporan supervisor · {row.referral_reason}</p>}
              {row.account_apk_risk !== undefined && <p>Risiko APK akun (30 hari) · {({
                low: "Rendah", high: "Tinggi", review: "Perlu tinjauan", unknown: "Belum terverifikasi",
              } as Record<string, string>)[row.account_apk_risk ?? ""] ?? "Belum ada data"}</p>}
              {row.last_sync_at !== undefined && <p>Sinkronisasi absensi luring terakhir · {row.last_sync_at ? format(row.last_sync_at) : "Belum tercatat"}</p>}
              <p className="text-xs text-muted-foreground">
                {row.kind ? "Diajukan " : view === "alerts" || view === "notices" || view === "apk" ? "" : "Terdaftar "}{format(row.date)}
                {row.expires_at && ` · Berlaku hingga ${format(row.expires_at)}`}
                {row.last_seen_at && ` · Kontak terakhir ${format(row.last_seen_at)}`}
                {row.suspended_at && ` · Ditangguhkan ${format(row.suspended_at)}`}
                {row.ended_at && ` · Berakhir ${format(row.ended_at)}`}
              </p>
            </div>
            {supervisor && (row.referred ? <span>Sudah dilaporkan ke HR</span> : button(row, "refer"))}
            {!supervisor && view === "pending" && row.kind === "recovery" && row.state === "pending" && (row.independent
              ? query.data.fresh_mfa && <>{button(row, "deny")}{row.identity_verified && button(row, "approve")}</> : <span>Perlu admin lain</span>)}
            {!supervisor && (view === "active" || view === "referrals") && row.state === "active" && button(row, "suspend")}
            {!supervisor && query.data.fresh_mfa && (view === "active" || view === "suspended" || view === "referrals") && button(row, "revoke")}
          </article>)}
          {(cursor || query.data.next_cursor) && <div className="flex gap-2 pt-2">
            <Button variant="outline" disabled={!cursor} onClick={() => setPages(pages.slice(0,-1))}>Sebelumnya</Button>
            <Button variant="outline" disabled={!query.data.next_cursor} onClick={() => setPages([...pages, query.data.next_cursor!])}>Berikutnya</Button>
          </div>}
        </div>}
    </div>}
    <Dialog open={!!target} onOpenChange={value => { if (!value && !change.isPending) setTarget(undefined); }}>
      {target && <DialogContent>
        <DialogHeader><DialogTitle>{actions[target.action]} · {target.row.name}</DialogTitle>
          <DialogDescription>{target.action === "refer"
            ? "Jelaskan gangguan dan referensi bukti tanpa data rahasia. HR akan meninjau laporan. Akses tetap berlaku hingga ditangguhkan."
            : target.action === "suspend"
            ? "Sesi ponsel segera berakhir. Penggantian tetap memerlukan persetujuan."
            : "Tindakan ini memerlukan verifikasi MFA dalam lima menit terakhir."}</DialogDescription></DialogHeader>
        <Input aria-label="Alasan tindakan" placeholder="Alasan tindakan" maxLength={500} value={reason} onChange={e => setReason(e.target.value)} />
        {change.isError && <p role="alert">{change.error.message.includes("fresh_mfa_required")
          ? "Verifikasi kedaluwarsa. Tutup dialog, perbarui daftar, lalu verifikasi ulang."
          : change.error.message.includes("already_referred") ? "Laporan sudah diterima HR. Perbarui daftar."
          : "Tindakan gagal. Perbarui daftar dan periksa status perangkat."}</p>}
        <DialogFooter>
          <Button variant="outline" disabled={change.isPending} onClick={() => setTarget(undefined)}>Batal</Button>
          <Button disabled={change.isPending || reason.trim().length < 3} onClick={() => change.mutate(target)}>{actions[target.action]}</Button>
        </DialogFooter>
      </DialogContent>}
    </Dialog>
  </section>;
}
