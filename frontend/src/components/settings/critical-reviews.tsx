"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";

type Review = {
  id: string; requester: string; target: string; organization_id: string; summary: string;
  expires_at: string; action: string; state: "pending" | "approved" | "rejected";
  mine: boolean; can_decide: boolean;
};
const labels = {pending: "Menunggu", approved: "Disetujui", rejected: "Ditolak"};

export function CriticalReviews({ actor }: { actor: string }) {
  const queue = useQuery({
    queryKey: ["critical-reviews", actor], retry: false, gcTime: 0,
    queryFn: () => api.get<Review[]>("auth/web/reviews"),
    refetchInterval: 30_000,
  });
  const decision = useMutation({
    mutationFn: async ({ id, approve }: { id: string; approve: boolean }) => {
      await stepUp();
      await api.post("auth/web/reviews/" + id, { approve });
    },
    onSettled: () => queue.refetch(),
  });
  if (queue.isPending) return <p role="status">Memuat permintaan…</p>;
  if (queue.isError) return <p role="alert">Permintaan tidak tersedia. Periksa sesi dan hak akses.</p>;
  return <section className="space-y-3 text-sm">
    <h3 className="font-semibold">Persetujuan tindakan kritis</h3>
    <p>Periksa organisasi, sasaran dan perubahan sebelum memutuskan. Persetujuan berlaku sekali sampai waktu yang tercantum.</p>
    {decision.isError && <p role="alert">Keputusan gagal. Periksa verifikasi dan status permintaan.</p>}
    {!queue.data.length && <p>Tidak ada permintaan aktif.</p>}
    {queue.data.map(item => <article key={item.id} className="space-y-2 break-words border-t pt-3">
      <strong>{item.action} · {labels[item.state]}</strong>
      <p>{item.summary}</p>
      <p className="break-all text-xs">Organisasi {item.organization_id}<br />
        Pengaju {item.mine ? "Anda" : item.requester}<br />Sasaran {item.target}</p>
      <p>Berlaku hingga {new Date(item.expires_at).toLocaleString("id-ID")}</p>
      {item.mine && item.state === "approved" && <p>Ulangi tindakan yang sama untuk menjalankan perubahan.</p>}
      {item.can_decide && !item.mine && <div className="flex gap-2">
        <Button disabled={decision.isPending} onClick={() => decision.mutate({id: item.id, approve: true})}>Setujui</Button>
        <Button variant="outline" disabled={decision.isPending} onClick={() => decision.mutate({id: item.id, approve: false})}>Tolak</Button>
      </div>}
    </article>)}
  </section>;
}
