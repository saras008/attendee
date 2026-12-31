"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";

type Review = {
  days_left: number; signature_verified: boolean; id: string; proof_id: string; status: "supervisor" | "hr"; captured_at: string;
  expires_at: string; reason: string; name: string; event: string; note?: string;
};

function Decision({ item, reload }: { item: Review; reload: () => void }) {
  const [note, setNote] = useState("");
  const [verified, setVerified] = useState(false);
  const hr = item.status === "hr";
  const days = item.days_left;
  const decision = useMutation({
    mutationFn: (approve: boolean) => api.post("/photo-reviews/" + item.id, {
      approve, note: note.trim(), identity_verified: verified,
    }),
    onSuccess: reload,
  });
  const disabled = note.trim().length < 10 || decision.isPending;
  return <article className="space-y-3 border-t py-4">
    <h3 className="font-medium">{item.name} · {item.event === "check_in" ? "Masuk" : "Pulang"} · {new Date(item.captured_at).toLocaleString("id-ID", { timeZoneName: "short" })}</h3>
    <p className="font-mono text-xs">{item.proof_id}</p>
    {days <= 7 && <p className="text-amber-800">{days <= 0 ? "Masa simpan berakhir" : "Sisa masa simpan " + days + " hari"}</p>}
    <p>{item.signature_verified ? "Tanda tangan perangkat atas sidik digital foto terverifikasi" : "Perlu tinjauan • Tanda tangan tidak tersedia atau tidak valid"}</p>
    <p>Alasan petugas — {item.reason}</p>
    {hr ? <p>Pemeriksaan supervisor — {item.note}</p> :
      <label className="flex gap-2"><input type="checkbox" checked={verified} onChange={e => setVerified(e.target.checked)} />Saya telah memeriksa kartu karyawan, foto di perangkat, nomor bukti dan bukti pendukung lain.</label>}
    <textarea aria-label="Catatan pemeriksaan" className="w-full rounded border p-2" maxLength={500} placeholder="Catatan dan bukti pendukung independen (minimal 10 karakter)" value={note} onChange={e => setNote(e.target.value)} />
    <div className="flex gap-2">
      <Button disabled={disabled || (!hr && (!verified || days <= 0))} onClick={() => decision.mutate(true)}>{hr ? "Setujui" : "Teruskan ke HR"}</Button>
      <Button variant="outline" disabled={disabled} onClick={() => decision.mutate(false)}>Tolak</Button>
    </div>
    {decision.isError && <p role="alert">Keputusan belum tersimpan. Periksa penugasan, periode payroll dan status absensi.</p>}
  </article>;
}

export function PhotoReviews({ scope }: { scope: string }) {
  const query = useQuery({ queryKey: ["photo-reviews", scope], queryFn: () => api.get<Review[]>("/photo-reviews"), retry: false, refetchInterval: 60000 });
  if (query.isError || !query.data?.length) return null;
  return <details className="rounded-xl border bg-white p-4 text-sm">
    <summary className="cursor-pointer font-medium">Validasi manual absensi ({query.data.length})</summary>
    {query.data.map(item => <Decision key={item.id} item={item} reload={() => void query.refetch()} />)}
  </details>;
}
