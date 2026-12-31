import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { api } from "@/lib/api/client";
import { dateLabel } from "@/lib/timezone";
import { ReviewDecision } from "./review-decision";

const labels = {
  pending_peer: "Menunggu rekan", pending_requester: "Menunggu konfirmasi pengaju", pending_supervisor: "Rekan setuju · Menunggu supervisor",
  rejected: "Ditolak", invalidated: "Batal karena validasi ulang", published: "Revisi terbit",
};
type Swap = {
  id: string;
  requester_name: string;
  requester_date: string;
  requester_shift: string;
  peer_name: string;
  peer_date: string | null;
  peer_shift: string | null;
  reason: string;
  status: keyof typeof labels;
  decision_note: string | null;
  can_decide: boolean;
};

export function SwapReview({ office, week, scope }: { office: string; week: string; scope: string }) {
  const [open, setOpen] = useState(false);
  const cache = useQueryClient();
  const swaps = useQuery({
    queryKey: ["shift-matrix", scope, "swaps", office, week],
    enabled: open,
    retry: false,
    gcTime: 0,
    staleTime: 0,
    queryFn: () => api.get<Swap[]>("shift-matrix/swaps", { params: { office_id: office, week_start: week } }),
  });
  const decision = useMutation({
    mutationFn: ({ id, approve, note }: { id: string; approve: boolean; note: string }) =>
      api.post<Pick<Swap, "status" | "decision_note">>(`shift-matrix/swaps/${id}/review`, { approve, note }),
    onSettled: async () => {
      await Promise.all([
        cache.invalidateQueries({ queryKey: ["shift-matrix"] }),
        cache.invalidateQueries({ queryKey: [`shift-matrix/exceptions/${office}`] }),
      ]);
    },
  });
  return <section className="space-y-3 rounded-lg border bg-white p-4 text-sm">
    <button type="button" className="w-full text-left text-base font-semibold" aria-expanded={open}
      onClick={() => setOpen(!open)}>Persetujuan tukar shift {open ? "−" : "+"}</button>
    {open && <>
      <p>Periksa kedua penugasan. Persetujuan memeriksa ulang konflik dan jam kerja sebelum menerbitkan revisi untuk kedua personel.</p>
      <Button variant="outline" size="sm" disabled={swaps.isFetching || decision.isPending}
        onClick={() => { decision.reset(); void swaps.refetch(); }}>Perbarui pengajuan</Button>
      {swaps.isLoading && <p>Memuat pengajuan…</p>}
      {swaps.isError && <Alert variant="destructive">Pengajuan tukar shift gagal dimuat.</Alert>}
      {decision.isError && <Alert variant="destructive">{decision.error.message}</Alert>}
      {decision.isSuccess && <Alert variant={decision.data.status === "invalidated" ? "warning" : "info"}>
        {labels[decision.data.status]}. {decision.data.status === "invalidated" && "Jadwal lama tetap berlaku. "}{decision.data.decision_note}
      </Alert>}
      {swaps.isSuccess && !swaps.data.length && <p>Tidak ada pengajuan untuk minggu ini.</p>}
      {swaps.isSuccess && swaps.data.map(item => <article key={item.id} className="space-y-2 rounded-md border p-3">
        <h3 className="font-medium">{labels[item.status]}</h3>
        <div className="grid gap-2 sm:grid-cols-2">
          <p>Pengaju · {item.requester_name}<br />{dateLabel(item.requester_date)} · {item.requester_shift}</p>
          <p>Rekan · {item.peer_name}<br />{item.peer_date && item.peer_shift ? dateLabel(item.peer_date) + " · " + item.peer_shift : "Menunggu pilihan rekan"}</p>
        </div>
        <p>Alasan · {item.reason}</p>
        {item.decision_note && <p>Catatan · {item.decision_note}</p>}
        {item.status === "pending_supervisor" && item.peer_date && item.peer_shift && item.can_decide &&
          <ReviewDecision approveLabel="Setujui dan terbitkan revisi" maxLength={300}
            busy={decision.isPending || swaps.isFetching}
            submit={(approve, note) => decision.mutate({ id: item.id, approve, note })} />}
      </article>)}
    </>}
  </section>;
}
