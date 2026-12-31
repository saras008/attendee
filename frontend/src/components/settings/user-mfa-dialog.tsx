import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { UserItem } from "@/lib/api/types";
import { answerPasskey, type PasskeyPrompt } from "@/lib/auth/passkeys";

const labels = {
  inactive: "Belum aktif",
  pending: "Menunggu aktivasi",
  expired: "Kode kedaluwarsa",
  active: "Aktif",
};
type Status = { status: keyof typeof labels; expires_at: string | null };
type Issued = { action: "issued"; ticket: string; expires_at: string };
type Result = Issued | PasskeyPrompt | { action: "totp" };

function mfaError(error: unknown) {
  if (!(error instanceof Error)) return "Kode aktivasi tidak dapat diterbitkan.";
  switch (error.message) {
    case "otp_invalid": return "Kode salah atau sudah digunakan. Tunggu kode Authenticator berikutnya.";
    case "passkey_invalid":
    case "web_challenge_expired": return "Verifikasi Passkey gagal atau kedaluwarsa. Coba lagi.";
    case "web_session_required":
    case "passkey_session_required": return "Aktifkan 2FA web di server dan masuk kembali dengan 2FA administrator.";
    default: return error.message;
  }
}

export function UserMfaDialog({ account, onClose }: { account: UserItem; onClose: () => void }) {
  const path = endpoints.admin.userMfa(account.id);
  const query = useQuery({
    queryKey: ["user-mfa", account.id],
    queryFn: ({ signal }) => api.get<Status>(path, { signal }),
    gcTime: 0, retry: false, refetchOnWindowFocus: false,
  });
  const [email, setEmail] = useState("");
  const [verified, setVerified] = useState(false);
  const [reason, setReason] = useState("");
  const [otp, setOtp] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [issued, setIssued] = useState<Issued | null>(null);
  const status = query.data?.status;
  const reset = status === "active";
  const operation = reset ? "reset" : status === "inactive" ? "issue" : "reissue";

  async function submit() {
    setBusy(true);
    setError("");
    try {
      const body = { operation, verified_email: email.trim(), identity_verified: verified,
        reason: reason.trim(), web_origin: window.location.origin };
      let result = await api.post<Result>(path, { ...body, otp: otp || undefined });
      if (result.action === "authenticate") {
        const proof = await answerPasskey(result);
        result = await api.post<Result>(path, { ...body, proof });
      }
      if (result.action === "totp") setOtp("");
      else if (result.action === "issued") setIssued(result);
      else throw new Error("Verifikasi administrator gagal.");
    } catch (err) {
      setError(mfaError(err));
      setOtp(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={open => { if (!open && !busy) onClose(); }}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Kelola 2FA web</DialogTitle>
          <DialogDescription>{account.full_name} · {account.email}</DialogDescription>
        </DialogHeader>
        {issued ? <>
          <p role="status">Kode aktivasi berlaku hingga {new Date(issued.expires_at).toLocaleString("id-ID")} (15 menit).</p>
          <code className="select-all break-all rounded-md bg-muted p-3">{issued.ticket}</code>
          <p className="text-sm">Kode hanya ditampilkan sekali. Sampaikan secara pribadi melalui saluran yang sudah diverifikasi. Jangan simpan di chat atau catatan.</p>
          <DialogFooter><Button onClick={onClose}>Selesai</Button></DialogFooter>
        </> : query.isPending ? <p role="status">Memuat status 2FA…</p>
          : query.isError ? <p role="alert">{mfaError(query.error)}</p>
          : <form className="space-y-4 text-sm" onSubmit={event => { event.preventDefault(); void submit(); }}>
            <p>Status 2FA · <strong>{labels[query.data.status]}</strong></p>
            {query.data.expires_at && <p>Berlaku hingga {new Date(query.data.expires_at).toLocaleString("id-ID")}. Kode baru membatalkan kode sebelumnya.</p>}
            {reset && <p className="text-destructive">Reset akan mencabut semua sesi web, Passkey, Authenticator, dan kode pemulihan lama. Pengguna harus mendaftar ulang.</p>}
            <fieldset disabled={busy || otp !== null} className="space-y-3">
              <label className="block space-y-1">Email terverifikasi
                <Input type="email" required autoComplete="off" value={email} onChange={e => setEmail(e.target.value)} />
              </label>
              {reset && <label className="block space-y-1">Alasan reset
                <Input required maxLength={500} value={reason} onChange={e => setReason(e.target.value)} />
              </label>}
              <label className="flex items-start gap-2">
                <input type="checkbox" required checked={verified} onChange={e => setVerified(e.target.checked)} />
                Saya sudah memverifikasi identitas pengguna dan kepemilikan email melalui saluran independen.
              </label>
            </fieldset>
            {otp !== null && <label className="block">Kode Authenticator administrator
              <Input inputMode="numeric" autoComplete="one-time-code" required pattern="[0-9]{6}" maxLength={6}
                value={otp} onChange={e => setOtp(e.target.value)} />
            </label>}
            {otp !== null && <p>Gunakan kode baru dari aplikasi Authenticator Anda sendiri.</p>}
            {error && <p role="alert" className="text-destructive">{error}</p>}
            <DialogFooter>
              <Button type="button" variant="outline" disabled={busy} onClick={onClose}>Batal</Button>
              <Button type="submit" variant={reset ? "destructive" : "default"}
                disabled={busy || !verified || !email.trim() || (reset && reason.trim().length < 3)}>
                {busy ? "Memverifikasi…" : reset ? "Reset 2FA dan buat kode" : operation === "issue" ? "Buat kode aktivasi" : "Terbitkan ulang"}
              </Button>
            </DialogFooter>
          </form>}
      </DialogContent>
    </Dialog>
  );
}
