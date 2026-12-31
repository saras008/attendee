"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";

type Request = { review?: boolean; id: string; name: string; kind: string; proof_id: string };

function Resolution({ item, reload }: { item: Request; reload: () => void }) {
  const [reason, setReason] = useState("");
  const save = useMutation({
    mutationFn: (decision: string) => api.post("/photo-privacy/" + item.id, { decision, reason }),
    onSuccess: reload,
  });
  const disabled = save.isPending || reason.trim().length < 5;
  return <section className="space-y-3 border-t py-3">
    <p>{item.name} · {item.kind} · {item.proof_id}</p>
    {item.review && <p role="status">Penahanan aktif. Tinjau bersama petugas privasi.</p>}
    <p className="text-sm">Verifikasi pemilik dan proses penghapusan terlebih dahulu. Tombol ini hanya mencatat keputusan HR.</p>
    <input className="w-full rounded border p-2" placeholder="Alasan dan tindakan HR" maxLength={300} value={reason} onChange={e => setReason(e.target.value)} />
    <div className="flex gap-3">
      <Button disabled={disabled || item.review} onClick={() => save.mutate("completed")}>Catat sudah dihapus</Button>
      <Button variant="outline" disabled={disabled} onClick={() => save.mutate("denied")}>Tolak</Button>
    </div>
    {save.isError && <p role="alert">Gagal mencatat keputusan.</p>}
  </section>;
}

export function PhotoPrivacy() {
  const query = useQuery({ queryKey: ["photo-privacy"], queryFn: () => api.get<Request[]>("/photo-privacy"), retry: false });
  if (!query.data?.length) return null;
  return <section className="mt-5 max-w-xl rounded-xl border p-5">
    <h2 className="font-semibold">Permintaan penghapusan foto</h2>
    {query.data.map(item => <Resolution key={item.id} item={item} reload={() => void query.refetch()} />)}
  </section>;
}
